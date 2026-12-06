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


## v91 — Editor de conflitos e revisão gráfica independente

Checkpoint v90: [85 testes aprovados](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7462552179). Novo controlador local `nexus.developer_operator_gui`, iniciado exclusivamente pelo operador em terminal interativo de instalação gerenciada revisada, com Tk e display disponíveis. Interface de janela independente, tema roxo escuro alinhado à identidade NEXUS, não homologação visual DA001. DeveloperPanel documenta a abertura manual; não existe nova rota HTTP, IPC de lançamento ou aprovação delegada à WebView. A dependência Tk é opcional e ausência de Tk/display falha fechada, sem instalação automática.

Editor apresenta base/nossa/outra versão, escolhas explícitas de conteúdo, exclusão e texto personalizado, navegação por conflito e resumo completo antes de publicar novo rascunho inerte. Reutiliza preview/resolução verificados existentes, autorização Guardian, digests dos recibos/preview/escolhas, rechecagem e publicação atômica existente. Admissão externa cobre o intervalo entre prévia, edição e confirmação final; revogação seguida de retomada invalida a sessão. Revisão gráfica reutiliza controlador humano v86, exibe diff integral com escapes de bytes e hashes, exige YES exato, registra canal interactive-native-gui e não autoriza merge/execução. Cancelar ou fechar janela não aprova. Tk/X11 não estabelece autenticação criptográfica do humano nem protege contra processos maliciosos do mesmo UID/display; não alegar tal proteção.

Exemplos de uso:
```sh
python -m nexus.developer_operator_gui resolve --sources BASE OURS THEIRS --receipts SHA_BASE SHA_OURS SHA_THEIRS TARGET
python -m nexus.developer_operator_gui review RECORD WORKSPACE BRANCH BASE HEAD SOURCE RECEIPT
```

15 casos adicionais: integração gerenciada com decisões simuladas, cancelamento, escolhas inválidas, revogação entre fases, aprovação vinculada ao diff e dois testes Tk reais sob Xvfb (interações roteirizadas de teste, não aprovação humana real). Exigir NEXUS_TEST_NATIVE_GUI=1 e NEXUS_TEST_NATIVE_DEVELOPER=1; sem skips. Validar também build frontend e testes de regressão. Editor não embutido na WebView e homologação visual/interação humana real ainda pendentes. Nenhum merge/deploy.


## v92 — Adaptador GitHub opcional

Checkpoint v91: [155 testes aprovados](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7462686155). Implementado `nexus.developer_github` como controlador humano independente, não como ferramenta de agente, rota HTTP ou IPC. Operações inspect/import requerem --online explícito e confirmação humana por endpoint fixo em https://api.github.com. Reutiliza ExternalTransport (GET anônimo, TLS, sem proxy de ambiente, redirecionamento, credenciais, compressão ou retry, timeout total de 10 s, resposta limitada a 64 KiB), com autorização de uso único network.external, verificação da admissão gerenciada durante a requisição e cancelamento da tarefa em revogação. Não pode desfazer dados de uma requisição já enviada. Offline continua padrão; nenhum acesso remoto na inicialização.

Referências estritas owner/repo:issue|review|release:number (release por ID numérico, não tag) e owner/repo:checks:SHA1. Normaliza somente metadados vinculados à identidade da resposta; ignora estado remoto como aprovação local. Checks são observações, não evidência de testes locais, primeira página limitada (complete=false se parcial), não importáveis como autorização. Importação requer segunda confirmação específica do digest, transação SQLite sob Guardian, ID determinístico, limite de registros/eventos e evento de proveniência. Repetição de snapshot idêntico não altera registro; snapshot diferente é conflito explícito, sem sobrescrita ou resolução automática. Refatorado DeveloperStore.import_external_in para compartilhar validação com o importador anterior e permitir transação gerenciada; comportamento legado preservado sem strict_snapshot. Exportação local de metadados ao terminal, sob confirmação e digest, não transmite dados.

