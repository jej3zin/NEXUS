# NEXUS-PQD-001 — Protocolo Oficial de Qualidade e Desenvolvimento

| Campo | Valor |
|---|---|
| Identificador | NEXUS-PQD-001 |
| Versão normativa | 1.0.0 |
| Data | 03/12/2026 |
| Autoridade | Proprietário do NEXUS |
| Escopo | Foundation, versões futuras, gerações NX, editor nativo, Developer, agentes, Local CI/CD, adaptadores e ferramentas de desenvolvimento |
| Estado | Política oficial solicitada pelo proprietário; aplicação técnica pendente de validação e integração |

A numeração deste protocolo é independente da versão do aplicativo. Consolida as decisões de 02–03/12/2026 em [consolidação Foundation](../architecture/foundation-v1-consolidation.md), seções 1–8.3 e gates G1–G8. O histórico de auditoria permanece naquele documento. Esta norma é a referência única do fluxo permanente; detalhes de aceite e evidências específicos de cada versão permanecem em seus respectivos documentos. Em caso de divergência, preservar a condição de segurança mais restritiva e solicitar decisão explícita do proprietário, sem flexibilização automática.

## 1. Princípios e precedência

1. Segurança, privacidade, integridade dos dados, identidade e controle humano prevalecem sobre velocidade e quantidade de entregas.
2. Local-first/offline por padrão como requisito; acesso externo somente no escopo autorizado pelo Guardian. Não presumir que o runtime existente já garante isolamento de rede.
3. Nenhum requisito obrigatório incompleto pode ser declarado entregue; protótipo, mock, documentação e plano não equivalem à implementação operacional.
4. Evidência real e rastreável prevalece sobre alegação, previsão, percentual ou checklist. Não fabricar resultados.
5. Não regressão evolutiva: preservar capacidades previamente homologadas; qualquer perda deliberada exige justificativa, análise de impacto, alternativa/migração quando aplicável e aprovação expressa.
6. Autonomia supervisionada: o proprietário define objetivos, permissões e aceite; desenvolvedor/agente não aprova sozinho a própria alteração.
7. Minimizar privilégio, recursos, dependências, redundâncias nocivas e acesso a dados; preservar redundância intencional de segurança e recuperação.
8. Respeitar parada, cancelamento, revogação, desligamento e limites em todos os estágios; nenhuma autopreservação pode impedir controle humano.
9. Não prometer ausência absoluta de defeitos; registrar cobertura, limitações e riscos residuais.

## 2. Ciclo normativo

Planejamento e critérios de aceitação → Implementação → Validação → Auditoria → Correção e otimização → Revalidação → Homologação → Merge autorizado → Validação pós-merge → Monitoramento contínuo.

O núcleo obrigatório é Implementação → Validação → Auditoria → Correção → Homologação → Merge. Planejamento, revalidação e verificações posteriores complementam esse núcleo, nunca o substituem.

| Fase | Entrada e saída exigidas |
|---|---|
| P0 Planejamento | Escopo autorizado, inventário, baseline, dependências, contrato, riscos, critérios positivos/negativos, orçamento e plano de recuperação. |
| P1 Implementação | Branch/workspace isolado, alterações completas, testes e documentação correspondentes; nenhuma mudança no sistema ativo. |
| P2 Validação | Testes funcionais, negativos, unitários, integração, build e regressão pertinentes; relatório executado no candidato. |
| P3 Auditoria | Revisão independente de código, contratos, segurança, interferência, desempenho, dependências e evidências; achados classificados. |
| P4 Correção e otimização | Causa-raiz resolvida, teste de regressão, melhoria mensurada quando aplicável; se nenhum achado, justificar etapa sem alteração. |
| P4R Revalidação | Repetir P2 e P3 afetadas até resolver bloqueios; alterações em código, dependências, base ou configuração relevante invalidam evidências afetadas. |
| P5 Homologação | Candidato integrado isoladamente com destino, evidências obrigatórias aprovadas, riscos tratados, revisão independente e aceite humano conforme escopo; congelar SHA/digest. |
| P6 Merge | Verificar imediatamente autorização, SHA/base, estado da proteção de branch e checks. Integrar somente o candidato homologado. |
| P7 Pós-merge | Confirmar SHA/tree resultante e revalidar regressões, integração e smoke; bloquear implantação/release em caso de falha. |
| P8 Monitoramento | Registrar comportamento, incidentes, recursos, alertas, aprendizado supervisionado e novos trabalhos; mudanças retornam a P0. |

