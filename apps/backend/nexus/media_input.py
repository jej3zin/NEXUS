"""Bounded offline media decoding; fail closed without a local sandbox."""
from pathlib import Path
import os
import stat
import subprocess
from time import monotonic
from tempfile import TemporaryDirectory
from nexus.vision_input import validate_jpeg

MEDIA_KINDS = frozenset({"wav", "mp3", "ogg", "flac", "mp4", "webm"})
VIDEO_KINDS = frozenset({"mp4", "webm"})
FORMATS = {"wav": "wav", "mp3": "mp3", "ogg": "ogg", "flac": "flac", "mp4": "mov", "webm": "matroska"}


class MediaCanceled(Exception):
    pass


def _run(args, directory, *, model=None, timeout=20, interrupted=lambda: False):
    # Only the isolated temporary directory and runtime libraries are visible.
    # No home, network, shell, device access, or user-supplied flags.
    command = ["/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
               "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
               "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
               "--bind", str(directory), "/work", "--chdir", "/work", "--clearenv",
               "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/work",
               "--setenv", "LC_ALL", "C.UTF-8"]
    if model is not None:
        command += ["--ro-bind", str(model), "/model.bin"]
    command += ["--", "/usr/bin/prlimit", "--fsize=4194304", "--cpu=120",
                "--nofile=64", "--as=" + ("3221225472" if model else "1073741824"), "--", *args]
    if interrupted():
        raise MediaCanceled()
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL) as child:
        deadline = monotonic() + timeout
        try:
            while True:
                if interrupted():
                    raise MediaCanceled()
                if monotonic() >= deadline:
                    raise RuntimeError("Local media operation timed out")
                try:
                    status = child.wait(timeout=0.1)
                except subprocess.TimeoutExpired:
                    continue
                if status:
                    raise ValueError("Media decoding or local sandbox failed")
                return
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()


def _read_output(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Invalid media output")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Media output exceeds limit")
    return data


def analyze_media(kind: str, data: bytes, interrupted=lambda: False):
    if kind not in MEDIA_KINDS:
        raise ValueError("Unsupported media")
    if not all(Path(p).is_file() for p in ("/usr/bin/bwrap", "/usr/bin/prlimit", "/usr/bin/ffmpeg")):
        raise RuntimeError("Install bubblewrap, util-linux and FFmpeg locally")
    with TemporaryDirectory(prefix="nexus-media-") as temp:
        root = Path(temp)
        (root / "input").write_bytes(data)
        base = ["/usr/bin/ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
                "-threads", "1", "-filter_threads", "1", "-protocol_whitelist", "file,pipe",
                "-f", FORMATS[kind], "-i", "/work/input"]
        frame = None
        if kind in VIDEO_KINDS:
            _run(base + ["-an", "-frames:v", "1", "-vf", "scale=640:640:force_original_aspect_ratio=decrease",
                         "-c:v", "mjpeg", "/work/frame.jpg"], root, interrupted=interrupted)
            frame = _read_output(root / "frame.jpg", 524288)
            validate_jpeg(frame)
        try:
            _run(base + ["-vn", "-t", "15", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
                         "/work/audio.wav"], root, interrupted=interrupted)
        except ValueError:
            if frame is not None:
                return "Apenas o primeiro quadro do vídeo foi extraído; áudio não disponível ou não decodificado.", frame
            raise
        # Never hand an unchecked decoder output to a second parser.
        audio = _read_output(root / "audio.wav", 1_048_576)
        if len(audio) < 44 or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
            raise ValueError("Invalid decoded WAV")
        (root / "audio.wav").unlink()
        # Remove any decoder-generated alias and create a fresh regular input.
        with (root / "verified.wav").open("xb") as stream:
            stream.write(audio)
        model = Path(os.environ.get("NEXUS_WHISPER_MODEL", ""))
        whisper = next((p for p in ("/usr/bin/whisper-cli", "/usr/local/bin/whisper-cli") if Path(p).is_file()), None)
        if not whisper or not model.is_absolute() or not model.is_file():
            if frame is not None:
                return "Primeiro quadro do vídeo; transcrição local indisponível.", frame
            raise RuntimeError("Local Whisper model or whisper-cli unavailable")
        _run([whisper, "-m", "/model.bin", "-f", "/work/verified.wav", "-l", "auto", "-t", "2",
              "--no-gpu", "-otxt", "-of", "/work/transcript"], root, model=model.resolve(), timeout=60, interrupted=interrupted)
        text = _read_output(root / "transcript.txt", 16000)
        prefix = "Amostra dos primeiros 15 segundos de áudio; "
        if frame is not None:
            prefix += "primeiro quadro do vídeo; "
        transcript = text.decode("utf-8").strip()
        if not transcript and frame is None:
            raise ValueError("No readable speech")
        return prefix + "transcrição: " + (transcript[:4000] or "nenhuma fala reconhecida"), frame
