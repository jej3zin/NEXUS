"""Operator-enrolled peers. Only a fixed synthetic benchmark crosses this boundary."""
import asyncio
import json
import os
import stat
import re
import socket
import sys
from uuid import UUID
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictBool, Field

from nexus.compute_worker import PROTOCOL, ROUNDS, BLOCK
from nexus.intelligence import authorize, generation, background_busy
from nexus.resources import admit

router = APIRouter(prefix="/api/v1/compute")
PEER = r"^[a-z][a-z0-9_-]{0,31}$"


def config_file(path, *, secret=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & (0o077 if secret else 0o022) or info.st_nlink != 1):
            raise ValueError("Unsafe compute configuration file")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def peers(root):
    path = root / "compute-peers.json"
    try:
        with config_file(path) as handle:
            raw = handle.read(8193)
    except FileNotFoundError:
        return {}
    if len(raw) > 8192:
        raise ValueError("Invalid compute configuration")
    entries = json.loads(raw)
    if not isinstance(entries, dict) or len(entries) > 16:
        raise ValueError("Invalid compute configuration")
    for peer, entry in entries.items():
        if not re.fullmatch(PEER, peer) or peer == "local" or not isinstance(entry, dict) or set(entry) != {"host","port","user"}:
            raise ValueError("Invalid compute peer")
        if not isinstance(entry["host"], str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}", entry["host"]):
            raise ValueError("Invalid compute host")
        if not isinstance(entry["user"], str) or not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", entry["user"]):
            raise ValueError("Invalid compute user")
        if type(entry["port"]) is not int or not 1 <= entry["port"] <= 65535:
            raise ValueError("Invalid compute port")
    return entries


def command(root, peer, config):
    if peer == "local":
        # A new interpreter does not inherit the parent's -B flag.
        # Keep the approved release immutable, including its Python runtime.
        return [sys.executable, "-B", "-m", "nexus.compute_worker"]
    entry = config[peer]
    # OpenSSH can try its default identities when an explicitly named key is missing.
    with config_file(root / f"compute-key-{peer}", secret=True), config_file(root / "compute-known-hosts"):
        pass
    return ["/usr/bin/ssh", "-F", "/dev/null", "-T", "-s", "-oBatchMode=yes",
            "-oIdentityFile=none", "-oIdentitiesOnly=yes", "-oIdentityAgent=none", "-oClearAllForwardings=yes",
            "-oStrictHostKeyChecking=yes", "-oGlobalKnownHostsFile=/dev/null",
            "-oPreferredAuthentications=publickey", "-oConnectTimeout=4",
            "-oUserKnownHostsFile=compute-known-hosts", "-i", f"compute-key-{peer}",
            "-p", str(entry["port"]), "-l", entry["user"], "--", entry["host"], "nexus-compute-v1"]


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    peer: str = Field(pattern=PEER)
    confirmed: StrictBool


def configuration(request):
    try:
        return peers(request.app.state.db.parent)
    except (OSError, ValueError):
        raise HTTPException(503, "Invalid compute inventory")


@router.get("/peers")
def inventory(request: Request):
    authorize(request, "compute.read")
    return {"peers": ["local", *sorted(configuration(request))], "protocol": PROTOCOL}


@router.post("/jobs/{job}/cancel")
async def cancel(job: UUID, request: Request):
    authorize(request, "compute.cancel")
    active = request.app.state.compute_jobs.get(job)
    if active:
        active.set()
    return {"requested": active is not None}


async def receive(channel):
    line = bytearray()
    loop = asyncio.get_running_loop()
    while len(line) <= 1024:
        chunk = await loop.sock_recv(channel, 1025 - len(line))
        if not chunk:
            break
        line.extend(chunk)
        if b"\n" in line:
            if len(line) <= 1024 and line.endswith(b"\n"):
                return json.loads(line)
            break
    raise ValueError("Incomplete or oversized compute result")