Exemplos no ambiente backend gerenciado revisado:
```sh
python -m nexus.developer_github inspect OWNER/REPO:issue:12 --online
python -m nexus.developer_github import OWNER/REPO:review:34 --online
python -m nexus.developer_github inspect OWNER/REPO:checks:COMMIT_SHA --online
python -m nexus.developer_github export RECORD_UUID
```

29 novos casos de teste (incluindo transporte real com HTTP simulado, sem conexão externa), regressão de records/storage/integrações pendente. Não adiciona dependências, schema ou token. Limitações: somente recursos públicos anônimos; sem autenticação de repositórios privados, paginação adicional, escrita/publicação GitHub, sincronização bidirecional, UI própria ou homologação com API remota real. Não afirmar equivalência integral da #60; manter lacunas explícitas. Sem merge/deploy.


## v93 — Ciclo full-stack supervisionado (controlador de validação)

Checkpoint v92: [126 testes aprovados](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7462802179). Novo scripts/local-ci/development-cycle.py coordena até três commits candidatos distintos e descendentes em ordem, com base fixa. Deve ser executado por operador normal em checkout confiável separado, previamente revisado, com Python isolado (-I -B), dependências confiáveis e seed offline existente. Verifica bytes dos controladores e módulos Python do backend contra SHA confiável explícito, preserva manifestos e digests, não importa código candidato no host. Reutiliza validate-candidate.py, plano fixo backend/local CI/frontend/TypeScript/Rust/build/smoke nativo, exportação e packaged-health, Bubblewrap e serviço systemd de 4 GiB/2 CPUs/128 tarefas/7200 s por tentativa. A admissão Developer e Guardian gerenciado é reavaliada pelo supervisor ao longo da execução. Nenhuma mudança no checkout ativo, rede, aprovação de merge ou instalação.

Cada tentativa exige YES específico; relatório deve pertencer à unidade e par base/head exatos, executor revisado, sequência completa de checks e pacote com digest revalidado. Código de saída do supervisor também é obrigatório. Falha de um check pode permitir próxima revisão fornecida pelo operador; não implica diagnóstico automático de causa-raiz. Bloqueio de pré-flight/exportação, interrupção ou revogação não permite nova tentativa automática. Evidências exclusivas e duráveis em development-cycles/cycle-UUID; início sem resultado significa incompleto. Uma revisão posterior aprovada após falha gera proposta de aprendizado pendente em JSON, sem escrever memória ou alegar causalidade. Relatórios e artefatos permanecem em development-reports. Não usar resultado como autorização ou substituir revisão independente.

24 novos casos focais: 22 do ciclo (relatórios, cadeia Git real, falhas, cancelamento, orçamento e proposta) e 2 do supervisor (admissão revogada antes/durante a execução). Simulações de resultados não são E2E de compilação. Próximo gate é executar o ciclo em candidatos reais descartáveis, com falha deliberada seguida de correção, usando uma instalação gerenciada revisada, seed offline e checkout controlador independente; NÃO executar durante pytest focal nem sobre a instalação produtiva sem autorização. O plano atual executa testes do candidato e não constitui prova contra candidato adversarial que modifica seus próprios testes; o executor host é separado, não uma garantia de integridade semântica. Não há ainda gerador cognitivo de patches, fila autônoma, aprendizado automático, validação independente de todos os testes, orçamento agregado entre ciclos, nem homologação completa do ciclo real/DA001. A v93 é a etapa de orquestração supervisionada; #47/#48 e gate V1 seguem abertos. Sem merge/deploy.


## v94 — Autovalidação de integridade na inicialização

Checkpoint v93: [74 testes aprovados](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7462876472). Novo Developer Startup executado uma vez por sessão de backend gerenciado, fora da thread de atendimento da API, desabilitado em sessão privada ou não gerenciada. Requer admissão developer.read, seleção gerenciada estável, Guardian independente e disponibilidade de área/agente; não executa shell, testes de código candidato, instalação, reparo ou rede. O launcher confiável mantém o gate independente pré-execução da release. O diagnóstico de runtime não é defesa contra o próprio binário/backend comprometido.

