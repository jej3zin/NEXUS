"""Independent truth table and deny-by-default seeding lifecycle regression."""
import unittest

from nexus.library_seeding_state import Event, State, transition


class SeedingStateTests(unittest.TestCase):
    def test_transition_matrix(self):
        # Independent table: every unspecified pair is denied.
        expected = {
            State.PROPOSED: {
                Event.VERIFY: State.VERIFYING, Event.PAUSE: State.PAUSED,
                Event.BLOCK: State.BLOCKED, Event.CANCEL: State.CANCELLED,
            },
            State.VERIFYING: {
                Event.VERIFIED: State.VERIFIED, Event.PAUSE: State.PAUSED,
                Event.INTERRUPT: State.INTERRUPTED, Event.BLOCK: State.BLOCKED,
                Event.CANCEL: State.CANCELLED,
            },
            State.VERIFIED: {
                Event.START_AUTHORIZED: State.SEEDING, Event.PAUSE: State.PAUSED,
                Event.INTERRUPT: State.INTERRUPTED, Event.BLOCK: State.BLOCKED,
                Event.CANCEL: State.CANCELLED,
            },
            State.SEEDING: {
                Event.FINISH: State.FINISHED, Event.PAUSE: State.PAUSED,
                Event.INTERRUPT: State.INTERRUPTED, Event.BLOCK: State.BLOCKED,
                Event.CANCEL: State.CANCELLED,
            },
            State.PAUSED: {
                Event.VERIFY: State.VERIFYING, Event.BLOCK: State.BLOCKED,
                Event.CANCEL: State.CANCELLED,
            },
            State.INTERRUPTED: {
                Event.VERIFY: State.VERIFYING, Event.BLOCK: State.BLOCKED,
                Event.CANCEL: State.CANCELLED,
            },
            State.BLOCKED: {},
            State.FINISHED: {},
            State.CANCELLED: {},
        }
        self.assertEqual(set(expected), set(State))
        for state in State:
            for event in Event:
                with self.subTest(state=state, event=event):
                    if event in expected[state]:
                        self.assertIs(transition(state, event), expected[state][event])
                    else:
                        with self.assertRaises(PermissionError):
                            transition(state, event)

    def test_interrupted_or_paused_never_reuses_verification(self):
        for state in (State.VERIFYING, State.VERIFIED, State.SEEDING):
            for event in (Event.PAUSE, Event.INTERRUPT):
                with self.subTest(state=state, event=event):
                    paused = transition(state, event)
                    with self.assertRaises(PermissionError):
                        transition(paused, Event.START_AUTHORIZED)
                    verifying = transition(paused, Event.VERIFY)
                    with self.assertRaises(PermissionError):
                        transition(verifying, Event.START_AUTHORIZED)
                    verified = transition(verifying, Event.VERIFIED)
                    self.assertIs(transition(verified, Event.START_AUTHORIZED), State.SEEDING)

    def test_only_explicit_start_from_verified_can_reach_seeding(self):
        allowed = set()
        for state in State:
            for event in Event:
                try:
                    if transition(state, event) is State.SEEDING:
                        allowed.add((state, event))
                except PermissionError:
                    pass
        self.assertEqual(allowed, {(State.VERIFIED, Event.START_AUTHORIZED)})

    def test_invalid_types_and_acquisition_enum_rejected(self):
        from nexus.library_acquisition_state import State as AcquisitionState
        for state, event in (
            ("verified", Event.START_AUTHORIZED),
            (State.VERIFIED, "start_authorized"),
            (AcquisitionState.QUARANTINED, Event.START_AUTHORIZED),
            (None, Event.VERIFY),
            (State.VERIFIED, None),
            (True, Event.VERIFY),
        ):
            with self.subTest(state=state, event=event), self.assertRaises(ValueError):
                transition(state, event)
