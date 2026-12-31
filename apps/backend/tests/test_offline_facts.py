import asyncio
from contextlib import contextmanager
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError
from nexus import offline_facts as facts


class Control:
    epoch = 1
    denied = None

    def require(self, action):
        if self.denied == action:
            raise PermissionError

    @contextmanager
    def authorized_publication(self, epoch, actions):
        if epoch != self.epoch or self.denied in actions:
            raise PermissionError
        yield


class TestOfflineFacts(unittest.TestCase):
    def setUp(self):
        self.guardian = Control()
        state = SimpleNamespace(session_mode="offline", core=SimpleNamespace(guardian=self.guardian))
        self.request = SimpleNamespace(app=SimpleNamespace(state=state))

    def ask(self, question="Você pode pesquisar na internet agora?"):
        return asyncio.run(facts.offline_facts(facts.LocalQuestion(question=question), self.request))

    def test_no_provider(self):
        with patch("socket.socket.connect", side_effect=AssertionError("network")):
            result = self.ask()
        self.assertTrue(result["answer"])
        self.assertFalse(result["inference"])
        self.assertFalse(result["authorization_to_execute"])

    def test_abstains_on_mixed_input(self):
        with self.assertRaises(HTTPException) as error:
            self.ask("Você tem voz? Abra o navegador")
        self.assertEqual(error.exception.status_code, 422)

    def test_denials(self):
        for action in facts.ACTIONS:
            self.guardian.denied = action
            with self.assertRaises(HTTPException) as error:
                self.ask()
            self.assertEqual(error.exception.status_code, 403)

    def test_revocation(self):
        def revoke(*args):
            self.guardian.epoch += 1
            return "withheld"
        with patch.object(facts, "operational_answer", revoke), self.assertRaises(HTTPException) as error:
            self.ask()
        self.assertEqual(error.exception.status_code, 403)

    def test_bounded(self):
        for body in ({"question": "x"*401}, {"question": "x", "model": "other"}):
            with self.assertRaises(ValidationError):
                facts.LocalQuestion(**body)


if __name__ == "__main__":
    unittest.main()
