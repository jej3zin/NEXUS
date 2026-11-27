import os
import secrets
import stat
from pathlib import Path

APP_DIR_NAME = "nexus"
TOKEN_FILE_NAME = "api-token"


def token_file_path() -> Path:
    data_home = os.environ.get("XDG_DATA_HOME")
    base = Path(data_home).expanduser() if data_home else Path.home() / ".local" / "share"
    return base / APP_DIR_NAME / TOKEN_FILE_NAME


def get_or_create_api_token() -> str:
    """Create a per-user API token in an owner-only local data directory."""
    path = token_file_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass

    if not path.exists():
        token = secrets.token_urlsafe(48)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            fd = os.open(path, flags, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w", encoding="ascii") as handle:
                handle.write(token)
                handle.flush()
                os.fsync(handle.fileno())

    if path.is_symlink():
        raise RuntimeError("O arquivo de autenticação do NEXUS não pode ser um link simbólico.")

    metadata = path.stat()
    if not stat.S_ISREG(metadata.st_mode):
        raise RuntimeError("O arquivo de autenticação do NEXUS precisa ser um arquivo regular.")
    if hasattr(os, "getuid") and metadata.st_uid != os.getuid():
        raise RuntimeError("O arquivo de autenticação do NEXUS pertence a outro usuário.")

    os.chmod(path, 0o600)
    token = path.read_text(encoding="ascii").strip()
    if len(token) < 40:
        raise RuntimeError("O token local do NEXUS está inválido.")
    return token
