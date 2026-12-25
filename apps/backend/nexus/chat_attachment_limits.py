"""Bound chat attachment envelopes before decoding; retain legacy mixed limits."""

LEGACY_BYTES = 2 * 1024 * 1024
IMAGE_BYTES = 8 * 1024 * 1024
IMAGE_KINDS = frozenset({"png", "jpeg"})
MAX_CHAT_ATTACHMENT_BASE64 = 4 * ((IMAGE_BYTES + 2) // 3)


def chat_attachment_budget(items):
    """Return the raw-byte budget for a bounded list of (kind, base64) pairs.

    Check lengths and padding before allocating decoded bytes. Strict alphabet
    validation remains in the decoder. Mixed requests retain the legacy cap.
    """
    if len(items) > 4:
        raise ValueError("Too many attachments")
    limit = IMAGE_BYTES if items and all(kind in IMAGE_KINDS for kind, _ in items) else LEGACY_BYTES
    total = 0
    for _, encoded in items:
        if not isinstance(encoded, str) or not encoded or len(encoded) % 4:
            raise ValueError("Invalid attachment envelope")
        if len(encoded) > 4 * ((limit + 2) // 3):
            raise ValueError("Attachment too large")
        padding = 2 if encoded.endswith("==") else int(encoded.endswith("="))
        total += len(encoded) // 4 * 3 - padding
        if total > limit:
            raise ValueError("Combined attachments too large")
    return limit
