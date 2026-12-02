"""Bind a startup request to its original availability and stop generations."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Admission:
    availability: int
    stop_generation: int
    epoch: int


def capture_admission(service, guardian, availability, stop, action):
    """Capture only a still-current independent maintenance authorization."""
    ticket = Admission(availability.require(), service._stop_generation(), guardian.epoch)
    require_admission(ticket, service, guardian, availability, stop, action)
    return ticket


def require_admission(ticket, service, guardian, availability, stop, action):
    if admission_cancelled(ticket, service, guardian, availability, stop):
        raise PermissionError('Startup admission revoked')
    service.require(action)
    if admission_cancelled(ticket, service, guardian, availability, stop):
        raise PermissionError('Startup admission revoked')


def admission_cancelled(ticket, service, guardian, availability, stop):
    if stop.is_set() or availability.cancelled(ticket.availability) or guardian.epoch != ticket.epoch:
        return True
    try:
        current = service._stop_generation()
    except PermissionError:
        return True
    return (current != ticket.stop_generation or stop.is_set()
            or availability.cancelled(ticket.availability) or guardian.epoch != ticket.epoch)
