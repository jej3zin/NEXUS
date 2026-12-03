import re


def validate_arguments(name, arguments):
    """Side-effect-free validation, shared by preflight and dispatch."""
    if not isinstance(arguments, dict):
        raise ValueError("Invalid tool arguments")
    if name == "memory_search":
        query = arguments.get("query")
        if set(arguments) != {"query"} or not isinstance(query, str) or not query.strip() or len(query) > 200:
            raise ValueError("Invalid query")
    elif name == "skill_list":
        if arguments:
            raise ValueError("Invalid skill discovery")
    elif name == "skill_run":
        from nexus.skills import SLUG, LIMIT, validate_input
        if set(arguments) != {"slug", "version", "text"}:
            raise ValueError("Invalid skill invocation")
        slug, version = arguments["slug"], arguments["version"]
        if not isinstance(slug, str) or not SLUG.fullmatch(slug) or type(version) is not int or not 1 <= version <= LIMIT:
            raise ValueError("Invalid skill reference")
        validate_input(arguments["text"])
    elif name == "research_plan":
        from nexus.research import plan_files
        if set(arguments) != {"owner", "repo", "commit", "files"} or not all(isinstance(arguments[k], str) for k in ("owner", "repo", "commit")) or not isinstance(arguments["files"], list) or not all(isinstance(p, str) for p in arguments["files"]):
            raise ValueError("Invalid research plan arguments")
        plan_files(**arguments)
    else:
        raise ValueError("Unsupported tool")


def research_scope_matches(goal, arguments):
    def literal(value):
        return bool(re.search(r"(?<![A-Za-z0-9_./-])" + re.escape(value) + r"(?![A-Za-z0-9_./-])", goal))
    repository = arguments["owner"] + "/" + arguments["repo"]
    return (literal(repository) or literal("https://github.com/" + repository)) and literal(arguments["commit"]) and all(literal(path) for path in arguments["files"])


def skill_reference_matches(arguments, catalog):
    return (arguments["slug"], arguments["version"]) in catalog


def available_skills(skills, guardian):
    if skills is None:
        return set()
    try:
        return {(item["slug"], item["version"]) for item in skills.discover(guardian)}
    except PermissionError:
        return set()


def dispatch(name, arguments, memory, guardian, skills=None, advanced=None):
    guardian.require("agents.run")
    validate_arguments(name, arguments)
    if name == "skill_list":
        if skills is None or arguments != {}:
            raise ValueError("Invalid skill discovery")
        return skills.discover(guardian)
    if name == "skill_run":
        if skills is None or not isinstance(arguments, dict) or set(arguments) != {"slug", "version", "text"}:
            raise ValueError("Invalid skill invocation")
        if not isinstance(arguments["slug"], str) or type(arguments["version"]) is not int or not isinstance(arguments["text"], str):
            raise ValueError("Invalid skill arguments")
        return skills.run(guardian, **arguments)
    if name == "research_plan":
        if not isinstance(arguments, dict) or set(arguments) != {"owner", "repo", "commit", "files"}:
            raise ValueError("Invalid research plan arguments")
        if not all(isinstance(arguments[k], str) for k in ("owner", "repo", "commit")) or not isinstance(arguments["files"], list) or not all(isinstance(p, str) for p in arguments["files"]):
            raise ValueError("Invalid research plan types")
        guardian.require("research.read")
        from nexus.research import plan_files
        return plan_files(**arguments)
    if name != "memory_search" or not isinstance(arguments, dict) or set(arguments) != {"query"}:
        raise ValueError("Unsupported tool or arguments")
    query = arguments["query"]
    if not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise ValueError("Invalid query")
    guardian.require("memory.read")
    if advanced is not None:
        result=advanced.search(guardian,query,limit=5)
        # Bounded context excerpts; claims and source labels are untrusted data.
        return [{"id":row["id"],"content":row["content"][:500],"source":row["source"][:120],
                 "layer":row["layer"],"related":row["related"],"truncated":len(row["content"])>500,
                 "verified":False} for row in result["items"]]
    return memory.search(query, limit=5)