Verifica novamente digest determinístico da árvore instalada contra aprovação SHA-256 externa, com formato compatível com release_integrity.py (teste de paridade), identidade dos arquivos backend/desktop e quick_check/schema SQLite. Limite cooperativo de 15 segundos, uma thread, leitura em blocos de 1 MiB, limites do inventário existente; não é cgroup dedicado nem garantia de tempo máximo de I/O bloqueado. Timeout/inconsistência não é sucesso. Guardian, mudanças de seleção/área/agente e encerramento invalidam a sessão; não recomeça automaticamente. Cancelamento/revogação não publica resultado autorizado; status atual cancelado ou incompleto não certifica aprovação. Encerramento aguarda até 2 s pelo worker daemon. Falha de persistência não é apresentada como aprovação.

Histórico JSON privado e limitado a 64 resultados/64 KiB, retenção de sete dias, sem conteúdo de usuário ou credenciais. Publicação atômica sob Guardian e lease; lock transitório excluído de backup e arquivo histórico sujeito ao inventário já existente. Endpoint GET /api/v1/developer/startup sob fronteira nativa/token e guardian.read, sem comandos de início ou alteração. IPC Rust somente leitura, parser frontend rejeita identidade/evidência incoerentes. DeveloperPanel mostra diagnóstico atual; Timeline/Ecos do Tempo expõe histórico finalizado e commit; App consulta status local e encaminha notificação terminal uma vez por sessão para NotificationCenter, com canal Linux existente sujeito a preferências/estado da interface. Não há notificação nativa garantida quando frontend fechado ou backend não inicia. Diagnósticos de integridade não substituem suíte full-stack ou aprovação de atualização.

19 novos casos (14 Python, 4 Vitest, 1 Rust): digest real em release descartável, adulteração, paridade com launcher, revogação, desligamento, timeout, histórico, inventário, API, validação de metadados e IPC. Execução local e homologação em release empacotada real/DA001 ainda pendentes. O controlador de desenvolvimento v93 permanece supervisionado; a autovalidação v94 não gera correções nem aciona a execução do ciclo. Não declarar #47/#48 concluídas ou V1 homologada. Sem merge/deploy.


### v94 — Correção do primeiro gate local

SHA inicial cd2787ee0c586461fed2773857e7b4dd9cf719c2: 88 passed, 14 errors no setup da fixture de startup, 1 aviso conhecido Starlette/httpx, 3,33 s, EXIT_CODE 1. Frontend/Rust não executados pelo fail-fast. Causa única observada: função interna check(meta) sombreava callback check() no inventário de integridade. Corrigido com check_metadata(meta) e checkpoints de cancelamento também antes/depois da caminhada. TimeoutError durante digest agora propaga ao controlador em vez de ser tratado como OSError genérico. Acrescentados três casos de regressão: callback real e propagação de TimeoutError/PermissionError (dois casos), interrupção do probe após timeout. Gate completo deve ser repetido no novo SHA (105 casos Python previstos mais frontend/Rust). Não afirmar aprovação antes do log.


## v95 — Auditoria cruzada e regressão integrada

Checkpoint v94-R2: [204 testes aprovados](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7463195520). Revisão dirigida do HEAD ec2054f89ea282895dd1fa9d62079514ae00aa48: fluxo de startup/publicação, admissão Developer, controlador de ciclo, revisão humana, GUI, adaptador GitHub, contrato de validação e smoke nativo. Não equivale a revisão integral de todos os arquivos do repositório nem a auditoria independente.

### Achados e correções

| Achado | Correção | Evidência pendente |
|---|---|---|
| Startup podia expor resultado atual antes da última rechecagem de admissão, ou conservar row incompatível com estado cancelado/incompleto | Publicação do status em memória após saída bem-sucedida do contexto, limpeza da row em exceção. Observação histórica já publicada antes da revogação não é desfeita | Novo teste de revogação na saída |
| Ciclo aceitava metadados adicionais do executor que podiam sobrescrever identidade da tentativa | Allowlist dos campos, digest válido, unidade válida quando presente, identidade autorizada prevalece | Seis casos de regressão |
| Novo artigo de startup interfere com seletores genéricos de article no smoke Developer | Seletores específicos para registros e diagnóstico, preservando teste de desaparecimento dos registros sob revogação | Smoke nativo recompilado no mesmo SHA |
| Smoke gerenciado não tinha arquivos/recibo de digest para o diagnóstico v94 | Fixture descartável com cópia de main.py e executável testado, recibo calculado e comparação de status IPC + Timeline | Marcador NATIVE DEVELOPER STARTUP IPC AND TIMELINE: PASS |

