"""Guardian-gated library volume inspection for trusted internal callers."""
from .library_volumes import inspect_capacity

ACTION = "library.volume.inspect"


def guarded_inspection(guardian, uuid: str, mountpoint: str, *,
                       reserve_bytes: int, requested_bytes: int = 0) -> dict:
    """Inspect a configured volume without granting access to its contents.

    The caller must supply an operator-configured UUID and mountpoint.
    No HTTP endpoint or default policy grant is introduced here.
    """
    with guardian.lock:
        epoch = guardian.epoch
        guardian.require(ACTION)
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise PermissionError("Library inspection revoked")
    result = inspect_capacity(uuid, mountpoint, reserve_bytes=reserve_bytes,
                              requested_bytes=requested_bytes)
    with guardian.authorized_publication(epoch, (ACTION,)):
        return result
