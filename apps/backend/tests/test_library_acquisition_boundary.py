"""Regression gates for the dormant acquisition feature, without app startup."""
import ast
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from nexus.guardian import Decision, Policy, RuntimeGuardian
from nexus.library_acquisition_native_job import ACTIONS

PACKAGE = Path(__file__).resolve().parents[1] / "nexus"
MAIN = PACKAGE / "main.py"
PREFIXES = ("library_acquisition_", "library_torrent_", "library_seeding_", "library_media_", "library_knowledge_")


def experimental(name):
    return any(part.startswith(PREFIXES) for part in name.split("."))


def modules(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield node.module or ""
            yield from (alias.name for alias in node.names)


def route_inventory(router, prefix="", ancestors=frozenset()):
    """Enumerate effective leaf routes, or fail closed on unsupported topology."""
    from fastapi import APIRouter, routing
    from starlette.routing import Route, WebSocketRoute

    if not isinstance(router, APIRouter) or id(router) in ancestors:
        raise AssertionError("Unsupported or recursive router topology")
    ancestors = ancestors | {id(router)}
    # Older FastAPI versions flatten includes; newer versions retain them.
    included = getattr(routing, "_IncludedRouter", ())
    # Also account for low-priority routes in versions supporting them.
    entries = [*router.routes, *getattr(router, "_low_priority_routes", ())]
    for route in entries:
        if isinstance(route, included):
            context = route.include_context
            child = route.original_router
            if (context.included_router is not child
                    or not isinstance(context.prefix, str)):
                raise AssertionError("Unsupported router inclusion context")
            yield from route_inventory(child, prefix + context.prefix, ancestors)
        elif isinstance(route, (Route, WebSocketRoute)):
            if not isinstance(route.path, str) or not callable(route.endpoint):
                raise AssertionError("Unsupported route leaf")
            yield prefix + route.path, route.endpoint
        else:
            # Opaque ASGI mounts/hosts and unknown future types need explicit
            # review rather than silently disappearing from the security audit.
            raise AssertionError(f"Unsupported route type: {type(route).__name__}")


def assert_no_acquisition_routes(test, routes):
    for path, endpoint in routes:
        parts = path.lower().strip("/").split("/")
        test.assertFalse({"acquisition", "torrent", "quarantine", "seeding", "reseeding", "library-media", "library_media", "library-knowledge", "library_knowledge"} & set(parts), path)
        test.assertFalse(experimental(getattr(endpoint, "__module__", "")), path)


# Full checkouts must have FastAPI: absence there is an import failure, not
# grounds for skipping. The minimal development checkout may lack dependencies.
@unittest.skipUnless(find_spec("fastapi") or (PACKAGE / "core.py").is_file(),
                     "FastAPI unavailable in partial backend checkout")
class RouteInventoryTests(unittest.TestCase):
    def test_effective_nested_paths_including_repeated_router_and_hidden_routes(self):
        from fastapi import APIRouter, FastAPI

        app = FastAPI()
        outer = APIRouter(prefix="/outer")
        inner = APIRouter(prefix="/inner")

        @inner.get("/hidden", include_in_schema=False)
        def hidden():
            raise AssertionError("Endpoint must not be executed")

        @inner.websocket("/socket")
        async def socket(websocket):
            raise AssertionError("WebSocket must not be executed")

        outer.include_router(inner, prefix="/first")
        outer.include_router(inner, prefix="/second")
        app.include_router(outer, prefix="/api")
        routes = dict(route_inventory(app.router))
        for added in ("first", "second"):
            base = "/api/outer/" + added + "/inner"
            self.assertIs(routes[base + "/hidden"], hidden)
            self.assertIs(routes[base + "/socket"], socket)
        assert_no_acquisition_routes(self, routes.items())

    def test_forbidden_effective_prefix_and_hidden_endpoint_are_rejected(self):
        from fastapi import APIRouter, FastAPI

        for forbidden_path in ("acquisition", "torrent", "quarantine", "seeding", "reseeding", "library-media", "library_media", "library-knowledge", "library_knowledge"):
            with self.subTest(prefix=forbidden_path):
                app = FastAPI()
                outer, inner = APIRouter(), APIRouter()

                @inner.get("/innocent", include_in_schema=False)
                def innocent():
                    raise AssertionError("Endpoint must not be executed")

                outer.include_router(inner, prefix="/" + forbidden_path)
                app.include_router(outer, prefix="/api")
                routes = list(route_inventory(app.router))
                self.assertIn(("/api/" + forbidden_path + "/innocent", innocent), routes)
                with self.assertRaisesRegex(AssertionError, "/api/" + forbidden_path):
                    assert_no_acquisition_routes(self, routes)

        for module in ("nexus.library_acquisition_native_job", "nexus.library_seeding_state", "nexus.library_media_subtitles", "nexus.library_knowledge_preview"):
            with self.subTest(module=module):
                app = FastAPI()
                inner = APIRouter()

                def disguised():
                    raise AssertionError("Endpoint must not be executed")

                disguised.__module__ = module
                inner.add_api_route("/innocent", disguised, include_in_schema=False)
                app.include_router(inner, prefix="/api")
                routes = list(route_inventory(app.router))
                self.assertIn(("/api/innocent", disguised), routes)
                with self.assertRaisesRegex(AssertionError, "/api/innocent"):
                    assert_no_acquisition_routes(self, routes)

    def test_opaque_mount_fails_closed(self):
        from fastapi import FastAPI

        app = FastAPI()
        app.mount("/opaque", FastAPI())
        with self.assertRaisesRegex(AssertionError, "Unsupported route type"):
            list(route_inventory(app.router))


class BoundaryTests(unittest.TestCase):
    def test_media_boundary_rejects_paths_and_disguised_endpoint(self):
        def harmless():
            raise AssertionError("Endpoint must not be executed")
        for path in ("/api/library-media", "/api/library_media", "/api/library-knowledge", "/api/library_knowledge"):
            with self.subTest(path=path), self.assertRaises(AssertionError):
                assert_no_acquisition_routes(self, [(path, harmless)])
        for module in ("nexus.library_media_subtitles", "nexus.library_knowledge_preview"):
            harmless.__module__ = module
            with self.subTest(module=module), self.assertRaises(AssertionError):
                assert_no_acquisition_routes(self, [("/api/innocent", harmless)])

    def policy(self):
        # Read the actual Foundation policy instead of reproducing its allowlist.
        tree = ast.parse(MAIN.read_text())
        calls = [node for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                 and node.func.id == "Policy"]
        self.assertEqual(len(calls), 1)
        values = {kw.arg: kw.value for kw in calls[0].keywords}
        self.assertEqual(set(values), {"allowed", "approval_required"})
        for expr in values.values():
            self.assertIsInstance(expr, ast.Call)
            self.assertIsInstance(expr.func, ast.Name)
            self.assertEqual(expr.func.id, "frozenset")
            self.assertEqual(len(expr.args), 1)
            self.assertFalse(expr.keywords)
        allowed = ast.literal_eval(values["allowed"].args[0])
        self.assertIsInstance(allowed, set)
        self.assertEqual(ast.dump(values["approval_required"].args[0]),
                         ast.dump(ast.Name(id="approvals", ctx=ast.Load())))
        assignments = [node for node in ast.walk(tree)
                       if isinstance(node, ast.Name) and node.id == "approvals"
                       and isinstance(node.ctx, ast.Store)]
        self.assertEqual(len(assignments), 1)
        assignments = [node for node in ast.walk(tree)
                       if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == "approvals"
                               for target in node.targets)]
        self.assertEqual(len(assignments), 1)
        approvals = ast.literal_eval(assignments[0].value)
        self.assertIsInstance(approvals, set)
        # Only the restrictive mode-specific removal may alter that set.
        uses = [node for node in ast.walk(tree)
                if isinstance(node, ast.Name) and node.id == "approvals"
                and isinstance(node.ctx, ast.Load)]
        self.assertEqual(len(uses), 2)
        mutations = [node for node in ast.walk(tree)
                     if isinstance(node, ast.Call)
                     and isinstance(node.func, ast.Attribute)
                     and isinstance(node.func.value, ast.Name)
                     and node.func.value.id == "approvals"]
        self.assertEqual(len(mutations), 1)
        self.assertEqual(mutations[0].func.attr, "remove")
        self.assertEqual([ast.literal_eval(arg) for arg in mutations[0].args],
                         ["network.external"])
        self.assertFalse(mutations[0].keywords)
        self.assertTrue(all(isinstance(action, str) for action in allowed | approvals))
        return frozenset(allowed), frozenset(approvals)

    def library_actions(self):
        # Discover all literal action declarations, also covering quarantine
        # scan/review/recovery and the catalog, not just this adapter's gates.
        actions = set()
        for path in PACKAGE.glob("library_*.py"):
            for node in ast.parse(path.read_text()).body:
                if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                        and isinstance(node.value.value, str)
                        and node.value.value.startswith("library.")):
                    actions.add(node.value.value)
        self.assertTrue(set(ACTIONS) <= actions)
        self.assertGreaterEqual(len(actions), 20)
        return actions

    def test_foundation_policy_excludes_library_even_in_broadest_mode(self):
        allowed, approvals = self.policy()
        self.assertFalse(any(action.startswith("library.") for action in allowed | approvals))
        actions = self.library_actions()
        with TemporaryDirectory() as directory:
            for name, grants in (("broadest", approvals),
                                 ("offline", approvals - {"network.external"})):
                guardian = RuntimeGuardian(Path(directory) / (name + ".sqlite"),
                                           Policy(allowed, grants))
                for action in sorted(actions):
                    with self.subTest(mode=name, action=action):
                        self.assertEqual(guardian.policy.evaluate(action), Decision.DENY)
                        with self.assertRaises(PermissionError):
                            guardian.require(action)
                        with self.assertRaises(PermissionError):
                            guardian.approve(action, "synthetic-fixture")
                        self.assertTrue(guardian.audit(action=action, decision="deny"))

    def test_unrelated_network_approval_cannot_authorize_library_jobs(self):
        allowed, approvals = self.policy()
        with TemporaryDirectory() as directory:
            guardian = RuntimeGuardian(Path(directory) / "guardian.sqlite",
                                       Policy(allowed, approvals))
            token = guardian.approve("network.external", "synthetic-fixture")
            for action in sorted(self.library_actions()):
                with self.subTest(action=action), self.assertRaises(PermissionError):
                    guardian.require(action, scope="synthetic-fixture", approval=token)
            # No network operation: this only checks the intended token scope.
            guardian.require("network.external", scope="synthetic-fixture", approval=token)

    def test_experimental_modules_not_imported_by_production_modules(self):
        for path in sorted(PACKAGE.rglob("*.py")):
            tree = ast.parse(path.read_text(), filename=str(path))
            if path.name.startswith("library_"):
                # Library modules are internal; no HTTP exposure there either.
                for name in modules(tree):
                    self.assertNotIn(name.split(".")[0], {"fastapi", "starlette"}, str(path))
                continue
            for name in modules(tree):
                self.assertFalse(experimental(name), f"{path}: {name}")
            # Catch literal dynamic imports as well as static imports.
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    value = node.value
                    if value.startswith(tuple("nexus." + prefix for prefix in PREFIXES)):
                        self.fail(f"{path}: experimental module reference {value}")

    @unittest.skipUnless((PACKAGE / "core.py").is_file(), "Requires full backend checkout")
    def test_actual_application_routes_exclude_acquisition(self):
        # Import a route table only. Do not run lifespan or open any live DB.
        from nexus.main import app

        routes = list(route_inventory(app.router))
        self.assertTrue(any(path == "/health" for path, _ in routes))
        self.assertGreater(len(routes), 1)
        assert_no_acquisition_routes(self, routes)
