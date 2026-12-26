"""Fixed synthetic FFmpeg qualification profile; not a general media adapter."""
from dataclasses import dataclass, field
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
from time import monotonic
import wave

from .library_media_subtitles import parse_srt, render_srt, Cue

FFMPEG = "/usr/bin/ffmpeg"
FFPROBE = "/usr/bin/ffprobe"
MAX_FIXTURE = 2 * 1024 * 1024
MAX_PROBE = 16 * 1024
MAX_AUDIO = 96 * 1024
MAX_SUBTITLE = 16 * 1024
MAX_DIAGNOSTIC = 16 * 1024
TIMEOUT = 15
SAMPLES = 32000
PCM = bytes(SAMPLES * 2)
CUES = (Cue(1, 0, 1000, "A new day."), Cue(2, 1000, 2000, "A quiet room."))
SRT = render_srt(CUES)
_ENV = {"PATH": "/usr/bin", "LC_ALL": "C", "HOME": "/tmp"}


@dataclass(frozen=True)
class Result:
    fixture_sha256: str
    audio_sha256: str
    subtitle_sha256: str
    ffmpeg_version: str
    ffprobe_version: str
    samples: int
    cues: int
    production_qualified: bool = field(default=False, init=False)


def _run(argv, *, cwd, maximum, cancelled, timeout=TIMEOUT):
    """Bound both streams independently; never interpret native diagnostics."""
    if (not argv or argv[0] not in (FFMPEG, FFPROBE)
            or type(maximum) is not int or not 1 <= maximum <= MAX_FIXTURE
            or type(timeout) is not int or not 1 <= timeout <= TIMEOUT):
        raise ValueError("Invalid fixed media process budget")
    if cancelled():
        raise InterruptedError("Media fixture cancelled")
    deadline = monotonic() + timeout
    process = subprocess.Popen(argv, cwd=cwd, env=_ENV, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               close_fds=True, start_new_session=True)
    data, diagnostics = bytearray(), bytearray()
    finished = False
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ, (data, maximum))
            selector.register(process.stderr, selectors.EVENT_READ, (diagnostics, MAX_DIAGNOSTIC))
            while selector.get_map() or process.poll() is None:
                if cancelled():
                    raise InterruptedError("Media fixture cancelled")
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError("Media tool deadline exceeded")
                if not selector.get_map():
                    try:
                        process.wait(timeout=min(.05, remaining))
                    except subprocess.TimeoutExpired:
                        pass
                    continue
                for key, _ in selector.select(min(.05, remaining)):
                    chunk = os.read(key.fd, 4096)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    buffer, limit = key.data
                    if len(buffer) + len(chunk) > limit:
                        raise ValueError("Media tool output budget exceeded")
                    buffer.extend(chunk)
            if cancelled():
                raise InterruptedError("Media fixture cancelled")
            if process.returncode != 0:
                raise RuntimeError("Media tool exited unsuccessfully")
            finished = True
            return bytes(data)
    finally:
        if not finished:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=2)
        process.stdout.close()
        process.stderr.close()


def _version(tool, cwd, cancelled):
    raw = _run((tool, "-version"), cwd=cwd, maximum=MAX_PROBE, cancelled=cancelled)
    header = raw.split(b"\n", 1)[0]
    prefix = Path(tool).name.encode("ascii") + b" version "
    if not header.startswith(prefix):
        raise ValueError("Unexpected media tool version")
    version = header[len(prefix):].split(b" ", 1)[0]
    if not re.fullmatch(rb"[A-Za-z0-9.+~:_-]{1,128}", version):
        raise ValueError("Invalid media tool version token")
    return version.decode("ascii")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate probe key")
        result[key] = value
    return result


def validate_probe(raw, *, size):
    """Exact narrow generated Matroska profile, not arbitrary media metadata."""
    if (type(raw) is not bytes or not 1 <= len(raw) <= MAX_PROBE
            or type(size) is not int or not 1 <= size <= MAX_FIXTURE):
        raise ValueError("Invalid probe evidence budget")
    try:
        data = json.loads(raw, object_pairs_hook=_unique)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Malformed probe evidence") from exc
    if (type(data) is not dict or not {"streams", "format"} <= set(data)
            or set(data) - {"streams", "format", "programs", "stream_groups"}
            or any(data.get(key, []) != [] for key in ("programs", "stream_groups"))):
        raise ValueError("Unexpected probe fields")
    streams, fmt = data["streams"], data["format"]
    expected = [{"index":0,"codec_name":"pcm_s16le","codec_type":"audio",
                 "sample_rate":"16000","channels":1},
                {"index":1,"codec_name":"subrip","codec_type":"subtitle"}]
    if (type(streams) is not list or streams != expected
            or any(type(row.get("index")) is not int for row in streams)
            or type(streams[0]["channels"]) is not int):
        raise ValueError("Unexpected fixture stream profile")
    if (type(fmt) is not dict or set(fmt) != {"format_name","duration","size"}
            or fmt["format_name"] != "matroska,webm"
            or fmt["duration"] != "2.000000" or fmt["size"] != str(size)):
        raise ValueError("Unexpected fixture container profile")