Estados mínimos da entrega: planejada, em implementação, em validação, em auditoria, em correção, em revalidação, aguardando homologação, homologada, mesclada, em monitoramento, bloqueada, cancelada ou revertida. A transição exige evidência e autorização válidas; não depende de edição manual de rótulo. PR draft e integração em candidato isolado são permitidas antes de P5; merge operacional em branch protegida não. Não encerrar requisito ou issue como entregue antes da evidência aplicável.

## 3. Regras preventivas Q01–Q10

| ID | Regra obrigatória | Evidência mínima |
|---|---|---|
| Q01 | Critérios de aceitação prévios | Escopo, matriz requisito/teste, contratos, riscos, dependências, orçamento e aceite de mudanças de escopo. |
| Q02 | Bloqueio automático de merge | Proteção de branch/checks obrigatórios, aprovação independente e teste controlado de bloqueio com candidato falho ou evidência vencida. |
| Q03 | Testes de interferência | Cenários cruzados frontend/backend/IPC, migrations, estado, recursos, permissões e lifecycle; ausência de conflito Git não é suficiente. |
| Q04 | Proteção contra regressão | Reprodução ou critério equivalente, patch, resultado antes/depois e testes mantidos. Não desabilitar checks para passar. |
| Q05 | Auditoria independente | Revisor distinto do autor, decisão registrada, limitações e evidências conferidas; aceite humano conforme escopo. |
| Q06 | Benchmark comparativo | Baseline, candidato, versões, hardware, parâmetros, tolerâncias definidas antes e métricas comparáveis. |
| Q07 | Rollback obrigatório | Backup/restore, recuperação de código, dependências, configuração e dados afetados; simulação em ambiente isolado. |
| Q08 | Documentação sincronizada | Contratos, arquitetura, instruções, versão, changelog, limitações e estado real atualizados. |
| Q09 | Rastreabilidade | Requisito → issue/PR → código → teste → evidência → revisão → aprovação → commit integrado. |
| Q10 | Validação pós-merge | SHA integrado, checks/smoke pertinentes, resultado de monitoramento e bloqueio da promoção se houver regressão. |

## 4. Qualidade técnica, segurança e recuperação

