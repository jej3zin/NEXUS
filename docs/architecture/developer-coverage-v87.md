# v87 — Matriz de cobertura Developer (#60 / #47 / #48)

Data: 06/12/2026. Comparação estática da PR #60 (c2a65333745b00ecdcf0024214d8b547f004a2f0) com a PR #129 (ddf183c22d21a37e79abb555577808f370712b4f), incluindo documentação original e issues #47/#48. 35 caminhos alterados na #60, 21 também alterados na #129, 14 fora da interseção. Treze dos 14 caminhos não existem no candidato consultado; AgentControlsPanel.tsx existe. Ausência de arquivo não significa ausência de função: o candidato usa controladores separados e contratos diferentes.

Evidências locais já registradas: [v83, 558 testes incluindo 27 nativos](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7461801753) (SHA não incluído no log copiado); [v84, 80 testes frontend e build](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7461860910); [v85, E2E focal WebKit/IPC](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7461955564); [v86, 68 testes focais](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7462052618). Essas evidências são de SHAs anteriores, não certificam v87.

| Requisito original / fonte | Candidato #129 | Estado / próxima ação |
|---|---|---|
| SQLite issues/reviews/releases e histórico | developer.py, developer_api.py, DeveloperPanel, IPC restrito | Criação, comentários e estados restritos comprovados; prioridade, vínculo issue/commit, fechamento confirmado e fluxo release/tag ainda pendentes. |
| Git init, branch, commit, review, merge | developer_workspace, source_controller, human_review | Fluxo de fontes TAR, patch, Git exato, revisão humana e merge privado (inclusive divergente) testado por etapas. Abrir/inspecionar repositório existente e histórico bundle ainda não equivalentes. |
| developer_git / git_security / controller | source/task/lifecycle controllers, loose_objects, build_workspace | Substituição arquitetural parcial; não reintroduzir comandos de índice mutável ou Git genérico. Preservar confirmação separada de merge. |
| developer_native_review / Zenity | human_review terminal, histórico via painel | Revisão exata comprovada; diálogo nativo gráfico ainda ausente; não converter flag HTTP em autoridade. |
| developer_conflict_editor / ConflictEditor | developer_conflicts, source_controller | Preview/resolução de três fontes e merge separado existentes; edição gráfica e leitura das versões não integradas ao painel. Evitar escrita direta no índice do checkout original. |
| developer_bundle | import TAR não preserva histórico Git | Lacuna real: bundle autossuficiente limitado, validação de objetos/expansão, sem checkout inseguro ou remotos. |
| developer_multifile | developer_native_build | Perfil C multifile, compilação e pacote testados; limites distintos documentar, não equivale a build full-stack. |
| Build/testes, logs e artefatos | developer_sandbox, developer_build, native_build, arch_package, lifecycle_controller | Tarefas fixas e artefatos ligados ao SHA; suíte integrada anterior cobre operações nativas. Pipeline próprio NEXUS e quotas agregadas não demonstrados. |
| Instalação e retirada | developer_install, developer_run, apps controllers | Instalação privada, execução isolada, retirada e diagnóstico Pacman; instalação/remoção privilegiada e rollback do SO permanecem bloqueados. |
| Backup/restore e exportação aberta | DeveloperStore.export/restore, managed backup, developer_restore_drill, evidence_export | Recuperação gerenciada testada por etapas; interface/CLI de exportação e restauração dos registros não demonstradas ponta a ponta; restauração não concede autorização. |
| developer_github / test_developer_github | DeveloperStore.import_external_draft | Persistência de rascunho presente; adaptador GET opcional não integrado; consulta checks, export/sync/publicação com aprovação e conflitos pendentes. Não importar código de transporte antigo sem revisar policy/limites. |
| #48 disponibilidade | managed_operation, AgentControls, v85 E2E | Revogação por agente/Guardian validada no painel; fila cognitiva permanece não implementada. Corrigida descrição/estado individual do painel na v87 sem habilitar a fila. |
| #47 autodesenvolvimento full-stack | Local CI, controladores fixos | Não demonstrado ciclo candidato backend/frontend com falha/correção/reteste, aprendizado, promoção e rollback. |
| #47 autovalidação startup | Local CI e monitoramento existentes | Não demonstrado disparo único por sessão, integridade crítica anterior à liberação, evidência/estado/notificação de sucesso/incompleto/falha, sem bloqueio da UI. |

