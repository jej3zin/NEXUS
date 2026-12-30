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

## R2 — rollback journal fora da configuração gerenciada

R1: CI Foundation 52661688966 e Validation 52661688965 aprovados no SHA `5ba300abda490a91af155bb22489b8dc76ccc6f7`. Primeira tentativa Foundation falhou no smoke nativo de memória por timeout; reexecução sem alteração passou. Causa não comprovada; não mascarar futuras falhas. Validation backend: 4209 passed, 37 skipped, 2 warnings, 1263 subtests, incluindo os cinco métodos R1.

Lacuna R2: a lista TRANSIENT excluía WAL e SHM, mas não o journal de rollback. SQLite em modo PERSIST pode deixar um journal real não quente após COMMIT. Inventário confundia esse arquivo com configuração; omiti-lo da revisão impedia preparação e incluí-lo permitia transportar journal cru ao estado candidato. Não foi observada corrupção real. O backup online continua responsável pelo estado do banco; excluir apenas o sidecar exato do banco gerenciado sem excluir outros arquivos, mantendo verificação de propriedade, tipo, permissões e links. Um sidecar não é autorizável como configuração. Não remover ou alterar o journal na origem. Manter quiescência e não forçar recuperação de journal quente/ativo: cenário separado ainda pendente.

Evidência: Python 3.12.16 e SQLite 3.55.0 reais, módulos de estado/schema/backup obtidos da candidata R1 e fixture descartável. Comando equivalente: `PYTHONPATH=<árvore-backend> python apps/backend/tests/test_managed_rollback_journal.py`. Base exit 1: quatro métodos, duas falhas e um erro; controle de symlink passou. Candidato: quatro métodos PASS (exit 0); confirma journal não revisável, rejeição de allowlist explícita, recuperação com recibo sem journal e dados/integridade preservados, recusa de link. Regressão R1: cinco métodos PASS (sete cenários). Nenhuma execução FastAPI/nativa local; CI do R2 e auditorias adicionais pendentes. Escopo do P04 continua em andamento, sem integração/deploy/homologação física.

Próximo: auditar publicação durável de recibos e estados durante falhas de I/O/interrupção, integridade dos bundles e recuperação de journal quente em ambiente descartável. Reconciliar candidatos antes da fase física.

## R3 — publicação indivisível do recibo de backup (30/12/2026 BRT)

R2 aprovado em CI no SHA `93a845e0ada8528b742bf57338ca403f197c9de0`: Foundation 52666117780 e Validation 52666117784. Backend Validation: 4213 passed, 37 skipped, 2 warnings, 1263 subtests; os quatro métodos novos aprovados.

Critério R3: um recibo final não pode ficar visível enquanto parcialmente escrito; se ocorrer erro de escrita ou interrupção antes da publicação, preservar bundle para análise sem recibo final e sem estado candidato. Recusar colisão sem sobrescrever recibo anterior. Erro na sincronização do diretório deve impedir a publicação do estado. Recibo íntegro continua vinculando digest real do bundle e permite restauração verificada.

Lacuna reproduzida: `_prepare_from` abria diretamente o nome final em modo exclusivo; erro de escrita e encerramento abrupto do processo após flush/fsync expunham JSON parcial. Implementação: diretório privado temporário no mesmo filesystem, recibo com modo 0600, escrita completa e fsync antes de hard link exclusivo, limpeza do staging no fluxo normal e fsync do diretório de backups antes de preparar estado. Mantém formato e digest. Não apagar bundles, não substituir recibos preexistentes. Um recibo confirma backup, não seleção ou prontidão de release. Se a sincronização falhar após link, o recibo pode existir completo com durabilidade não confirmada e o estado deve permanecer bloqueado; se houver crash, staging oculto pode permanecer, inclusive hard link extra após publicação. Não há limpeza automática de órfãos. Diretório privado e serialização via contrato do chamador continuam obrigatórios. Não equivale a ensaio de perda física de energia.

Evidência local: Python 3.12.16, SQLite 3.55.0 real, módulos do R2 em workspace descartável. Comando equivalente: `PYTHONPATH=<árvore-backend> python apps/backend/tests/test_backup_receipt_publication.py`. Base exit 1: 5 métodos, 2 falhas, 3 positivos. Candidato exit 0: 5/5 métodos, incluindo injeção de erro de escrita, saída real do subprocesso via os._exit(73), colisão, falha de fsync do diretório, recibo/digest e restauração real, PRAGMA integrity_check OK. Regressões R1/R2: 9/9 métodos PASS. CI R3, revisão independente, falha física de energia, journal quente e homologação não executados neste checkpoint. Nenhuma alteração em Guardian/PQD-001, instalação ativa ou master; sem merge/deploy.

Próximo: revisar recuperação de journal quente em cópia descartável, publicação de estado após falhas I/O, outros caminhos de restauração e critérios de aceite P04. Conservar backups sem recibo e staging órfão para revisão; não promover sem evidência.
