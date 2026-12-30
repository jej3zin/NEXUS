import asyncio
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from nexus import model_router_runtime as runtime

MIB = 1024 * 1024
HIGH = {"ram": {"available": 8 * 1024 * MIB},
        "effective_ram": {"total": 8 * 1024 * MIB, "available": 4 * 1024 * MIB}}
LOW = {**HIGH, "effective_ram": {"total": 8 * 1024 * MIB, "available": 600 * MIB}}
UNKNOWN = {**HIGH, "effective_ram": None}
GPU_HIGH = [{"total_mib": 4096, "used_mib": 512}]
GPU_LOW = [{"total_mib": 4096, "used_mib": 3900}]


def profile(name, device, quality):
    return {"name": name, "digest": ("a" if device == "gpu" else "b") * 64,
            "tasks": ["chat"], "context_tokens": 4096, "quantization": "fixture",
            "device": device, "ram_mib": 1024, "vram_mib": 2048 if device == "gpu" else 0,
            "quality": quality, "latency": 3}


class GuardianFixture:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0

    def require(self, action):
        pass

    def status(self):
        return {"stopped": False}


class ProviderFixture:
    provider_id = "fixture"

    def __init__(self, profiles):
        self.rows = [{"name": p["name"], "digest": p["digest"]} for p in profiles]
        self.calls = []

    async def installed(self):
        return self.rows

    async def generate(self, name, prompt, context, output):
        self.calls.append(name)
        return {"text": "fixture", "effective_context": context}


class FinalResourceAdmissionTests(unittest.TestCase):
    def run_generation(self, profiles, *, ram_drop=None, gpu_drop=None, attempts=1):
        guardian = GuardianFixture()
        catalog = SimpleNamespace(list=lambda _: [{"profile": p} for p in profiles])
        provider = ProviderFixture(profiles)
        self.provider = provider
        self.ram_samples = 0
        self.gpu_samples = 0

        def snapshot(_root):
            self.ram_samples += 1
            # A change at the already-existing telemetry sample immediately
            # after the pinned candidate recheck, before provider.generate.
            return ram_drop if self.ram_samples == 3 and ram_drop is not None else HIGH

        def gpus():
            self.gpu_samples += 1
            return gpu_drop if self.gpu_samples == 3 and gpu_drop is not None else GPU_HIGH

        async def scenario():
            with patch.object(runtime, "snapshot", side_effect=snapshot), \
                 patch.object(runtime, "gpu_snapshot", side_effect=gpus), \
                 patch.object(runtime, "generation", asyncio.Semaphore(1)), \
                 patch.object(runtime, "background_busy", return_value=False):
                return await runtime.generate_local(guardian, catalog, Path("."),
                    "fixture prompt", "chat", 2048, 64, "balanced", attempts, provider)

        return asyncio.run(scenario())

    def test_ram_drop_at_final_sample_blocks_provider(self):
        with self.assertRaisesRegex(RuntimeError, "No admitted"):
            self.run_generation([profile("cpu", "cpu", 5)], ram_drop=LOW)
        self.assertEqual(self.provider.calls, [])

    def test_unknown_effective_ram_at_final_sample_blocks_provider(self):
        with self.assertRaisesRegex(RuntimeError, "No admitted"):
            self.run_generation([profile("cpu", "cpu", 5)], ram_drop=UNKNOWN)
        self.assertEqual(self.provider.calls, [])

    def test_vram_drop_at_final_sample_uses_only_admitted_fallback(self):
        result = self.run_generation([profile("gpu", "gpu", 5), profile("cpu", "cpu", 3)],
                                     gpu_drop=GPU_LOW, attempts=2)
        self.assertEqual(self.provider.calls, ["cpu"])
        self.assertEqual([a["outcome"] for a in result["attempts"]],
                         ["no_longer_admitted", "completed"])
        self.assertEqual(result["identity"], "cpu@" + "b" * 64)

    def test_vram_unavailable_at_final_sample_blocks_gpu_choice(self):
        with self.assertRaisesRegex(RuntimeError, "No admitted"):
            self.run_generation([profile("gpu", "gpu", 5)], gpu_drop=[])
        self.assertEqual(self.provider.calls, [])

    def test_stable_resources_allow_generation_without_additional_sampling(self):
        result = self.run_generation([profile("gpu", "gpu", 5)])
        self.assertEqual(result["text"], "fixture")
        self.assertEqual(self.provider.calls, ["gpu"])
        self.assertEqual((self.ram_samples, self.gpu_samples), (5, 5))
        self.assertFalse(result["system_resources"]["peak_measured"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
