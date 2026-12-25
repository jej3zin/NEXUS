"""Explicit paged staging with original-file provenance."""
from hmac import compare_digest
import re

from nexus import knowledge_stage, knowledge_stream
from nexus.knowledge_batch_review import authorization_epoch, READ_ACTIONS


def _source(meta):
    return f"knowledge-import:v1:{meta['kind']}:{meta['file_digest']}:p{meta['page']:02d}"


def _scan(uploads, key, page, *, store=None, digest=None, confirmed=False):
    g = uploads.guardian
    staging = store is not None
    actions = knowledge_stage.ACTIONS if staging else READ_ACTIONS
    if staging and confirmed is not True:
        raise PermissionError("Explicit page confirmation required")
    if staging and (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("Invalid page digest")
    epoch = authorization_epoch(g, actions)
    with uploads.complete_stream(key) as (kind, stream, size, file_digest, observed):
        if observed != epoch:
            raise PermissionError("Upload authorization revoked")

        def cancelled():
            return uploads.cancelled(key, epoch)

        def interrupted():
            # Check live permission on each cooperative parser checkpoint.
            with g.lock:
                if g.epoch != epoch:
                    raise PermissionError("Upload authorization revoked")
                if any(g.policy.evaluate(a) != "allow" for a in actions):
                    raise PermissionError("Upload permission revoked")
            return cancelled()

        try:
            result = knowledge_stream.scan_page(kind, stream, size, file_digest,
                                                page=page, cancelled=interrupted)
        except InterruptedError as error:
            raise knowledge_stage.ImportCancelled() from error
        source = _source(result)
        if not staging:
            with g.authorized_publication(epoch, actions):
                if cancelled():
                    raise knowledge_stage.ImportCancelled()
                return {**result, "source": source}
        if not compare_digest(result["digest"], digest):
            raise ValueError("Page preview changed")
        records = result.pop("records")
        return knowledge_stage.publish_records(store, g, epoch, source, result,
                                               [r["content"] for r in records], cancelled)


def preview(uploads, key, page):
    return _scan(uploads, key, page)


def stage(store, uploads, key, page, digest, *, confirmed):
    return _scan(uploads, key, page, store=store, digest=digest, confirmed=confirmed)