### Matriz de rastreabilidade e limites

| Checkpoint | Evidência focal anterior | Ainda não comprovado |
|---|---|---|
| v85 | E2E Developer | Regressão no HEAD atual |
| v86 | Revisão humana Git | Homologação humana final |
| v87 | Auditoria de cobertura | Auditoria integral e resolução de lacunas |
| v88 | Gestão de issues | Regressão integrada |
| v89 | Exportação de release | Homologação de instalação/promoção real |
| v90 | Importação Git restrita | Casos de histórico fora dos limites definidos |
| v91 | Editor e revisão gráfica Tk | Homologação visual DA001 |
| v92 | 126 casos locais | API real, autenticação privada/escrita remota não implementadas |
| v93 | 74 casos | Ciclo real de candidato falho/corrigido, geração cognitiva e aprendizado revisado; executor separado não protege semântica de testes modificados pelo candidato |
| v94 | 204 casos | Release completa real, entrega de aviso Linux e DA001 |

Não eliminar duplicação do algoritmo de digest entre instalador e runtime por importação de código candidato no host. Manter teste de paridade. Não alterar política Guardian para tornar testes verdes. Código revisado deve manter validação sem rede e sem autoridade de merge. O controlador v93 pressupõe ambiente confiável, inclusive dependências e bytecode; -I -B não é garantia de ausência de bytecode pré-existente.

### Gate v95

Executar suíte inteira de apps/backend/tests e scripts/local-ci sob Xvfb, com flags NEXUS_TEST_NATIVE_DEVELOPER=1 e NEXUS_TEST_NATIVE_GUI=1; depois Vitest, TypeScript/Vite, Rust all-targets, build Tauri offline e smoke Developer com --developer-sha apontando HEAD exato. Registrar falhas, skips e avisos, não promover por exit zero isolado. O smoke usa fixture de digest e não constitui aceitação de release empacotada completa. Porta 8765 deve estar livre; nunca parar serviços do proprietário automaticamente. Sem instalação de dependências, sem merge/deploy. Gate V1 (incluindo resistência 72h, caos, migração/rollback, auditoria integral, revisão independente e aprovação do proprietário) continua aberto.


### v95-R2 — Regressão integrada e concorrência da API

Log local 2affe558d937ed38dbb60091994901e875bbc3ae: 1848/1848 backend + Local CI em 168,16 s, 85/85 Vitest, 14/14 Rust (1947 testes, zero skips), TypeScript/Vite PASS, Tauri release offline PASS em 25,63 s. Startup IPC e Timeline nativos PASS. E2E interrompido em POST /developer/records e GET subsequente HTTP 503, EXIT_CODE 1. Dois avisos Python (Starlette/httpx, referência de tipo lifespan do SDK MCP/Pydantic) e aviso Mesa DRI3 do Xvfb. A causa exata do 503 não consta no log; não declarar causa-raiz confirmada.

Mitigação de hipótese de contenção SQLite: tempo de espera de transações de metadados HTTP de 150 para 750 ms, sem replay de escrita, sem alterar política Guardian nem timeouts de admissão/revogação, libera snapshot de leitura antes da rechecagem final. Logs de erro agora incluem operação, fase, tipo de exceção e código SQLite/errno; sem SQL, texto do erro, credenciais ou conteúdo de registros. Três regressões: leitor concorrente temporário, bloqueio persistente sem registro parcial ou retry, diagnóstico sanitizado. Revalidar API focal e smoke Developer; se passar, repetir regressão integrada para novo SHA antes de declarar gate aprovado. Se 503 persistir, usar código/fase registrados para localizar causa. Não instalar nem parar serviços automaticamente.


## v96 — Integração cognitiva Developer: propostas de correção locais

