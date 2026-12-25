import unittest

from nexus.library_acquisition_state import Event, State, transition


class AcquisitionStateTests(unittest.TestCase):
    def test_complete_transfer_is_not_quarantine_or_release(self):
        active = transition(State.QUEUED, Event.START)
        self.assertIs(active, State.TRANSFERRING)
        verifying = transition(active, Event.TRANSFER_FINISHED)
        self.assertIs(verifying, State.VERIFYING)
        self.assertIs(transition(verifying, Event.QUARANTINE_CONFIRMED),
                      State.QUARANTINED)

    def test_all_state_event_pairs(self):
        allowed = {
            State.QUEUED: {Event.START: State.TRANSFERRING,
                           Event.PAUSE: State.PAUSED, Event.CANCEL: State.CANCELLED},
            State.TRANSFERRING: {Event.TRANSFER_FINISHED: State.VERIFYING,
                                Event.PAUSE: State.PAUSED,
                                Event.INTERRUPT: State.INTERRUPTED,
                                Event.FAIL: State.FAILED, Event.CANCEL: State.CANCELLED},
            State.VERIFYING: {Event.QUARANTINE_CONFIRMED: State.QUARANTINED,
                             Event.PAUSE: State.PAUSED,
                             Event.INTERRUPT: State.INTERRUPTED,
                             Event.FAIL: State.FAILED, Event.CANCEL: State.CANCELLED},
            State.PAUSED: {Event.REQUEUE: State.QUEUED, Event.CANCEL: State.CANCELLED},
            State.INTERRUPTED: {Event.REQUEUE: State.QUEUED, Event.CANCEL: State.CANCELLED},
        }
        for state in State:
            for event in Event:
                with self.subTest(state=state, event=event):
                    expected = allowed.get(state, {}).get(event)
                    if expected is None:
                        with self.assertRaises(PermissionError):
                            transition(state, event)
                    else:
                        self.assertIs(transition(state, event), expected)

    def test_resume_requires_queued_and_fresh_start(self):
        for state in (State.TRANSFERRING, State.VERIFYING):
            for event in (Event.PAUSE, Event.INTERRUPT):
                halted = transition(state, event)
                self.assertIs(transition(halted, Event.REQUEUE), State.QUEUED)
                with self.assertRaises(PermissionError):
                    transition(halted, Event.START)

    def test_no_raw_values_or_unrecognized_events(self):
        for state, event in (("queued", Event.START), (State.QUEUED, "start"),
                             (None, Event.START), (State.QUEUED, None)):
            with self.subTest(state=state, event=event), self.assertRaises(ValueError):
                transition(state, event)


if __name__ == "__main__":
    unittest.main()
