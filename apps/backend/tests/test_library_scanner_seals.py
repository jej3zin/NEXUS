"""Real kernel checks and fail-closed behavior with incomplete Python exports."""
import fcntl
import mmap
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from nexus import library_scanner_seals as seals


class SealTests(unittest.TestCase):
    def test_real_kernel_without_exported_constants(self):
        fd = os.memfd_create("nexus-seal-test", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        try:
            os.write(fd, b"fixture")
            # No Python constants, but the real fcntl syscall is still used.
            with patch.object(seals, "fcntl", SimpleNamespace(fcntl=fcntl.fcntl)):
                self.assertFalse(seals.is_sealed(fd))
                seals.seal_fd(fd)
                self.assertTrue(seals.is_sealed(fd))
            self.assertEqual(fcntl.fcntl(fd, 1034) & 15, 15)
            for operation in (
                lambda: os.pwrite(fd, b"x", 0),
                lambda: os.ftruncate(fd, 0),
                lambda: os.ftruncate(fd, 8),
                lambda: mmap.mmap(fd, 7, access=mmap.ACCESS_WRITE),
            ):
                with self.assertRaises(PermissionError):
                    operation()
            self.assertEqual(os.pread(fd, 7, 0), b"fixture")
        finally:
            os.close(fd)

    def test_regular_file_refused(self):
        with tempfile.TemporaryFile() as source:
            with self.assertRaises(OSError):
                seals.seal_fd(source.fileno())

    def test_partial_readback_refused(self):
        with patch.object(seals, "fcntl", SimpleNamespace(
                fcntl=lambda *args: 7 if args[1] == 1034 else 0)):
            self.assertFalse(seals.is_sealed(123))
            with self.assertRaises(RuntimeError):
                seals.seal_fd(123)

    def test_kernel_failure_propagated(self):
        with patch.object(seals, "fcntl", SimpleNamespace(
                fcntl=lambda *args: (_ for _ in ()).throw(OSError("unsupported")))):
            with self.assertRaises(OSError):
                seals.seal_fd(123)

    def test_conflicting_constants_refused(self):
        with patch.object(seals, "fcntl", SimpleNamespace(F_GET_SEALS=0)):
            with self.assertRaises(OSError):
                seals.require_linux_abi()

    def test_nonlinux_refused(self):
        with patch.object(seals.sys, "platform", "other"):
            with self.assertRaises(OSError):
                seals.require_linux_abi()