Base validada: [v95-R2, 1950/1950 + build e E2E](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7463539608). Novo developer_cognition.py reutiliza o roteador de inferência local no processo do backend, sem concorrência com chat via semáforo existente. POST /api/v1/developer/proposals exige autenticação nativa, perfil gerenciado não privado, confirmação explícita da inferência, developer.read, models.read, resources.read, chat.generate, agente/área habilitados e modelo Ollama revisado para coding por nome/digest. Sem fallback, uma tentativa, orçamento de contexto/saída/timeout do perfil Developer e admissão estimada de hardware do roteador. Não é isolamento por cgroup nem limite rígido de CPU/RAM do modelo; num_thread e mínimo de RAM adicional do especialista não são aplicados por generate_local.

Apenas rascunhos importados e verificados por recibo SHA-256; seleção de até dois arquivos existentes de uma allowlist conservadora (agenda_events.py, ollama_metrics.py e utilitários frontend de agenda, espectro, reações, sons e memória). Exclui testes, Guardian, validadores, entradas principais, builds e configurações. Prompt limitado, sem truncar fontes, sem ferramentas, sem memória de usuário ou anexos automáticos; modelo recebe apenas objetivo e arquivos selecionados. Uma inferência por solicitação, cancelada cooperativamente por revogação Guardian/alteração de área/agente ou timeout. Mudança de fonte, modelo ou revisão invalida proposta. Não garante que um servidor Ollama comprometido não faça conexões; manter OLLAMA_NO_CLOUD e controle de rede do host.

Diff UTF-8 exato, sem criação/deleção, sem alterações fora da seleção, validado por apply_exact. Retorna patch e digests de origem, alterações antes/depois, prompt, perfil e proposta. Nenhum arquivo fonte ou registro de aprendizagem é gravado; auditoria Guardian permanece. A validade textual não comprova correção semântica ou segurança do código. O modelo não recebe autoridade de ferramenta, execução, aprovação ou instalação. Para materializar a proposta, operador salva o diff exato em arquivo privado e usa python -m nexus.developer_source_controller patch-source (confirme os argumentos com --help), com recibo/digest e confirmação humana separada. Criar workspace, revisar, validar e promover seguem controladores existentes; não encadear automaticamente.

IPC Rust restrito à operação proposal, timeout de 135 s somente para proposta, 8 s para demais operações. Painel Developer em Órbita Operacional exige seleção explícita e confirmação, exibe diff inerte e digests; resultado não persistido e removido ao esconder/desmontar a interface. Fechar a seção não é comando de cancelamento do backend; Guardian ou timeout interrompe a inferência. Sem persistência da fila cognitiva nesta etapa.

Gate focal: novos casos backend (inclui transporte Ollama simulado pelo HTTPX, roteador real e materialização humana em fixture), 4 Vitest, 1 Rust; build frontend e smoke Developer de regressão. Não alegar inferência com modelo real antes de teste no host, nem homologação visual DA001. Próximo passo: prova nativa com modelo instalado, geração de candidato Git e execução supervisionada no ciclo v93; vincular evidência a aprendizado sujeito a revisão. Autodesenvolvimento automático full-stack, aprendizagem persistente, revisão independente e gate V1 permanecem pendentes. Sem merge/deploy.


### v96-R2 — Importação privada de árvores aninhadas

Log local SHA 97f70c5a27b14b1a50b8d9c5f5360cd2c73810e0: 138 casos coletados, 115 passed, 23 errors no setup de prepared em test_developer_cognition.py, um aviso conhecido Starlette/httpx, 9,35 s, EXIT_CODE 1. Frontend/Rust/E2E não executados. A preparação da fixture usa caminhos profundos, expondo falha no importador existente: pathlib.mkdir(parents=True, mode=0o700) não aplica o modo aos pais implícitos, que ficam sujeitos ao umask padrão. inventory rejeita esses diretórios corretamente. Corrigido em developer_import.py: criação componente por componente com 0700 e validação canônica de cada diretório, sem chmod de entradas existentes nem mudança de umask global. Três novos casos de regressão: importação aninhada com umask 022 e 000, e rejeição de diretório existente inseguro. Gate focal ampliado com test_developer_import.py; repetir todos os estágios no novo SHA. Não há evidência de inferência cognitiva real ou sucesso dos 23 casos que não chegaram a executar. Sem merge/deploy.