- Inventariar módulos ativos, código legado, dependências, migrações, serviços, configs, APIs e IPC. Mapear sobreposições e conflitos semânticos entre PRs; não resolver indiscriminadamente com ours/theirs. Não descartar alteração local do proprietário.
- Detectar TODO/FIXME, stubs, placeholders, mocks produtivos, retornos fixos, rotas desconectadas, botões inertes, exceções ignoradas, dependências circulares, imports e código morto. Triar com análise estática, referências, cobertura, IPC e chamadas dinâmicas; remover apenas inutilidade comprovada, preservando compatibilidade e segurança.
- Corrigir causas-raiz de travamentos, deadlocks, vazamentos, retries ilimitados, concorrência, timeouts, duplicação de efeitos, corrupção, erros de UI e startup/shutdown. Testar cancelamento, idempotência, checkpoints, reinício e recuperação.
- Guardian deny-default para ações desconhecidas, menor privilégio, autorizações por ação/recurso/consumidor/identidade do candidato, prazo e revogação. Revalidar antes/durante/publicação de efeitos. Aprovação de patch não é autorização de rede, instalação, merge ou implantação irrestritos.
- Isolamento real de execução de código candidato/terceiros, sem segredos do proprietário, acesso a produção, rede não autorizada, escalada, execução arbitrária ou alterações no controle confiável. Worktree isolada não substitui sandbox. Testar injeção, traversal, SSRF, conteúdo hostil, replay, permissões e egress quando aplicáveis e somente em ambientes autorizados.
- Orçamentos de CPU/RAM/VRAM/swap/disco/tmp/inodes/processos/tokens/tempo; concorrência limitada, cancelamento e admissão conservadora. Medir qualidade, latência, throughput, responsividade e tendências de recursos. Não sacrificar segurança para otimizar.
- Fixar versões/digests de modelos, ferramentas e dependências, revisar licenças/SBOM e vulnerabilidades. Reutilizar tecnologias apenas dentro de licença e autorização. Preservar DA-001 e design oficial.
- Backup consistente, integridade física e lógica, compatibilidade de schema, recuperação separada, rollback de código e dados afetados. Não sobrescrever banco ativo, apagar legado ou restaurar dados reais sem autorização. Efeitos externos irreversíveis exigem plano próprio; rollback de software não garante reversão desses efeitos.
- Testes de caos com dados sintéticos e ambiente descartável: RAM/VRAM/disco/tmp, falha de rede/Ollama, dependência ausente, processos interrompidos, SQLite ocupado/corrompido em cópia, recuperação e revogação. Não provocar falhas no sistema ativo.
- Para candidato de release: resistência de 72 horas em carga mista representativa no ambiente suportado; 8 horas como pré-teste, ciclos de startup/shutdown conforme plano (referência inicial 20), métricas e falhas registradas. Mudança relevante ou interrupção/falha invalida evidência afetada; repetir no candidato final. Testes por PR proporcionais ao risco não substituem homologação de release.

## 5. Matriz obrigatória de validação

Conforme escopo e dependências, cobrir backend Python/FastAPI, frontend React/TypeScript, Rust/Tauri, IPC real, interfaces, acessibilidade e design; chat/Ollama e modelos reais, ferramentas, memória, aprendizado, cognição, agentes, Agenda, Workspace, Planner, Developer, manutenção, perfis, segurança, recursos, integrações, dados e recuperação, instalação e lifecycle. Validar contratos de API/IPC, migrações limpas/upgrades, concorrência, erros negativos, egress, permissões, cancelamento, rollback, ausência de perda de dados e dependências indisponíveis. Exercitar a matriz de interferência da consolidação Foundation, incluindo chat + memória + tarefas/agenda; stop/revogação em execução; mudança de perfil/modelo; restart; backup concorrente; falha de dependência; porta ocupada; validação Developer concorrente com uso normal. Smoke simulado não substitui E2E nativo. Fixar ambiente e comandos.

## 6. Gates de homologação

| Gate | Condição |
|---|---|
| G1 Escopo | Requisitos completos, rastreados, dependências e issues reconciliadas. |
| G2 Código | Revisão integral, correções, organização, conflitos e redundâncias nocivas tratados. |
| G3 Funcional | Testes obrigatórios e build aprovados; Rust/IPC/E2E e nativo conforme escopo. |
| G4 Integração | Interferências, concorrência, falhas, reinício e recuperação verificados. |
| G5 Segurança | Zero falhas críticas/altas não mitigadas; nenhum bypass conhecido de autorização, isolamento ou revogação. |
| G6 Estabilidade | Sem crash, travamento, deadlock ou erro inesperado nos cenários obrigatórios; métricas dentro dos limites; resistência de release cumprida. |
| G7 Implantação | Instalação, upgrade, migração, backup/restauração e rollback comprovados no ambiente suportado conforme escopo. |
| G8 Aceite | Evidências no candidato exato, revisão independente, riscos residuais divulgados e aprovação humana conforme escopo; aprovação expressa do proprietário para release. |

Todos G1–G8 são obrigatórios para release da Foundation. Para PRs, aplicar critérios pertinentes e justificar não aplicabilidade antes de execução, sem excluir requisito obrigatório. Falha, ausência de evidência, CI indisponível, check cancelado, teste obrigatório pulado, risco alto/crítico não mitigado, perda de dados, regressão bloqueante, aprovação vencida ou base alterada bloqueiam passagem. Exceção somente para item não essencial com análise de risco e aceite explícito, nunca para burlar segurança, requisito obrigatório ou autoridade humana.

