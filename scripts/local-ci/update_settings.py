"""Private local-CI preferences; never grants installation authority."""
import argparse
import os
from pathlib import Path
import stat
import tempfile

MODES = ('disabled', 'manual', 'supervised', 'autonomous')


def config_dir():
    return Path.home() / '.config/nexus-local-ci'


def _private_directory(root):
    meta = root.lstat()
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o022:
        raise PermissionError('Unsafe local CI configuration directory')


def _read(root, name, maximum):
    _private_directory(root)
    fd = os.open(root / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        meta = os.fstat(stream.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o022 or meta.st_nlink != 1:
            raise PermissionError('Unsafe local CI configuration file')
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError('Oversized local CI configuration')
    return data


def read_mode(root):
    try:
        mode = _read(root, 'mode', 32).decode('ascii').strip()
    except FileNotFoundError:
        return 'supervised'
    if mode not in MODES:
        raise ValueError('Invalid update mode')
    return mode


def set_mode(root, mode):
    if mode not in MODES:
        raise ValueError('Invalid update mode')
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    _private_directory(root)
    # Reject unsafe existing files; replacing a preference never grants network.
    read_mode(root)
    with tempfile.NamedTemporaryFile(dir=root, prefix='.mode-', delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write((mode + '\n').encode('ascii'))
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, root / 'mode')
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            temporary.unlink(missing_ok=True)


def discovery_gate(root, *, manual=False, network=False):
    """Return a denial reason or None. Recheck before each scheduled fetch."""
    mode = read_mode(root)
    if mode == 'disabled':
        return 'disabled'
    if mode == 'manual' and not manual:
        return 'manual_required'
    if network:
        try:
            _read(root, 'allow-network', 64)
        except FileNotFoundError:
            return 'network_denied'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=MODES, nargs='?')
    args = parser.parse_args()
    root = config_dir()
    if args.mode is not None:
        set_mode(root, args.mode)
    print('Requested mode:', read_mode(root))
    print('Automatic installation: blocked pending validation')


if __name__ == '__main__':
    main()
