"""Prepare bounded corrective review proposals, never approve or execute them."""
import hashlib
import json

from nexus.autonomy_preview import AutonomyPreview, review_proposal
from nexus.operational_investigation import CHECKS

OBJECTIVES = {
    "backend_rss_growth": "Investigar crescimento de RSS do backend com carga equivalente e revisar a retenção de objetos.",
    "backend_fd_growth": "Investigar descritores do backend e revisar o ciclo de vida de arquivos e conexões.",
    "effective_ram_low": "Investigar pressão de memória efetiva e revisar limites de recursos sem alterá-los.",
    "disk_low": "Revisar capacidade do volume e retenção de artefatos sem remover arquivos.",
    "system_tmp_low": "Revisar capacidade temporária e retenção de artefatos sem remover arquivos.",
    "database_needs_review": "Investigar integridade e compatibilidade SQLite em cópia isolada, preservando o banco ativo.",
    "database_unavailable": "Investigar indisponibilidade do SQLite e verificar recuperação em cópia isolada.",
    "resource_metrics_unavailable": "Investigar falha dos coletores e distinguir dados desconhecidos de valores medidos.",
}


def prepare_corrections(investigation, reproduction, session, version):
    """Plans derive only from current trusted monitor snapshots.

    A synthetic detector pass is not proof of a defect or permission to
    modify anything. The existing autonomy preview contract is reused
    for planning, not for recording an approval.
    """
    result = {"state": investigation["state"], "items": [],
              "approval_recorded": False, "execution_allowed": False,
              "installation_allowed": False}
    if investigation["state"] != "needs_review":
        return result
    for finding in investigation["findings"]:
        signal = finding["signal"]
        if signal not in OBJECTIVES or signal not in CHECKS:
            continue
        replay = reproduction.get(signal)
        state = replay.get("state") if replay else "pending"
        passed = bool(replay and state == "passed"
                      and replay.get("kind") == "synthetic_detector_replay"
                      and replay.get("signal_detected") is True
                      and replay.get("negative_control_passed") is True)
        evidence = finding["evidence"]
        identity = {"session": session, "version": version, "signal": signal,
                    "evidence": evidence, "replay_state": state}
        digest = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":"),
                                          allow_nan=False).encode("utf-8")).hexdigest()
        proposal = AutonomyPreview(objective=OBJECTIVES[signal], budget_minutes=45,
                                  steps=[{"kind": "review", "minutes": 15},
                                         {"kind": "document", "minutes": 10},
                                         {"kind": "verify", "minutes": 20}])
        result["items"].append({
            "signal": signal, "priority": finding["priority"], "evidence_sha256": digest,
            "evidence": evidence, "declared_version": version,
            "state": "awaiting_real_reproduction" if passed else "detector_check_required",
            "preview": proposal.model_dump(), "review": review_proposal(proposal),
            "verification_steps": list(CHECKS[signal][1]),
            "required_gates": ["real_reproduction", "root_cause_evidence", "reviewed_patch",
                               "isolated_validation", "guardian_authorization", "owner_acceptance"],
            "synthetic_detector_passed": passed, "root_cause_confirmed": False,
            "patch_prepared": False, "correction_validated": False,
            "execution_allowed": False,
        })
    return result
