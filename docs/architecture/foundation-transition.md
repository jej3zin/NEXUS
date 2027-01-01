# Foundation transition

**Nota de leitura R6 (PT-BR):** os parágrafos abaixo registram a transição histórica. A árvore consultada em `891c3ccb5ba87985ef3736e2f2b1f43e87ffbdc3` não contém caminhos sob `app/`; preserva `apps/backend` e `apps/desktop` e o [README atual](../../README.md) documenta a retirada do código legado da árvore oficial. Isso não verifica o disco, os serviços ou os backups do proprietário. Não interpretar “remains separate” como instrução para restaurar código legado ou migrar/excluir dados. Consulte as fontes de disposição do legado, o README e o guia de recuperação. O texto original permanece preservado.

## Historical baseline — Foundation v0.1.0 (PR #2)

At the original integration, `app/backend` and `app/frontend` remained the production application; `apps/backend` and `apps/desktop` were an isolated experimental Foundation. This is a historical description, not the current operating policy.

## Current policy — official Foundation

The Foundation is now the official local NEXUS application. The backend is in `apps/backend`, the React/Tauri desktop in `apps/desktop`. The legacy application under `app/` remains separate until its inventory, reuse and retirement are explicitly approved (#54, #71). Do not migrate or delete legacy data automatically.

- Foundation API: `127.0.0.1:8765`; database: `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db` (default profile).
- Legacy API: port 8000; database: `data/database/nexus.db`.
- The Foundation uses authenticated local native requests, denies browser origins and untrusted Host values, and enforces the Runtime Guardian policy for protected operations. Keep the service bound to loopback; authentication does not constitute complete isolation from processes running under the same operating-system user.
- Current installation, recovery and validation instructions: [repository README](../../README.md), [recovery guide](../guides/mvp-installation-recovery.md).
- The existing legacy autostart script must not be mistaken for a Foundation installation; follow the current README and track lifecycle consolidation in #71 and #118.

The original PR #2 gate required both CI workflows, lockfiles, native smoke on EndeavourOS and no regressions in the existing application. The current global release gate is defined by [Foundation v1.x consolidation](foundation-v1-consolidation.md) (#129). Historical approval does not certify the current SHA. Full integration, current CI, native validation, security and recovery evidence remain mandatory.

This correction updates the operating description only. It does not change services, permissions, database schema, executable code or legacy data.
