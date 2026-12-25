from base64 import b64encode
import pytest
from nexus.chat_attachment_limits import chat_attachment_budget, IMAGE_BYTES, LEGACY_BYTES


def encoded(size):
    return b64encode(b"x" * size).decode("ascii")


def test_three_mib_image():
    assert chat_attachment_budget([("png", encoded(3 * 1024 * 1024))]) == IMAGE_BYTES


def test_exact_image_budget():
    assert chat_attachment_budget([("jpeg", encoded(IMAGE_BYTES))]) == IMAGE_BYTES
    with pytest.raises(ValueError):
        chat_attachment_budget([("png", encoded(IMAGE_BYTES + 1))])


def test_combined_images():
    assert chat_attachment_budget([("png", encoded(3 * 1024 * 1024)), ("jpeg", encoded(5 * 1024 * 1024))]) == IMAGE_BYTES
    with pytest.raises(ValueError):
        chat_attachment_budget([("png", encoded(IMAGE_BYTES)), ("jpeg", encoded(1))])


def test_legacy_and_mixed_budget():
    assert chat_attachment_budget([("txt", encoded(LEGACY_BYTES))]) == LEGACY_BYTES
    assert chat_attachment_budget([("png", encoded(LEGACY_BYTES - 1)), ("pdf", encoded(1))]) == LEGACY_BYTES
    for kind in ("pdf", "txt", "docx", "mp3", "mp4"):
        with pytest.raises(ValueError):
            chat_attachment_budget([(kind, encoded(LEGACY_BYTES + 1))])
    with pytest.raises(ValueError):
        chat_attachment_budget([("png", encoded(LEGACY_BYTES)), ("pdf", encoded(1))])


@pytest.mark.parametrize("bad", ["", "abc", None])
def test_invalid_envelope(bad):
    with pytest.raises(ValueError):
        chat_attachment_budget([("png", bad)])


def test_empty_and_count():
    assert chat_attachment_budget([]) == LEGACY_BYTES
    with pytest.raises(ValueError):
        chat_attachment_budget([("png", "eA==")] * 5)