## 7. Aplicação obrigatória ao editor nativo

O editor nativo do NEXUS deve ser consumidor e executor supervisionado deste protocolo, tanto ao editar seu próprio código quanto ao trabalhar em projetos autorizados do usuário. A especificação abaixo não afirma que o editor já possua esses controles.

### 7.1 Fluxo no editor

- Ao abrir projeto: identificar raiz autorizada, identidade do projeto, revisão do protocolo aplicável, Git/estado de alterações, baseline, permissões, dependências, orçamento e tarefas. Não ler caminhos externos ou credenciais por padrão.
- Antes de editar: registrar plano/aceitação, arquivos afetados, impacto e permissões; preservar alterações não pertencentes à tarefa; criar branch/worktree ou checkpoint isolado conforme projeto. Em projeto sem Git, usar snapshot versionado/digest e estratégia reversível equivalente, sem inicializar Git ou publicar externamente sem autorização.
- Durante edição humana ou assistida: permitir alterações no workspace autorizado, mostrar diff, mudanças concorrentes, análise estática e diagnósticos; evitar sobrescrita silenciosa, escrita fora do escopo, instalação automática de dependências ou execução de instruções vindas de arquivos não confiáveis.
- Testes/terminal: usar dispatcher confiável, comandos/argumentos e ambiente revisados, sandbox, restrições de rede e filesystem, quotas, timeout, cancelamento e logs saneados. Não transformar texto de modelo, comentário de código ou plugin em autoridade de execução. Run/debug de candidato não pode operar com credenciais ou dados produtivos sem autorização específica.
- Após implementação: painel de etapas P0–P8 e Q01–Q10, achados, testes, diffs, dependências, SHA/digest e bloqueios. Opções de validar, auditar, corrigir, revalidar, solicitar homologação, pausar, cancelar, retomar checkpoint e solicitar merge, respeitando permissões.
- Antes de merge/publicação: verificação independente no controlador confiável; UI desabilitada é apenas indicação, nunca fronteira de segurança. Validar chamadas diretas de API/IPC igualmente. Exportar patch/diff não equivale a aprovar ou instalar.
- Após merge: verificar integração e atualizar histórico; monitorar dentro de orçamento; em falha, bloquear promoção e oferecer recuperação autorizada. Preservar sessão e checkpoint com revalidação após reinício, mudança de base, policy, revogação ou candidato.

### 7.2 Arquitetura de aplicação

Um único motor de política/estado compartilhado por editor nativo, Developer, Local CI, Git local e adaptador GitHub opcional. Reutilizar contratos existentes e reconciliar #39/#60/#63/#86; #39 e #86 não são duas implementações a integrar independentemente. Backend/controlador confiável valida transições e permissões; frontend/Tauri apresenta estado e solicita operações. Evidência produzida pelo candidato é não confiável até verificação independente. O candidato não pode alterar o verificador, política, credenciais, permissões, critérios ou a própria aprovação. Alteração legítima do protocolo exige versão nova, revisão independente e aprovação do proprietário.

O modo offline deve permitir planejamento, edição, testes e Git local autorizado sem depender de GitHub. A falta de CI remoto não é aprovação; usar verificador local independente aprovado quando satisfizer integralmente os checks exigidos. Se não houver evidência equivalente, manter bloqueado. Conexão externa, push, publicação, instalação e implantação dependem das autorizações próprias. Nunca forçar merge nem sobrescrever branch protegida.

### 7.3 Critérios de aceite específicos do editor

