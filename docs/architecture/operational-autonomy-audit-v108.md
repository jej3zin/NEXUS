# v108 — operational autonomy consolidation

Base: e97ac3d3ebbc642ea0eea0c327395e0fdc47e5d3. v107 R1–R8 scoped homologation integrated. Do not revive historical competing maintenance daemons or bypass the Guardian.

Existing production foundations: developer_startup (one bounded managed-session integrity report); operational_monitor (periodic local resource and database observation, incident investigation and synthetic replay); operational_history (private bounded history); agenda_scheduler; Local CI monitor; manual managed backup/update/recovery; notifications. These are not proof of autonomous repair, nor a recurring full-stack validation executor.

## R1 — diagnostic integrity and collection serialization
Share a narrow read-only diagnostic evidence reader for startup receipts/history and operational history. Enforce private ordinary files, bounded bytes, before/after descriptor and pathname identity, UTF-8 JSON with unique fields, finite integer-only numeric format and nesting limit eight. Keep current history schemas and legacy process-metric compatibility. A concurrent atomic history replacement may conservatively produce unavailable evidence; retry only via existing normal scheduling. Reject a startup probe that returns after its deadline as incomplete, retaining explicit failed checks. Serialize each monitor tick across collection/replay/persistence using a nonblocking lock; do not queue overlapping collection. No new scheduler, privileged worker, network, auto-correction, installation or memory authority. 13 new regression cases; target regression and native lifecycle pending. Same-UID adversarial writes beyond the checked read boundary are not ruled out.

Next: review recurring admission, notification transitions and actual local CI scheduling against historical #39/#86/#63; group related validations. Final V1 endurance and live cognitive gates still pending.