### v96-R3 — Isolamento de estado de teste HTTP

Log local SHA f815459ab89a944e914c446ff283922d3d1eb1c5: 162 coletados, 159 passed, 3 failed, 1 teardown error, 1 aviso Starlette/httpx, 12,36 s, EXIT_CODE 1. Os 24 casos cognitivos passaram nas etapas de execução; os três casos novos de importação privada também passaram. Falha de teardown KeyError session_mode após dupla alteração de atributo dinâmico de app.state no teste HTTP cognitivo. Os três casos subsequentes do Model Router falharam no lifespan por identidade gerenciada incompleta, compatível com interrupção da restauração do ambiente pytest. Correção exclusivamente de teste: State descartável substituído uma vez em contexto monkeypatch delimitado, mudança de modo diretamente no objeto isolado, fechamento do TestClient sem iniciar lifespan, assert de restauração da identidade original. Nenhuma alteração no controle de segurança do runtime. Repetir suíte focal completa na mesma ordem, frontend, Rust, build e smoke nativo; inferência real pendente. Sem merge/deploy.


## v97 — Aceitação cognitiva real em fixture descartável

Base v96-R3: [266/266, build e E2E aprovados](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7463784488). Novo teste opt-in apps/backend/tests/test_developer_cognition_live.py, com dois casos determinísticos sempre disponíveis e um caso real habilitado somente por NEXUS_TEST_LIVE_COGNITION=1, NEXUS_LIVE_MODEL e NEXUS_LIVE_DIGEST (SHA-256 completo). Exige terminal interativo de usuário normal; usar pytest -s. Sem download, fallback, serviço remoto, alteração de catálogo real ou execução do código produzido. Usar Ollama local previamente instalado com cloud desabilitada. A identidade selecionada é conferida no catálogo instalado e pelo roteador antes/depois da inferência. Estimativa RAM para perfil temporário = tamanho instalado arredondado em MiB + 1024, sem garantia de alocação; Ollama decide posicionamento real.

Fixture sintética (não o módulo real) usa caminho permitido apps/backend/nexus/agenda_events.py, função combine(a,b) com subtração incorreta. Objetivo explícito: retornar soma sem alterar assinatura. Uma única tentativa do pipeline de produção v96; não ajustar automaticamente saída inválida, não substituir resposta por patch esperado, não repetir automaticamente. Perfil gerenciado, banco e Guardian descartáveis dos testes existentes. Operador confirma separadamente inferência/perfil, importação, criação da base Git, materialização do patch exato e criação de branch review-live. Antes de materializar, verifica recibo de origem, digests do patch e da proposta, autoridade falsa e alteração exata esperada. Oráculo independente usa somente a gramática aritmética fixa e cinco pares de inteiros; compara baseline 1/5 com candidato 5/5, rejeita qualquer código diferente das duas formas conhecidas; não importa/eval/exec/subprocessa código gerado. Git real comprova objeto pai, bytes do commit, ausência de remoto e preservação da base; não faz merge. Saída JSON escapada inclui identidade do modelo, proposta/patch SHA-256, base/head e placar. Marcador LIVE COGNITIVE FIXTURE PASS somente ao final. Sem alegar testes reais antes do log.

Limite: demonstração controlada da geração de uma correção simples e candidato Git revisável, não geração autônoma de mudanças no NEXUS real, não teste de execução de código arbitrário, não ciclo full-stack v93, não aprendizado persistente. O teste live normalmente aparece como skip na regressão offline; isso é intencional e deve ser relatado separadamente. Próximo gate: evidência live, avaliação de confiabilidade/limites, revisão humana, aprendizagem supervisionada somente de resultados verificados. Homologação V1 permanece aberta. Sem merge/deploy.


### v97-R2 — Delimitação final do diff do modelo