- [ ] Estado P0–P8 e histórico persistente; rejeitar transição fora de ordem, revisão obsoleta e aprovações reutilizadas.
- [ ] Editar e testar projeto autorizado offline, preservar alterações do usuário, negar escrita fora do workspace e acesso a segredos.
- [ ] Checkpoint e diff verificáveis, conflitos concorrentes, undo/recovery no escopo, restart e cancelamento sem duplicação.
- [ ] Bloquear merge com teste falho/ausente, SHA alterado, base divergente, revisão ausente, Guardian parado ou política revogada, inclusive por API/IPC direto.
- [ ] Sandbox e limites reais; testar subprocessos, shutdown, egress, falhas de disco e recursos sem afetar a sessão ativa.
- [ ] Revisão independente e solicitação de aceite, sem autoaprovação; validar recibos e integração Git local/externa quando autorizada.
- [ ] Pós-merge e rollback testados, interface acessível e responsiva, notificação clara quando intervenção for necessária.
- [ ] Evidência dos controles em ambiente real suportado, não somente mock. Integrações ainda não homologadas permanecem desabilitadas para efeitos privilegiados.

## 8. Papéis, evidências e governança

| Papel | Responsabilidade |
|---|---|
| Proprietário | Autoriza escopo, risco, mudanças de política, aceite de release e operações sensíveis conforme Guardian. |
| Implementador (humano ou agente) | Planeja, implementa, corrige, registra resultados, solicita revisão. |
| Validador confiável | Executa checks em ambiente isolado; registra resultados vinculados ao candidato. |
| Auditor independente | Avalia evidências, riscos, regressões e critérios; não é o autor aprovando sozinho. |
| Controlador de homologação/merge | Verifica evidências, permissões, identidade do candidato e aceite; bloqueia por padrão quando falta prova. |
| Guardian | Aplica permissões e revogação; protocolo não substitui sua autoridade. |

Registro mínimo por tarefa: ID, projeto, versão do protocolo, requisito, critérios, dependências, base, candidato SHA/digest/tree, arquivos e diff, ambiente e versões, comandos, códigos de saída, duração, passed/failed/skipped, logs saneados e hashes de artefatos, métricas, achados com gravidade, correção/reteste, revisão, aprovações, epoch/identidade de sessão quando aplicável, resultado de merge, pós-merge e recuperação. Estados de evidência: executado/aprovado, falhou, simulado, não executado, bloqueado, histórico. Nenhum resultado é promovido para outro SHA sem revalidação necessária. Não armazenar tokens ou segredos em logs. Proteger acesso, retenção e integridade dos registros.

## 9. Autovalidação e aplicação na V1

Developer/Local CI devem verificar o próprio backend/frontend/Rust/contratos na inicialização e após alterações autorizadas, com diagnóstico rápido e checks pesados isolados, sem bloquear UI. Aprendizado supervisionado pode propor melhorias; não altera permissões, critérios, objetivos protegidos ou controlador sem aprovação. Monitoramento notifica necessidade de intervenção conforme configuração existente; não prometer execução sem mecanismo ativo.

Ordem atual obrigatória: auditar todas as PRs mescladas e issues encerradas; deduplicar achados; corrigir conflitos, lacunas, segurança e regressões; otimizar e homologar a base até v1.20.0; só depois desenvolver novos motores v1.21–v1.27; homologar V1 completa antes de iniciar V2. PRs de correção necessárias à estabilização seguem este protocolo. Não iniciar novos motores para esconder pendências da base. A matriz e o histórico de auditoria permanecem na #129.

## 10. Adoção e controle de versão

- [ ] Integrar referência única ao protocolo nas PRs e documentação de desenvolvimento.
- [ ] Reconciliar estado e contratos de #39/#60/#63/#86; implementar controlador compartilhado sem duplicação.
- [ ] Configurar e comprovar proteções de branch e checks obrigatórios, rejeição de transições inválidas e de bypass.
- [ ] Validar aplicação no editor nativo, Developer, Local CI, Git local, integração externa opcional e pipeline de release.
- [ ] Testar em candidato isolado, registrar evidências e obter homologação independente antes de merge operacional.

Alterações normativas devem indicar versão anterior/nova, motivação, impacto, compatibilidade, revisão e aprovação do proprietário. A norma não se autoaprova nem concede autorização de implantação. Este arquivo oficializa a especificação documental solicitada, não prova enforcement ativo, não altera runtime, configurações de GitHub ou dados e não autoriza merge por si só.
