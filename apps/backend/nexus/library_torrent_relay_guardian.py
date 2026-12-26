"""Internal offline qualification gate; no external network authorization."""
from .library_catalog_guardian import _authorize, _cancelled
from .library_quarantine_worker import worker_lease
from .library_torrent_wire_relay import relay, relay_native_fixture

QUALIFY = "library.acquisition.torrent.relay.qualify"

def guarded_relay(guardian, directory_fd, engine, peer, *, info_hash,
                  cancelled, timeout_seconds=10, max_bytes=1048576):
    """Trusted controller supplies connected fixture endpoints and private lease directory.

    Revocation is cooperative; bytes already handed to the kernel cannot be recalled.
    This gate does not bind a production acquisition job or establish OS isolation.
    """
    return _guarded(guardian, directory_fd, engine, peer, transport=relay,
                    info_hash=info_hash, cancelled=cancelled,
                    timeout_seconds=timeout_seconds, max_bytes=max_bytes)


def guarded_native_fixture_relay(guardian, directory_fd, engine, peer, *,
                                 info_hash, piece_lengths, cancelled,
                                 timeout_seconds=10, max_bytes=1048576):
    """Synthetic fixture only; no production job or network permission."""
    return _guarded(guardian, directory_fd, engine, peer,
                    transport=relay_native_fixture, info_hash=info_hash,
                    piece_lengths=piece_lengths, cancelled=cancelled,
                    timeout_seconds=timeout_seconds, max_bytes=max_bytes)


def _guarded(guardian, directory_fd, engine, peer, *, transport, cancelled, **options):
    try:
        epoch = _authorize(guardian, (QUALIFY,))
        with worker_lease(directory_fd):
            def stop():
                return _cancelled(guardian, epoch, cancelled)
            if stop():
                raise InterruptedError("relay authorization revoked")
            transport(engine, peer, cancelled=stop, **options)
            with guardian.authorized_publication(epoch, (QUALIFY,)):
                if cancelled():
                    raise InterruptedError("relay cancelled")
    finally:
        try:
            engine.close()
        finally:
            peer.close()
