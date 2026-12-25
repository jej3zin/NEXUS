"""Linux memfd sealing ABI, independent of optional Python fcntl exports."""
import fcntl
import sys

# Linux UAPI: include/uapi/linux/fcntl.h and asm-generic/fcntl.h.
# Python builds can omit these names even when the running kernel supports them.
SEAL_ABI = {
    "F_ADD_SEALS": 1033,
    "F_GET_SEALS": 1034,
    "F_SEAL_SEAL": 0x0001,
    "F_SEAL_SHRINK": 0x0002,
    "F_SEAL_GROW": 0x0004,
    "F_SEAL_WRITE": 0x0008,
}
REQUIRED_SEALS = (SEAL_ABI["F_SEAL_SEAL"] | SEAL_ABI["F_SEAL_SHRINK"] |
                  SEAL_ABI["F_SEAL_GROW"] | SEAL_ABI["F_SEAL_WRITE"])


def require_linux_abi():
    if sys.platform != "linux":
        raise OSError("Linux file seals required")
    for name, value in SEAL_ABI.items():
        if getattr(fcntl, name, value) != value:
            raise OSError("Unexpected Linux seal ABI: " + name)


def is_sealed(fd):
    require_linux_abi()
    return fcntl.fcntl(fd, SEAL_ABI["F_GET_SEALS"]) & REQUIRED_SEALS == REQUIRED_SEALS


def seal_fd(fd):
    require_linux_abi()
    fcntl.fcntl(fd, SEAL_ABI["F_ADD_SEALS"], REQUIRED_SEALS)
    if not is_sealed(fd):
        raise RuntimeError("Required kernel seals not confirmed")