## Disposição

Não fazer merge direto da #60, não fechá-la nem fechar #47/#48 até equivalência demonstrada ou decisão explícita de escopo. A aprovação histórica da v86 não concede autorização de execução ou merge. Não alterar migrações ou dependências para copiar arquivos antigos.

Ordem proposta: v88 ciclo de issues (prioridade, vínculo e fechamento humano; revisão de schema); v89 release local (tag e pacote/checksums); v90 bundle e inspeção Git restritos; v91 editor de conflitos e aprovação gráfica confiável; v92 adaptador GitHub opcional; v93 pipeline full-stack de autovalidação/aprendizado; v94 disparo startup e notificações; gate final integrado. Numeração de checkpoints é proposta, não promessa de escopo concluído nem versão pública.

Gate v87: regressão Developer + local_update_state esperada 572 casos (558 + 14), sem skips, com NEXUS_TEST_NATIVE_DEVELOPER=1; frontend Vitest 80 e build após correção de estado visual. Registrar SHA e exit code no mesmo log. Auditoria estática não equivale a auditoria integral da Foundation; testes ainda pendentes. Sem merge/deploy.


## v88 — Ciclo local de issues

Checkpoint v87: [regressão integrada registrada](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7462213514). Implementado developer_issues.py: prioridade baixa/normal/alta/crítica (normal por padrão), revisão SHA-256 do histórico para comparação otimista, vínculos históricos a HEAD/main de workspaces Git locais verificados e fechamento com motivo explícito. Eventos persistidos na tabela existente developer_events, exportados em ordem de inserção; sem migração de schema. Links limitados a 30 por issue; não são prova de resolução nem autorização. Projeção e prioridade acessíveis pelo API/IPC restrito e painel; reabertura de issue fechada por metadados. Vincular e fechar somente pelo controlador humano de terminal, com escopo específico, Guardian independente, rechecagem de refs/histórico e transação; sem flags de aprovação HTTP ou execução. Pode fechar uma issue não relacionada a código sem link, desde que declare motivo e confirme. Não há edição arbitrária de links, ordenação global por prioridade ou importação de histórico externo nesta etapa.

Comandos no ambiente backend de instalação gerenciada revisada: python -m nexus.developer_issues link RECORD_UUID WORKSPACE COMMIT_SHA; python -m nexus.developer_issues close RECORD_UUID "Motivo". Não executar sobre perfil real durante a validação; testes usam fixtures descartáveis. Dez novos casos backend, um Vitest e um Rust; regressão E2E v85 preservada pelo rótulo de reabertura de revisão. Validação ainda pendente. Sem merge/deploy.


## v89 — Release local versionada e distribuição offline

Checkpoint v88: [177 testes locais aprovados](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7462322966). Novo controlador exclusivamente humano `nexus.developer_release`, sem schema novo, rota HTTP de publicação, execução ou instalação. Requer registro release aberto, workspace Git local com HEAD/main exato, versão estrita vMAJOR.MINOR.PATCH e manifesto de build independente. Perfis Python bytecode e C Linux portátil; pacote Arch opcional vinculado ao mesmo build, commit e recibo, não assinado. As notas vêm do título e corpo do registro existente. Hash do estado e histórico da release impede confirmação sobre registro alterado.

O controlador copia objetos Git loose verificados para repositório bare descartável com configuração própria, cria tag leve e main exatos, exporta bundle v2 autossuficiente, verifica e importa em segundo repositório vazio com fsck. Não altera tags ou checkout de origem. Artefatos inertes, notas, bundle, manifestos, SHA256SUMS e release.json são publicados como uma unidade em developer-releases/WORKSPACE--TAG, sem sobrescrever versões. Escopo Guardian de uso único vinculado ao digest do recibo; rechecagem de objetos, artefatos e histórico; inventário compatível com backup gerenciado. Verificação independente do recibo compara conjunto de arquivos, checksums, identidade Git declarada e vínculo com build/Arch; não autentica o autor nem substitui testes, assinatura ou homologação. Nenhuma publicação externa, instalação, execução de payload ou promoção automática.