Log local SHA be55003fcf49022ed7ed3b4a62b20d5fdca00458: qwen2.5:3b@357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b, dois testes determinísticos PASS, oráculo base 1/5, resposta de inferência recebida, rejeição por text_lines (newline-terminated UTF-8), 2 passed/1 failed em 19,38 s, EXIT_CODE 1. O roteador Ollama preserva content sem strip. O log inicial não discrimina ausência de LF de caracteres de controle. Normalização única admitida em exact_proposal: acrescentar um LF se ausente, mantendo todos os outros bytes; validação estrita integral do patch continua obrigatória. Limite de tamanho antes e depois. Digests do texto original e patch normalizado mais final_lf_appended vinculados à proposta e exibidos no painel. Nenhuma extração de Markdown, remoção de controle, ajuste de offsets, alteração semântica ou retry. Oito novos casos Python e um Vitest verificam normalização e rejeições. Live agora usa wrapper observacional do roteador real para registrar tamanho/hash/formato/controle/tempo sem imprimir resposta bruta não validada; prova que hash original corresponde ao patch antes da eventual inclusão do LF. Sem flexibilizar parser de patch ou segurança Guardian. Repetir gate focal, build frontend e teste live com mesmo modelo; regressão integral futura e homologação pendentes. Sem merge/deploy.


### v97-R3 — Compilação determinística de substituições exatas

Experimento qwen3:4b-instruct@0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0 no SHA 7998084a7703b06d217044b7b323ed706a2c9f45: oráculo 2/2, base 1/5, resposta real 296 bytes em 7188,3 ms, sem LF final/CR/fence/controle, começa com diff, hash b746a2e5bf4d57758857f448a337e4afdf56f7d6210eaa8601bf9b94d835904c. Parser rejeitou contexto divergente; 2 passed/1 failed em 12,61 s, EXIT_CODE 1. Sem prova de correção semântica ou criação de candidato. Não inferir motivo específico do contexto incorreto sem texto.

Novo protocolo preferido: JSON estrito edits, até dois arquivos permitidos, um bloco contíguo de linhas antigas/novas por arquivo, old e new completos sem LF terminal. O bloco antigo deve coincidir exatamente uma única vez no snapshot revisado, inclusive indentação. Chaves duplicadas, campos extras, caminhos fora do escopo, ambiguidade, alterações vazias ou inválidas são recusados. NEXUS compila os offsets e um hunk por arquivo, sem executar código ou Git na etapa de proposta, e exige igualdade byte a byte entre resultado esperado e aplicação pelo parser existente. Diferença de formato não significa autorização; validação funcional e confirmação humana permanecem obrigatórias. Diff direto continua suportado com as mesmas restrições R2. Sem retry ou correção automática da intenção. Evidência inclui output_format, digest original, digest do patch e indicador de LF; painel distingue compilação. Live compara hash observado do roteador, exibe somente resposta sintética escapada e limitada a 2048 bytes, nunca em logs de produção. 19 casos Python adicionais (inclui MockTransport estruturado), um Vitest adicional. Repetir gate focal e live qwen3:4b-instruct. Decisão: mudar protocolo e prompt mantendo modelo, fixture, oráculo, permissões e aprovações; não comparar latências como benchmark controlado. Sem merge/deploy.


### v97-R4 — Contrato estruturado nativo do Ollama

Log local SHA 4965f59ba44126a05ce34d8e252d6231e67c985e: 116/116 Python em 10,56 s, 91/91 Vitest em 623 ms, Vite PASS em 1,25 s, oráculo 2/2. Live qwen3:4b-instruct respondeu 105 bytes em 4718,25 ms, JSON com path e old (incluindo LF terminal), mas sem new. Parser rejeitou corretamente; live 2 passed/1 failed em 9,56 s, EXIT_CODE 1. Nenhum candidato materializado.

