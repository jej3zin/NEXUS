# Independência P04 R1 — recuperação e autorreparo supervisionados

Checkpoint de 29/12/2026. Base: `f22ff27e81def5618ca5b9a7497e82228ead199c` (master). Candidato isolado, sem merge, deploy, modificação da instalação ativa ou alteração do Guardian/PQD-001.

## Inventário e critério deste incremento

Reutilizar `database_backup` (SQLite online backup, schema, integridade), `local_update_backup` (digest e recuperação), `local_update_config` (allowlist), `local_update_recovery` (bundle), `local_update_state` (estado novo e lease), `developer_restore_drill` (ensaio descartável), módulos de recuperação de aplicativos e endurance. Não criar um segundo motor de backup. P01–P03 continuam em drafts separados; P03 R2 local não foi incorporado.

R1: recusar publicação de um banco novo caso o nome do banco ou seus auxiliares SQLite (-wal, -shm, -journal) já existam, inclusive symlink pendente, preservando os arquivos existentes; revalidar imediatamente antes do hard link dentro do contexto de publicação; manter cópia e restauração normais. Arquivos órfãos poderão pertencer a outro banco; sua integridade/limpeza não pode ser presumida. Não foi demonstrada corrupção de dados reais; a lacuna reproduzida foi a publicação coexistente.

## Evidências executadas

Python 3.12.16, SQLite 3.55.0, workspace descartável, sem FastAPI ou inferência. Código real de backup/schema e dependências Python locais obtidos da base, dados sintéticos SQLite. Comando equivalente: `PYTHONPATH=<árvore-backend> python apps/backend/tests/test_database_backup_destination.py`.

- Base: exit 1, 5 métodos, 6 falhas (três subcasos de auxiliares, link pendente, auxiliar no contexto de publicação, restauração); controle positivo passou.
- Candidato: exit 0, 5 métodos, todos aprovados (7 cenários contando subcasos); restauração normal e PRAGMA integrity_check OK.
- A garantia de namespace não é atômica contra escritores não cooperantes; os chamadores devem serializar acesso ao diretório privado/confiável. Não apagar sidecars, nem alterar autorização, política ou banco ativo.
- A suíte integral e workflows remotos ainda não executados no momento deste registro. CI não é homologação física nem revisão independente.
- Sobreposições: P01–P03 não alteram o módulo; PR histórica #63 toca testes antigos e deverá ser reconciliada antes de integração. Mantidos testes antigos intactos.

## Retomada

Auditar outros pontos de publicação e recuperação (bundles, recibos, interrupção, validação dos arquivos e falhas de I/O) antes de considerar P04 concluído. Executar CI Foundation e Validation no SHA exato. Reavaliar interferência na candidata integrada. Homologação física apenas após P01–P08 validados em CI, em ambiente isolado no computador do proprietário e com revisão independente. Reversão do incremento: descartar a branch candidata; não há migração ou alteração da instalação.