def _fixture_identity(path):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or not 1 <= info.st_size <= MAX_FIXTURE):
        raise ValueError("Invalid generated fixture size or type")
    # Only generated files inside private scratch; no caller-provided asset.
    with path.open('rb') as stream:
        content = stream.read(MAX_FIXTURE + 1)
    after = path.lstat()
    stamp = lambda st: (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    if stamp(info) != stamp(after) or len(content) != info.st_size:
        raise ValueError("Generated fixture changed")
    return info.st_size, sha256(content).hexdigest(), stamp(info)


def qualify_fixture(root, *, cancelled):
    """Create only harmless generated silence + text inside empty private scratch.

    Actual process isolation and cgroup acceptance are external to this routine.
    No input pathname, URL, codec option or user asset accepted.
    """
    root = Path(root)
    info = root.lstat()
    if (not root.is_absolute() or root.resolve() != root or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid() or info.st_mode & 0o077 or any(root.iterdir())):
        raise PermissionError("Expected empty private fixture directory")
    if cancelled():
        raise InterruptedError("Media fixture cancelled")
    mux, probe = _version(FFMPEG, root, cancelled), _version(FFPROBE, root, cancelled)
    with wave.open(str(root / "source.wav"), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(16000)
        output.writeframes(PCM)
    (root / "source.srt").write_bytes(SRT)
    wav_identity = _fixture_identity(root / "source.wav")
    subtitle_identity = _fixture_identity(root / "source.srt")
    ff = (FFMPEG, "-hide_banner", "-nostdin", "-v", "error", "-xerror",
          "-max_alloc", "16777216")
    bounded_input = ("-protocol_whitelist", "file,pipe", "-probesize", "1048576",
                     "-analyzeduration", "2000000", "-threads", "1")
    _run(ff + bounded_input + ("-f", "wav", "-i", "source.wav")
         + bounded_input + ("-f", "srt", "-i", "source.srt",
              "-map", "0:a:0", "-map", "1:s:0", "-map_metadata", "-1",
              "-map_chapters", "-1", "-c:a", "pcm_s16le", "-c:s", "srt",
              "-threads", "1", "-fs", str(MAX_FIXTURE), "-f", "matroska",
              "-n", "fixture.mkv"), cwd=root, maximum=MAX_PROBE, cancelled=cancelled)
    identity = _fixture_identity(root / "fixture.mkv")
    raw = _run((FFPROBE, "-hide_banner", "-v", "error", "-max_alloc", "16777216")
               + bounded_input + ("-f","matroska","-show_entries",
                 "stream=index,codec_name,codec_type,sample_rate,channels:format=format_name,duration,size",
                 "-of","json","fixture.mkv"), cwd=root, maximum=MAX_PROBE, cancelled=cancelled)
    validate_probe(raw, size=identity[0])
    base = ff + bounded_input + ("-f","matroska","-i","fixture.mkv")
    audio = _run(base + ("-map","0:a:0","-vn","-sn","-dn","-c:a","pcm_s16le",
                         "-ar","16000","-ac","1","-threads","1","-f","s16le","pipe:1"),
                 cwd=root, maximum=MAX_AUDIO, cancelled=cancelled)
    text = _run(base + ("-map","0:s:0","-an","-vn","-dn","-c:s","srt","-threads","1",
                        "-f","srt","pipe:1"), cwd=root, maximum=MAX_SUBTITLE, cancelled=cancelled)
    if audio != PCM or parse_srt(text) != CUES:
        raise ValueError("Extracted stream differs from exact generated fixture")
    if (identity != _fixture_identity(root / "fixture.mkv")
            or wav_identity != _fixture_identity(root / "source.wav")
            or subtitle_identity != _fixture_identity(root / "source.srt")):
        raise PermissionError("Original generated fixture changed")
    return Result(identity[1], sha256(audio).hexdigest(), sha256(text).hexdigest(),
                  mux, probe, SAMPLES, len(CUES))
