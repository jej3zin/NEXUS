import pytest
from nexus.image_admission import admit_images, required_headroom, MIB


def test_headroom_scales_with_bytes_and_count():
    assert required_headroom(4*MIB, 1) == (512+16+64)*MIB
    assert required_headroom(4*MIB, 4) == (512+16+256)*MIB
    assert required_headroom(8*MIB, 1) > required_headroom(4*MIB, 1)


def test_effective_ram_takes_precedence():
    required = required_headroom(4*MIB, 1)
    admit_images({"ram":{"available":required}}, 4*MIB, 1)
    admit_images({"effective_ram":{"available":required}}, 4*MIB, 1)
    for effective in (None, {"available":required-1}, {"available":True}):
        with pytest.raises(RuntimeError):
            admit_images({"ram":{"available":16*1024*MIB}, "effective_ram":effective}, 4*MIB, 1)


@pytest.mark.parametrize("size,count", [(0,1),(True,1),(12*MIB,1),(4,0),(4,5),(4,True)])
def test_invalid_preflight(size,count):
    with pytest.raises(ValueError):
        required_headroom(size,count)
