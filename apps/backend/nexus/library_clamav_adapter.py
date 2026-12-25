"""Interpret ClamAV results from a trusted isolated runner.

No subprocess, network access, installation or signature update is performed here.
Exit code zero alone is insufficient to establish a complete scan.
"""
from .library_scanner_contract import Verdict

def classify(*,exit_code,completed,coverage_verified,interrupted=False,available=True):
    if any(type(value) is not bool for value in
           (completed,coverage_verified,interrupted,available)):
        raise ValueError("Invalid runner status")
    if not available:
        return Verdict.UNAVAILABLE
    if interrupted:
        return Verdict.INTERRUPTED
    if type(exit_code) is not int:
        return Verdict.ERROR
    if exit_code==1:
        return Verdict.DETECTED
    if exit_code!=0 or not completed:
        return Verdict.ERROR
    if not coverage_verified:
        return Verdict.SUSPICIOUS
    return Verdict.CLEAN
