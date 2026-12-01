"""Prepare a reviewable experience from independently exported recovery evidence.

No database writes, training, approval, or transfer across the UID boundary.
The trusted caller supplies a pending ledger proposal, never a comparison result.
"""
from nexus.selfdev_correction import _digest
from nexus.selfdev_exported_comparison import compare_exported, WORKER_CATEGORIES
from nexus.selfdev_startup import CHECKS, _session

ACTION = 'selfdev.correction.learn'


def draft_recovery_learning(guardian, proposal, *, worker_uid, baseline_session,
                            candidate_session, base_manifest, candidate_manifest):
    guardian.require(ACTION)
    proposal_id = _session(proposal['id'])
    comparison = compare_exported(guardian, proposal, worker_uid=worker_uid,
        baseline_session=baseline_session, candidate_session=candidate_session,
        base_manifest=base_manifest, candidate_manifest=candidate_manifest)
    if comparison['worker_scope_recovery_reported'] is not True:
        raise ValueError('Comparable worker recovery evidence required')
    recovered = [name for name in WORKER_CATEGORIES
                 if comparison['checks'][name]['outcome'] == 'observed_recovery']
    missing = [name for name in CHECKS if comparison['checks'][name]['candidate'] != 'passed']
    if not recovered:
        raise ValueError('No observed worker recovery')
    payload = proposal['payload']
    # Only validated identifiers and fixed vocabulary. Never include model text,
    # source fragments, review rationale or raw logs in the learning payload.
    content = (f"Observação de recuperação reportada pelo worker independente. "
               f"Proposta {proposal_id}, revisão original {payload['base_sha']}, "
               f"candidata {payload['candidate_sha']}. "
               f"Sessões {comparison['baseline_session']} e {comparison['candidate_session']}. "
               f"Categorias recuperadas: {', '.join(recovered)}. "
               "Backend, frontend e desktop reportaram aprovação no candidato, "
               "com inventários de runtime, dependências e plano de testes coincidentes. "
               f"Categorias sem confirmação: {', '.join(missing) or 'nenhuma'}. "
               "A equivalência operacional, a causa da recuperação e a melhoria não foram comprovadas. "
               "Reproduzir e revisar independentemente antes de generalizar. "
               f"Digest da proposta: {comparison['proposal_digest']}; "
               f"digest do relatório candidato: {comparison['candidate_summary_sha256']}. "
               "Este registro não autoriza execução, promoção ou treinamento.")
    draft = dict(kind='experience', content=content,
                 source=f"selfdev:recovery:{proposal_id}:{comparison['candidate_session']}", confidence=0.5)
    guardian.require(ACTION)
    return dict(proposal=draft, draft_sha256=_digest(draft),
                comparison_sha256=_digest(comparison), review_required=True,
                persisted=False, improvement_verified=False, promotion_authorized=False)
