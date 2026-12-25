import pytest

from nexus.library_volume_observation import VolumeObservation


def test_initial_blocked():
    volume = VolumeObservation()
    assert not volume.is_current(0)
    with pytest.raises(RuntimeError):
        volume.ticket()


def test_stable_observation():
    volume = VolumeObservation()
    generation = volume.observe("ABCD", "/mnt/library", "available")
    assert volume.ticket().generation == generation
    assert volume.observe("ABCD", "/mnt/library", "available") == generation
    assert volume.is_current(volume.ticket())


@pytest.mark.parametrize("status", ["disconnected", "blocked", "unknown"])
def test_invalidation_and_reconnect(status):
    volume = VolumeObservation()
    volume.observe("ABCD", "/mnt/library", "available")
    old = volume.ticket()
    volume.observe("ABCD", "/mnt/library", status)
    assert not volume.is_current(old)
    with pytest.raises(RuntimeError):
        volume.ticket()
    new = volume.observe("ABCD", "/mnt/library", "available")
    assert new > old.generation
    assert not volume.is_current(old)
    assert volume.is_current(volume.ticket())


@pytest.mark.parametrize("uuid,mount", [("OTHER", "/mnt/library"), ("ABCD", "/mnt/other")])
def test_changed_identity(uuid, mount):
    volume = VolumeObservation()
    volume.observe("ABCD", "/mnt/library", "available")
    old = volume.ticket()
    new = volume.observe(uuid, mount, "available")
    assert new > old.generation
    assert not volume.is_current(old)


def test_invalid_ticket_type():
    volume = VolumeObservation()
    volume.observe("ABCD", "/mnt/library", "available")
    assert not volume.is_current(True)
    assert not volume.is_current(1.0)


def test_cross_instance_ticket():
    first, second = VolumeObservation(), VolumeObservation()
    for volume in (first, second):
        volume.observe("ABCD", "/mnt/library", "available")
    assert not second.is_current(first.ticket())
    assert second.is_current(second.ticket())
