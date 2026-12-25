"""Conservative classification of bounded clamscan single-input reports.

Exit 0 and OK never attest coverage. ClamAV may silently skip content that it
cannot unpack, recognize or fully analyze; no coverage result grants CLEAN.
"""
from dataclasses import dataclass
from enum import Enum
import re

from .library_scanner_contract import Verdict


class CoverageReason(str, Enum):
    NO_DETECTION_COVERAGE_UNPROVEN = "no_detection_coverage_unproven"
    SIGNATURE_DETECTED = "signature_detected"
    ENCRYPTED_CONTENT = "encrypted_content"
    LIMIT_EXCEEDED = "limit_exceeded"
    BROKEN_CONTENT = "broken_content"
    HEURISTIC_ALERT = "heuristic_alert"
    POTENTIALLY_UNWANTED = "potentially_unwanted"
    UNSUPPORTED_FORMAT_REPORTED = "unsupported_format_reported"
    INCOMPLETE_ANALYSIS_REPORTED = "incomplete_analysis_reported"
    SCANNER_ERROR = "scanner_error"
    INVALID_REPORT = "invalid_report"
    NO_FILES_SCANNED = "no_files_scanned"


@dataclass(frozen=True)
class CoverageAssessment:
    verdict: Verdict
    engine_version: str
    reason: CoverageReason


def assess_scan(code, output):
    """Understand one status and summary, reject inconsistent or partial output."""
    engine = "unverified"

    def result(verdict, reason):
        return CoverageAssessment(verdict, engine, reason)

    def invalid():
        return result(Verdict.ERROR, CoverageReason.INVALID_REPORT)

    if type(code) is not int or type(output) is not bytes or len(output) > 64 * 1024:
        return invalid()
    try:
        text = output.decode("utf-8", errors="strict")
    except UnicodeError:
        return invalid()
    # No control sequences except the usual line breaks/tabs. No progress
    # escape interpretation is required by the non-TTY service stream.
    if any(ord(c) < 32 and c not in "\r\n\t" for c in text):
        return invalid()
    lines = text.splitlines()
    markers = [i for i, line in enumerate(lines) if line == "----------- SCAN SUMMARY -----------"]
    if len(markers) != 1:
        return invalid()
    before, summary = lines[:markers[0]], lines[markers[0]+1:]

    def field(label, pattern):
        # Count matching labels even when their values are malformed.
        values = [line[len(label):].strip() for line in summary if line.startswith(label)]
        if (len(values) != 1 or any(line.startswith(label) for line in before)
                or not re.fullmatch(pattern, values[0])):
            raise ValueError("Invalid scan summary")
        return values[0]

    try:
        engine = field("Engine version:", r"[0-9]+(?:\.[0-9]+){1,3}")
        known = int(field("Known viruses:", r"[0-9]{1,12}"))
        scanned = int(field("Scanned files:", r"[0-9]{1,12}"))
        infected = int(field("Infected files:", r"[0-9]{1,12}"))
    except ValueError:
        return invalid()
    if known == 0 or infected > scanned:
        return invalid()

    # Diagnostic classification is deliberately limited to explicit reports.
    # Unexpected warnings are never silently accepted as coverage evidence.
    diagnostics = [line for line in lines if re.match(
        r"(?i)^(?:LibClamAV\s+)?(?:warning|error)\s*:", line)]
    statuses = [line[len("stdin: "):] for line in before if line.startswith("stdin: ")]
    if any(line.startswith("stdin:") for line in summary) or len(statuses) > 1:
        return invalid()
    if any(re.search(r"(?i)\b(?:unsupported|not supported|unknown format)\b", line)
           for line in diagnostics + statuses):
        return result(Verdict.SUSPICIOUS if code in (0, 1) else Verdict.ERROR,
                      CoverageReason.UNSUPPORTED_FORMAT_REPORTED)
    if code not in (0, 1) or any(re.match(r"(?i)^(?:LibClamAV\s+)?error\s*:", line)
                                    for line in diagnostics):
        return result(Verdict.ERROR, CoverageReason.SCANNER_ERROR)
    if scanned == 0:
        return result(Verdict.ERROR, CoverageReason.NO_FILES_SCANNED)
    if len(statuses) != 1:
        return invalid()

    status = statuses[0]
    if code == 1 and infected == 1 and status.endswith(" FOUND"):
        name = status[:-len(" FOUND")]
        if not name or name != name.strip():
            return invalid()
        lower = name.casefold()
        if lower.startswith("heuristics.encrypted"):
            return result(Verdict.SUSPICIOUS, CoverageReason.ENCRYPTED_CONTENT)
        if lower.startswith("heuristics.limits.exceeded"):
            return result(Verdict.SUSPICIOUS, CoverageReason.LIMIT_EXCEEDED)
        if lower.startswith("heuristics.broken"):
            return result(Verdict.SUSPICIOUS, CoverageReason.BROKEN_CONTENT)
        if lower.startswith("heuristics."):
            return result(Verdict.SUSPICIOUS, CoverageReason.HEURISTIC_ALERT)
        if lower.startswith("pua."):
            return result(Verdict.SUSPICIOUS, CoverageReason.POTENTIALLY_UNWANTED)
        if not re.fullmatch(r"[A-Za-z0-9_.:+-]+", name):
            return invalid()
        if diagnostics:
            return result(Verdict.SUSPICIOUS, CoverageReason.INCOMPLETE_ANALYSIS_REPORTED)
        return result(Verdict.DETECTED, CoverageReason.SIGNATURE_DETECTED)
    if code == 0 and infected == 0 and status == "OK":
        reason = (CoverageReason.INCOMPLETE_ANALYSIS_REPORTED if diagnostics
                  else CoverageReason.NO_DETECTION_COVERAGE_UNPROVEN)
        return result(Verdict.SUSPICIOUS, reason)
    return invalid()