Novo contrato interno fixo developer-edits-v1: Ollama /api/chat recebe format JSON Schema com edits obrigatório, até dois objetos, path/old/new obrigatórios, campos extras proibidos. Só admite tarefa coding, identidade fixada, uma tentativa, provedor Ollama padrão. Não exposto à API genérica e sem alteração de formato para chat/embedding/outros provedores. Resposta não JSON é rejeitada; parser independente verifica campos, correspondência única exata, escopo, digests e round-trip. Prompt simplificado sem exemplo concorrente. Uma LF terminal em old/new pode ser tratada como delimitador de linha; LF adicional, CR, diferenças de indentação e mudanças vazias permanecem rejeitadas. Resposta original continua vinculada pelo hash. Não preencher new ausente, não corrigir intenção nem aplicar fallback automático. Sete casos adicionais (dois Developer, cinco roteador); testes existentes de MockTransport agora verificam schema e ausência de retry. Gate focal inclui runtime API. Live real com mesmo Qwen3 permanece pendente; schema não garante solução correta. Sem merge/deploy.


## v98 — Aprendizado persistente supervisionado de observações Developer

Base: [v97-R4, 129/129 e primeiro candidato cognitivo real, oráculo 1/5 → 5/5](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7464120753). Novo controlador humano terminal python -m nexus.developer_learning observe SOURCE RECEIPT MODEL DIGEST GOAL --paths PATH [PATH] e summary. Executar somente a partir da instalação/checkout confiável revisado, usuário normal interativo e perfil gerenciado; não exposto por HTTP/IPC/ferramentas do modelo. Reutiliza o pipeline local v97, uma tentativa com identidade fixada, sem fallback, sem alterações de código. Confirmações distintas para inferência e publicação de observação, admissão Developer e learning.write, autorização Guardian específica de digest, lease de publicação e transação SQLite. Observa patch_verified (validade textual/determinística, não correção funcional) e exact_validation_rejected (saída recebida e rejeitada pelo parser). Erros de transporte, admissão, timeout e rejeições anteriores ao parser não contam como desempenho do modelo. Não importar logs históricos como prova nem inventar resultados.

Observação de campos fixos (versão, release SHA, tarefa, identidade/revisão/perfil do modelo, recibo de origem, hashes prompt/resposta e, quando aceito, proposta/patch/formato). Não persiste código, objetivo, texto bruto do modelo ou alegação gerada de aprendizagem. functional_validation=false explícito. Fonte reservada developer-observation:v1:<digest>, UUID5 determinístico, até 1000 evidências distintas; repetir a mesma evidência não conta nova tentativa, não altera revisão e não duplica memória. LearningStore.propose genérico recusa prefixo reservado; LearningStore.review revalida identidade e conteúdo canônico antes de inserir memória, revertendo transação em caso inválido. Usa tabelas existentes, sem migração. Observação entra como experience/pending; review existente do Learning exige aprovação para memória, confiança 0,5 é parâmetro fixo de revisão, não probabilidade de acerto. summary contabiliza evidências distintas por modelo/digest do perfil/release, estados de revisão separados de resultado do parser. Sem ranking automático, alteração de perfis ou uso de observações como autoridade; dados locais não assinados, não defendem contra operador malicioso com mesmo UID e acesso direto ao banco.

Treze casos novos test_developer_learning.py: pendência/persistência/revisão, deduplicação, rejeição de proposta, recusas, revogação stop/resume e disable/enable, falha infraestrutura, adulteração/rollback, origem reservada, permissões e modo privado. Live opt-in NEXUS_TEST_LIVE_COGNITION=1 e NEXUS_TEST_LIVE_LEARNING=1 reutiliza o Qwen3 e a mesma fixture v97, registra observação em banco descartável, confirma ausência de memória antes da revisão, verifica candidato Git/oráculo 5/5, exige nova confirmação humana de revisão e comprova a memória registrada. Marcadores LIVE LEARNING PENDING, LIVE LEARNING REVIEW PASS e LIVE COGNITIVE FIXTURE PASS. A observação persistida continua restrita ao resultado textual, não registra o oráculo como prova geral; validação funcional permanece separada. Nenhuma alteração do banco pessoal no teste. Frontend existente de Learning serve para revisão, sem novo painel de métricas. Persistência de relatórios full-stack v93, aprendizado causal, reaproveitamento automático orientado a tarefas e seleção adaptativa por desempenho ainda pendentes; não confundir com autodesenvolvimento integral. Sem merge/deploy.
