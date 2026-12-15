"""Conservative host-memory preflight, not a model-fit or VRAM guarantee."""
MIB = 1024 * 1024
BASE_HEADROOM = 512 * MIB
MAX_IMAGE_PIXELS = 2048 * 2048


def required_headroom(encoded_bytes, image_count):
    if (type(encoded_bytes) is not int or not 1 <= encoded_bytes <= 4 * ((8*MIB + 2)//3) + 12
            or type(image_count) is not int or not 1 <= image_count <= 4):
        raise ValueError("Invalid image admission input")
    # Allow multiple transport copies and a conservative 16 bytes per pixel.
    return BASE_HEADROOM + 4 * encoded_bytes + 16 * MAX_IMAGE_PIXELS * image_count


def admit_images(sample, encoded_bytes, image_count):
    required = required_headroom(encoded_bytes, image_count)
    ram = sample.get("effective_ram", sample.get("ram"))
    available = ram.get("available") if isinstance(ram, dict) else None
    if type(available) is not int or available < required:
        raise RuntimeError("Insufficient or unknown image processing headroom")
