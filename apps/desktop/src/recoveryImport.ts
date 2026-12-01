/** Preview an untrusted maintenance archive; only the backend verifies digests. */
export const MAX_RECOVERY_BYTES = 16384;
const HASH = /^[0-9a-f]{64}$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const UNSAFE = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/u;

function fields(value: unknown, names: string[]): Record<string, unknown> {
 if (!value || typeof value !== "object" || Array.isArray(value) ||
     Object.keys(value).length !== names.length || !names.every(k=>Object.hasOwn(value,k))) throw Error("Formato inválido");
 return value as Record<string, unknown>;
}
function hash(value: unknown): value is string { return typeof value === "string" && HASH.test(value); }

export function previewRecoveryImport(raw: string, expected: string) {
 if (!raw.trim() || raw.length>MAX_RECOVERY_BYTES || new TextEncoder().encode(raw).length>MAX_RECOVERY_BYTES || !hash(expected)) throw Error("Arquivo ou digest inválido");
 const record=fields(JSON.parse(raw),["draft","record_sha256"]);
 if (record.record_sha256!==expected) throw Error("Digest declarado divergente");
 const draft=fields(record.draft,["proposal","draft_sha256","comparison_sha256","review_required","persisted","improvement_verified","promotion_authorized"]);
 if (!hash(draft.draft_sha256)||!hash(draft.comparison_sha256)||draft.review_required!==true||draft.persisted!==false||draft.improvement_verified!==false||draft.promotion_authorized!==false) throw Error("Estado incompatível");
 const proposal=fields(draft.proposal,["kind","content","source","confidence"]);
 if (proposal.kind!=="experience"||proposal.confidence!==0.5||typeof proposal.content!=="string"||!proposal.content.trim()||proposal.content.length>16000||UNSAFE.test(proposal.content)||typeof proposal.source!=="string") throw Error("Experiência inválida");
 const [namespace,category,proposalId,candidateSession,...extra]=proposal.source.split(":");
 if (namespace!=="selfdev"||category!=="recovery"||extra.length||!UUID.test(proposalId??"")||!UUID.test(candidateSession??"")) throw Error("Identificadores inválidos");
 return {content:proposal.content,source:proposal.source,expected_record_sha256:expected,proposal_id:proposalId,candidate_session:candidateSession,record:raw};
}

export function recoveryImportPayload(preview: ReturnType<typeof previewRecoveryImport>, confirmed: boolean) {
 if (confirmed!==true) throw Error("Confirmação obrigatória");
 const checked=previewRecoveryImport(preview.record,preview.expected_record_sha256);
 if (checked.content!==preview.content||checked.source!==preview.source||checked.proposal_id!==preview.proposal_id||checked.candidate_session!==preview.candidate_session) throw Error("Visualização divergente");
 return {record:checked.record,expected_record_sha256:checked.expected_record_sha256,proposal_id:checked.proposal_id,candidate_session:checked.candidate_session,confirmed:true};
}