@router.post("/jobs")
async def execute(body: Job, request: Request):
    guardian = request.app.state.core.guardian
    epoch = guardian.epoch
    authorize(request, "compute.run")
    if not body.confirmed:
        raise HTTPException(403, "Confirmation required")
    root = request.app.state.db.parent
    config = configuration(request) if body.peer != "local" else {}
    if body.peer != "local" and body.peer not in config:
        raise HTTPException(404, "Unknown compute peer")
    jobs = request.app.state.compute_jobs
    if jobs:
        raise HTTPException(409, "Compute slot busy")
    if body.peer == "local":
        # Share the process-wide model-generation slot. Reject rather than queue
        # a benchmark behind an interactive request or another heavy operation.
        if background_busy(generation):
            raise HTTPException(409, "Local generation busy")
        async with generation:
            try:
                admit(root)
            except (RuntimeError, OSError) as error:
                raise HTTPException(503, "Insufficient or unknown local resources") from error
            if guardian.epoch != epoch or guardian.status()["stopped"]:
                raise HTTPException(403, "Compute revoked")
            authorize(request, "compute.run")
            if jobs:
                raise HTTPException(409, "Compute slot busy")
            return await execute_job(body, request, guardian, epoch, root, config, jobs)
    return await execute_job(body, request, guardian, epoch, root, config, jobs)


async def execute_job(body, request, guardian, epoch, root, config, jobs):
    if body.peer != "local":
        entry = config[body.peer]
        scope = f"compute:{body.peer}:{entry['user']}@{entry['host']}:{entry['port']}:{body.id}"
        try:
            grant = guardian.approve("network.external", scope, consumer="compute.benchmark")
            guardian.require("network.external", approval=grant, scope=scope, consumer="compute.benchmark")
        except PermissionError:
            raise HTTPException(403, "Remote compute denied")
    try:
        incoming, outgoing = socket.socketpair()
    except OSError as error:
        raise HTTPException(503, "Compute channel unavailable") from error
    try:
        incoming.setblocking(False)
    except OSError as error:
        incoming.close()
        outgoing.close()
        raise HTTPException(503, "Compute channel unavailable") from error
    stopped = jobs[body.id] = asyncio.Event()

    def revoked():
        if stopped.is_set() or guardian.epoch != epoch or guardian.status()["stopped"]:
            return True
        return body.peer != "local" and peers(root).get(body.peer) != config[body.peer]

    proc = None
    reader = None
    try:
        async with asyncio.timeout(12):
            proc = await asyncio.create_subprocess_exec(*command(root, body.peer, config),
                cwd=root if body.peer != "local" else Path(__file__).resolve().parents[1],
                stdin=asyncio.subprocess.PIPE, stdout=outgoing,
                stderr=asyncio.subprocess.DEVNULL)
            outgoing.close()
            if revoked():
                raise HTTPException(409, "Compute revoked")
            proc.stdin.write(json.dumps({"protocol": PROTOCOL, "id": str(body.id)}).encode() + b"\n")
            await proc.stdin.drain()
            reader = asyncio.create_task(receive(incoming))
            while not reader.done():
                if revoked() or await request.is_disconnected():
                    raise HTTPException(409, "Compute revoked")
                await asyncio.wait({reader}, timeout=.05)
            result = reader.result()
            if revoked():
                raise HTTPException(409, "Compute revoked")
            if not isinstance(result, dict):
                raise ValueError("Invalid result")
            if result.get("error") in ("interrupted","quota","capacity","busy"):
                raise HTTPException(409, "Worker " + result["error"])
            if (result.get("protocol") != PROTOCOL or result.get("id") != str(body.id)
                    or type(result.get("elapsed_ns")) is not int or not 0 < result["elapsed_ns"] <= 10_000_000_000):
                raise ValueError("Invalid result")
            return {"id": body.id, "peer": body.peer, "protocol": PROTOCOL,
                    "bytes": ROUNDS*len(BLOCK), "elapsed_ns": result["elapsed_ns"]}
    except (OSError, TimeoutError, ValueError):
        raise HTTPException(503, "Compute response unavailable")
    finally:
        try:
            incoming.close()
            outgoing.close()
            if proc:
                proc.stdin.close()
                if proc.returncode is None:
                    try:
                        await asyncio.wait_for(proc.wait(), timeout=.25)
                    except TimeoutError:
                        if proc.returncode is None:
                            proc.kill()
                        await proc.wait()
            if reader:
                reader.cancel()
                await asyncio.gather(reader, return_exceptions=True)
        finally:
            jobs.pop(body.id, None)
