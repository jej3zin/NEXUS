"""Conservative diagnosis from digest-checked process metadata, not log text."""
import sqlite3

from nexus.selfdev_validation_plan import CHECKS

CATEGORIES = {check.name: check.category for check in CHECKS}
HINTS = {
    'timeout': 'Reproduzir com medição de tempo e recursos; investigar lentidão ou bloqueio.',
    'signal': 'Investigar o término por sinal e os limites de recursos; a origem do sinal não foi confirmada.',
    'nonzero_exit': 'Reproduzir o teste isolado e revisar a evidência privada do código de saída.',
    'failure_without_exit': 'Revisar a evidência de falha anterior ou independente da execução do processo.',
}


def collect_diagnostics(row, read_artifact):
    """Return only fixed codes for observed negative evidence in failed categories."""
    if row['state'] != 'failed':
        return {}
    result = {}
    for check, category in CATEGORIES.items():
        if row['checks'].get(category) != 'failed':
            continue
        try:
            report = read_artifact(row['session'], check)
        except (KeyError, ValueError, sqlite3.Error):
            # Missing/corrupt evidence is not a diagnosis or a passing result.
            continue
        if report.outcome == 'timeout':
            result[check] = 'timeout'
        elif report.outcome == 'failed':
            code = report.returncode
            result[check] = ('signal' if code is not None and code < 0 else
                             'nonzero_exit' if code is not None and code > 0 else
                             'failure_without_exit')
    return result


def validate_diagnostics(value, checks):
    if not isinstance(value, dict) or len(value) > len(CATEGORIES):
        raise ValueError('Invalid diagnostic inventory')
    if any(name not in CATEGORIES or not isinstance(code, str) or code not in HINTS
           or checks.get(CATEGORIES[name]) != 'failed' for name, code in value.items()):
        raise ValueError('Invalid diagnostic code or category')
    return dict(value)