Exemplo no ambiente de backend da instalação gerenciada revisada (não usar perfil real nos testes):
```sh
python -m nexus.developer_release export RECORD_UUID WORKSPACE COMMIT v1.2.3 python BUILD MANIFEST_SHA256
python -m nexus.developer_release verify WORKSPACE v1.2.3 RECEIPT_SHA256
# Para kind native, pacote Arch opcional: --arch EXPORT --arch-sha RECEIPT
```

A tag existe no bundle distribuível, não no checkout original. O diretório publicado é o recibo autoritativo; o registro SQLite permanece aberto, evitando uma transação ilusória entre banco e filesystem. A interface mantém criação de rascunho e notas, não lista os exports nem oferece publicação gráfica. Importação segura de bundles externos e inspeção de repositórios existentes pertencem à v90. Limites atuais de backup/objetos permanecem; não é empacotador generalista de aplicações full-stack. 18 novos casos focais, incluindo recuperação e build/Arch real sob sandbox quando flag nativa habilitada; ainda não executados no host. Sem merge/deploy.


## v90 — Importação offline de histórico Git e inspeção

Checkpoint v89: [98 testes aprovados](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7462404633). Novo controlador `nexus.developer_bundle`: recebe um arquivo local explícito, SHA-256 esperado, branch selecionada, SHA-1 exato do HEAD e nome de um novo workspace. Somente bundle Git v2 SHA-1 autossuficiente; até 16 MiB de entrada, 32 refs anunciadas, 256 objetos, 1 MiB por objeto e 16 MiB agregados expandidos. Rejeita pré-requisitos externos, digest/checksum incorretos, refs inválidas e objetos de tipo não suportado. Parser inicial unbundle em serviço Bubblewrap/systemd isolado sem rede, com limites de memória, CPU, tempo e arquivo; verificações posteriores cat-file/fsck/rev-list em processo Git local de configuração fixa e limites prlimit, não execução de código importado. Não constitui isolamento absoluto contra vulnerabilidades do próprio Git.

Confere identidade de todos os objetos lidos e preserva apenas o histórico alcançável da branch escolhida. Materialização por escrita controlada dos blobs e índice read-tree; sem git checkout, filtros, hooks, configuração, remotes, symlinks, modos executáveis ou submódulos. A árvore selecionada deve conter arquivos regulares e caminhos compatíveis com o perfil atual. A branch importada passa a main; tags e outras refs são documentadas como anunciadas, não restauradas. Commits anteriores preservam bytes/identidade, mas suas árvores não são materializadas. Confirmação humana exata de escopo, rechecagem do bundle, Guardian, registro histórico .git/nexus-import.json, inventário de backup e publicação de novo workspace sem sobrescrita. Inspeção restrita a HEAD/main e ancestrais: commit/tree, parents, assunto, arquivos do commit e diff opcional com SHA-256 dos bytes originais. Não representa diagnóstico de arquivos não commitados nem autoriza execução.

Comandos no ambiente backend gerenciado revisado:
```sh
python -m nexus.developer_bundle import /caminho/history.bundle SHA256 BRANCH HEAD WORKSPACE
python -m nexus.developer_bundle inspect WORKSPACE HEAD --base BASE
```

A importação de bundles maiores, SHA-256/v3, tags anotadas, históricos com pré-requisitos, repositórios arbitrários in-place, edição gráfica e criação automática de source draft não fazem parte deste perfil. A preparação de source draft continua pelo fluxo TAR separado. Sem schema novo, acesso remoto, instalação, merge ou publicação gráfica. Adicionados 19 casos de teste, incluindo parser nativo, seleção de branch, limite expandido e recuperação; ainda pendentes de execução no host. 
