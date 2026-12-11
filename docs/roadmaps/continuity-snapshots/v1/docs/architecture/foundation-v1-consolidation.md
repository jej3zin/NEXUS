# NEXUS Foundation v1.x — Consolidação, auditoria integral e gate de estabilidade

**Decisão do proprietário:** 02/12/2026 — antes de avançar para a 2.0.0, consolidar toda a série v1.XX.0, revisar e corrigir código, eliminar conflitos e redundâncias, validar interferências entre implementações e comprovar funcionamento integrado do backend e frontend.
**Estado:** especificação de aceite e trabalho obrigatório; nenhuma auditoria de runtime ou correção é declarada concluída por este documento.
**Escopo:** todo o Foundation ativo, não somente arquivos alterados recentemente. Sem novas funcionalidades da 2.0.0, 3.0.0 ou 4.0.0 nesta etapa.

## 1. Regra de consolidação

O fechamento de PRs e issues isoladas não comprova estabilidade do produto. A série v1.x só pode ser considerada consolidada quando a revisão integrada, correções e validações desta especificação passarem no mesmo candidato imutável, com evidências rastreáveis. Este é um gate de entrada obrigatório para a implementação 2.0.0 (#126), e por consequência para #127 e #128. Não criar release nem avançar de geração NX automaticamente.

Tratar a PR #71 (transição e retirada do legado) como dependência, não substituto desta auditoria global. Reconciliar PRs e issues da série atual, inclusive #33–40, #60, #63, #64, #71, #74–75, #83, #86–87, #103, #105–113 e #116–124 conforme estado e escopo reais no momento do inventário. A lista é indicativa, não declaração de que todas estão abertas ou completas. Os planos de versões futuras são excluídos do backlog de implementação v1.x.

## 2. Procedimento obrigatório

### A. Inventário e integração incremental

- [ ] Identificar HEAD de master, branches, PRs, issues, versões, contratos, serviços, módulos, migrations, configurações e dependências ativas; congelar baseline e definir ambiente de validação.
- [ ] Construir matriz de rastreabilidade requisito → código → testes → dependências → evidência → estado. Distinguir entregue, parcial, planejado, obsoleto, bloqueado e não verificado. Nenhum fechamento sem evidência ou justificativa explícita de substituição/descopo aprovada.
- [ ] Montar grafo de dependências e sobreposições entre PRs, incluindo alterações nos mesmos arquivos, APIs, schemas, CSS, IPC, estado e workflows. Resolver conflitos sem descartar silenciosamente implementação válida. Não usar resolução global ours/theirs.
- [ ] Integrar em lotes pequenos por dependência, em branches/worktrees isoladas; comparar diffs semânticos, rodar testes antes e depois de cada lote e registrar SHA. Não sobrescrever alterações locais do proprietário.
- [ ] Verificar interferência mesmo quando Git não acusa conflito: contratos incompatíveis, mudanças de comportamento, migrations concorrentes, recursos partilhados, inicialização, eventos, permissões, estado e dependências.
- [ ] Revisar todos os módulos ativos e caminhos de integração, não apenas PRs abertas. Revisar reaproveitamento e remoção do legado conforme #54/#71, com inventário, backup e aceite específico; não remover dados/código legado indiscriminadamente.
- [ ] Congelar candidato final sem novas funcionalidades. Qualquer correção após congelamento invalida os resultados afetados e exige reexecução dos gates obrigatórios no SHA novo.

### B. Code review, correções e organização

- [ ] Revisão de Python, Rust, TypeScript/React, shell, SQL, configurações, dependências e workflows de build/release.
- [ ] Identificar código duplicado, funções/módulos redundantes, implementações concorrentes, wrappers desnecessários, APIs duplicadas, imports mortos, arquivos órfãos, flags sem uso, ciclos de dependências, dead code, configurações contraditórias e documentação desatualizada.
- [ ] Consolidar apenas equivalências comprovadas, preservando comportamento, compatibilidade, testes, identidade DA-001 e autorização. Redundância intencional para segurança, recuperação ou isolamento não deve ser removida.
- [ ] Analisar erros ignorados, exceções genéricas, retries ilimitados, loops, race conditions, deadlocks, vazamentos de recursos, filas sem limites, falhas de cancelamento, bloqueio de UI, chamadas síncronas custosas, estados inconsistentes, falhas de inicialização e encerramento.
- [ ] Corrigir causas-raiz; para cada defeito, registrar reprodução, gravidade, impacto, patch, teste de regressão, SHA e revalidação. Proibido esconder erro desabilitando teste, Guardian, timeout, checagem de integridade ou log essencial.
- [ ] Verificar padrões de estilo, tipagem, build, análise estática, vulnerabilidades e dependências fixadas; adotar ferramentas de lint/segurança compatíveis com a stack mediante revisão. Eliminar warnings relevantes ou documentar explicitamente os não bloqueantes.

## 3. Matriz obrigatória de validação integrada

| Área | Validações mínimas |
|---|---|
| Backend FastAPI/Python | Todos os testes, rotas e schemas OpenAPI, validação de entrada/saída, autenticação, erros previsíveis, timeout, concorrência, idempotência, cancelamento, jobs e recuperação após restart |
| Frontend React/TypeScript | Testes, typecheck/build, navegação de todas as telas, estados loading/empty/error/success, acessibilidade, console sem erros inesperados, controles reais, responsividade, preferências e DA-001 |
| Rust/Tauri e IPC | Testes Rust completos pertinentes, contratos de comandos/eventos, streaming, revogação, abertura/fechamento, janela, tray, permissões e pacote nativo |
| Backend ↔ frontend | E2E contra API e IPC reais, não apenas mocks: ações visíveis geram estado persistente correto, erros propagados, atualizações concorrentes, cancelamento, reconexão, respostas atrasadas, schema e versões |
| Chat, modelos e ferramentas | Ollama real e modelos instalados, streaming, histórico, roteamento/identidade, planejamento, confirmação, execução permitida/negada, modelo ausente, timeout, falha e cancelamento |
| Memória e cognição | CRUD, persistência, embeddings, revisão, proveniência, busca, grafo, exclusão, consentimento, aprendizado e metacognição; isolamento de contextos e ausência de índices obsoletos |
| Agentes, agenda e projetos | Ativar/desativar, dependências, checkpoints, retomada, tarefas simultâneas, lembretes, timeline de sete dias, estado após reinício, deduplicação e limites globais |
| Developer e autodesenvolvimento | Workspace isolado, Git, autovalidação frontend/backend no startup, permissões, testes do candidato, notificação, revisão, revogação, atualização e rollback sem afetar o sistema ativo |
| Recursos e integrações | Orçamento CPU/RAM/VRAM/disco/tokens, Ollama indisponível, plugins/adaptadores autorizados e isolados, recursos esgotados, execução distribuída somente no escopo comprovado |
| Identidade e UX | Espectro/cores/animações, Ana/Arthur conforme implementado, ícones desktop/tray, anexos, voz/visão conforme suporte real, status consistentes, temas, configurações persistentes |
| Dados e recuperação | SQLite migrations limpas e upgrades de cada schema suportado, constraints, transações, backup, restore, corrupção simulada em cópias, rollback, preservação de dados e separação do legado |
| Instalação e lifecycle | Instalação limpa, atualização, autostart systemd, launcher, frontend/backend iniciando e encerrando juntos, portas ocupadas, processo externo preservado, crash/restart, desinstalação sem apagar dados indevidamente |

Cada requisito aprovado da série v1.x deve ter fluxo de teste ou critério explícito equivalente; recursos indisponíveis, simulados ou não entregues não podem ser reportados como funcionais. Testes de interface simulados são complementares, nunca substitutos de E2E nativo. Validar também caminhos negativos e erros esperados tratados corretamente.

## 4. Testes de interferência entre implementações

Obrigatório exercitar combinações de funcionalidades, além dos testes individuais:

- [ ] Chat/streaming simultâneo com embeddings, agenda e tarefas em execução: UI responsiva, orçamentos compartilhados respeitados, nenhuma perda de mensagens.
- [ ] Trocar modelo, desativar agente, revogar permissão ou acionar Guardian durante operação: cancelamento correto, bloqueio de novas ações e nenhuma reativação indevida.
- [ ] Atualizar preferências, avatar e design durante chat ou tarefas: nenhuma perda de estado nem alteração de permissões.
- [ ] Reiniciar backend/desktop durante tarefas, embeddings, migração de teste ou atualização: recuperação consistente, sem execução duplicada ou processo órfão.
- [ ] Developer/autovalidação concorrente com uso normal: caches e worktrees separados, limites de CPU/RAM/disco, sem modificar código ativo ou bloquear interface.
- [ ] Alterar ou excluir memória durante indexação e busca: resultados atualizados, sem vazamento ou referência inválida.
- [ ] Backup/restauração e transações concorrentes: consistência, integridade, permissões preservadas e controle de operações incompatíveis.
- [ ] Desconectar Ollama, rede, dispositivo autorizado ou plugin durante tarefa: erros claros, fallback permitido, sem retry infinito nem acesso externo automático.
- [ ] Disputas de porta, startup simultâneo, falha de processo, encerramento por sinal e nova abertura: nenhum serviço alheio encerrado, nenhuma janela preta persistente ou sessão travada.
- [ ] Validar scheduler, notificações, timeline, atualização e Guardian juntos; estados e evidências coerentes e sem duplicação de eventos.

Adicionar cenários derivados da matriz real de dependências e defeitos encontrados. Testar operações simultâneas em ordem variada e repetir para detectar intermitência. Não usar banco de produção nem segredos reais em testes destrutivos.

## 5. Segurança, estabilidade e desempenho

- [ ] Auditoria de Guardian, menor privilégio, autorização e revogação em cada efeito sensível; API loopback, IPC autenticado, isolamento de plugins, sandbox real, controles de rede, validação de uploads/paths e proteção de segredos.
- [ ] Testes negativos de injeção, conteúdo não confiável, traversal, SSRF, escalada, replay quando aplicável, corrupção, falhas de dependência e bypass; somente recursos próprios/autorizados. Revisar SBOM/licenças e vulnerabilidades.
- [ ] Verificar funcionamento offline e ausência de egress não autorizado em ensaios monitorados; desligamento e cancelamento obedecidos, sem persistência oculta.
- [ ] Medir baseline e candidato no hardware Linux alvo: startup, responsividade, latência de API/chat, tokens/s, CPU, RAM/VRAM, swap, disco, tmp, processos e descritores. Definir limites e tolerâncias previamente conforme capacidade real.
- [ ] Executar teste prolongado de uso misto (proposta inicial: 8 horas, ajustável por evidência e aprovação) e repetição de ciclos de startup/shutdown (proposta inicial: 20 ciclos), incluindo carga normal, concorrência e pressão de recursos. Registrar duração, carga, falhas, picos, tendência de memória e recuperação.
- [ ] Investigar travamentos, deadlocks, crash, congelamento da interface, vazamentos, crescimento de filas, disco/tmp cheio, swap excessivo e erros intermitentes. Nenhum travamento ou erro inesperado reproduzível nos cenários obrigatórios pode permanecer aberto.
- [ ] Não prometer ausência absoluta de defeitos: atestar cobertura e resultados observados, riscos residuais e limites. Falha não reproduzida continua investigação ou exceção explícita; nunca marcar como resolvida sem evidência.

## 6. Execução e evidências

O script atual `scripts/validate-foundation.sh` cobre pytest, testes/build web e, com `--native`, testes de streaming Rust e smoke Tauri. Ele declara que Ollama real e medições no hardware alvo não são cobertos. Portanto é ponto de partida, não gate suficiente por si só.

```bash
# Em checkout isolado do candidato final, não no ambiente ativo:
git status --short
git rev-parse HEAD
bash scripts/validate-foundation.sh --native
```

Complementar com suite Rust pertinente completa, E2E nativo ampliado, testes de contratos e integração, execução real de Ollama, lifecycle systemd/launcher/tray, migração, segurança, carga e recuperação. Fixar versões de dependências e ferramentas; evitar resolução silenciosa de dependências em build de release. Registrar ambiente gráfico Wayland/X11 conforme suporte declarado, requisitos WebKitGTK, driver Intel/GPU, memória, disco/tmp, versão/digest de modelos. Verificar recursos antes de executar testes pesados; não limpar arquivos do proprietário ou matar processos alheios.

Cada execução gera relatório versionado:
- SHA, tag/candidato, estado do checkout, data, versões, ambiente e modelos/digests.
- comando, código de saída, duração, contagem de passed/failed/skipped e logs saneados; artefatos e hashes.
- matriz de cenários, resultados observados, screenshots/logs quando úteis, métricas, regressões, defeitos e links de patches.
- distinção entre **executado e aprovado**, **falhou**, **simulado**, **não executado**, **bloqueado**; não herdar resultado de outro SHA.
- responsável pela verificação, limitações, riscos residuais e aprovação final.

Atualizar o Painel de Desenvolvimento e Validação existente com evidências e bloqueios; manter notificações somente para necessidade de intervenção do proprietário. Autonomia delegada para revisão, correções e testes isolados; solicitar intervenção apenas quando acesso/hardware local, aprovação de risco, dados reais ou decisão de escopo forem indispensáveis.

## 7. Gate de release v1.x

| Gate | Condição obrigatória |
|---|---|
| G1 — escopo | Inventário completo da série v1.x; PRs/issues reconciliadas com rastreabilidade e nenhuma entrega obrigatória incompleta |
| G2 — código | Revisão integral concluída, conflitos resolvidos, redundâncias nocivas tratadas, compatibilidade e organização verificadas |
| G3 — funcional | Todos os testes obrigatórios backend/frontend/Rust/IPC/E2E e smoke nativo aprovados no candidato final |
| G4 — integração | Cenários cruzados, concorrência, falhas, reinício, lifecycle e recuperação aprovados; nenhuma interferência funcional conhecida sem correção |
| G5 — segurança | Zero vulnerabilidades críticas/altas não mitigadas; nenhum bypass conhecido de autorização, isolamento ou revogação |
| G6 — estabilidade | Nenhum crash/travamento/deadlock ou erro inesperado nos cenários obrigatórios; carga prolongada e métricas dentro dos limites aprovados |
| G7 — implantação | Instalação limpa, upgrade, rollback e restauração validados no Linux alvo, incluindo dados e serviços |
| G8 — aceite | Evidências completas no mesmo SHA, revisão independente, limitações divulgadas e aprovação expressa do proprietário |

Todos os testes obrigatórios devem ser executados e aprovados; skip, indisponibilidade de CI ou ausência de hardware não equivalem a aprovação. Se a validação depender do computador do proprietário, registrar bloqueio e fornecer comando exato e critério para retorno. Defeitos críticos, altos, regressões funcionais, perda de dados, interferência, falhas de startup/shutdown ou testes obrigatórios pendentes impedem release. Exceções somente para itens não essenciais, documentadas, com risco e aceite explícito; nunca para contornar gates de segurança ou funcionalidades obrigatórias.

**Sequência:** inventário → integração incremental → code review → correção → testes unitários → testes cruzados/E2E → auditoria de segurança e desempenho → teste prolongado → candidato final → revisão e aceite. Repetir até satisfazer todos os gates. Somente então registrar a versão v1.x consolidada e liberar o P0 da 2.0.0 conforme #126.

Este documento não autoriza merge, lançamento, alteração de permissões, desativação de segurança ou exclusão de dados/legado. É um compromisso verificável de qualidade e estabilidade, não garantia de software sem bugs.

**Diretriz final:** não avançar por quantidade de PRs fechadas. Avançar somente quando o Foundation integrado demonstrar funcionamento estável, seguro, recuperável e consistente no ambiente suportado.


## 8. Política permanente de qualidade — aprovada em 02/12/2026

**Referência normativa permanente:** [NEXUS-PQD-001 v1.0.0](../governance/NEXUS-PQD-001.md). Protocolo oficial unificado solicitado em 03/12/2026, aplicável também ao editor nativo e ao Developer. As seções seguintes preservam decisões e histórico; os critérios específicos de release e a matriz de validação continuam obrigatórios. A documentação não comprova aplicação técnica.

Aplicável à consolidação v1.x e a todas as versões futuras, incluindo correções e evolução NX. Aprovação do plano não significa execução, homologação ou autorização automática de merge/release.

- [ ] **Rastreabilidade completa:** inventariar requisitos de PRs merged e issues fechadas, inclusive pendências históricas; vincular cada requisito a arquivo/símbolo, API/IPC, interface (quando aplicável), teste positivo/negativo, evidência no SHA final, estado e responsável. Reavaliar critérios obsoletos somente com justificativa e aceite; não reabrir automaticamente itens já comprovados.
- [ ] **Detector de incompletude:** analisar TODO/FIXME, stubs, placeholders, mocks em caminhos produtivos, retornos constantes, exceções não implementadas, botões inertes, rotas e IPC desconectados. Triar manualmente achados para separar testes, fallback legítimo e código incompleto. Nenhum requisito obrigatório pode depender de simulação apresentada como real.
- [ ] **Testes de caos:** em ambiente isolado com dados sintéticos, injetar pressão de RAM/VRAM, disco/tmp cheio, indisponibilidade do Ollama, falhas de rede, encerramentos abruptos, SQLite ocupado e corrupção em cópias. Verificar limites, erros claros, recuperação, integridade, revogação e ausência de efeitos duplicados ou egress não autorizado. Nunca provocar falhas no ambiente ativo do proprietário.
- [ ] **Resistência baseada em risco e autodiagnóstico contínuo:** aceitar o ensaio de 8h no SHA 23e98e32ea8da2783866b3449658d6f646f05854 como evidência delimitada (349 rodadas, 28814,557s, 1047/1047 benchmark; [registro](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7430961760)). Adiar o ensaio dedicado de 72h; manter `--soak-72h` disponível e exigi-lo quando análise de risco fundamentada e aceite do proprietário o indicarem para homologação. Definir antes do ensaio final carga representativa, duração, limites e tolerâncias comparativas; repetir evidências afetadas por mudanças operacionais. Nenhum gate é dispensado. Interrupções não planejadas invalidam o ensaio contínuo correspondente; falta de recursos bloqueia checks exigidos. Não enfraquecer limites. Integrar diagnóstico permanente supervisionado conforme seção Autodiagnóstico contínuo.
- [ ] **Código morto e dependências:** combinar análise estática, referências, cobertura e revisão de chamadas dinâmicas/IPC; remover somente inutilidade comprovada e testar regressões, preservando redundância de segurança, recuperação e compatibilidade.
- [ ] **Benchmark comparativo:** congelar baseline, cargas, ambiente, versões/digests de modelos e tolerâncias antes de medir. Comparar qualidade funcional, latência, throughput, CPU/RAM/VRAM, disco e startup; bloquear regressões acima de limites aprovados, sem sacrificar segurança. Registrar variabilidade e limitações; não fabricar métricas.
- [ ] **Proteção de regressão:** checks obrigatórios no SHA candidato, contratos API/IPC, testes cruzados e E2E conforme risco e escopo. Não aceitar checks ausentes, falhos, cancelados ou ignorados como sucesso. Corrigir testes instáveis pela causa-raiz. Verificar configuração efetiva da proteção de branch; se indisponível, registrar bloqueio para adoção do gate automático.
- [ ] **Privacidade verificável:** monitorar egress em testes offline/online autorizados, incluindo adaptadores, telemetria, plugins e subprocessos; verificar escopo, consentimento, revogação, destinos e saneamento de logs. Sem tráfego externo não autorizado nos cenários avaliados; não alegar garantia absoluta.
- [ ] **Autovalidação permanente:** integrar o agente Developer (#39/#60/#86) e Local CI (#63) à validação versionada do backend, frontend, Rust e contratos no startup e após alterações autorizadas. Startup rápido com diagnóstico limitado e checks pesados isolados, assíncronos no próprio NEXUS, com orçamento, cancelamento, notificação, prevenção de duplicidade e sem bloquear a interface. O agente não aprova seus próprios patches, não altera gates/Guardian, não implanta automaticamente sem autorização exigida.
- [ ] **Certificação por versão:** publicar relatório de evidências de G1–G8 com SHA, cobertura por requisito, métricas comparativas, testes de resistência/caos, defeitos e riscos residuais, revisão independente e aceite. Zero falhas críticas conhecidas; falhas altas não mitigadas e regressões bloqueantes também impedem homologação. Não prometer ausência absoluta de bugs.

### 8.1 Ciclo obrigatório — regra de seis etapas — 03/12/2026

**Decisão do proprietário:** Implementação → Validação → Auditoria → Correção → Homologação → Merge. Esta ordem é obrigatória para alterações operacionais da Foundation, correções da V1, versões futuras e evolução NX. Substitui qualquer interpretação anterior que permita integrar código incompleto em master antes da homologação.

| Etapa | Critério de passagem |
|---|---|
| 1. Implementação | Escopo aprovado integralmente entregue em branch/worktree isolada; código, contratos, documentação e testes correspondentes. |
| 2. Validação | Executar testes positivos, negativos, integração, regressão e build pertinentes no candidato; registrar comando, ambiente, SHA e resultado real. |
| 3. Auditoria | Revisão independente do código, segurança, desempenho, dependências, concorrência, conflitos, redundâncias, perda de dados e interferência entre motores. |
| 4. Correção | Resolver causas-raiz, otimizar com evidência, adicionar regressões e retornar à validação e auditoria até resolver bloqueios. Se não houver achados, registrar a etapa como sem correções necessárias, com justificativa. |
| 5. Homologação | Candidato integrado isoladamente com a base de destino, requisitos comprovados, checks pertinentes aprovados, ausência de falhas bloqueantes, revisão independente e aceite humano conforme escopo. Para release, todos os gates G1–G8 e resistência definida por risco e aceite do proprietário; 72h quando tecnicamente justificadas. |
| 6. Merge | Somente o candidato homologado e autorizado pode entrar na branch principal/protegida. Conferir SHA, base e checks imediatamente antes, sem contornar proteção. Confirmar o resultado integrado e revalidar alterações relevantes antes de implantação/release. |

**Regras de bloqueio:** nenhuma etapa pode ser pulada; PR draft e integração em branch candidata isolada são permitidas antes da homologação, mas não merge operacional em master. Mudança no código, dependências ou base após o aceite invalida as evidências afetadas e exige revalidação e nova aprovação do candidato resultante. Falha, teste obrigatório não executado, skip não justificado, revisão ausente, CI indisponível ou risco crítico/alto não mitigado bloqueiam a passagem. Não aprovar os próprios patches nem desabilitar Guardian, testes ou gates para prosseguir. Relatos de execução devem corresponder a evidências efetivamente obtidas; distinguir inspeção estática, simulação, teste real e resultados históricos. Nunca usar contagem de PRs merged como prova de completude.

**Aplicação imediata à V1:** primeiro auditar e corrigir as entregas já mescladas, incluindo PRs complementares e issues encerradas; concluir a validação e homologação da base até v1.20.0 antes de desenvolver os novos motores v1.21.0–v1.27.0. PRs abertas de correção necessárias à estabilização seguem as seis etapas. Depois, desenvolver e homologar os motores restantes antes de consolidar definitivamente a V1 e liberar a V2. Documentação do processo pode ser revisada separadamente, sem declarar homologação de runtime.

**Enforcement:** manter a regra como política obrigatória e implementar/verificar proteção de branch, checks vinculados ao SHA, revisão independente e bloqueio efetivo de merge em trabalho separado de configuração/CI. Até essa comprovação, não alegar que GitHub já bloqueia tecnicamente merges. Esta regra não autoriza merge ou implantação por si só.

### 8.2 Evidência inicial da auditoria pós-merge (02/12/2026)

Snapshot master [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be): consulta retornou 56 PRs merged, 3 issues fechadas (#42, #44, #46) e 41 issues abertas. Os workflows [Foundation](https://github.com/jej3zin/NEXUS/actions/runs/46900963071) e [Validation](https://github.com/jej3zin/NEXUS/actions/runs/46900963267) apresentaram quatro jobs com falha; tentativa de leitura de log retornou 404 BlobNotFound. Não atribuir causa sem evidência. A auditoria inicial leu metadados e arquivos selecionados, não executou a suíte completa. Reconciliar contagens e estados no início de cada rodada.

Prioridades iniciais: recuperar diagnóstico de CI; verificar lacunas das versões #13–26 e #32 contra implementações posteriores (especialmente #57/#64, #39/#86, #60, #63); conferir memória, previsão, multimodalidade e computação distribuída no escopo aprovado; resolver sincronização de versões dos manifests; confirmar importação operacional do vault #104 e critérios das issues fechadas. Preservar correções já comprovadas e dependências #71/#83/#118. Nenhuma prioridade inicial é declaração de defeito definitivo sem verificação no código atual.

**Status:** exigências aprovadas pelo proprietário e registradas; todos os itens de implementação e testes permanecem pendentes até evidência. Esta especificação não executa nem habilita os mecanismos descritos.

### 8.3 Regras preventivas e não regressão evolutiva — 03/12/2026

**Decisão aprovada pelo proprietário:** incorporar as dez regras preventivas abaixo ao ciclo obrigatório da seção 8.1. Aplicação a correções, novas funcionalidades, integrações, autodesenvolvimento, versões futuras e gerações NX. Complementam, sem duplicar ou enfraquecer, a política da seção 8 e os gates G1–G8.

| Regra | Exigência verificável |
|---|---|
| Q01 — Critérios de aceitação prévios | Antes de implementar, definir escopo, requisitos funcionais e não funcionais, dependências, contratos, riscos, cenários positivos/negativos, limites de recursos e evidências necessárias para declarar conclusão. Mudança de escopo exige registro e aceite. |
| Q02 — Bloqueio automático de merge | Proteger a branch principal com checks obrigatórios vinculados ao candidato integrado, revisão independente e autorização aplicável. Falha, indisponibilidade ou evidência vencida bloqueia merge. Não contornar controles por alteração de configuração ou privilégios. Verificar a proteção efetiva mediante teste controlado. |
| Q03 — Testes de interferência | Executar cenários cruzados com módulos afetados, backend, frontend, IPC, schema, permissões, recursos, lifecycle e dados compartilhados. Não aceitar ausência de conflito Git como prova de compatibilidade funcional. |
| Q04 — Proteção contra regressão | Para cada defeito corrigido, manter teste reproduzível ou critério equivalente justificado, com evidências antes/depois. Reexecutar a suíte pertinente no candidato; não remover ou enfraquecer testes para obter aprovação. |
| Q05 — Auditoria independente | Desenvolvedor ou agente não aprova sozinho o próprio código. Revisão independente verifica escopo, qualidade, segurança, limitações e evidências; homologação humana conforme escopo. Mudanças relevantes invalidam aprovação anterior. |
| Q06 — Benchmark comparativo | Comparar baseline e candidato em condições equivalentes, com metodologia, métricas, tolerâncias previamente definidas e resultados reais. Regressões acima dos limites aprovados bloqueiam homologação; não sacrificar segurança ou qualidade para obter desempenho. |
| Q07 — Rollback obrigatório | Antes de atualização operacional, preparar e validar recuperação/rollback de código, dependências, configurações e dados afetados em ambiente isolado. Migrations irreversíveis exigem estratégia de restauração comprovada e autorização explícita. Não restaurar ou excluir dados ativos sem autorização. |
| Q08 — Documentação sincronizada | Atualizar contratos, arquitetura, instruções, versões, limitações, configuração, changelog e estado funcional conforme a alteração. Não declarar funcionalidade planejada, mock ou protótipo como disponível. |
| Q09 — Rastreabilidade | Vincular requisito, issue/PR, arquivos/símbolos, decisões, riscos, testes, ambiente, resultado, SHA, revisão e aprovação. Separar evidência histórica, inspeção estática, teste simulado e execução real. Não fabricar resultados nem marcar teste ausente como aprovado. |
| Q10 — Validação pós-merge | Confirmar SHA integrado, executar checks e smoke pertinentes, verificar regressões e registrar evidência. Se houver falha, interromper promoção/implantação e aplicar correção ou rollback autorizado. Manter monitoramento contínuo dentro dos limites e permissões existentes. |

**Princípio de não regressão evolutiva:** nenhuma versão ou geração NX poderá perder ou degradar capacidades anteriormente homologadas sem justificativa técnica, análise de impacto, documentação, alternativa ou plano de migração quando aplicável e aprovação expressa do proprietário. A regra preserva capacidades úteis e seguras, não impede remoção justificada de vulnerabilidades ou código morto. Não enfraquecer Guardian, privacidade, limites ou autorização.

**Fluxo definitivo:** Planejamento e critérios de aceitação → Implementação → Validação → Auditoria → Correção e otimização → Revalidação e nova auditoria quando necessário → Homologação → Merge → Validação pós-merge → Monitoramento contínuo. O ciclo central da seção 8.1 permanece obrigatório; planejamento antecede a implementação e monitoramento sucede a integração. Retornar à etapa afetada sempre que houver falha ou alteração de candidato. Teste pós-merge não substitui homologação prévia. G1–G8 continuam exigidos para release; duração da resistência final é definida por risco, com 72 horas quando justificadas e aprovadas.

**Autodesenvolvimento:** aplicar as mesmas regras ao Developer, Local CI e demais agentes que propõem ou executam alterações. Integrar os controles com #39/#60/#63/#86, evitando mecanismos duplicados. Aprovação independente, permissões, budgets e isolamento não são modificáveis pelo próprio candidato. Notificar falhas e bloqueios conforme configuração autorizada. Não iniciar desenvolvimento de novos motores enquanto a estabilização da base mesclada estiver pendente, salvo correções necessárias a essa estabilização, conforme 8.1.

**Estado:** política aprovada e documentada. Implementação técnica e verificação dos mecanismos de proteção, CI, rastreabilidade, validação, rollback e monitoramento devem ser comprovadas antes de declarar enforcement concluído. Nenhum check ou proteção de branch é habilitado por este texto; não autoriza merge, implantação ou alteração de dados.

### 8.4 Arquitetura proativa aprovada — 03/12/2026

[NEXUS Mission](nexus-mission.md) registra o conceito, níveis A0–A5, continuidade, composição dos motores e aplicação do PQD-001. Planejamento documental aprovado; implementação condicionada à homologação da base mesclada v1.20.0, sem antecipar motores não mesclados ou V2. Nenhuma nova capacidade de runtime é declarada disponível por este registro.

### 8.5 Organização integral e retirada definitiva do legado — 04/12/2026

**Decisão do proprietário:** no fechamento da V1, organizar integralmente a arquitetura e retirar o código legado do produto ativo, depois de preservar e validar tudo que for útil. Esta etapa é requisito de conclusão da V1, não autorização de exclusão imediata. Aplicar [NEXUS-PQD-001](../governance/NEXUS-PQD-001.md), #54 e #71; preservar a prioridade de corrigir a base já mesclada antes dos novos motores. Preparar inventário e correções de organização durante a estabilização; realizar a consolidação final antes de homologar a V1 e iniciar a V2.

#### Organização arquitetural

- [ ] Inventariar os componentes do Foundation, seus pontos de entrada, dependências, responsabilidades, APIs, eventos, schemas e fronteiras de confiança. Produzir mapa do estado real e arquitetura-alvo revisável; distinguir o Core técnico (EventBus e Guardian em core.py, composição em main.py) dos motores conectados. A arquitetura já é modular; não confundir organização insuficiente ou integração incompleta com ausência de arquitetura.
- [ ] Avaliar sete áreas conceituais sugeridas: identidade, cognição, memória, propósito, orquestração, governança e evolução. São eixos de organização a validar, não módulos novos obrigatórios nem autorização de mover todos os motores para dentro de Core. Manter núcleo enxuto, independente de provedor de IA, com contratos explícitos e sem acoplamento indevido; preservar o Guardian como fronteira de autorização.
- [ ] Consolidar responsabilidades sobrepostas, fontes canônicas de estado, eventos, lifecycle, API/IPC e recursos. Integrar Mission, Developer, editor e Local CI conforme roadmap aprovado, sem criar núcleos concorrentes ou antecipar motores pendentes. Preservar DA-001 e capacidades já homologadas.
- [ ] Organizar diretórios, nomenclatura, imports, testes, configurações, scripts, dependências e documentação de backend, frontend e Rust. Avaliar cada refatoração por impacto e benchmark; evitar reestruturação cosmética ampla ou mudanças incompatíveis sem benefício comprovado. Manter histórico Git, rastreabilidade, interfaces e migrações verificadas.
- [ ] Entregar documentação arquitetural atualizada, mapa de dependências, limites do núcleo e dos motores, matriz de responsabilidades e evidência de regressão/integridade no candidato final.

#### Retirada controlada do legado (#54 / #71)

- [ ] Revalidar inventário atual: #54 registra historicamente 59 arquivos versionados em app/ na revisão d3c5d7a, classificados, mas não integralmente portados. Mapear 100% dos caminhos e comportamentos atuais para reaproveitar/adaptar, equivalência comprovada, substituir com justificativa ou arquivar como referência histórica. Não copiar falhas, credenciais, permissões inseguras, vetores obsoletos ou runtime paralelo.
- [ ] Completar paridade dos comportamentos úteis e testes pertinentes, incluindo Timeline, Developer, Agenda, Workspace, diagnósticos, memória e bandeja, conforme escopo aprovado. Vincular cada destino ao requisito, commit, teste e evidência.
- [ ] Mapear dados, formatos e dependências de serviço. Exportar/migrar seletivamente com prévia, backup consistente, comparação de integridade e teste de restauração em perfil descartável. Preservar bases de dados, Vault, configurações e credenciais locais; retirada de código não significa apagamento de dados nem migração de segredos ou execução automática de tarefas antigas.
- [ ] Validar instalação limpa, atualização, lifecycle, build, testes e smoke nativo do Foundation sem depender de app/ ou da API legada na porta 8000. Atualizar workflows, instaladores, unidades systemd, scripts, guias e referências ativas; preservar serviços alheios.
- [ ] Registrar estado "pronto para exclusão" com matriz de paridade, referência Git recuperável, plano de desativação do serviço e rollback testado. Solicitar autorização explícita para executar a retirada efetiva no candidato; nenhuma remoção no ambiente ativo por este registro.
- [ ] Remover somente o código legado e referências obsoletas autorizadas em branch isolada. Não reescrever histórico Git. Reexecutar auditoria, testes integrados, segurança, desempenho, migração/restauração e homologação do candidato conforme PQD-001 e G1–G8; merge somente depois de aprovado.

**Aceite final:** Foundation como única implementação ativa, arquitetura e responsabilidades documentadas, nenhum comportamento obrigatório perdido, nenhuma dependência operacional do legado, dados preservados e recuperação comprovada. Sem achados bloqueantes conhecidos. A retirada do legado não dispensa nenhum gate de release, inclusive resistência final baseada em risco. Se alguma dependência não estiver resolvida, a V1 permanece bloqueada para conclusão; manter legado isolado até o aceite da retirada.

**Estado:** planejamento registrado; organização, paridade, migração, desativação, exclusão, testes e homologação ainda dependem de execução e evidência. Não há remoção de código, alteração operacional ou merge nesta atualização.

## 9. Auditoria 01 — Foundation v0.1.0 (#2)

**Data:** 02/12/2026. **Baseline de runtime:** [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be). **Origem:** #2, merge 50b5023273e97e5e8868f0334713f5483e3d0084. Avaliação do Foundation atual, não downgrade para o código histórico.

| Requisito original | Rastreabilidade no baseline | Evidência e estado |
|---|---|---|
| FastAPI e lifecycle | apps/backend/nexus/main.py, tests/test_health.py e test_http_integration.py | Presente; startup/shutdown real e HTTP não executados nesta rodada. |
| SQLite | apps/backend/nexus/schema.py, SCHEMA_VERSION=10, migrations 1–9, check_schema | Inspeção confirma transação e checagem de objetos; migração de bancos históricos, rollback e recuperação ainda precisam ser executados no candidato. |
| Core/eventos | apps/backend/nexus/core.py, tests/test_core.py | 2 testes pytest passaram em cópia isolada com hashes idênticos ao baseline; não certifica concorrência nem integração runtime. |
| Guardian deny-by-default | core.py, guardian.py (Policy e RuntimeGuardian), main.py | Teste unitário do Guardian inicial passou; inspeção confirma política runtime separada, auditoria e revogação. Revisar e testar RuntimeGuardian na etapa #6; isolamento completo não certificado. |
| API autenticada local | main.py, local_credentials.py, tests/test_health.py, test_http_integration.py | Inspeção confirma bearer, rejeição de Origin, TrustedHost e credenciais privadas; testes HTTP reais pendentes. Não assumir isolamento de processos do mesmo usuário. |
| Desktop e health | src/health.ts, src/health.test.ts, src/main.tsx, src-tauri/src/system.rs e main.rs | Contrato estático 1.0.0 consistente, IPC registrado, loopback fixo, timeout 3s e bearer. 6 asserções equivalentes aos casos de health.test.ts passaram via Node assert, não Vitest. Build e smoke Tauri pendentes. |
| Lockfiles | apps/backend/uv.lock, apps/desktop/package-lock.json, apps/desktop/src-tauri/Cargo.lock | Presença confirmada; instalação congelada e verificação de ausência de alterações nos locks pendentes. Workflow mantém fallback sem lock: avaliar remoção na revisão da CI, sem alterar workflow nesta etapa. |
| CI | .github/workflows/nexus-foundation.yml | Workflow existente; dois runs do baseline falharam (4 jobs), logs indisponíveis conforme seção 8.2; causa desconhecida. |
| Separação do legado | README.md, apps/backend/README.md, apps/desktop/README.md e foundation-transition.md | Corrigida documentação obsoleta na branch desta PR; não alterados código nem dados legados. Validar separação e lifecycle nas #71/#118. |

### Evidências reproduzidas nesta rodada

- Python 3.13.5, `python -m pytest -q test_core.py`: **2 passed in 0.05s**. Arquivos reproduzidos em diretório temporário e conferidos por `git hash-object`: core.py `506fd20ff86a89623fe3a2c21dc9f3cb5605eb8b`, test_core.py `93cdece2a238796d9170fb0d0d69885a7f5d411a`. Testes do Guardian inicial, não do RuntimeGuardian.
- Node 22.16.0 / TypeScript 5.8.3: `tsc --strict --target ES2020 --module commonjs health.ts`, seguido de Node assert: **6 asserções aprovadas** (resposta válida e cinco inválidas). Hash health.ts `28669695ee7272b36d82abceb261849a8e62fe9a`. Não executado Vitest, build web completo ou IPC real.
- Lockfile blobs no baseline: Python `499d01dddbc537fc4e75a0a6fb76df7aa323a160`, npm `bb8e83a344119c584833e8853f3b3a56511c310f`, Cargo `f03d40673213f19d060dd0a671ee990debdd179c`. Presença comprovada; conteúdo integral e instalação ainda não validados.
- Correção documental em [foundation-transition.md](foundation-transition.md), commit [49d7513](https://github.com/jej3zin/NEXUS/commit/49d7513d37b14037cb336acb16744396a7f48164): preserva contexto histórico da #2 e declara política atual oficial, separação de dados e gate #129.

### Pendências da etapa 01

- [ ] Obter checkout integral do SHA candidato e instalar dependências bloqueadas; rodar testes completos backend/frontend/Rust e smoke nativo.
- [ ] Executar HTTP real (auth/Host/Origin, saúde, erros e reinício), migração de schemas históricos e preservação de dados, inclusive banco incompatível.
- [ ] Diagnosticar os quatro jobs falhos, validar contratos e locks sem fallback silencioso, registrar resultados no SHA final.
- [ ] Validar isolamento e permissões efetivas em conjunto com #6/#40 e lifecycle #71/#118; não confundir presença de política com sandbox comprovado.
- [ ] Executar teste nativo no EndeavourOS, com evidência de startup/shutdown e separação do legado; revalidar após integração.

**Parecer da etapa:** implementação original preservada e evoluída no código inspecionado, pendência histórica de presença de lockfiles resolvida; instalação reproduzível ainda não comprovada. Uma inconsistência documental corrigida. Nenhum defeito de runtime declarado resolvido nesta rodada. Homologação bloqueada pela ausência da validação integrada, CI verde e ambiente Linux alvo. Próxima etapa de inventário: Intelligence v0.2.0 (#4), sem dispensar as pendências da #2.


## 10. Auditoria 02 — Intelligence v0.2.0 (#4)

**Data:** 02/12/2026. **Baseline de runtime:** [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be), master. **Origem:** #4, merge 69bea2f90ecde0e3c2224f2914ab1cdd99a7a1d2. Inspeção estática de código e testes, sem execução da suíte ou de Ollama nesta rodada.

| Requisito | Implementação no baseline | Evidência/estado |
|---|---|---|
| Descoberta local | intelligence.py: models/list_models; chat.rs: backend_models | Loopback fixo, trust_env=False, redirects desabilitados; auth e models.read. Testes MockTransport presentes, não executados. |
| Streaming autenticado | intelligence.py: chat/prepare_chat/stream; chat.rs; chat_stream.rs; ChatPanel.tsx | NDJSON, IPC autenticado, limite de uma geração ativa, deadline 180s da geração, timeout IPC 320s. Testes backend e Rust presentes; não executados. |
| Histórico | ChatInput.history, ChatPanel.tsx, conversations.ts | Três turnos enviados, 1000 caracteres por campo, sessões persistidas em localStorage. #44/#52 são evidência de evolução; testar isolamento de sessões, exclusão, armazenamento e ausência de gravação automática na memória permanente. |
| Cancelamento | chat/{request_id}/cancel; await_interruptible; ChatPanel.tsx | UUID e sinal Event; frontend distingue user_cancel, guardian_stop, context_mismatch; confirmação do provedor/recursos no Linux pendente. |
| Guardian | authorize, epoch, checks no streaming | Controle de chat, memória, visão/documentos e revogação presente. #49/#73 tratam NDJSON da parada, #41 ainda aberta para confirmação visual. |
| Limites de geração | Semaphore, num_predict 512/1024, num_ctx 2048/4096 ou recomendação, admissão RAM | Implementação presente; verificar orçamento global, concorrência de preparação, tamanho real do contexto e recuperação de slots. |
| Offline / ferramentas | endpoint 127.0.0.1:11434, sem tools explícitas no payload | Não basta para certificar egress; ver achados abaixo e #64. |

### Achados e correções necessárias

- [ ] **A02-01 (alta prioridade, privacidade):** no baseline, sufixos :cloud/-cloud são rejeitados com comparação sensível a maiúsculas; metadados remote_host/remote_model são inspecionados por supports_local_attachment apenas quando há anexos. Chat textual não comprova que modelo anunciado pelo Ollama é local. Testar catálogo com aliases e metadados remotos, caso misto e metadados indisponíveis; rejeitar antes de enviar conteúdo, aplicar política de egress no servidor Ollama. A #64 já normaliza sufixo com casefold, mas a consulta de metadados ainda está no caminho de anexos; revisar contrato e compatibilidade sem assumir que alias remoto foi explorado.
- [ ] **A02-02 (concorrência):** ChatInput.request_id é opcional e chat() registra/limita active_generations a quatro somente quando UUID fornecido. Chamadas sem ID não passam pelo limite de preparação, embora semaphore limite streaming. Comprovar concorrência, admissão antes de I/O, limpeza em falhas/desconexão e compatibilidade com clientes existentes; preferir ID interno para todas as requisições, preservando cancelamento por ID público e sem alterar contratos desnecessariamente. A mesma condição existe no HEAD da #64 consultado.
- [ ] **A02-03 (streaming/robustez):** backend master usa aiter_lines sem limite explícito acumulado de bytes/linha e não rejeita tool_calls inesperadas ou identidade divergente declarada pelo provedor. Rust limita buffer de linha a 1 MiB, mas não impede alocação prévia no backend. #64 contém limites de 1 MiB total/64 KiB por linha, rejeição de tool_calls e identidade divergente, e revalidação adicional de Guardian; reconciliar e testar essa correção existente, não duplicar.
- [ ] **A02-04 (aceitação nativa):** manter #41 aberta até demonstrar Tauri/WebKitGTK exibindo parada Guardian, texto parcial e encerramento sem erro de conexão; testar cancelamento antes do envio, durante metadados, espera e geração, retomada e desconexão. Não declarar que fechar stream necessariamente interrompe o cálculo do Ollama sem medição.
- [ ] **A02-05 (contexto e sessões):** testar mensagens longas, truncamento de histórico e orçamento efetivo com diferentes modelos/contextos, troca de sessão durante streaming, persistência e falha de localStorage. Não confundir limite de caracteres com limite de tokens ou memória semântica.

### Evidências existentes e limites

- apps/backend/tests/test_intelligence.py: três casos parametrizados de modo e um contrato de roteamento, incluindo auth, modelo desconhecido, NDJSON, opções, digest divergente e contexto efetivo; inspecionados, não executados. Rust chat_stream.rs contém dois testes de HTTP loopback simulado (lotes e parada Guardian).
- #64 (HEAD consultado b2fdf72e2dead4a3da1e7dea44126e859796ce59, ainda aberta) registra testes reais históricos Ollama/llama.cpp/LocalAI, incluindo 396 backend, 27 grupos reais e 8 smoke em c728467; não são evidência do baseline master nem do HEAD atual. Reaproveitar runner model_router_live_check e evidências após reconciliar a PR; validar chat, contexto, cancelamento e memória com modelos locais reais.
- Blobs inspecionados: intelligence.py d7d7a70fd067ce7b0aa013c8f959231aee5316b2; chat_stream.rs c8224df145fd742fd7eb63f01a1c797507355047; ChatPanel.tsx fa1adadbc1a2f0fa58993353283d9fc64b9d2351; conversations.ts a327b6869224c00d188967803a5c535ef9e81317.

**Parecer:** implementação original presente e evoluída; ainda não homologada. Achados A02-01–05 registrados como trabalho obrigatório, sem alterações de runtime nesta PR documental. Priorizar correção junto da #64 para evitar duas implementações concorrentes do chat. CI e testes nativos no candidato final seguem bloqueantes; nenhuma aprovação de teste novo nesta etapa. Próxima etapa: Memory v0.3.0 (#5).


## 11. Auditoria 03 — Memory v0.3.0 (#5)

**Data:** 02/12/2026. **Baseline:** [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be). **Origem:** #5, merge ce91ca254407e86382570110aca365ac4a53fcc1. Inspeção estática e reprodução isolada com SQLite real e dados sintéticos, sem checkout integral ou execução da suíte oficial.

| Requisito | Evidência no baseline | Estado |
|---|---|---|
| Persistência, criação e exclusão | memory.py, memory_api.py, test_memory.py, test_memory_api.py | Implementação presente; testes oficiais não executados. Revisão de conteúdo disponível pelo domínio avançado. |
| Busca lexical FTS5 | MemoryStore.search_terms, reconstrução temporária por consulta, termos escapados; exclusão de arquivadas | Presente; medir custo em bases grandes e concorrência. |
| Busca semântica | semantic.py, memory_api.py, test_memory_extensions.py | Janela dos primeiros 100 registros ativos, vetor normalizado e dimensão comparada. Embeddings reais no SHA atual não testados. |
| Exportação Markdown | MemoryStore.sync_markdown, /vault/export | Criação exclusiva sem sobrescrita; defeito A03-01 reproduzido. |
| Painel desktop | MemoryPanel.tsx, memory.rs | CRUD básico, busca, exportação e grafo presentes. Lista simples consulta página padrão de 100; testar navegação/paginação e feedback de falhas. |
| Memória avançada | advanced_memory.py | Classificação, relações, revisão, consolidação, exclusão protegida e busca lexical/relacional limitada a 500 candidatos. Conferir #18/#65/#105 na etapa própria. |
| Privacidade e origem | memory_api.py, semantic.py, #121 | Guardian consultado antes da busca; ausência de revalidação explícita no caminho semântico original. Correções em andamento na #121. |

### Achados e ações obrigatórias

- [ ] **A03-01 (defeito reproduzido, exportação):** sync_markdown itera sempre self.export(100), offset padrão zero. Em fixture SQLite de 101 registros, reproduzindo os métodos de exportação e escrita inspecionados, primeira operação criou 100 arquivos, segunda criou zero e o registro 101 permaneceu sem arquivo; uma nota editada foi preservada. Correção deve paginar com ordem estável/snapshot ou cursor e orçamento explícito, continuar após arquivos existentes, não sobrescrever, e indicar progresso/limites. Testar 0, 100, 101 e múltiplas páginas, alterações concorrentes, notas externas e falhas parciais. #121 ainda contém self.export(100); alinhar com essa branch e exportação avançada antes de alterar.
- [ ] **A03-02 (alta prioridade, privacidade):** caminho semântico básico envia consulta e até 100 textos ao /api/embed após verificar modelo anunciado, sem verificar metadados remotos, epoch/revogação e janela de registros antes da devolução. #121 introduz controle de modelo, concorrência, orçamento, cancelamento, remessas e revalidação do snapshot; reconciliar com #64 e confirmar segurança com testes de alias remoto, revogação, arquivamento/exclusão durante busca e egress. Não declarar vazamento ocorrido.
- [ ] **A03-03 (procedência):** API básica permite source declarado livremente, inclusive etiquetas de origem interna; #121 recusa origens reservadas e verifica procedência transacional. Manter distinção entre autoria declarada e verificada; testar registros importados/legados e não promover conhecimento sem autorização.
- [ ] **A03-04 (cobertura e desempenho):** janela semântica direta de 100 mais antigos ativos e índice avançado limitado não equivalem a busca de toda a base. FTS temporário reconstruído por consulta pode aumentar custo conforme volume; medir antes de otimizar. Exibir limites da busca, paginar lista, testar recuperação além da janela, invalidar derivados em mutações e preservar separação por modelo/digest/dimensão. Conciliar com #64/#121/#105.
- [ ] **A03-05 (governança e recuperação):** comparar DELETE básico com revisão/exclusão avançada (digest, revisão, confirmação), verificar triggers de proteção e rastreamento de exportações; testar edição concorrente, memória protegida, backups, vault, falha de escrita, restauração e isolamento de perfis. Não prometer apagamento físico ou exclusão de cópias externas. Sincronização bidirecional Obsidian requer teste próprio; exportação simples não a comprova.

### Evidência executada

Reprodução local, com fixture mínima de SQLite e lógica equivalente aos métodos export/sync_markdown (não execução integral dos blobs do repositório): `fixture=101; first_export=100; second_export=0; record_101_missing=True; manual_edit_preserved=True`. Asserções confirmadas. Nenhum dado real ou produção utilizado. Testes oficiais de persistência, FTS, API, Markdown e semantic MockTransport foram inspecionados, não executados.

Blobs inspecionados: memory.py ea9b8ebae0150b14e9bc54520dd00d143f6cdbaf; memory_api.py 2c2b4f2f0ca864325743eac79ad3309246b23e96; semantic.py 97f6166123aaa6621c3ba0b1b50103885d46d5de; advanced_memory.py c611649cd0f9e80c9db47f2c5c3bdaf1ff233a9f; MemoryPanel.tsx 78b9e503fff3c2235e904029d6dc3548ec53ac06. #121 consultada em 9b1276c6810ee1bc368f75c5c1e9ff528b3c7ac6, ainda aberta; suas correções não certificam master. #64 continua aberta e contém trabalho relacionado de índice/provedores.

**Parecer:** não homologada; um defeito reproduzido em lógica isolada e quatro áreas de verificação/correção registradas. Nenhuma alteração operacional nesta PR documental. Consolidar correções sem duplicar #121/#64 e revalidar integração, CI e hardware no candidato final. Próxima etapa: Guardian v0.4.0 (#6).


## 12. Auditoria 04 — Guardian v0.4.0 (#6)

**Data:** 02/12/2026. **Baseline:** [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be). **Origem:** #6, merge 8a1721a457b51eb8f9d8d7edf8582f3f5ab553db. Inspeção de código e reprodução isolada da ordenação de autorização/auditoria; sem execução da suíte integral.

| Requisito | Rastreabilidade | Estado |
|---|---|---|
| Negação padrão | guardian.py Policy.evaluate/require | Presente; política configurada no runtime, estado e auditoria persistentes. |
| Autorizações de uso único | RuntimeGuardian.approve/require | Ação, escopo, consumidor, TTL (15s para system.execute/files.write, até 60s nos demais), epoch e capacidade 100. Testes versionados, não executados nesta etapa. |
| Stop/resume | RuntimeGuardian.set_stopped, guardian_api.py | Event e epoch, marcador durável, SQLite e recuperação; stop sinaliza antes de persistir. Testes de contenção presentes; validar falhas combinadas e reinício. |
| Auditoria | RuntimeGuardian._audit/audit, GuardianPanel.tsx | Filtros/paginação e decisão local sem payload; achado A04-01. SQLite não é inviolável. |
| Controle desktop | guardian_api.py, GuardianPanel.tsx | Política efetiva/configurada, confirmação visual de resume e tratamento de persistência incerta; verificar Tauri real. |
| Isolamento | isolation.py: isolated_probe | Diagnóstico fixo Bubblewrap fail-closed; não comprova sandbox geral. #40 permanece aberta. |
| Revogação e cancelamento | RuntimeGuardian.epoch, intelligence.py e controladores | Presente em caminhos inspecionados; não comprova interrupção de todo trabalho em voo ou cálculo externo. |

### Achados e ações obrigatórias

- [ ] **A04-01 (integridade da auditoria, reprodução isolada):** RuntimeGuardian.require registra a decisão no SQLite antes da verificação final de epoch/stop. Se a parada ocorrer entre o registro e a verificação final, a operação pode ser negada com PermissionError apesar do registro allow. Fixture Python com SQLite real, Event e RLock, que reproduz a ordenação do método e injeta deterministamente uma parada após INSERT, confirmou denied=True e recorded=allow. Não é execução integral do módulo nem prova de bypass: o bloqueio funcionou na reprodução. Implementar distinção entre decisão inicial e resultado efetivo/revogação, com correlação de eventos e tratamento de falha de auditoria; preservar a capacidade de stop sem esperar um lock de auditoria. Adicionar regressão concorrente no RuntimeGuardian real.
- [ ] **A04-02 (P0, revogação integrada):** inventariar todos os consumidores de autorização e efeitos sensíveis (chat, embeddings, agentes, plugins, pesquisa, arquivos, voz, câmera, compute, atualização). Verificar nova autorização/epoch antes dos efeitos e da divulgação de dados, operação em voo, stop/resume rápido, desconexão, restart, cancelamento e recursos liberados. Reaproveitar #41/#49/#64/#73/#121; não afirmar interrupção do processo Ollama por fechamento do stream.
- [ ] **A04-03 (P0, persistência):** executar testes com contenção SQLite, disco/tmp cheio, marcador indisponível, falha de fsync e encerramento abrupto em stop/resume. Em especial, investigar falha de sincronização após remoção do marcador durante resume; distinguir estado em memória, banco e recuperação após reinício. Nenhuma falha desse cenário foi reproduzida nesta etapa. Manter fail-closed e estado de persistência incerta visível, sem apagar dados reais.
- [ ] **A04-04 (isolamento):** #40 permanece aberta e o diagnóstico Bubblewrap executa apenas /usr/bin/true. Comprovar sandbox real em ambiente Linux autorizado, fronteiras de filesystem, rede, subprocessos, recursos e encerramento; não habilitar plugins terceiros sem evidência. Bearer local e loopback não equivalem a autenticação de uma pessoa distinta de processos da mesma conta; manter modelo de confiança documentado, sem ampliar permissões.
- [ ] **A04-05 (auditoria operacional):** medir volume de registros e custo de polling/contenda, estabelecer retenção e recuperação auditáveis sem perda silenciosa de evidência; validar que logs não incluem segredos. Verificar expiração, consumo único, escopo, consumidor, capacidade, corrida stop/approve e restart. Atualizar guardian-v0.4.md como histórico, reconciliando TTL, controles e escopos atuais na etapa de Guardian avançado #30, sem substituir a política efetiva.

### Evidências e limites

Blobs inspecionados: guardian.py 4d19f44304fb8b9a9c8061300b16c7cd22cec711; guardian_api.py 773adb356640ef37cdb754f6a59a75ce5468e3ec; isolation.py 81a4110477e35587b2fa17e2f66e82e9c7c591ae. Testes test_guardian.py, test_guardian_approval.py, test_guardian_runtime.py e test_isolation.py revisados, não executados. A #30 registra 532 testes backend, 57 frontend e testes Chromium em b87dba1; evidência histórica, não certifica o SHA atual. #40 registra isolamento de terceiros ainda não implementado/validado. Não confundir diagnóstico fail-closed com isolamento geral.

**Parecer:** não homologada. Cinco áreas de correção/validação registradas, incluindo uma inconsistência de auditoria reproduzida em fixture. Nenhum código operacional alterado. Validar regressão real e segurança integrada, inclusive na etapa v1.18.0 (#30). Próxima etapa: Agents v0.5.0 (#7).


## 13. Auditoria 05 — Agents v0.5.0 (#7)

**Data:** 02/12/2026. **Baseline:** [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be), master. **Origem:** #7, merge 9e1c1e126755105ce95a2dc767b0c1d3b587256f. Inspeção estática; testes existentes consultados, não executados nesta rodada.

| Requisito | Evidência | Estado |
|---|---|---|
| Fila persistente e lifecycle | agents.py: submit, transition, cancel, pause, resume, __init__ | SQLite, BEGIN IMMEDIATE, comparação de estado, limite 100 ativos; reinício marca execução interrompida. |
| Planejamento local | agent_planning.py: execute; agents_api.py: plan | Ollama local, metadados de modelo, perfil e ticket, semaphore compartilhado, polling de 100ms e timeout de perfil. |
| Ferramentas | agent_tools.py: dispatch; agent_planning.py | Allowlist memory_search, research_plan, skill_list, skill_run; máximo três chamadas, sem execução arbitrária. Proposta de pesquisa não executa rede. |
| Guardian e recursos | agent_controls.py, agents_api.py, agent_planning.py | Perfil versionado, disponibilidade por área/agente, limites RAM/CPU/contexto/saída, epoch e revalidação. |
| Desktop | AgentPanel.tsx, agents_api.py | Histórico, execução, pausa/cancelamento e recolocação na fila com confirmação; pausa não é checkpoint, UI declara isso. |
| Agente de programação/autonomia | CATALOG, AgentTasks.submit | Developer reservado e não aceito pelo submit; #60/#86/#63 e #47 tratam integração. Sem scheduler desacompanhado neste núcleo, conforme escopo original. |
| Teste real | #64, registros históricos | 396 testes backend e 27 grupos de provedores reais em c728467 segundo PR; não certificam master ou o HEAD mais recente. |

### Achados e ações obrigatórias

- [ ] **A05-01 (alta prioridade, confiabilidade):** agent_planning.py rejeita qualquer lote com mais de uma chamada, mesmo quando cabe no orçamento restante. A #64 registrou falha real histórica Tool budget exceeded e já implementa contagem total, tratamento de lotes Ollama, rejeição sem dispatch e deduplicação. Reconciliar #64, não duplicar motor; testar orçamento 0–3, repetição, lote excessivo, ferramentas inválidas, revogação e recuperação. Não ampliar privilégios.
- [ ] **A05-02 (alta prioridade, escopo):** master oferece research_plan sem conferir no dispatcher se owner/repo/commit/files constam literalmente no objetivo; proposta é offline e não equivale à execução externa. Oferece skill_run quando há store, mesmo sem verificar catálogo elegível antes do envio. #64 já contém research_scope_matches, skill_reference_matches e revalidação do catálogo. Integrar e testar referências inventadas, permissões ausentes, skill desativada e argumentos fora do escopo. Sem alegação de acesso externo ocorrido.
- [ ] **A05-03 (alta prioridade, robustez):** agent_planning.py usa response.json() sem limite explícito de bytes e aceita mensagem final sem validar identidade declarada/done. #64 contém limite de 1 MiB, validação de envelope e identidade e tratamento de saída inválida; reconciliar e verificar respostas grandes, incompletas, inválidas, timeout e modelo divergente.
- [ ] **A05-04 (continuidade):** AgentTasks.__init__ altera running/stopping/pausing para interrupted; resume aceita apenas paused e limpa result, recolocando na fila. Não há checkpoint de etapa nem chave de idempotência no submit. O comportamento atual é explicitamente apresentado como reinício de tarefa, não retomada. Para operações futuras com efeitos, exigir checkpoint, revisão, idempotência e nova autorização, sem repetir efeitos; avaliar integração com #113/#122 (projetos) e #60/#86 (Developer) sem confundir domínios.
- [ ] **A05-05 (autonomia e cancelamento):** catálogo marca Developer não implementado; submit só permite planner/archivist/reviewer. Não apresentar todos os agentes como operacionais. Validar desativação individual/global, cancelamento durante consulta e dispatch, retorno do slot, efetiva interrupção do provedor e transições concorrentes; manter Guardian e núcleo fora de controles opcionais. Diferenciar planejamento e execução; agendamento autônomo e escrita/execução geral não pertenciam à entrega #7.
- [ ] **A05-06 (evidência e escala):** queue limita ativos a 100; list/history limitam 100/30 e eventos 2000. Revisar paginação, retenção de tarefas terminais, exposição de limites e consistência de auditoria com A04. Testar carga mista de agentes, chat, memória e agenda sem bloquear UI; validar limites efetivos em hardware alvo.

### Evidência inspecionada e limites

Testes test_agent_planning.py incluem planejamento, proposta offline, desativação durante requisição e perfil/contexto; test_agent_tools.py cobre allowlist, argumentos, permissões e ausência de fetch; test_agents_persistence.py cobre reinício e capacidade; test_agents.py cobre API. Nenhum executado nesta rodada. Blobs: agents.py cf9824303b366c90e5a52d775981039dc3b96276; agents_api.py 847d6f9a6d7b69f11212cc3fbc97961add4740ad; agent_planning.py 832279fa5f106fdac71e16c5f051d60a6126721c; agent_tools.py bfe6a7ba3ebd4f71455771b9165304aa64b1ef30; agent_controls.py 7f3a6b908ce12cb6a95860221aed6a1010af1231; AgentPanel.tsx 27ef15b44614a270f75c7553e24d253662d612eb. #64 consultada em b2fdf72e2dead4a3da1e7dea44126e859796ce59; #122 consultada como trabalho de checkpoint para projetos, não prova recuperação de agentes.

**Parecer:** núcleo original presente e evoluído, ainda não homologado. Seis achados registrados. Integrar correções existentes da #64 e dependências de continuidade/Developer antes de validar no candidato. Não implementar scheduler ou acesso geral nesta PR documental. Sem alterações de runtime, novos testes executados ou merge. Próxima etapa: Learning v0.6.0 (#8).


## 14. Auditoria 06 — Learning v0.6.0 (#8)

**Data:** 02/12/2026. **Baseline:** [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be), master. **Origem:** #8, merge 3a0a3cf44534f9333e4c18328d14f1bad9e5d7ca. Inspeção estática e reprodução isolada de consulta SQLite, sem suíte integral.

| Requisito | Rastreabilidade | Estado |
|---|---|---|
| Propostas persistentes | learning.py: propose/get/list; learning_api.py: Proposal/propose | Quatro tipos, UUID, origem e confiança declaradas, estado pendente. |
| Aprovação/rejeição | LearningStore.review; API review; LearningPanel.tsx | Transação única atualiza estado pendente e insere memória se aprovada; justificativa obrigatória, confirmação de aprovação na UI. |
| Preservação | learning.py; schema_objects.py | Não sobrescreve memória original; triggers protegem registros learning. Requer testes de correção/revogação de conhecimento obsoleto. |
| Sugestões relacionadas | LearningStore.related | Busca lexical por até 12 termos e 5 memórias ativas; não verifica contradição semântica. |
| Permissões | learning_api.py; Guardian | Leitura/escrita/revisão e memory.write na aprovação; revalidação no commit não demonstrada. |
| Desktop | LearningPanel.tsx; agents.rs: backend_learning | Formulário, lista, revisão e atualização da memória; falta paginação e tratamento de resultados ambíguos. |
| Aprendizado contínuo | #106, #105/#121, #13/#14/#17/#38/#53/#86 | Não confundir fluxo supervisionado com treinamento de pesos, autoaprovação ou autodesenvolvimento; integração pendente. |

### Achados e ações obrigatórias

- [ ] **A06-01 (defeito reproduzido, fila de revisão):** list() retorna os 100 registros mais recentes de todos os estados, sem cursor, filtro ou paginação; UI depende dessa lista para aprovar/rejeitar. Reprodução isolada da consulta SQL em SQLite com 101 registros: 100 propostas recentes aprovadas e 1 antiga pendente; retornadas 100, pendentes retornadas zero, pendente no banco 1. A proposta antiga deixa de ser acessível pela listagem normal, não está apagada. Implementar filtro de estado, prioridade para pendentes e paginação determinística na API/IPC/UI; testar 0, 100, 101+, concorrência e acesso às propostas antigas.
- [ ] **A06-02 (alta prioridade, revogação):** API review autoriza learning.review e memory.write antes de chamar store.review; não há captura/revalidação explícita de epoch no commit. Como stop pode mudar estado durante operação, testar interleaving determinístico antes do UPDATE/INSERT/commit e garantir que promoção seja negada/rollback quando revogada, conforme contrato Guardian. Não declarar bypass comprovado; verificar também propose e leitura de related durante revogação. Reconciliar A04.
- [ ] **A06-03 (procedência):** master cria UUID de memória independente e guarda source learning:<proposal_id>; fonte é declarada, confiança não é probabilidade calibrada. #121 cria memória com ID e reviewed_at da proposta na mesma transação e verifica identidade/conteúdo/data no grafo. Integrar e testar registros legados, importados, falsos labels e permissão learning.read; não promover fonte declarada a evidência verificada.
- [ ] **A06-04 (qualidade e correção):** related só oferece candidatos lexicais; não detecta contradições, validade temporal, evidência insuficiente ou duplicidade. Aprovação de conteúdo idêntico em propostas diferentes não tem deduplicação explícita. Preservar registros originais e resultados negativos; permitir contestação, substituição versionada e revisão de conhecimento sem apagar silenciosamente histórico. Integrar #106 e #105; exigir revisão humana e distinguir confiança declarada da verificada.
- [ ] **A06-05 (efeitos e escala):** proposals() faz related separadamente por proposta pendente (até 100 consultas adicionais); medir latência e memória com base grande, limitar e carregar sob demanda se necessário. Testar recuperação após falha de escrita/timeout, resposta perdida após commit e nova consulta antes de repetir; transição pending impede reaprovacão do mesmo UUID, mas submit não tem idempotência de operação. Frontend pode mostrar erro após mutação bem-sucedida se refresh falhar; distinguir estado confirmado de atualização visual pendente. Não repetir efeitos automaticamente.
- [ ] **A06-06 (ciclo de aprendizado):** #106 requer observar/compreender/validar/aprender/aplicar/avaliar, contratos e eventos persistentes idempotentes, evidências, revisão independente, isolamento de experimentos e testes de regressão. Reutilizar LearningStore, memória, metacognição e Developer; não introduzir novo motor concorrente. Treinamento/alteração de pesos, permissões ou código não autorizados por esta auditoria.

### Evidência executada e limitações

Reprodução isolada com SQLite em memória da consulta exata `SELECT * FROM learning_proposals ORDER BY created_at DESC,id LIMIT 100`, em fixture mínima: 101 registros, 100 retornados, 1 pendente persistido, 0 pendentes retornados; asserções aprovadas. Não foi executado o módulo integral nem a suíte oficial. test_learning.py inspecionado: persistência, não promoção antes da aprovação, proteção de memória anterior, rejeição de segunda aprovação, rejeição sem promoção e sugestão lexical. Faltam testes de rollback por falha de INSERT, concorrência/revogação e E2E nativo.

Blobs: learning.py d8fcfb0d6322db059f987e0633a030e900e03fdc; learning_api.py a8f7f14f615c10404ce266cd3aeea495e6eb1e33; test_learning.py 47b0322b29a0abce5428da8dcf3dbab20632a768; LearningPanel.tsx dcb98b79e77771dd68acb3eca610a40a226814d3. #121 consultada em 9b1276c6810ee1bc368f75c5c1e9ff528b3c7ac6, aberta. #106 aberta.

**Parecer:** núcleo original implementado, não homologado. Um defeito reproduzido em consulta isolada e cinco áreas de correção/verificação registradas; nenhum patch operacional ou merge. Próxima etapa: Resources v0.7.0 (#9).


## 15. Auditoria 07 — Resources v0.7.0 (#9)

**Data:** 02/12/2026. **Baseline:** [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be), master. **Origem:** #9, merge 34ff57bdbd910e142608133f6aefdf74ee9d1d84. Inspeção estática e reprodução isolada do predicado de admissão; não executada suíte oficial ou teste físico.

| Requisito | Rastreabilidade | Estado |
|---|---|---|
| CPU/RAM/disco | resources.py: snapshot | /proc/meminfo, loadavg, cpu_count e disk_usage do diretório de dados. Carga não equivale a percentual de CPU. |
| GPU/NPU | gpu_snapshot, npu_count | NVIDIA por comando fixo, timeout 2s; NPU por drivers conhecidos; ausência/falha NVIDIA retorna lista vazia. |
| API/desktop | resources_api.py, ResourcesPanel.tsx, main.tsx | Guardian com epoch antes/depois da coleta, cache GPU 5s (#123), polling sem sobreposição no painel e suspensão quando oculto. |
| Admissão | resources.py: admit; intelligence.py, agents_api.py | RAM disponível mínima de 512 MiB, desconhecida rejeitada; sem reserva global nesse predicado. |
| Roteamento | model_router.py: hardware_budget/route; #19/#57/#64 | Estimativas RAM/VRAM e margens, não garantem alocação ou dispositivo real. |
| Distribuição | compute_api.py; #32 | Benchmark sintético fixo em nó autorizado; não é inferência distribuída. |
| Testes físicos | #43 e #123 | RTX 2050, Intel iGPU/NPU, recuperação e desempenho precisam de comprovação no Linux alvo; resultados históricos não certificam baseline. |

### Achados e ações obrigatórias

- [ ] **A07-01 (alta prioridade, admissão):** admit verifica exclusivamente RAM >=512 MiB; mesmo com disco livre zero o predicado aceita. O escopo original exigia RAM, logo é uma lacuna para o gate atual e não uma violação daquele requisito. Introduzir admissão por tipo de operação, incluindo espaço no volume de dados e temporários, inodes, estimativa de escrita e margens configuradas; não bloquear operações somente leitura sem justificativa. Testar ENOSPC, recuperação e preservação dos dados, sem limpeza automática do ambiente do usuário.
- [ ] **A07-02 (alta prioridade, concorrência):** amostras pontuais e orçamentos estimados não reservam recursos entre chat, agentes, embeddings, backup, Developer e outros processos. Auditar semáforos, quotas e fronteiras entre perfis; implementar orçamento compartilhado e liberação em cancelamento/falha/restart, com limites compatíveis com cgroups/host. Integrar #64/#121/#63/#86; não duplicar gerenciadores. Validar ausência de OOM, starvation e bloqueio da UI com carga simultânea.
- [ ] **A07-03 (telemetria):** gpu_snapshot retorna [] tanto para ausência como erro, e parser não verifica faixas de total/used/utilização; snapshot não inclui swap, tmpfs, inodes, pressão de memória, limites cgroup, temperatura, nem métricas por processo. Diferenciar desconhecido/ausente/falha/amostra obsoleta, validar faixas e amostrar fontes Linux de modo limitado. Cobertura de Intel/AMD/NPU conforme hardware real; não inferir capacidade a partir de driver instalado. Medir RTX 2050 e Intel no ambiente alvo (#43, #93).
- [ ] **A07-04 (degradação adaptativa):** main.tsx trata RAM desconhecida como proporção 1 e carga desconhecida como 0 na escolha do nível de animação; erro de IPC já reduz escala. Avaliar fallback conservador para dados ausentes, histerese e compartilhamento de amostras entre painel de recursos e espectro; preservar opção global de desativar animações e DA-001. Testar ocultação, retorno, amostras inválidas e uso prolongado.
- [ ] **A07-05 (dimensionamento):** #19 usa estimativas declaradas de RAM/VRAM e maior GPU individual; #64 amplia provedores e benchmarks. Não confundir modelo recomendado com alocação efetiva, consumo máximo, capacidade de contexto ou offload garantido. Medir pico por workload e digest, registrar dispositivo efetivo e recusar ou degradar explicitamente quando necessário; não alterar driver, matar processos alheios ou reduzir segurança para liberar recursos.
- [ ] **A07-06 (estabilidade e documentação):** docs/architecture/resources-v0.7.md ainda descreve admissão como planejada, embora admit exista. Atualizar descrição após reconciliação. Testar telemetria lenta/indisponível, disco/tmpfs cheio, RAM/VRAM sob pressão, reinício, concorrência e resistência prolongada conforme risco. Manter #32 separado para aceitação distribuída, sem alegar execução distribuída geral.

### Evidência executada e limites

Reprodução isolada do predicado de admissão com quatro snapshots sintéticos (não importação do módulo integral): RAM desconhecida negada; 511 MiB negados; 512 MiB admitidos; 512 MiB com disco livre zero admitidos. 4/4 asserções confirmaram o comportamento previsto da lógica. Não foi realizado teste de esgotamento de disco real ou medição de hardware. test_resources.py inspecionado: snapshot, limiar RAM, GPU ausente, cache e revogação durante coleta. #123 registra 487 testes backend/32 frontend aprovados no checkout histórico; não reutilizar como aprovação deste SHA.

Blobs: resources.py 562223d7d30c6279c1e1c764593aedb5525bf35c; resources_api.py 678d5967420ca58bccd8ca267b836c5ab6689382; test_resources.py 54b8c97ca0c660e8b5a796a384606fdd22e59a29; ResourcesPanel.tsx a456308b5b0909d65b20ead140de2e34fd9c16fe; model_router.py 75159787ff5974fc31315f6a43617155916dd510; compute_api.py ffe6a590cd85194233e30bebb6acf8b333e7f7c6.

**Parecer:** monitoramento original presente, admissão básica confirmada por reprodução isolada; proteção integrada contra sobrecarga ainda não homologada. Seis achados registrados. Sem alteração operacional, teste físico ou merge. Próxima etapa: Integration v0.8.0 (#10).


## 16. Auditoria 08 — Integration v0.8.0 (#10)

**Data:** 03/12/2026. **Baseline:** [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be), master. **Origem:** #10, merge 3f6697ed0600b20431c99301a0ba2998bc030575. Inspeção estática de código, contratos SDK e testes; nenhum teste novo ou conexão externa executados nesta rodada.

| Requisito | Rastreabilidade | Estado |
|---|---|---|
| Registro persistente e desativação por padrão | integrations.py: Manifest, Registry | Metadados persistem; habilitação reinicia desativada. Limite de 100 incluindo builtin; somente memory-search pode ser ativado. |
| Invocação builtin | Registry.invoke, integrations_api.py | Allowlist, Guardian e busca local de até cinco memórias. Revalidar autorização e revogação na divulgação do resultado. |
| HTTPS externo | integration_transport.py, external_integrations.py | Endpoint GitHub fixo, confirmação estrita, aprovação por endpoint/consumidor, TLS padrão, sem proxy/redirecionamento, timeout global 10s e resposta máxima de 64 KiB. |
| Credenciais | integration_credentials.py, #123 | Arquivo regular privado, proprietário correto, link único, sem symlink, entrada limitada. Validar permissões efetivas e ausência de segredos em logs. |
| MCP | mcp_adapter.py | Inicialização, versão fixa 2025-03-26, notificação initialized e tools/list com allowlist. Sem API pública, tools/call, stdio, SSE ou sessão stateful. Não certificar suporte MCP geral. |
| SDK | packages/sdk/integrations/manifest.schema.json e README.md | Contrato inicial de registro e rotas locais; não é SDK de execução isolada. |
| Desktop | IntegrationPanel.tsx, system.rs: backend_integrations | Lista, ativação/desativação do builtin, consulta de memória e GitHub confirmada. Sem gerenciamento completo do ciclo de vida de plugins. |
| Sandbox | #40; isolation.py | Probe Bubblewrap fixo não comprova isolamento de plugins. Execução de terceiros continua bloqueada, conforme escopo aprovado da #10. |

### Achados e ações obrigatórias

- [ ] **A08-01 (alta prioridade, revogação):** Registry.invoke usa lock do registro e chama guardian.require antes de memory.search, mas não verifica epoch/stop após a leitura. Rotas list/register/toggle também não apresentam revalidação explícita após a operação. Testar interleaving de stop/revogação e desligamento do plugin durante consulta, divulgação e mutações; preservar ordem de locks, sem deadlocks. Não declarar vazamento ou bypass observado; alinhar A04/A03.
- [ ] **A08-02 (alta prioridade, isolamento):** #40 permanece aberta e seu diff consultado contém documentação e alterações de telemetria/credenciais/visual, não comprova runtime de terceiros. Manter execução externa desabilitada até sandbox real, limites CPU/RAM/disco/processos, isolamento de rede/segredos, encerramento de subprocessos, revogação e testes negativos no Linux alvo. Não incorporar Goose/OpenCode/Aider ou outros runtimes sem revisão e autorização.
- [ ] **A08-03 (ciclo de vida e capacidade):** Registry limita a 100 entradas incluindo builtin, mas não oferece remoção, atualização versionada, paginação ou limpeza de manifests. API e UI não têm ciclo de vida completo. Após 99 cadastros externos válidos, o registro recusa novas entradas até manutenção fora do contrato disponível. Avaliar remoção/atualização autorizada, limites, conflitos, recuperação e migração; tratar manifests externos como metadados, não como autorização de execução.
- [ ] **A08-04 (MCP/contratos):** adapter aceita apenas versão e transporte documentados; _request valida envelope/id/result, mas tools/list retorna result sem validação estrutural específica de ferramentas; json.loads não rejeita explicitamente chaves duplicadas. Testar respostas inválidas/ambíguas, limites, reconexão e revogação entre handshake e listagem. Qualquer extensão MCP deve ser escopo separado, com allowlist de operações, aprovação por método e argumentos quando houver efeitos, sem execução automática de ferramentas desconhecidas.
- [ ] **A08-05 (rede e privacidade):** transporte rejeita redirects/proxy e URLs de argumentos, mas confirmação do cliente local não constitui atestado humano independente; aprovação por endpoint não substitui escopo de método/payload em integrações futuras. Verificar egress em modos offline/private, revogação enquanto conecta/recebe, concorrência/orçamento global, logs saneados e tratamento seguro de respostas não confiáveis. Não alterar configurações de rede nem enviar credenciais em testes. Validar GitHub em fixture controlada antes de ensaio externo explicitamente autorizado.
- [ ] **A08-06 (UX/SDK e regressão):** UI pode apresentar falha genérica caso listagem falhe após toggle/invoke bem-sucedido; separar confirmação da operação e refresh. Verificar contrato SDK/registro para IDs/versões inválidos, capacidade e compatibilidade; registrar limites MCP e status de plugins externos. Reexecutar smoke Tauri, API autenticada, integração TLS local com SDK MCP, cancelamento e timeout no mesmo SHA final; não transformar documentação histórica em certificação atual.

### Evidências e limites

test_integrations.py contém testes de desativação, schema/registro, URLs inválidas, persistência, credenciais, aprovação única, escopo, limite de resposta, revogação e GitHub simulado. test_mcp.py cobre handshake e rejeições; test_mcp_https.py cobre interoperabilidade com SDK oficial em TLS loopback. Testes inspecionados, não executados. #10 registra 69 testes backend e seis checks aprovados historicamente em 76d265e, além de smoke nativo histórico em fb3e24c; não comprovam o baseline atual.

Blobs: integrations.py 92fdd26a4a3c19e401258edbfe5ca3862110c65f; integrations_api.py ee0122bd867dd2b81605450b8521671cb83efaa1; integration_transport.py 7eae4ae0479bad618b49bbf59e27afad0e1a3836; integration_credentials.py fe78f844698aacc1500045c09df215dacb6fda65; external_integrations.py ea3940f650de3c92522c627acf33243e0bde60eb; mcp_adapter.py cc7e98eff13831a3dcb0985b24b9f83a72ab83d9; manifest.schema.json 686e6220b25d4463476346132483285799fa1aae; IntegrationPanel.tsx 11e1dc61dc949f9b2d692c2dafcbaa5a1c59ceae.

**Parecer:** escopo original limitado presente no código; seis achados de consolidação registrados. MCP geral e execução de terceiros não foram prometidos como concluídos na #10; #40 segue dependência de isolamento. Não homologada no SHA atual. Nenhum patch operacional, novo teste, tráfego externo ou merge realizado. Próxima etapa: Beta v0.9.0 (#11).


## 17. Auditoria 09 — Beta v0.9.0 (#11)

**Data:** 03/12/2026. **Baseline:** [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be), master. **Origem:** #11, merge cfecf01cc00329e1f06e0078a81b143a98bafcb7. Inspeção estática de implementação, scripts e testes; reprodução isolada de publicação com SQLite real, sem suite integral.

| Requisito | Evidência | Estado |
|---|---|---|
| Backup consistente | database_backup.py, copy_database | API SQLite, staging no volume de destino, integridade, schema, chmod 0600, fsync, publicação por link exclusivo; ambiguidade de falha pós-publicação A09-01. |
| Recuperação e WAL | test_database_backup.py | Testes de transação confirmada/não confirmada, escritor abrupto, destino existente, timeout, API em XDG separado e marcador Guardian. Inspecionados, não executados. |
| Migrações | schema.py | Schema atual 10, migrações 1–9, transação e verificação de objetos; guia de recuperação descreve apenas schema 3. |
| Validação local | scripts/validate-foundation.sh | Backend pytest, frontend testes/build, opção native com Rust e Tauri; caminhos sem locks e instalação auxiliar não congelada; não cobre hardware real. |
| Smoke nativo | apps/desktop/smoke_native.py | XDG temporário, backend e WebDriver, saúde autenticada, UI, módulos e workspace; porta fixa 8765 e readiness limitada; execução atual pendente. |
| CI | runs 46900963071 e 46900963267 | Falha em ambos no baseline, confirmada novamente nesta rodada. #12 registra bloqueio histórico de faturamento/limite; não confirma causa dos runs atuais sem logs. |
| Instalação/rollback | docs/guides/mvp-installation-recovery.md; #118 | Guia e build assistido presentes; launcher conjunto em PR aberta, ainda não homologado. Backup SQLite não cobre todo estado de aplicativo. |
| Offline/desempenho | docs/architecture/beta-v0.9.md | Gates descritos; evidência de egress, Ollama/NVIDIA reais e resistência final baseada em risco pendentes no SHA final. |

### Achados e ações obrigatórias

- [ ] **A09-01 (alta prioridade, recuperação):** copy_database publica por os.link e só então sincroniza o diretório com fsync. Se fsync falha após link, a função propaga OSError mas destino permanece visível; nova tentativa ao mesmo destino encontra FileExistsError. Reprodução isolada do trecho de publicação, com banco SQLite sintético e falha fsync injetada: erro=True, destino_existe=True, integrity_check=ok e dado preservado. Não comprova durabilidade após queda de energia nem execução integral do módulo. Distinguir publicação concluída de durabilidade não confirmada; inspecionar/recuperar o destino sem sobrescrever ou apagar arquivos alheios, usar recibo/estado idempotente e testar falhas pré/pós-link, fsync, ENOSPC e revogação. Não repetir automaticamente publicação de backup em estado ambíguo.
- [ ] **A09-02 (alta prioridade, migração/recovery):** schema.py cria arquivo antes da transação de inicialização; testar interrupção entre criação e commit, banco vazio resultante e recuperação explícita sem substituir banco existente. copy_database aceita versões históricas, mas somente versão corrente recebe check_current_objects; validar snapshots de todas as versões suportadas, migração integral, schema incompatível, rollback, marcador Guardian e integridade após crash. Atualizar guia que ainda indica schema 3; não migrar dados reais durante teste.
- [ ] **A09-03 (alta prioridade, isolamento de testes):** smoke_native usa XDG_DATA_HOME temporário, mas herda restante do ambiente; porta backend fixa 8765 e portas WebDriver reservadas e liberadas antes do bind. Testar colisão de porta, ambientes XDG_CONFIG_HOME/XDG_CACHE_HOME e configurações de sessão herdadas, limpeza de processos descendentes e execução repetida sem interferir na instalação real. Não presumir isolamento completo; conciliar launcher #118. Readiness e regressão de erros WebDriver precisam de evidência no host.
- [ ] **A09-04 (alta prioridade, CI/reprodutibilidade):** validate-foundation.sh permite fallback sem lockfiles e instala selenium por faixa; não exige ambiente sem rede nem compara todos os locks antes/depois. Reconciliar com preflight/build_linux e CI, exigir locks em gate, fixar auxiliares e distinguir preparação autorizada de execução offline. Diagnosticar workflows atuais, recuperar logs/checks e validar o mesmo SHA; não contornar regras obrigatórias.
- [ ] **A09-05 (alta prioridade, cobertura):** suites/smoke não comprovam chat Ollama real, interrupção de geração, egress, uso de NVIDIA/Intel, concorrência e estabilidade prolongada. Executar matriz de #129, incluindo instalação limpa, atualização, backup/restauração, falhas, 20 ciclos de lifecycle, resistência do candidato conforme risco, com evidências e limites. Não confundir smoke Xvfb com homologação física.
- [ ] **A09-06 (documentação e recuperação integral):** guia declara estágio candidato e compatibilidade schema 3, enquanto README oficial descreve Foundation e schema atual é 10. Atualizar somente após validar migrações e release; registrar separação de SQLite, tokens, vault, histórico localStorage e configurações. Inventariar backup/restauração de todos os estados autorizados, sem publicar segredos ou afirmar backup integral. #118 aberto: validar start/stop conjunto e recuperação no host.

### Evidência executada e limites

Teste isolado em diretório temporário: SQLite com uma linha sintética; reprodução do trecho os.link -> os.open(directory) -> os.fsync(directory) -> os.close, com OSError injetado em fsync; asserções confirmaram erro, destino existente, integrity_check ok e dado preservado. Nenhuma falha de disco real ou banco do usuário utilizado. Não executado o módulo integral, a suíte oficial, build, smoke ou CI nesta rodada.

Blobs consultados: database_backup.py 0c1a85bf529e7cc85d3116997586fd004d819d62; test_database_backup.py faa89690597c56ddb35aebb1a0c9db13280c1b78; schema.py 61a6fe94777791685fbe588d8f66cafa98c74d6e; validate-foundation.sh 4a9995cb5bf367845fd176244ef828f2ae12024a; smoke_native.py 6a35208e4b884cfc2f2b57cf00064c94f291fb15; beta-v0.9.md 96bed2c74d1dfe14c4d2ddc9e3e0334597334dc2; guia mvp-installation-recovery.md 61d16d30eee76ac45b3e0b1b32d773ad7c910082. #11 registra aprovação histórica de 77 testes e smoke em revisões anteriores; não certifica master atual. Workflows [Foundation](https://github.com/jej3zin/NEXUS/actions/runs/46900963071) e [validation](https://github.com/jej3zin/NEXUS/actions/runs/46900963267) com falha.

**Parecer:** implementação original de backup e validação presente, não homologada. Um cenário de falha pós-publicação reproduzido isoladamente e seis achados registrados. Nenhuma alteração operacional ou merge. Próxima etapa: MVP v1.0.0 (#12).


## 18. Auditoria 10 — MVP Foundation v1.0.0 (#12)

**Data:** 03/12/2026. **Baseline:** [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be), master. **Origem:** #12, merge 6f9f408948cb77dc2233067816d132213092878a. Inspeção estática e execução isolada dos arquivos exatos de preflight/testes, com hashes Git conferidos.

| Requisito | Evidência | Estado |
|---|---|---|
| Metadados e locks | release_preflight.py; quatro manifests, três locks, versões runtime/health | Preflight estrutural presente; não equivale a resolução ou build congelado. |
| Preflight | test_release_preflight.py | 6/6 testes originais passaram em fixture temporária; dois casos adicionais demonstram limitações. |
| Build Linux | build_linux.sh | Sem root, Node 22, Python >=3.12, locks rastreados, cache offline por padrão e verificação de alterações; não é isolamento de rede ou instalador. |
| CI | nexus-foundation.yml, nexus-release-prerequisites.yml | Workflows versionados; falhas do baseline permanecem bloqueantes, ver auditoria Beta. |
| Segurança e dados | schema.py, database_backup.py, Guardian | Migrações e backups evoluíram; aceitação das etapas 01–09 pendente. |
| Release | docs/architecture/mvp-v1.0.md; docs/releases/v1.0.0-draft.md | Gates e notas históricas presentes; publicação e aprovação de tag não certificadas por merge. |
| UX e operação | DA-001 e evoluções posteriores, #118 | Design oficial e lifecycle precisam de validação integrada no candidato; não assumir aceite pelo preflight. |

### Achados obrigatórios

- [ ] **A10-01 (defeito reproduzido, preflight):** o regex de health.ts aceita uma ocorrência em comentário, mesmo que a função retorne true para qualquer resposta. Em fixture isolada, substituição do health.ts por comentário com versão correta e função incondicional retornou inspect(root)==[]. Usar verificação semântica/AST e testes executáveis do contrato, incluindo ausência, tipo inválido e versão divergente. O teste não indica que health.ts real esteja adulterado.
- [ ] **A10-02 (defeito reproduzido, lock):** isinstance(..., int) aceita bool em Python; package-lock com lockfileVersion=true e versão raiz correta passa inspect(root). Rejeitar boolean e versões de formato não suportadas, validar estrutura mínima e manter validação de resolução pelo gerenciador. Preflight continua sendo gate estrutural, não certificação de dependências.
- [ ] **A10-03 (CI):** workflow de release filtra manifests, locks e scripts, mas omite paths apps/backend/nexus/main.py e apps/desktop/src/health.ts, embora o preflight examine ambos; push limitado a branch histórica. Alterações apenas nesses arquivos podem não disparar esse gate por paths. Reconciliar workflows para candidato e master; exigir locks e remover fallback livre do caminho de release, fixar auxiliares, verificar todos os locks e regras obrigatórias. Causa da falha atual de CI não confirmada; diagnóstico histórico de faturamento em #12 não prova causa atual.
- [ ] **A10-04 (build reproduzível):** build_linux exige locks limpos, mas não exige árvore de código limpa nem registra SHA/identidade de artefatos por si; versões de uv, toolchain, dependências do sistema e selenium não congeladas integralmente. Validar build em checkout isolado, com manifesto de toolchains, hashes de artefatos e rede efetivamente isolada, revisão de dependências e licenças. Não confundir cache offline com sandbox.
- [ ] **A10-05 (documentação/versionamento):** arquitetura MVP ainda indica schema 1, guia indica schema 3 e schema atual é 10. Preflight TARGET fixo em 1.0.0; distinguir versão de empacotamento, versão de API/schema e versões de capacidades v1.x; não alterar automaticamente números nem compatibilidade. Atualizar documentação e notas conforme evidência final, sem anunciar publicação.
- [ ] **A10-06 (certificação):** os gates de #2–#12 não estão integralmente comprovados no SHA atual. Reconciliar achados das auditorias 01–10 com #129 e PRs existentes, corrigir código em branches adequadas, executar regressão integrada, instalação/rollback, isolamento offline, testes físicos e resistência final baseada em risco; aprovação independente antes de tag/distribuição. Não promover por merge histórico.

### Evidência executada

Arquivos copiados exatamente do GitHub em diretório temporário, verificados com git hash-object: release_preflight.py ed628a460f7a218ecffc9a0abf71dcc035af5680; test_release_preflight.py 2d4280a090d3a5bcc5dd8620efc56029c778c727. Python 3.13.5 (não 3.12 alvo), python -m unittest -v: 6 testes, 0.022s, OK. Dois casos adicionais confirmados: comment_only_health_contract_accepted=True e boolean_lock_version_accepted=True. Fixtures sintéticas, não alteração de produção. Build Linux, checkout integral, Tauri e CI não executados nesta rodada.

Blobs adicionais: build_linux.sh 694785bec6da463362c7b01bfa6b6e6f761c8660; nexus-release-prerequisites.yml 11e26838f32883cbf1f1afbfba3b84cd0729b1bb; nexus-foundation.yml 034a2122dcd7b3969ca603ea2ce78810a1271941; mvp-v1.0.md e5fdae62fd3120bb6284ef857ee728e00a04d873; v1.0.0-draft.md b4a64ebe785fb8761adb3dd2e37bbf68bb76f257.

### Fechamento do inventário inicial

10/10 etapas iniciais (v0.1.0–v1.0.0) auditadas inicialmente, não 10/10 homologadas. Nenhum gate G1–G8 é encerrado apenas pelo registro documental. Priorizar defeitos e segurança transversal; manter pendências abertas até testes no candidato integrado. Próxima etapa: Research & Learning v1.1.0 (#13), seguida das demais v1.x, antes da consolidação final. Nenhum código operacional alterado, tag, publicação ou merge efetuado.


## 19. Auditoria 11 — Research & Learning v1.1.0 (#13)

**Data:** 03/12/2026. **Baseline:** [5574f543](https://github.com/jej3zin/NEXUS/commit/5574f54302ee5ef5d9635f9e4ae696be86fb54be), master. **Origem:** #13, merge 63251cd09adcc8d172ef3b1fe9cb91d7649f9ee9. Inspeção estática e reprodução isolada da persistência de evidências em SQLite; sem rede externa.

| Requisito | Evidência | Estado |
|---|---|---|
| Pesquisa pública delimitada | research.py: validate/capture | GitHub anônimo, commit e caminho explícitos, verificação de repositório público, diretórios e blob regular UTF-8 até 24.000 bytes. |
| Integridade e fontes | decode_blob, evidence_source | SHA-1 do objeto blob e SHA-256 dos bytes calculados; associação commit/árvore fornecida pela API autenticada por TLS, não reconstituição criptográfica independente do commit/árvore. |
| Planejamento e orçamento | plan_files, execute_plan | Até três caminhos, 21 GETs, 120s por plano; 75s por captura; confirmação estrita e epoch. |
| Documentação | DOCUMENTS, capture_document | Três fontes predefinidas, sem URL livre, digest por captura. |
| Análise estrutural | research_analysis.py | AST Python, heurísticas lexicais e extração de texto HTML; não executa conteúdo e não constitui auditoria semântica ou completa de código. |
| Aprendizado | ResearchEngine.propose, LearningStore | Resumo humano, confiança inicial zero, revisão obrigatória. Exclusão da evidência não apaga propostas anteriores. |
| Desktop/API | ResearchPanel.tsx, research_api.py | Captura, plano, consulta, análise, proposta e exclusão; interrupção parcial não dispõe de recibo de execução persistente. |
| Validação | test_research.py; registros #13 | Casos de integridade, autorização, orçamento, revogação e API presentes. Histórico de 119 backend/2 frontend e build Vite em 3adf7c3, não certifica baseline. |

### Achados e ações obrigatórias

- [ ] **A11-01 (defeito de eficiência reproduzido isoladamente):** ResearchStore.save gera UUID novo e verifica somente quantidade total antes de INSERT. Não há deduplicação explícita por fonte/revisão/caminho/digest. Em fixture SQLite mínima, 100 inserções da mesma evidência ocuparam todas as vagas, embora houvesse apenas um digest distinto; a 101ª inserção foi rejeitada. Reutilizar evidência idêntica por chave canônica e distinguir captura nova de referência já existente; preservar fontes distintas e histórico de revisão. Testar repetição, concorrência, limite e falha após commit.
- [ ] **A11-02 (continuidade):** execute_plan devolve IDs somente quando todo plano conclui; resultados parciais permanecem em SQLite, mas a API devolve erro genérico e não há recibo por plano/arquivo nem checkpoint. Nova confirmação pode repetir capturas e consumir quota (A11-01). Registrar plano, estado, orçamento consumido, identidade de resultados e retomada explícita; revalidar autorização/epoch sem ampliar escopo. Reconciliar #113/#122 e #106 sem duplicar mecanismos de execução.
- [ ] **A11-03 (capacidade):** transporte integrado limita resposta a 64 KiB, inclusive árvore GitHub; árvore truncada é recusada. Limites de 4 componentes, 24.000 bytes, 100 registros, três caminhos e catálogo de três documentos tornam pesquisa geral/repositórios extensos fora do escopo atual. Não remover limites por conveniência; projetar paginação/descoberta delimitada, análise incremental e orçamento por operação com autorização explícita. Testar limites, arquivos grandes e repositórios com árvores extensas sem baixar código arbitrário.
- [ ] **A11-04 (alta prioridade, revogação e privacidade):** capture verifica epoch antes de save; Guardian stop pode mudar epoch sem aguardar guardian.lock. Testar interleaving antes da publicação SQLite, análise, leitura e proposta (rotas read/analyze só autorizam antes da leitura); assegurar contrato de revogação transversal A04/A06. Testar egress offline/private, nenhuma credencial enviada, timeout, concorrência e resposta não confiável. Não alegar bypass ou vazamento comprovado.
- [ ] **A11-05 (procedência e licenças):** metadata.license descreve licença declarada pelo repositório no momento da consulta, não necessariamente a revisão/arquivo específico. Análise associa arquivos de licença da mesma revisão por nome e deixa revisão humana obrigatória, sem determinar aplicação a subdiretórios ou compatibilidade jurídica. Preservar digest, evidência original, vínculo de proposta/revisão e estado contestado/excluído; não tratar aprovação de resumo como validação semântica ou autorização de incorporação de código. Reconciliar #121/#105/#106. Distinguir verificação de bytes e confiança no mapeamento retornado pelo provedor.
- [ ] **A11-06 (integração e validação):** agente master oferece proposta offline sem conferência determinística de escopo do objetivo (A05-02; #64 já trabalha correção). Não habilitar pesquisa desacompanhada, navegação geral ou execução remota por esta auditoria. Testar fluxo desktop/IPC/API, plano interrompido, revogação, armazenamento cheio, recuperação e promoção supervisionada; reexecutar smoke GitHub/documentação apenas com autorização e fixture segura, e regressão integral no candidato.

### Evidência executada e limites

Python/SQLite em memória, fixture sintética mínima reproduzindo o predicado de capacidade e INSERT com UUID do ResearchStore.save; **3 asserções passaram**: 100 registros, um digest distinto, inserção 101 rejeitada. Não importado o módulo integral; não usado banco real, rede ou credenciais. Testes oficiais inspecionados, não executados nesta etapa.

Blobs: research.py 0220fbc05885050f5d4c3298f34699450b6f3498; research_api.py 0973eea0d3ada7c489953dbe370ef746c7cff8ee; research_analysis.py e99028faef470e2328314b2c05037513e812a6e6; ResearchPanel.tsx 32fb28b3334827721dda3d6bb77721e246694150; test_research.py 67c61e5da0c404e76165e8a2a7b07ae197d44d3d.

**Parecer:** escopo delimitado original presente, seis achados de consolidação registrados, um comportamento de duplicação reproduzido isoladamente. Não homologada. Nenhuma alteração operacional ou merge. Próxima etapa: Skills Evolution v1.2.0 (#14).


## 20. Auditoria 12 — Skills Evolution v1.2.0 (#14)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #14, merge a0bac3fcb7808135332bd457b44f9e338c6d88e7. Inspeção estática.

| Requisito | Evidência | Estado |
|---|---|---|
| Catálogo, versões e origem | skills.py: propose/row | UUID e digest de aprendizado aprovado; 100 versões totais. |
| Avaliação e revisão | validate/review/compare | Fixtures fixas e específicas, memória simulada, confirmação explícita. |
| Ativação e rollback | activate/deactivate | Versão aprovada, revisão persistente, dependências fixadas. |
| Execução e composição | dependencies/pipeline/run | Cinco operações fixas, até três transformações folha, Guardian e revalidação. |
| Agentes | discover/agent_tools.py | Descoberta até 20, sem gestão de ciclo de vida. |
| Sugestão | skill_suggestions.py | Prévia sem escrita, 16KiB/45s, sem ferramentas. Localidade do modelo não confirmada. |
| Desktop/API | SkillsPanel.tsx, skills_api.py | Gestão supervisionada e execução; depende da listagem Learning. |

- [ ] **A12-01 (alta, privacidade):** suggest verifica nome em models(), sem rejeição cloud ou metadados remote_host/remote_model antes de enviar até 2000 caracteres de aprendizado. Loopback não garante execução local. #64 consultada em b2fdf72 mantém mesmo blob de skill_suggestions.py. Integrar identidade/digest/localidade comum e validar resposta do modelo; testar aliases, revogação, egress, envelope incorreto. Nenhum vazamento demonstrado.
- [ ] **A12-02 (capacidade):** limite de 100 inclui versões rejeitadas e não existe fluxo de arquivamento. Após 100 versões, novas propostas são recusadas, mesmo sem nenhuma aprovada. Validar retenção revisada sem perder referências, histórico ou monotonicidade, não eliminar versões ativas/fixadas.
- [ ] **A12-03 (procedência):** digest de aprendizado é registrado na proposta, mas validade da fonte não é reconsultada explicitamente na validação, aprovação, ativação ou execução. Integrar contestação e obsolescência com #105/#106/#121; reavaliar dependências sem autoaprovação.
- [ ] **A12-04 (concorrência):** revisão de ativação global invalida execução mesmo se mudar outra habilidade. Avaliar granularidade sem enfraquecer revogação; testar stop durante transações de gestão e devolução de resultado, concorrência SQLite, prazo de 1s e ausência de deadlock. Não afirmar bypass demonstrado.
- [ ] **A12-05 (qualidade):** fixtures determinísticas não demonstram competência semântica; comparação usa fixtures do candidato. Criar critérios independentes, negativos, Unicode (expansão upper/lower), limites, conjunto congelado e evidências de desempenho. Integrar #110, sem promover NX por fixtures apenas.
- [ ] **A12-06 (UX e descoberta):** discover retorna primeiras 20 por slug, listagem Learning limita 100 (A06-01); verificar seleção das versões e origens, paginação/descoberta autorizada, dependências indisponíveis, comunicação de resultado e falha pós-mudança. Reconciliar #64 e testes reais Ollama/Tauri.

**Evidências:** skills.py ee234598863af572b7cbdd50d8922a7e1dfd14bc; skills_api.py 685eb8c53993d532a9401b2c259477e7d4c8d1f2; skill_suggestions.py 6633fa3604f6a0f91ed51953c3db3814bd306331; test_skills.py d53ffa509a7ad5b85e09176e3fec231ec2e50d51; test_skill_suggestions.py 6cd25a2b7e2dbad7f3a36ae1cfd95aa8a0b6771d; SkillsPanel.tsx d912fa9354d8530e798cdaa7085d6648d882115e. Testes existentes inspecionados, não executados. #14 registra 150 backend/2 frontend e build histórico em bb72f61, não certifica baseline.

**Parecer:** seis achados, escopo declarativo original presente, não homologado. Sem novo teste executado, alteração operacional ou merge. Próxima etapa: Strategic Planning v1.3.0 (#15).


## 21. Auditoria 13 — Strategic Planning v1.3.0 (#15)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #15, merge 8ac62ccb34fe35af4655c388e89d2fbfd7111bf0. Inspeção estática; testes existentes inspecionados, não executados.

| Requisito | Evidência | Estado |
|---|---|---|
| Grafos, objetivos, dependências | projects.py: validate_graph/create | SQLite, validação de DAG e critérios, até 50 projetos/30 tarefas. |
| Prévia estratégica | project_planning.py: preview | JSON validado, catálogo ativo, alternativas/riscos/hipóteses/marcos; sem persistência ou execução. Timeout atual 300s, leitura 240s, 64 KiB. |
| Execução e aprovação | _run, finish, batch | Manual, skill, agente consultivo determinístico; máximo 2 tentativas/tarefa, orçamento do projeto, lote sequencial até 3; resultado aguarda aceite. |
| Controle e revisão | transition, reconcile, checkpoint | Pausa, retomada, cancelamento e retry explícitos; revisão vinculada a checkpoint, preserva predecessor. |
| Colaboração | accepted_agent_inputs, collaborations | Encaminhamento de resultados aceitos entre especialistas; não comprova execução paralela ou autonomia geral. |
| API e desktop | projects_api.py, ProjectsPanel.tsx | Operações com confirmação; editor inicial JSON, revisão de checkpoints em #122. |

### Achados

- [ ] **A13-01 (alta, concorrência e recuperação):** _run verifica execução ativa, projeto, estado e orçamento antes de BEGIN IMMEDIATE; construtor marca claims running como interrompidos em reinício. Lock em processo e backend único reduzem risco, mas não garantem segurança entre processos/instâncias. #122 (714e4703f2be4a428c6338098b95c2c2953fb83e) registra correção por reserva transacional e proteção de claims; reconciliar sem duplicar. Testar disputa de duas instâncias, restart, falha de escrita, revogação e orçamento.
- [ ] **A13-02 (alta, privacidade):** preview envia objetivo, feedback, catálogo e cognição após verificar apenas nome no catálogo models(), sem verificar remote_host/remote_model. #64 (b2fdf72) integra seleção dinâmica/identidade na rota automática e validação de resposta; verificar também o caminho manual. Unificar gate local de A02/A12, testar alias remoto e ausência de egress; nenhum vazamento demonstrado.
- [ ] **A13-03 (continuidade):** resume/reconcile no master recebem confirmação booleana sem checkpoint esperado na requisição; mudança entre consulta e ação não é detectada por essa confirmação. #122 registra checkpoint explícito e comparação transacional, incluindo instância/epoch e tentativa por tarefa; validar integração UI/API, replay, mudança de revisão e resposta perdida. Não iniciar retry automaticamente.
- [ ] **A13-04 (limites e cancelamento):** deadline de 5s em _run verifica saída após execução, não preempção rígida; lote não é transação única e resultados anteriores podem permanecer. Preservar estado/resultados parciais, apresentar orçamento consumido e motivos, testar latência, interrupção, revogação, falha pós-claim e retorno de recursos. Não ampliar execução para efeitos externos sem contrato idempotente.
- [ ] **A13-05 (catálogo e escala):** check_contracts depende das primeiras 20 habilidades retornadas por discover; 50 projetos totais incluem estados terminais. Limites deliberados, mas avaliar busca por identificador autorizado, arquivamento com preservação de dependências, paginação, feedback aprovado e rastreabilidade do conhecimento contestado. Reconciliar A06/A12, #105/#106.
- [ ] **A13-06 (qualidade e UX):** prévia estrutural não comprova qualidade estratégica; contratos atuais limitam execução a operações locais fixas e sugestões consultivas. Validar planos acíclicos, escopo objetivo, critérios mensuráveis, incerteza, qualidade do modelo real e revisão humana. Consolidar editor e feedback de ações, comparação, recuperação e testes E2E sem alegar scheduler, paralelismo ou execução Developer completa; alinhar #113/#122 e #64.

**Evidências:** projects.py e439ebd2b3236fa11eacb2371ab403c4c59868fc; projects_api.py 14725a1cc673fdd706462d029ee06f4524080a21; project_planning.py 2c187dc630cff90356ac989611db762c348f525a; test_projects.py 77687083edbaea95e394bc9e2c88eb3710aa310d; ProjectsPanel.tsx 8b5fb32fec4ebca47753881eb5edd34e050c8dd8. Histórico #15: 183 backend, 2 frontend e build Vite em 72ae66c; não certifica baseline. Não executados testes novos, build, Ollama ou alterações operacionais.

**Parecer:** seis achados registrados, escopo original delimitado presente, não homologado. Integrar #122 e #64 sem duplicar módulos. Nenhum merge. Próxima etapa: Cognition v1.4.0 (#16).


## 22. Auditoria 14 — Cognition Engine v1.4.0 (#16)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #16, merge 95e611d50b18bd8c94b91d29a20efd81c3b53903. Inspeção estática e duas reproduções isoladas, sem checkout completo.

| Requisito | Evidência | Estado |
|---|---|---|
| Evidências e contradições | cognition.py: evidence_report | Agrupa posições por identificador de afirmação; conflito explícito, não verificação semântica. |
| Causal e contrafactual | graph_order/evaluate/simulate | DAG binário até 24 nós, AND/OR/NOT e intervenção; abstenção por observação incompatível. |
| Probabilidades | estimate | Atualização bayesiana condicional a premissas, não confiança aprendida. |
| Abstração | cognition_logic.py: abstract | Taxonomia transitiva e abstenção por ausência ou conflito; sem resolução automática de exceções. |
| Casos revisados | cognition_store.py: save/get | Até 100 casos, links/digests de fontes, aprendizado aprovado e revalidação na leitura. |
| Previsões | forecast/resolve/scores, diagnostics | Até 500 registros, resolução única, Brier/ECE, mínimo 20 registros resolvidos. Sem calibração automática. |
| Proposta neural | cognition_neural.py | JSON validado pelo motor simbólico, 32 KiB/60s, sem ferramentas ou escrita automática. |
| Planner/API | planner_context, cognition_api.py | Diagnóstico condicional, confirmação e Guardian; não concede autorização de execução. |

### Achados e ações obrigatórias

- [ ] **A14-01 (alta, privacidade):** cognition_neural.propose verifica somente nome em models() antes de transmitir pergunta; não verifica metadados remote_host/remote_model, digest ou localidade efetiva. Unificar gate de provedores com A02/A12/A13 e #64, revalidar antes da transmissão e resultado, testar alias remoto, envelope e egress. Nenhum vazamento demonstrado.
- [ ] **A14-02 (precisão numérica):** estimate calcula p*a e (1-p)*b em float. Reprodução da expressão com p=a=1e-200 e b=0: denominador float zero, mas cálculo Decimal tem posterior 1 e evidência não nula. Caso extremo, não prova erro em probabilidades usuais. Utilizar cálculo numericamente estável e distinguir evidência impossível de underflow; testar extremos, limites e resultados não finitos.
- [ ] **A14-03 (qualidade da avaliação):** forecast não vincula identidade de evento independente, horizonte ou evidência de resolução; scores conta linhas resolvidas por coorte. Fixture SQLite mínima com 20 UUIDs/mesmo evento confirmou 20 linhas e apenas um evento distinto. O limiar atual mede registros, não independência; diagnóstico já declara calibrated=False e outcomes_user_asserted=True. Adicionar identidade/horizonte, procedência de resultado, política para duplicatas e correções auditadas; evitar viés retrospectivo/seletivo. Validar métricas, separação por coortes e amostra efetiva.
- [ ] **A14-04 (contradições e causalidade):** evidence_report agrupa IDs declarados, não detecta conflito entre textos equivalentes, datas ou fontes; abstract não trata exceções com prioridade; simulate depende de equações fornecidas, não descobre causalidade. Reconciliar #107/#119 (0048653953089133fe0623f50d6b35dbc275e1df) com posições e vigências humanas, preservando abstenção e origem. Não anunciar compreensão semântica ou prova de causalidade.
- [ ] **A14-05 (revogação e continuidade):** store.save/get/forecast/resolve/delete usam guardian.lock e require, mas sem revalidação explícita de epoch após cálculo/leitura/transação. Stop pode mudar epoch independentemente do lock; testar interleavings antes de publicação e resposta, sem alegar bypass. Fonte excluída/alterada invalida leitura de caso; oferecer estado revisável de fonte indisponível, não sobrescrever histórico nem conceder acesso. Alinhar #105/#121 e A04.
- [ ] **A14-06 (capacidade e integração):** limite 100 casos/500 previsões, sem arquivamento de previsões nem paginação de listing; scores realiza consultas separadas sem snapshot transacional explícito. Avaliar retenção, paginação, consistência de amostra e revisão de resultados. Planner recebe diagnóstico resumido; revalidar atualidade do caso, conflitos e riscos, sem autorização automática. Executar testes oficiais de cognição, API, Planner, Ollama real e desktop no candidato; integrar #106/#107/#110 sem duplicar motores.

### Evidência executada e limites

Python local: reprodução isolada da aritmética de estimate (float denominador=0; Decimal posterior=1), e SQLite em memória com tabela sintética cognition_forecasts, 20 registros resolvidos para um mesmo evento, consulta de scores reproduzida (20 linhas, um evento distinto). Asserções passaram. Não importado módulo integral nem usados dados reais, rede ou credenciais. Testes oficiais inspecionados, não executados nesta etapa. #16 relata 221 backend/2 frontend e build Vite em 6a57b81, não certifica baseline.

Blobs: cognition.py b5a438707f4b09d88ad88bfec9288ca88861e4da; cognition_logic.py 40024833367b0b472b1474e6b5f851095227021b; cognition_store.py e8abce209549c92f1b0c2604673afec9ed963221; cognition_neural.py 71649d3aa76673686c17683176ef39ced6c81630; cognition_api.py 9d3c8803b0fda0b9c886f9966b3b65ace98bb748; test_cognition_extended.py 30cdd72d874a40f79be55c8691e8ec4e94735a0f.

**Parecer:** núcleo simbólico/neural delimitado presente, seis achados registrados e duas reproduções isoladas. Não homologado. Nenhum patch operacional ou merge. Próxima etapa: Metacognition v1.5.0 (#17).


## 23. Auditoria 15 — Metacognition Engine v1.5.0 (#17)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #17, merge e7182f8dca6eecc2dc26deaad527293b6e3eb4cd. Inspeção estática e reprodução isolada de comparação literal.

| Requisito | Evidência | Estado |
|---|---|---|
| Atenção | metacognition.py: attention | Até 30 itens, orçamento 1000–7000 bytes por registro JSON, prioridade, contexto obrigatório, omissões e conflitos; não mede tokens ou relevância semântica. |
| Memória de trabalho | ReviewSessions | Até 12 sessões RAM, TTL absoluto 600s com purge lazy, epoch, descarte e limpeza no stop. Não equivale a apagamento seguro. |
| Autoavaliação | review_case, start/revise | Replay determinístico, até três rodadas, revisão desatualizada recusada, caso fixo. Consistência não comprova verdade. |
| Resultados | metacognition_results.py: compare/inspect_target | Presença literal e diagnóstico estrutural de snapshots autorizados; não verificação factual. |
| Crítica neural | metacognition_neural.py | Prévia JSON, 16 KiB/45s, sem ferramentas; localidade efetiva do modelo não confirmada. |
| Correção | ReviewSessions.correction, correction_status | Uma proposta por sessão, confiança zero, revisão humana; eficácia não verificada. |
| API/desktop | metacognition_api.py, guardian_api.py, MetacognitionPanel.tsx | Rotas de revisão, fontes revalidadas, controles e descarte; cópias de contexto na interface. |

### Achados e ações obrigatórias

- [ ] **A15-01 (alta, privacidade):** critique verifica somente nome em models() e envia objetivo/candidato ao Ollama loopback, sem confirmação de remote_host/remote_model, digest ou execução exclusivamente local. Unificar gate de localidade com A02/A12/A13/A14 e #64; testar modelos remotos/aliases, identidade de resposta, revogação e egress. Nenhum vazamento demonstrado.
- [ ] **A15-02 (qualidade, limitação reproduzida):** compare usa literal in texto; reprodução isolada Python com baseline 'A operação foi autorizada.', candidate 'A operação não foi autorizada.' e literal 'foi autorizada': baseline=True, candidate=True, regression_detected=False. O comportamento corresponde ao contrato literal documentado, não é erro de implementação desse contrato; é lacuna para autoavaliação semântica. Preservar indicação verified=False; integrar critérios executáveis, testes negativos, contradições, avaliação independente e evidências (#107/#110/#111).
- [ ] **A15-03 (atenção e incerteza):** attention conta bytes de registros individuais, sem overhead do envelope, tokens ou ranking de relevância; fonte é string declarada, não validação de evidência. start eleva risco por conflitos mas missing_sources não participa da regra; contexto pode estar selecionado sem evidência. revise aceita substituição de entradas mantendo caso fixo; revisar relação com objetivo, relevância e justificativa de omissões. Integrar #111/#105/#91 sem duplicar retrieval; testar orçamento, Unicode, dados hostis e fontes ausentes.
- [ ] **A15-04 (privacidade de sessão e revogação):** purge lazy mantém dados expirados até nova operação; stop limpa sessões backend, não cópias já entregues à UI. Painel permite limpar cópia local separadamente e informa expiração. Verificar TTL, limpeza em stop/encerramento, revogação durante leitura/correction, sincronização com UI e recuperação de sessão expirada. Não prometer apagamento físico de RAM/swap. Operações síncronas usam guardian.lock/require, sem revalidação explícita de epoch na publicação da proposta; testar interleavings conforme A04/A06.
- [ ] **A15-05 (procedência e idempotência):** correction_status identifica correções pelo kind e prefixo metacognition:, enquanto Learning master permite fonte declarada livremente; rótulo não comprova origem. correction grava proposta e depois marca correction_id em RAM, sem vínculo idempotente persistente. Testar falhas entre persistência e atualização, resposta perdida, sessão descartada e tentativas repetidas. Reconciliar A06/#105/#121, reservar origem interna e vincular revisão/diagnóstico sem armazenar contexto privado desnecessariamente.
- [ ] **A15-06 (aprendizado contínuo):** diagnóstico de snapshot e crítica avulsa não constituem monitoramento contínuo, autoaperfeiçoamento ou verificação da eficácia. #106 define ciclo baseado em evidências; #111 define contexto e consolidação. Integrar avaliações antes/depois, resultados negativos, feedback e revisão independente; manter limites de execução, sem loops automáticos ilimitados, autoaprovação ou alteração de permissões. Testar integração real com agentes, projetos, cognição, Learning, Developer e Tauri no candidato final.

### Evidências e limites

Executado Python local com expressão de comparação literal reproduzida isoladamente: dois testes de presença verdadeiros para afirmações opostas e nenhuma regressão detectada. Uma asserção confirmada; não importado módulo integral. Nenhum dado real, provedor ou rede utilizado. Testes oficiais consultados, não executados: atenção/omissão, conflitos, replay, TTL, epoch, revisão obsoleta, correção única, capacidade, diagnósticos, crítica simulada e fontes removidas. #17 registra 252 backend/2 frontend e build Vite em ea4b22f, histórico que não certifica baseline.

Blobs: metacognition.py 90923a64a964ccd2ae6bf264026baf0bb03231bb; metacognition_results.py c848656fd65f56d39baf5cf721743775c205c400; metacognition_neural.py 73aa02b13c3d153908b30ecd85156838f1dd0790; metacognition_api.py 587beae0e39d6a43beeb895288beae87f6e02d34; test_metacognition.py 0977f04854ef7e39fa3b570ef70bc2429530bf26; test_metacognition_extended.py 784b4eda5eca2e23eef79c1f4e8afed55b2e7754; MetacognitionPanel.tsx 04343decc17fcde4d3766638e76d6c4aa6107a89.

**Parecer:** autoavaliação funcional delimitada presente; seis achados, uma limitação reproduzida. Não homologado. Sem patch operacional, suíte integral, build ou merge. Próxima etapa: Advanced Memory v1.6.0 (#18).


## 24. Auditoria 16 — Advanced Memory v1.6.0 (#18)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #18, merge 33eba41b949d5627da74f4fc25a9d84e2d4cec5e. Inspeção estática e reprodução das consultas de janela em SQLite isolado.

| Requisito | Evidência | Estado |
|---|---|---|
| Camadas e proteção | advanced_memory.py, schema_objects.py | Seis camadas, pin, revisão e proteção de origem learning; governança por registro ainda incompleta. |
| Histórico e consolidação | change_content, consolidate, duplicates | Revisão por digest, até 20 versões anteriores, arquivamento de duplicata exata e vínculo. |
| Grafo | memory_graph.py, graph_overview/detail | Grafo paginado, vínculos registrados e tópicos compartilhados, até 200 arestas de retorno. |
| Busca | search, memory_vectors.py | Janela lexical/relacional 500 recentes, 64 vetores, prefixo 4000 caracteres; não é cobertura integral. |
| Retenção | review_candidates, mark_used | Revisão supervisionada e adiamento por uso explícito, sem exclusão automática. |
| Vault | memory_vault.py | Exportação exclusiva, prévia/importação por digest e conflito; troca manual, não watcher de memória. |
| Integração | advanced_memory_api.py, agentes, #64/#121 | Contratos existentes, evolução de embeddings e procedência em PRs abertas. |

### Achados e ações obrigatórias

- [ ] **A16-01 (alta, cobertura):** search e snapshot selecionam registros recentes antes de aplicar relevância ou gerar vetores. Reprodução das consultas exatas em SQLite em memória: 501 registros ativos, fato exclusivo no mais antigo; janela lexical retorna 500 e vetorial 64, fato ausente de ambas, mas preservado no banco. Limitação deliberada do escopo original, não perda de dados. Implementar recuperação lexical indexada por toda base autorizada, processamento vetorial incremental/segmentado, limites de custo e sinalização de cobertura. Testar 64/65, 500/501, memórias antigas/fixadas e consultas sem correspondência. Não confundir fallback lexical da busca híbrida com busca direta FTS.
- [ ] **A16-02 (alta, privacidade e consistência):** memory_vectors.model_identity no master valida nome/digest via tags, sem verificar localidade efetiva; rebuild captura snapshot e só compara no commit, podendo transmitir lote desatualizado após arquivamento/edição/exclusão durante geração. Nenhum envio indevido demonstrado. #121 acrescenta verificação local_model_info e revalidação na busca direta, mas o blob consultado ainda usa snapshot inicial até o commit do rebuild; #64 descreve índice por identidade/dimensão/provedor. Reconciliar ambas sem assumir merge ou cobertura completa; revalidar localidade, revisão, permissões por registro e lote antes de envio e publicação; testar egress e cancelamento.
- [ ] **A16-03 (alta, procedência/governança):** memory_graph.detail consulta confiança de proposta aprovada via prefixo source sem verificar conteúdo/identidade e sem autorização learning.read específica no caminho master. #121 já cobre esses pontos conforme escopo; validar dados legados e origem reservada. #105 continua exigindo classificação revisável, estado epistêmico, confidencialidade e controle de acesso efetivo antes de busca, contagem, grafo, embeddings e exportações. Unificar sem criar banco paralelo.
- [ ] **A16-04 (integridade e capacidade):** histórico com 20 versões bloqueia novas alterações e recomenda criar memória nova; duplicatas considera apenas 500 recentes, inclusive arquivadas; associações de grafo podem ficar obsoletas após revisão de conteúdo. Projetar retenção/versionamento supervisionado e revalidação de relações, sem eliminar evidências, versões protegidas ou origem. Medir grafo, ranking, paginação, concorrência e quotas. Manter exclusão de arquivadas nos consumidores normais e explicitar limites.
- [ ] **A16-05 (Vault e recuperação):** export_note grava reserva SQLite antes da criação exclusiva, grava no destino final e fsync do arquivo; falha após criação pode deixar nota parcial e reserva persistente. Não foi reproduzida falha de armazenamento. Testar ENOSPC/crash e recuperação sem sobrescrever edição externa; publicação atômica, confirmação de durabilidade e reconciliação de reservas. Reutilizar padrões do Workspace sem confundir watcher de workspace com sincronização de memória. Validar Obsidian real, importação concorrente, arquivos movidos, backup e rollback; ausência no caminho não é apagamento físico.
- [ ] **A16-06 (segurança e integração):** operações síncronas de classificação, revisão, consolidação, exportação e exclusão devem ter testes de revogação durante leitura/publicação, incluindo stop que muda epoch independentemente de guardian.lock. Sem bypass demonstrado. Integrar #105/#111/#121/#64 e achados A03/A06/A14; preservar proteções, histórico, revisão humana, DA-001 e limites de recursos. Validar restauração e consumidores reais (chat, agentes, skills, cognição), sem remoção automática de memórias.

### Evidência executada e limites

Executado Python com SQLite em memória e fixture sintética mínima: 501 registros, um fato único no mais antigo, consultas SQL copiadas de search e snapshot. Saída: candidatos lexicais 500, janela vetorial 64, fato antigo ausente de ambas, registro preservado. Três asserções passaram. Não importado módulo integral; nenhuma chamada ao Ollama, Obsidian ou rede. Testes oficiais inspecionados, não executados. #18 registra 282 backend/2 frontend e build Vite em 4ee1db1, não certifica baseline.

Blobs: advanced_memory.py c611649cd0f9e80c9db47f2c5c3bdaf1ff233a9f; memory_vectors.py 68a3f1fc09ea39e2e2bd36f5019e693a70131e6c; memory_vault.py 2731658ed1444ed00c0731ee84df0120bca71891; advanced_memory_api.py 21cd3d0718312f4f58f63154aefcf7711d4259b9; memory_graph.py c161f184108c396dfa5a9c9fd52f13e01e62e25d; schema_objects.py d672f2c2e283aa3bd1ae1068744bcd1fac120d12; test_advanced_memory_extended.py f9298c7b8efbf60b550c44893466d8532b8d2a7f. #121 head 9b1276c6810ee1bc368f75c5c1e9ff528b3c7ac6; #64 head b2fdf72e2dead4a3da1e7dea44126e859796ce59, ambas abertas na consulta.

**Parecer:** escopo delimitado presente, seis achados registrados e uma limitação de cobertura reproduzida. Não homologado. Nenhum patch operacional, suíte integral ou merge. Próxima etapa: Model Router v1.7.0 (#19).


## 25. Auditoria 17 — Model Router v1.7.0 (#19)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #19, merge 537754f0252577491969f4d61276c71a8b325ceb. Inspeção estática, comparação com #57 mesclada e #64 aberta.

| Requisito | Evidência | Estado |
|---|---|---|
| Catálogo e identidade | model_providers.py, model_router.py | Ollama loopback, nome/digest, 100 modelos, 1 MiB/10s; perfis revisados e revisões monotônicas. |
| Seleção | route, hardware_budget | Capacidade declarada, contexto, estimativas RAM/VRAM, reserva 512/256 MiB, maior GPU individual, ranking determinístico. |
| Chat roteado | intelligence.py, #57 | Recomendação confirmada, revalidação de identidade e orçamento, contexto solicitado; caminho manual preservado. |
| Provedores alternativos e planejamento | #64, model_router_execution.py | Implementação em branch aberta, não disponível integralmente na master. |
| Fallback, embeddings e benchmark | #64 | Contratos e evidências históricas em branch aberta; revalidar integração. |
| Segurança/API | model_router_api.py | Guardian, confirmação, epoch após consulta; estimativa não é reserva física nem prova de localidade. |

### Achados e ações obrigatórias

- [ ] **A17-01 (alta, localidade/identidade):** OllamaCatalog.installed valida nome/digest e tamanho, mas não verifica remote_host/remote_model. route confia na presença no catálogo e capacidades declaradas; aplicar verificação uniforme de localidade e identidade antes do envio de dados em todos os consumidores, inclusive manuais (A02/A12–A16). Manifesto de provedor alternativo não é atestado dos pesos carregados. Reconciliar #64/#121; validar isolamento efetivo, aliases remotos, troca de modelo e ausência de egress. Nenhum vazamento demonstrado.
- [ ] **A17-02 (alta, orçamento):** hardware_budget usa amostras de RAM/VRAM e margens fixas, sem reserva concorrente ou garantia de colocação real. context_tokens compara valor solicitado com perfil declarado; não contabiliza sozinho prompt, resposta, KV cache, offload, overhead e concorrência. Integrar A07/#90/#91/#93/#94; medir pico por digest e contexto, testar degradação, cancelamento, pressão de memória e recusa segura. Não forçar troca de modelo silenciosamente.
- [ ] **A17-03 (alta, integração):** #57 já integra chat; #64 estende provedores, agentes, Planner e embeddings. Na branch #64 consultada, planning_selection revalida perfis/identidade e orçamento, mas ainda depende do catálogo/provedor. Reconciliar com #121, limites de geração, disponibilidade, envelopes e revogação; preservar contratos IPC, memória canônica e isolamento dos espaços vetoriais. Verificar conflitos de migração e consumidores; não duplicar roteador.
- [ ] **A17-04 (qualidade):** score combina notas ordinais declaradas (quality e latency), não medições calibradas de desempenho. Benchmark #64 registra exact match e latência, sem medir pico de memória nem comprovar qualidade semântica geral. Definir conjunto independente por tarefa/idioma, hardware/contexto/digest, repetição e distribuição de latência; medir acerto, aderência offline e custo de recursos. A amostra histórica em português foi 1/3, ainda limitação conhecida.
- [ ] **A17-05 (capacidade e revogação):** catálogo limita 100 perfis ativos e 500 identidades históricas, com tombstones necessários para evitar revisão obsoleta; avaliar retenção sem reutilizar revisões. API checked revalida epoch antes de operation, não após sua conclusão; testar revogação durante coleta e mutações, concorrência SQLite e latência de telemetria. Não afirmar bypass comprovado. Distinguir capacidade declarada, observada e efetivamente disponível.
- [ ] **A17-06 (homologação):** #64 permanece aberta, head b2fdf72e2dead4a3da1e7dea44126e859796ce59. Registros históricos no c728467: 396/396 backend, 27/27 grupos reais dos três provedores, 8/8 smoke e benchmark 9/9; aderência offline 3/3 em amostra e idioma 1/3 em português. CI hospedada falhou. Reexecutar validações no SHA integrado, inclusive seleção manual/automática, fallback sem efeitos repetidos, cancelamento, embeddings, troca de digest, segurança e desempenho; não substituir checks obrigatórios sem autorização.

### Evidências e limites

Blobs consultados: model_router.py 75159787ff5974fc31315f6a43617155916dd510; model_providers.py bcfe3bfe355e1f17bf27e5fe923ac4561187441b; model_router_api.py 406a0c56c4e6fbbb25c8deed4aa46b94c352ae4c; test_model_router.py 7d35a5f6d8dc1365ef3f64c55b31839f2c107bfb; intelligence.py d7d7a70fd067ce7b0aa013c8f959231aee5316b2; model_router_execution.py na #64 7c236946c2b406a298cf6c4079e180182acffc0e. #19 registra 303 backend/2 frontend e build Vite em 5c669fb, não certifica master atual. Testes existentes inspecionados, não executados nesta etapa. Não houve conexão real aos provedores, build ou teste de hardware.

**Parecer:** núcleo consultivo e chat roteado presentes; seis achados registrados, não homologado. Reconciliar #64/#121 antes de novas implementações. Sem alteração operacional ou merge. Próxima etapa: Linux Integration v1.8.0 (#20).


## 26. Auditoria 18 — Linux Execution Engine v1.8.0 (#20)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #20, merge d3dee4df7118bbb0178c6dac1f1d276bf58f53d5. Inspeção estática e reprodução isolada dos predicados de diagnóstico em diretório temporário.

| Requisito | Evidência | Estado |
|---|---|---|
| Diagnóstico somente leitura | linux_diagnostics.py: inventory | Kernel, PID próprio, tipo do banco/Vault e detecção de três ferramentas em caminhos fixos. |
| Autorização/revogação | resources_api.py: linux_diagnostics | Permissão linux.diagnostics.read, epoch antes/depois, resposta descartada após stop. |
| Desktop | LinuxDiagnosticsPanel.tsx | Consulta manual via IPC, presença/ausência e erro genérico. |
| Isolamento | isolation.py | Probe fixo Bubblewrap, /usr/bin/true, timeout 3s; não é runtime de execução geral. |
| Ferramentas Linux | #20, docs/architecture/linux-execution-v1.8.md | Contratos de arquivos, processos, aplicativos, prévia e execução autorizada ainda previstos. |
| Developer e lifecycle | #40/#60/#86/#118 | Entregas delimitadas em PRs abertas; não disponíveis integralmente em master. |

### Achados e ações obrigatórias

- [ ] **A18-01 (alta, completude):** #20 mesclou apenas diagnóstico; não encerra o escopo geral de execução Linux. Definir inventário e contratos de operações permitidas, classificação de risco, autorização por recurso e argumentos, limites e resultados auditados. Reutilizar Guardian, Workspace e Developer; não habilitar shell genérico, sudo automático ou acesso irrestrito. Validar operações de leitura e efeitos autorizados separadamente.
- [ ] **A18-02 (alta, isolamento):** detecção de bwrap por shutil.which não prova disponibilidade de namespaces; isolated_probe testa comando fixo, não isolamento de código externo. #40 mantém terceiros desabilitados; #60/#86 contêm trabalhos distintos de Developer e supervisor, ainda abertos. Consolidar runtime autorizado sem duplicar controles, com workspace delimitado, rede negada por padrão, isolamento de segredos e limites CPU/RAM/pids/disco, encerramento de descendentes e testes negativos em ambiente descartável. Não executar ferramentas externas por esta auditoria.
- [ ] **A18-03 (alta, permissões/cancelamento):** diagnóstico já verifica epoch depois da coleta. Para operações com efeitos, comprovar autorização ligada ao alvo, revisão, argumentos e consumidor, revogação cross-process, cancelamento e tratamento de resultado ambíguo; prevenir repetição automática de efeitos. Reconciliar A04/A07/A08/A13 e #60/#86/#113. Não alegar bypass observado.
- [ ] **A18-04 (diagnóstico):** _has_type verifica apenas tipo do arquivo, não integridade SQLite, propriedade ou permissões; ferramentas detectadas não são necessariamente funcionais. Reprodução isolada: arquivo regular com texto não SQLite retornou presença verdadeira; symlink de entrada e symlink do diretório final foram rejeitados. Comportamento conforme contrato de presença, não defeito de integridade do banco. Distinguir presença, funcionamento e aptidão operacional; integrar database-check, recursos e probe com evidência, sem expor caminhos/segredos nem executar programas arbitrários.
- [ ] **A18-05 (lifecycle e UX):** #118 implementa launcher e supervisão em branch aberta, sem garantia de limpeza após SIGKILL; atalho/empacotamento ainda precisa usar entrada unificada. Diagnóstico não supervisiona processos. Validar start/stop conjunto, colisão de portas, limpeza de filhos próprios, atualização e rollback no Linux alvo; não afetar serviços externos. Preservar DA-001 e apresentar estados de indisponibilidade/revogação distintos de erro de transporte.
- [ ] **A18-06 (documentação e homologação):** arquitetura ainda rotula módulo como proposta, embora seção final descreva diagnóstico implementado. Atualizar matriz de capacidades sem marcar execução geral concluída. Reexecutar testes autenticados, symlink/travessia, revogação, isolamento, limites, instalação e smoke no candidato; teste físico de namespaces/cgroup, Intel/NVIDIA e estabilidade depende de ambiente alvo. #20 registra validação nativa histórica em d3dee4d (311 backend/2 frontend, Vite/Tauri e smoke de diagnóstico), não certifica master atual.

### Evidência executada e limites

Python local, diretório temporário, reprodução do predicado _has_type e flags os.open: 3/3 verificações passaram. Arquivo regular não SQLite classificado como presente, entrada symlink rejeitada, diretório final symlink rejeitado. Não importado módulo integral nem executado programa externo, sandbox ou operação no computador do usuário. Testes oficiais inspecionados, não executados nesta rodada.

Blobs: linux_diagnostics.py b9be584a60b7131173f346d0edf9576d491be014; resources_api.py 678d5967420ca58bccd8ca267b836c5ab6689382; isolation.py 81a4110477e35587b2fa17e2f66e82e9c7c591ae; test_linux_diagnostics.py 5abd231b9f514fda4303ed848bad30ca7359d967; LinuxDiagnosticsPanel.tsx 93a93e8e8a18a2e14bef9675936d9a81bada0f5d; linux-execution-v1.8.md d7b6f455fef2be06f2725ddc80e10dd115b66485. PRs abertas consultadas: #40 8384d6ec42d9c85fda165418a55b4e8cb3d8a47b; #60 c2a65333745b00ecdcf0024214d8b547f004a2f0; #86 9c707d429085382055c6b2d2ce9cfd5f6b6d4b85; #118 db647ff08fa2e5939a145b322270b548054b1684.

**Parecer:** diagnóstico original presente; execução Linux geral incompleta. Seis achados registrados, três verificações isoladas. Não homologado. Nenhum patch operacional ou merge. Próxima etapa: Predictive Intelligence v1.9.0 (#21).


## 27. Auditoria 19 — Predictive Intelligence v1.9.0 (#21)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #21, merge 50368ba168eba1255355dbf2a86f08db20fd0641. Inspeção estática e reprodução isolada de predicados de elegibilidade e Brier.

| Requisito | Evidência | Estado |
|---|---|---|
| Backtest | predictive_backtest.py: Backtest/evaluate_backtest | Até 100 casos, dez observações por caso, identificadores distintos, datas com fuso, coorte declarada. |
| Controle temporal | exclusion_reason | Observação <= disponibilidade <= corte; corte anterior ao horizonte; resultado observado entre horizonte e as_of. |
| Revogação | revoked_sources; cognition_api.py | Lista declarada no lote, não consulta estado de fonte persistente; Guardian e epoch antes/depois do cálculo. |
| Métricas | cognition_logic.diagnostics | Brier/ECE, cinco bins, abstenção abaixo de 20 registros elegíveis; calibrated=False. |
| Interface | CognitionPanel.tsx | Entrada JSON manual e resultado sob demanda; sem coleta ou persistência do backtest. |
| Sinais, cenários, alertas | #21 e documentação | Escopo geral ainda pendente; simulações condicionais e previsões declaradas já existem em #16, não são previsão autônoma. |

### Achados e ações obrigatórias

- [ ] **A19-01 (qualidade, limitação reproduzida):** unique_cases rejeita identificadores repetidos, mas vinte registros com conteúdo idêntico e IDs diferentes satisfazem o limiar de amostra. Reprodução isolada confirmou vinte elegíveis, um conteúdo distinto e Brier 0,0625 para probabilidade 0,75 e resultado verdadeiro. A identidade não demonstra independência estatística; alinhar A14-03. Definir identidade de evento, dependência entre amostras, proveniência e janela, sem excluir previsões distintas legítimas.
- [ ] **A19-02 (alta, integridade temporal):** datas de observação/disponibilidade são declaradas, sem timestamp de criação imutável da previsão, evidência da probabilidade registrada no corte, nem available_at do resultado. O controle formal não comprova ausência de informação retrospectiva. Distinguir avaliação retrospectiva declarada de backtest prospectivo verificável; registrar versões, fontes e eventos antes do resultado, validar corte/horizonte e revisões, evitar seleção retrospectiva. Nenhum vazamento temporal efetivo demonstrado.
- [ ] **A19-03 (alta, procedência e acesso):** revoked_sources é fornecida pelo cliente; o cálculo não consulta autorização/estado real das fontes. Não tratar essa lista como mecanismo de autorização. Para integração futura, verificar acesso, origem, digest, vigência e revogação antes da recuperação e publicação; considerar metadados sensíveis. Preservar Guardian e minimização de dados, A14/#105/#111. Nenhum acesso indevido demonstrado.
- [ ] **A19-04 (completude):** não há neste módulo aquisição de sinais, geração de probabilidades, detecção de mudanças, intervalos ou alertas. Reutilizar Cognição, Resources, Planner e Agenda existentes; definir eventos observáveis consentidos, orçamento, horizonte, incerteza, limiares e revisão. Previsão não autoriza ação. Nenhuma vigilância contínua ou rede externa sem escopo aprovado.
- [ ] **A19-05 (avaliação):** métricas reaproveitam diagnostics sem baseline de frequência, comparação temporal de modelos ou controle de dependência. Relatar cobertura e exclusões, comparar baseline simples com método candidato em janelas temporais separadas, medir falsos alarmes e calibração com tamanho efetivo da amostra; não promover modelo com base em Brier isolado. Reutilizar #38/#110 e A14, sem duplicar motor.
- [ ] **A19-06 (integração e UX):** UI recebe JSON manual, backtest não persiste recibo/evidência e não vincula casos ao ForecastStore. Definir contrato versionado de avaliação e histórico auditável, sem confundir dados declarados com fatos; manter operações atuais somente leitura. Testar datas equivalentes com fusos, fronteiras do horizonte, duplicatas, fonte revogada, dados tardios, erro/timeout, cancelamento e integração Tauri/Planner. Atualizar documentação histórica, executar regressão no candidato integrado.

### Evidência executada e limites

Python local, fixture sintética de 20 casos com observações e resultado idênticos, identificadores distintos; reprodução dos predicados temporais de eligibility e fórmula Brier. 3/3 asserções passaram: IDs distintos=20, elegíveis=20, Brier=0,0625; um conteúdo distinto excluindo ID. Não importado módulo integral nem executados testes oficiais ou provedor real. Testes existentes inspecionados: disponibilidade tardia, fonte revogada declarada, resultado fora da janela, abstenção, autenticação, data sem fuso e Guardian. #21 registra 314 backend/2 frontend e build Vite em 1eda845, smoke histórico d5a6874; não certifica baseline.

Blobs: predictive_backtest.py 314ae4eae466e97e240f4fbaaa489dee16e22b82; test_predictive_backtest.py 9a07a25c0324297f49441d0fa4fd7bdc993febdd; cognition_api.py 9d3c8803b0fda0b9c886f9966b3b65ace98bb748; CognitionPanel.tsx 653d14211c854e782d81bf608964687edae208c0; predictive-intelligence-v1.9.md 6ae0b0b0e50f87ec6479b0456f2793d988b1d497.

**Parecer:** avaliação retrospectiva delimitada presente, motor preditivo geral incompleto. Seis achados registrados, uma limitação reproduzida. Não homologado. Sem patch operacional, suíte integral ou merge. Próxima etapa: Creativity v1.10.0 (#22).


## 28. Auditoria 20 — Creativity Engine v1.10.0 (#22)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #22, merge 24d79b8bb20490955d04e9466ced83b4ec0258d8. Inspeção estática e execução isolada do módulo exato, com hash Git conferido.

| Requisito | Evidência | Estado |
|---|---|---|
| Roteiro | creative_ideation.py: Ideation/worksheet | Objetivo 500 caracteres, cinco restrições de 200, três perspectivas fixas. |
| Geração contextual | worksheet | Retorna objetivo/restrições e perguntas estáticas; não gera soluções por modelo. |
| API/Guardian | cognition_api.py: ideation/compute | Autorização cognition.analyze, epoch antes/depois, sem persistência ou rede. |
| Desktop | CreativeIdeationPanel.tsx | Formulário e exibição de roteiro, sem edição/revisão estruturada de ideias. |
| Curiosidade, exploração, avaliação | #22, creative-intelligence-v1.10.md | Implementações previstas, ainda não disponíveis neste motor. |

### Achados e ações obrigatórias

- [ ] **A20-01 (completude, limitação confirmada):** worksheet retorna exatamente as mesmas perspectivas para objetivos e restrições diferentes. O teste com organização de notas e redução de RAM confirmou igualdade da lista de perspectivas. Comportamento conforme recorte original, não defeito do roteiro. Implementar alternativas contextualizadas e justificativas, mantendo roteiro determinístico como opção offline sem modelo. Não confundir três perguntas com três soluções.
- [ ] **A20-02 (avaliação):** não existe avaliação estruturada de novidade, viabilidade, requisitos, custo, risco ou evidências. Reutilizar Cognition, Metacognition, Planner e #110/#112; distinguir hipótese, avaliação e fato, registrar premissas, alternativas rejeitadas e resultados negativos. Não promover competência ou originalidade sem avaliação independente.
- [ ] **A20-03 (curiosidade e exploração):** não há detector de lacunas ou exploração com orçamento; integrar oportunidades revisáveis de #108, Research e Learning sem ações automáticas, rede implícita ou loops ilimitados. Definir objetivos, prioridade, limite, cancelamento e revisão; nenhuma ideia autoriza experimento.
- [ ] **A20-04 (segurança futura):** módulo atual não usa modelo ou rede e não grava conhecimento. Caso seja ampliado para geração neural, reutilizar gate de localidade/identidade de A17, permissões por fonte, limites de contexto/resposta, validação estrutural, proteção contra instruções em dados e epoch. Sem execução de ferramentas ou promoção automática; não atribuir risco de egress ao roteiro atual.
- [ ] **A20-05 (continuidade):** resultado não possui recibo persistente, autoria/evidência, versões ou vínculo com projetos/aprendizado. Implementar fluxo opcional de proposta revisável, referências e transferência autorizada para motores existentes, sem persistir automaticamente conteúdo privado. Reconciliar #106/#108/#112; evitar motor paralelo e duplicação de efeitos.
- [ ] **A20-06 (UX e regressão):** editar objetivo/restrições após gerar mantém roteiro anterior visível até próxima geração; o resultado mostra seu objetivo original, mas não marca divergência explicitamente. Distinguir rascunho/resultado antigo, negação/revogação e erro de transporte. Testar Unicode e limites Python/JS, acessibilidade, revogação, ausência de efeitos e integração desktop. Atualizar documentação de estado. #22 relata 316 backend/2 frontend e Vite históricos em 1c626c7; smoke do candidato atual pendente.

### Evidência executada e limites

Arquivo creative_ideation.py copiado e conferido com git hash-object (e8da3ad125352317b9c16b48c192ccd87be23458). Python 3.13.5, Pydantic 2.13.5, diretório temporário. 7/7 verificações adicionais passaram: normalização de espaços, igualdade das três perspectivas entre dois objetivos distintos, rejeição de objetivo vazio, objetivo >500, seis restrições, restrição >200 e campo execute extra. Não executados testes oficiais de API, Guardian integrado, suite integral, build ou smoke. Nenhum modelo/rede/dados reais utilizados.

Blobs: creative_ideation.py e8da3ad125352317b9c16b48c192ccd87be23458; test_creative_ideation.py c3bb6037f9c9dc791f59957c888d0fd0134bc9d9; CreativeIdeationPanel.tsx ed875f0661861606d2c1c4ef7ee756a1745381cb; cognition_api.py 9d3c8803b0fda0b9c886f9966b3b65ace98bb748; creative-intelligence-v1.10.md ffe94206565660e5a895967ae4467523c4778e4d.

**Parecer:** roteiro original presente e módulo isolado verificado, motor criativo geral incompleto. Seis achados registrados. Não homologado. Nenhum patch operacional ou merge. Próxima etapa: Identity & Personality v1.11.0 (#23).


## 29. Auditoria 21 — Identity & Personality v1.11.0 (#23)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #23, merge 8a5f55acc1a5fb321e5a5e2d76195fbf95938f91. Inspeção estática e reprodução isolada da condição de composição de instruções, sem inferência real.

| Requisito | Evidência | Estado |
|---|---|---|
| Estilo de resposta | intelligence.py, ChatPanel.tsx, chat.rs | Três estilos allowlist, persistência local e reset; padrão não injeta identidade explícita. |
| Identidade comportamental | STYLE_GUIDANCE | Instrução NEXUS e respeito nos dois estilos personalizados; registro protegido/versionado geral pendente. |
| Avatar e identidade visual | #59, #31, avatarPreferences.ts, AvatarPanel.tsx, Home.tsx | Forma espectral, Ana/Arthur estilizados, apelido, opções de figura/voz e armários. Home ainda renderiza SVG espectral. |
| Importação e perfis | avatarPreferences.ts | JSON v1 limitado, rejeita campos extras e vozes não reconhecidas; perfis de aparência não equivalem a sessões isoladas. |
| Arte oficial e valores | #116, #124 | PRs abertas documentais; PNG aprovado ainda não versionado/malha 3D inexistente, comportamento descrito não implementado. |

### Achados e ações obrigatórias

- [ ] **A21-01 (alta, consistência):** STYLE_GUIDANCE contém somente concise e step_by_step. A identificação "You are NEXUS" e orientação de não alegar emoções/consciência ficam dentro da condição de estilo. standard não injeta essas instruções; test_chat_session.py espera mensagem de usuário sem system nesse caso. Reprodução isolada 3/3: standard=False, concise=True, step_by_step=True. Separar identidade invariável de estilo mutável; reset deve remover apenas preferência. Reconciliar testes atuais e #124; preservar honestidade, segurança, revisão e respeito à autonomia do proprietário. Não afirmar que modelo real perdeu identidade: não houve inferência.
- [ ] **A21-02 (completude da personalidade):** não há neste recorte identidade comportamental versionada e aplicada de modo consistente entre chat, agentes, Planner e demais provedores. #124 documenta gratidão e dedicação sem alegações de sentimentos subjetivos; é alteração documental. Integrar valores e preferências autorizadas sem substituir permissões Guardian, sem manipulação, dependência ou obediência irrestrita. Testar conflitos de contexto, prompt injection, reset e consistência em todos os provedores. Não confundir instrução com garantia de adesão.
- [ ] **A21-03 (identidade visual):** Home.tsx renderiza o círculo SVG sem receber preset ativo; Armário usa figura estilizada e permite aplicar aparência. A troca para o avatar oficial 3D Ana na tela inicial e apresentação de rosto/corpo não está comprovada. #116 ainda documental; versionar apenas assets autorizados, validar hash/licença, aparência aprovada, olhos roxos quando presentes, voz, retorno ao espectro e desempenho no Linux. Preservar DA-001 e não alegar revisão visual executada.
- [ ] **A21-04 (perfil e persistência):** STYLE_KEY global do WebView, não específico do perfil de aparência; Armário distingue explicitamente aparência/voz da conversa e memória da sessão. Não tratar como isolamento de usuário. changeStyle ignora falha de persistência; comunicar preferência temporária e testar reset, reabertura, armazenamento indisponível e troca de perfil/sessão. Manter separação XDG #31, não migrar dados reais.
- [ ] **A21-05 (invariantes e contratos):** importAppearance rejeita atributos extras, mas decodeAvatar descarta extras/valores de voz/figura incompatíveis; documentar diferença entre recuperação tolerante de preferências locais e importação estrita. Testar dados corrompidos, versões incompatíveis, apelidos Unicode, aliases, campos protegidos, rollback da aparência e eventos de atualização. Invariantes de apresentação não são fronteira de segurança.
- [ ] **A21-06 (homologação e integração):** avaliar aderência à identidade por testes de comportamento, não apenas presença textual de prompt. Reutilizar metacognição e benchmark, cobertura de modelo real/manual/roteado (#64), testes de UI/IPC, voz, consumo de recursos, DA-001, perfis e modo privado. #23 relata 318 backend/2 frontend e build Vite em aaadc63 e smoke histórico; #31/#59 relatam evoluções posteriores. Não certificam baseline atual. Atualizar documentação histórica sem anunciar avatar 3D ou personalidade completa.

### Evidência executada e limites

Python local: reprodução isolada do mapa STYLE_GUIDANCE e condição de montagem de instrução, 3/3 asserções passaram. Resultado: standard sem instrução de identidade; concise e step_by_step com instrução. Não importado módulo integral, nem executados suíte oficial, modelo, build ou smoke nesta etapa. Testes oficiais inspecionados: estilo allowlist, preservação de memória, padrão sem system, preferências de avatar, perfis e importação.

Blobs: intelligence.py d7d7a70fd067ce7b0aa013c8f959231aee5316b2; test_chat_session.py 0916a364901ab93f18253dc3c0ae96d0d8b6c765; ChatPanel.tsx fa1adadbc1a2f0fa58993353283d9fc64b9d2351; chat.rs e33c6aafb1bdf65833491edb24c9aba77ab9ee6e; avatarPreferences.ts 229ec988efcb9e744e38d881d61fe52fb21028a4; avatarPreferences.test.ts 97417d0d7a949243c88a88aed9f383aa6d76b7b6; AvatarPanel.tsx 37ee738c8dde939e05292d22a5a85975967e4024; Home.tsx 8f9c3b76bed981bbe374d4015269b137afd0c6fc; identity-personality-v1.11.md 72d33c20004b3b2009c91b8ed34c332af85a5494. #124 head 0af49392c0b46803a3d2a8389c8ad89abb8629c1; #116 head c995c329012ed9024b62c8193bad7cc3d651c097, ambas abertas.

**Parecer:** personalização original e evoluções de apresentação presentes, identidade comportamental e avatar oficial incompletos. Seis achados registrados e três asserções isoladas. Não homologado. Nenhum patch operacional ou merge. Próxima etapa: Autonomy v1.12.0 (#24).


## 30. Auditoria 22 — Advanced Autonomy v1.12.0 (#24)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #24, merge 06abe272d776c0c4f4937e11c2eaddf5645616c3. Inspeção estática e fixture SQLite executada isoladamente.

| Requisito | Evidência | Estado |
|---|---|---|
| Prévia | autonomy_preview.py: AutonomyPreview/review_proposal | Objetivo até 500 caracteres, até três etapas distintas, 1–60 min por etapa, orçamento declarado de 1–120 min. |
| Revisão | projects_api.py, Approval/Restore | projects.read/propose, confirmação estrita, rejeição de orçamento excedido e revisão obsoleta. |
| Histórico | append_revision/read_revision | SQLite, até 50 revisões globais, restauração por nova revisão. |
| Desktop | AutonomyPreviewPanel.tsx | Prévia e registro manual, consulta da última revisão, restauração da imediatamente anterior. |
| Execução e iniciativa | #24 e arquitetura | Não cria ou inicia tarefas; orçamento real, iniciativa e rollback operacional ainda pendentes neste módulo. |
| Integração | #59 mesclada; #39/#60/#86/#122 abertas | Não duplicar histórico, execução, supervisor ou checkpoints existentes. |

### Achados e ações obrigatórias

- [ ] **A22-01 (alta, completude):** review_proposal soma duração declarada; não mede recursos, risco, permissões, efeitos ou duração efetiva. Registro não concede autorização operacional. Integrar projetos/agentes/Guardian e Resources com escopo, orçamento real agregado, prazo e critérios de encerramento. Distinguir aprovação da proposta de aprovação de execução; manter autonomia supervisionada, parada independente e menor privilégio.
- [ ] **A22-02 (capacidade, reproduzida):** append_revision recusa current>=50; não há arquivamento nem paginação de revisões. Fixture SQLite executada com mesmo esquema, consultas e guarda: 50 revisões permanecem, a 51ª inserção e a restauração de uma revisão anterior são recusadas. Limite deliberado, não perda de dados. Projetar retenção/versionamento sem reutilizar IDs ou descartar evidências; testar restauração, concorrência e resposta perdida.
- [ ] **A22-03 (alta, procedência/aprovação):** autonomy_reviews contém apenas revision e proposal; não registra autoria, instante, digest da revisão, decisão, justificativa nem revisão de política. Confirmação booleana e revisão otimista não comprovam aprovação independente nem vínculo à instância/epoch. Ao conectar a execução, vincular autorização ao alvo e contrato exato, revalidar no consumo, preservar histórico de rejeições. Testar replay após restart/stop e alteração de escopo. Não afirmar bypass de execução: este módulo não executa.
- [ ] **A22-04 (revogação e recuperação):** rotas síncronas mantêm guardian.lock e authorize, sem revalidação explícita de epoch após leitura/mutação. Testar interleavings de stop independente do lock e falhas de commit. Restauração é apenas de proposta, não desfaz efeitos reais. Reutilizar checkpoints #122 e mecanismos autorizados de backup/rollback Developer #60/#86. Não implementar retry de efeitos irreversíveis.
- [ ] **A22-05 (alta, integração):** #39 permanece referência de autodesenvolvimento, #86 sua migração Foundation, #60 Developer local e #122 continuidade de projetos. Reconciliar schemas, eventos, orçamentos e autorizações, sem integrar #39/#86 como motores independentes; separar sugestão, teste isolado, revisão humana e implantação. Nenhuma autoaprovação, ampliação de privilégios, replicação ou resistência ao desligamento. Validar startup, notificações, supervisor, isolamento e revogação cross-process.
- [ ] **A22-06 (UX e evidência):** formulário pode mudar após prévia; registro usa resultado anterior exibido, não o rascunho novo, sem indicação explícita de divergência. UI restaura apenas revisão anterior apesar da API aceitar qualquer anterior válida. Expor comparação/histórico paginado, estado desatualizado e confirmação precisa do conteúdo. Testar orçamento limítrofe, revisão concorrente, armazenamento cheio, API/IPC, cancelamento e ausência de criação de tarefas. Atualizar documentação de capacidades.

### Evidência executada e limites

Executado Python/SQLite em memória, tabela sintética com mesmo DDL de autonomy_reviews e reprodução das consultas max(revision), seleção de revisão anterior, INSERT e guarda current>=50. Três verificações passaram: 50 registros persistidos, nova inserção rejeitada e restauração rejeitada no limite. Não importado o módulo integral; não executados testes oficiais, modelo, sandbox, build ou smoke. #24 registra 320 backend/2 frontend, Vite e smoke nativo históricos em ddfdee1, não certifica master atual.

Blobs: autonomy_preview.py 93f9a6ad591782d36fa9c8046e23f4758966e5e5; projects_api.py 14725a1cc673fdd706462d029ee06f4524080a21; test_autonomy_preview.py 18c019260b03260dcfe103b24f518041e79e76f3; AutonomyPreviewPanel.tsx 846b33ec58e4f3d6222c76b02abdba668b5e0098; schema_objects.py d672f2c2e283aa3bd1ae1068744bcd1fac120d12; advanced-autonomy-v1.12.md 15b8550ce4568f3c7da6bd3c437b994cdf1c561c. PRs abertas consultadas: #39 42d242bfc5c0353ddc01a4f224aad58a63d1689d; #60 c2a65333745b00ecdcf0024214d8b547f004a2f0; #86 9c707d429085382055c6b2d2ce9cfd5f6b6d4b85; #122 714e4703f2be4a428c6338098b95c2c2953fb83e.

**Parecer:** revisão de propostas implementada, autonomia operacional geral incompleta. Seis achados registrados e três verificações isoladas. Não homologado. Nenhum patch operacional ou merge. Próxima etapa: Voice v1.13.0 (#25).


## 31. Auditoria 23 — Voice Engine v1.13.0 (#25)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #25, merge dfa054f0644136cc75d74bd2106803eef3d72252. Inspeção estática e simulação isolada de ordenação de eventos, sem dispositivo de áudio.

| Requisito | Evidência | Estado |
|---|---|---|
| Ditado | voice_linux.rs | ALSA 16 kHz mono, captura de 15s, Whisper CPU, transcrição parcial e final; revisão antes de enviar. |
| Síntese | voice_linux.rs, VoicePreviewPanel.tsx | eSpeak NG/aplay, 500 caracteres, voz/volume/velocidade, anúncio opcional de frase fixa. |
| Preferências | VoicePreviewPanel.tsx | Vozes locais, Ana/Arthur, armazenamento por perfil e preset. |
| Permissões | voice.rs, guardian.rs, localInputGuard.ts | Autorização antes da operação, monitor periódico, epoch/instance, cancelamento; lacuna de validação final nativa. |
| Fallback | LocalDictation.tsx | Web Speech com processLocally, síntese localService; texto disponível. |
| Conversação natural | documentação e painel | Ditado e prévia delimitados, não diálogo contínuo duplex. |

### Achados e ações obrigatórias

- [ ] **A23-01 (alta, revogação):** voice.rs run obtém autorização antes de iniciar e monitora a cada 500ms, com consulta de até 2s. Após spawn_blocking, aborta monitor e retorna resultado sem revalidar epoch/instance. LocalDictation nativo insere texto se session.canceled=false, diferentemente do fallback que verifica autorização antes de publicar. Simulação Python de ordem de eventos confirmou possibilidade lógica de revogação antes do primeiro poll e retorno antes de observá-la; não foi reproduzida corrida Rust/IPC real. Revalidar autorização imediatamente antes da captura/saída, publicação parcial/final e retorno; testar stop/restart, falha de transporte e revogação entre polls. Áudio já reproduzido não pode ser recolhido.
- [ ] **A23-02 (alta, isolamento e recursos):** caminhos fixos e argumentos allowlist reduzem risco de shell injection, mas executáveis são detectados por is_file e modelo por caminho absoluto existente. Não há atestado do artefato, reserva compartilhada de recursos ou isolamento demonstrado dos subprocessos. Reutilizar A07/A17/A18, verificar identidade e origem local de binários/modelos, controlar ambiente, limites CPU/RAM/disco, cancelamento e descendentes; não instalar nada automaticamente. Preservar fallback seguro e consentimento de microfone.
- [ ] **A23-03 (alta, privacidade de áudio):** diretório temporário 0700 com limpeza Drop normal; crash/SIGKILL e falha de remoção podem deixar PCM/WAV/texto. A leitura de prévia usa fs::read integral antes de limitar bytes; gravações/saídas são limitadas em leitura final, não por quota de escrita. Testar falta de espaço/inodes, limites no produtor, recuperação segura de resíduos próprios e cancelamento; não prometer apagamento físico nem apagar arquivos de terceiros. Alinhar A09/#118.
- [ ] **A23-04 (concorrência e UX):** VoiceJob serializa operações nativas, mas voice_control e eventos parciais usam slot/eventos globais sem ID de trabalho. Cancelamento durante autorização anterior à criação do slot e eventos tardios exigem teste; não afirmar cancelamento perdido demonstrado. Vincular operação e sessão, prevenir resultados obsoletos, verificar mudanças de perfil/voz, fechamento e disputa captura/síntese. Falha de persistência deve ser visível.
- [ ] **A23-05 (funcionalidade):** limite de captura e síntese curta, prévia manual e transcrição parcial única não constituem conversação duplex ou voz contínua. Desenvolver interação por turnos, interrupção natural e leitura segmentada com opt-in, limites e prioridade de áudio; evitar eco e ativação involuntária. Integrar Agenda e estados de atividade apenas com autorização e sem divulgar conteúdo privado em anúncios. Não adicionar escuta permanente por padrão.
- [ ] **A23-06 (homologação):** testar microfone ALSA/PipeWire, ruído, idiomas pt-BR/en-US/es, qualidade/latência, dispositivo removido, falhas de reconhecimento, síntese real, volume zero, WebKitGTK e cancelamento no EndeavourOS. Verificar fallback local sem egress, observabilidade e integração Tauri/Guardian. #25 relata 329 backend/7 frontend e build web em 16ceda2, testes Rust isolados e Chromium com IPC simulado; Tauri e dispositivos reais desse commit estavam pendentes. Não certifica baseline atual.

### Evidência executada e limites

Nesta rodada, Python executou uma simulação sintética de ordenação: autorização epoch 7, revogação para epoch 8 antes da primeira sondagem, conclusão antes de o monitor cancelar. Três asserções passaram (epoch alterado, retorno no modelo sem check final, incompatibilidade com o epoch original). Não é teste do código Rust, não prova exploração, nem medição de tempo real. Testes existentes inspecionados, não executados. Nenhum microfone, alto-falante, modelo Whisper, rede, build nativo ou sandbox utilizado.

Blobs: voice.rs 4d95a58ab5e45532bfbea316cc4273fba69f8643; voice_linux.rs 99da55770f89cbe45d7e80e471d8556688143046; guardian.rs 7cd198205d3c4d0ef32668487096d0a96dbcfbfb; LocalDictation.tsx 1f1af18241727943e219bcde65e0d9b008a66a58; localInputGuard.ts ead5fab832c4c4d84523d1cb32906f3a64a55ef7; LocalDictation.test.ts 512577d7940746df8f4fab6c61033aaa4087e3ab; VoicePreviewPanel.tsx b9963f20b1f8b159e037942b332350b37bfacb4e; voice-engine-v1.13.md 4bc0b1cb79393a78699744b0885c642b3ef6bce5.

**Parecer:** ditado e síntese delimitados presentes; seis achados registrados, simulação de três asserções. Não homologado. Nenhum patch operacional ou merge. Próxima etapa: Multimodal v1.14.0 (#26).


## 32. Auditoria 24 — Vision & Multimodal Engine v1.14.0 (#26)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #26, merge f13ec103b4271dce77c479456c008db237659a20. Inspeção estática e reprodução isolada da validação estrutural PNG.

| Requisito | Evidência | Estado |
|---|---|---|
| Imagens | vision_input.py, intelligence.py | PNG/JPEG, até 2048x2048, validação estrutural e envio ao Ollama de visão local declarado. |
| Documentos/código | documents.py, attachment.ts | TXT/Markdown/código, DOCX OOXML limitado, PDF primeiras dez páginas com prlimit. Sem OCR. |
| Áudio/vídeo | media_input.py | FFmpeg/Whisper em Bubblewrap, 15s de áudio, primeiro quadro de vídeo; sem compreensão temporal integral. |
| Anexos | ChatInput, intelligence.py | Até quatro, total decodificado 2 MiB, um arquivo de mídia, 12.000 caracteres de contexto documental. |
| Câmera | camera.rs, CameraPanel.tsx | Consentimento explícito, janela de permissão 15s, prévia WebView, revalidação e monitor Guardian. |
| Integração | API/IPC e UI | Processamento de referências não confiáveis, limites e cancelamento; integração multimodal plena e validação real pendentes. |

### Achados e ações obrigatórias

- [ ] **A24-01 (alta, validação de entrada):** validate_png confere assinatura, chunks, CRC, dimensões e presença de IDAT/IEND, mas não decodifica pixels; validate_jpeg retorna após marcador SOS com dimensões válidas, sem verificar o fluxo de imagem. Reprodução isolada Python da lógica PNG: fixture 1x1 com CRC válido e IDAT contendo bytes sem fluxo zlib foi aceita pelo validador estrutural; zlib rejeitou os dados. Duas verificações passaram. Não demonstra exploração do decodificador Ollama. Implementar normalização/decodificação limitada e isolada ou contrato explícito de validação estrutural, testar conteúdo corrompido e limites de pixels/memória, preservar original somente mediante autorização.
- [ ] **A24-02 (alta, isolamento e orçamento):** extract_pdf usa prlimit para memória, tamanho de saída, CPU e timeout, sem namespace de filesystem/rede como media_input._run. A mídia usa bwrap com /usr somente leitura, /work e modelo montado, limites e cancelamento, mas não há teste real de isolamento no host nesta rodada. Reutilizar runtime seguro A18, verificar identidade e versões dos binários/modelo, compatibilidade de namespaces e bibliotecas, quotas agregadas, limpeza, subprocessos e falhas de disco. Não ampliar privilégios se sandbox indisponível.
- [ ] **A24-03 (alta, localidade e revogação):** supports_local_attachment rejeita sufixos cloud e metadados remote_host/remote_model antes da extração, mas nome/digest não é novamente conferido imediatamente antes da geração manual; extração pode durar dezenas de segundos. Reconciliar A02/A17/#64/#121 para revalidar identidade, capacidades e autorização antes de cada envio. PDF em to_thread termina por timeout próprio, não é interrompido diretamente pelo Guardian; descartar resultado após revogação e testar interrupção real. Nenhum vazamento comprovado.
- [ ] **A24-04 (privacidade da câmera):** camera.rs armazena prazo único de 15s após autorização, não vincula o callback nativo de permissão a epoch/instance. CameraPanel já monitora autorização e verifica após getUserMedia, encerrando tracks se inválido. Testar stop/restart entre consentimento e callback, cancelamento, ocultação, mudança de dispositivo e janela; impedir captura/publicação após revogação com contratos vinculados à sessão. Não afirmar captura indevida observada. Sem vigilância permanente.
- [ ] **A24-05 (qualidade e procedência):** áudio/vídeo fornece amostra inicial, primeiro quadro e transcrição; não comprova eventos posteriores. Múltiplos documentos viram texto/lista sem identificador de origem por trecho; orçamento recorta conteúdo e pode omitir evidências, PDF não possui OCR. Expor formato, página/quadro/tempo, truncamento, falhas parciais e fonte; avaliação temporal e multimodal com amostragem autorizada, limites e incerteza. Integrar Cognition/Memory sem promover conteúdo a instrução ou fato verificado.
- [ ] **A24-06 (homologação):** documentação original ainda indica vídeo/Office pendentes apesar das evoluções em master. Atualizar inventário de capacidades e limites reais. Testar anexos mistos, arquivos inválidos, decompression bounds, ausência de ferramentas, sandbox, cancelamento, concorrência, egress, UI/IPC e Ollama visual real. #26 relata 329 backend/6 frontend e Vite, build/smoke Tauri em c24c0a4; reprodução manual de congelamento ao enviar anexos e câmera física foram adiadas. O arquivo test_media_input.py não foi encontrado no caminho consultado (404); não concluir ausência de testes de mídia em outros arquivos. Revalidar em candidato integrado.

### Evidência executada e limites

Python local executado com reprodução da lógica de validate_png apresentada no blob abaixo, fixture sintética construída com struct e CRC32. Validação estrutural aceitou IDAT inválido, decompressor zlib rejeitou: duas verificações concluídas. Não importado o módulo integral, não executado parser de imagens do provedor nem suíte oficial. Não utilizada câmera, microfone, Ollama, FFmpeg, Whisper, Poppler, sandbox real ou dados do usuário. Inspeção estática das demais lacunas.

Blobs: vision_input.py 00427913936af7694e84d35d4ccffb8ad4cf277f; documents.py 3d9e370e0ba1e466912320c7c1a59a44bbfc34dd; media_input.py a197fbf8455566c10b693683df5777cb174c4091; intelligence.py d7d7a70fd067ce7b0aa013c8f959231aee5316b2; camera.rs 5eaa3e8eb7b183bd062c9c2108b33324039fd0a9; CameraPanel.tsx 6c1fbede8c14bb6dc6eddb66bde3e9bc0f6b7063; attachment.ts bbe4cc3ffb4b31012b03ab93b7a2211dd640888d; vision-multimodal-v1.14.md db354b601ba467564f5f1a4928ecd846d3965102.

**Parecer:** processamento multimodal delimitado presente, seis achados registrados e uma limitação estrutural reproduzida. Não homologado. Nenhum patch operacional ou merge. Próxima etapa: Workspace v1.15.0 (#27).


## 33. Auditoria 25 — Workspace Engine v1.15.0 (#27)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #27, merge a0eb32398894ec870a24b9f8302c42aff139d76c. Inspeção estática e teste isolado de publicação em diretório temporário com falha de fsync injetada.

| Requisito | Evidência | Estado |
|---|---|---|
| Notas, tabelas, decisões | workspace_collections.py | Contratos tipados, limites, revisão otimista, persistência SQLite e migração WebView explícita. |
| Histórico e vínculos | NoteContent/Revision, workspace-v1.15.md | Três revisões locais por nota, referências textuais para projeto/tarefa/memória/decisão; histórico de exportação separado. |
| Intercâmbio Obsidian | workspace_api.py | Arquivos gerenciados, UUID/digest, publicação exclusiva, histórico, checkpoints e recuperação sem sobrescrita. |
| Sincronização | apply_external | Confirmação, comparação de base/local/externo, revisão e digest, checkpoint e alteração SQLite na mesma transação. |
| Monitor | scan_exports, workspaceVaultMonitor.ts | Somente leitura opt-in de sessão, páginas de até 50, estados de divergência e cursor. |
| Recuperação e validação | testes versionados e #27 | Cobertura histórica de CI/smoke; validação visual no Linux real e recuperação de falhas no candidato pendentes. |

### Achados e ações obrigatórias

- [ ] **A25-01 (alta, durabilidade):** publish grava arquivo temporário exclusivo, fsync de arquivo, hardlink para destino, remoção do temporário e fsync do diretório. Erro no último fsync ocorre após publicação visível; export_note retorna 503 embora arquivo e base registrada possam existir. Reprodução isolada com corpo de publish copiado, check_epoch simulado e falha somente no fsync do diretório: erro propagado, conteúdo final preservado, temporário removido, nova tentativa recusada sem sobrescrita. Não comprova persistência após perda de energia. Reconciliar A09/A16; distinguir operação não publicada de publicação com durabilidade incerta, consultar identidade/digest e permitir recuperação idempotente sem sobrescrever edição externa. Testar crash/ENOSPC e falhas em cada fronteira DB/filesystem.
- [ ] **A25-02 (alta, integridade referencial):** NoteContent valida strings e exige projeto quando existe taskKey, mas não confirma existência/pertencimento da tarefa ou referências a memória/decisão. Note.id aceita string até 64, enquanto exportação exige UUID. export_note registra conteúdo fornecido pelo cliente sem verificar versão salva da nota; o monitor pode reportar órfãos. Não equivale a bypass comprovado. Definir semântica de referência histórica/ativa, validar vínculos novos e IDs exportáveis, preservar referências indisponíveis sem apagá-las, vincular exportação a snapshot/revisão quando anunciada como nota salva. Testar migração de IDs legados, remoção de destinos e autorização por registro.
- [ ] **A25-03 (capacidade e concorrência):** coleções são blobs JSON inteiros, limite de 24 MiB de requisição/coleção e atualização global por revisão; 50 notas ativas + 50 arquivadas, 50 decisões, dez tabelas, três revisões por nota; 1000 exports e 2000 checkpoints. Não há neste fluxo política de retenção de checkpoints/exportações para liberar espaço. Medir RAM/disco/WAL, latência e conflitos de edição; implementar paginação e retenção auditada, preservar checkpoints que sustentam bases de sincronização e restaurabilidade. Não descartar histórico automaticamente.
- [ ] **A25-04 (revogação e privacidade):** operações verificam epoch e permissões; há janelas entre última verificação e commit/publicação do hardlink. Testar interleavings do stop independente do lock, cancelamento durante scan e confirmação externa, sem alegar bypass observado. Rever read_file: arquivo regular de dono atual, único link, sem escrita de grupo/outros, mas pode ser legível por terceiros se diretório não proteger; validar cadeia de diretórios e permissões efetivas, sem modificar arquivos Obsidian do usuário. Garantir auditoria sem conteúdo sensível e respeitar isolamento de perfis.
- [ ] **A25-05 (sincronização e continuidade):** apply_external usa bytes lidos e digest conferido, preserva arquivo externo e checkpoint na transação; edição externa após leitura pode gerar nova divergência e não deve ser sobrescrita. Monitor paginado percorre exportações vivas, não snapshot global fixo; testar mudanças durante paginação, cópias movidas, conflito simultâneo, CRLF, duplicatas, interrupção e reabertura. Backup SQLite não inclui alterações externas nunca capturadas; consolidar backup/restore do conjunto autorizado DB/Vault e recuperação de resíduos sem remover dados externos.
- [ ] **A25-06 (homologação):** preservar fluxo manual, DA-001, contratos IPC e dados legados; não confundir monitor de sessão com sincronização automática permanente. Reexecutar testes de coleção, migração, histórico, scan/apply, concorrência, limites, rollback e regressão Agenda (módulo compartilhado), UI/IPC e Obsidian real. #27 registra CI verde em 84c1fc3 (runs 46800394229/46800394228) e backend/frontend/build locais em 386028a; smoke nativo deste último e validação visual real ficaram pendentes. Não certificam baseline atual. Atualizar documentação de estado e schema sem declarar homologação.

### Evidência executada e limites

Teste efetivamente executado com Python no container, diretório temporário descartável, reprodução literal do corpo de publish, check_epoch simulado e unittest.mock.patch injetando OSError somente em os.fsync(fd do diretório). Quatro verificações aprovadas: erro propagado; arquivo final com bytes esperados; nenhum temporário restante; repetição recusada e original preservado. Operações reais de filesystem na fixture, não importação integral do módulo nem teste de energia/disco real. Testes oficiais de aplicação externa, rollback de checkpoint e migração inspecionados, não executados nesta etapa. Nenhum dado do usuário, Obsidian real, build ou smoke utilizado.

Blobs: workspace_collections.py f7904462c425049a7191b1ebc2d9cab6444b052e; workspace_api.py e0ebaa561d149b6b27ac5a8379322aa0c139262c; test_workspace_vault_apply.py 6f00f4f12d30c2217f53f4c5491677738472a235; workspaceVaultMonitor.ts 57c2a8de9d762a74a1b5cef80511e7946444324b; workspace-v1.15.md 27ecd5fe3972e233dd1ea53894f1b1df2e7a2373.

**Parecer:** escopo delimitado da v1.15 presente; seis achados registrados e quatro verificações isoladas. Não homologado. Sem patch operacional ou merge. Próxima etapa: Agenda v1.16.0 (#28).


## 34. Auditoria 26 — Agenda & Scheduler v1.16.0 (#28)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #28, merge 28991aa7c1f6346cd51626370525ccbd1ab1fa80. Inspeção estática e teste sintético SQLite efetivamente executado.

| Requisito | Evidência | Estado |
|---|---|---|
| Eventos e recorrência | agenda_events.py | Até 100 eventos, dias civis 2000–2099, fuso IANA, séries diárias/semanais 2–52. |
| Persistência | workspace_collections.py, schema_objects.py | Coleção revisada SQLite, migração explícita, reservas por evento/dia/fuso. |
| Scheduler | agenda_scheduler.py | Consentimento de sessão, tick de 60s, recuperação hoje ou sete dias anteriores, pausa e epoch. |
| Entrega | AgendaSessionReminders.tsx | Contagem pendente em RAM drenada no claim; reserva durável não equivale a aviso exibido. |
| iCalendar | agendaCalendar.ts | Subconjunto de dia inteiro, UID e RRULE limitados; preferências locais não transferidas. |
| Projetos e continuidade | eligible_tasks, #120 | Dependências de tarefa consultadas; não executa agentes. Compromissos/Diário em PR aberta. |

### Achados e ações obrigatórias

- [ ] **A26-01 (alta, confiabilidade):** claim_due reserva ocorrência com INSERT OR IGNORE; collect soma pending em RAM; claim zera pending antes de entregar resposta. Perda de resposta/restart/pausa entre reserva e apresentação pode impedir novo aviso. Limitação já documentada em #28. Fixture SQLite executada com chave primária equivalente e reprodução do estado pending: primeira reserva=1, repetição após resposta perdida=0, histórico=1; três asserções passaram. Não é teste de transporte real. Introduzir recibo durável e estados distintos reservado/entregue/reconhecido, repetição deduplicada e reconsulta autorizada; não prometer entrega exatamente uma vez. Preservar consentimento, silêncio e minimização de conteúdo.
- [ ] **A26-02 (consistência temporal):** chave evento/dia/fuso permite nova reserva se fuso for alterado; expiração de histórico após 60 dias e relógio do host podem permitir repetições em cenários de alteração temporal. Definir identidade da ocorrência e semântica de edição, testar DST, fusos extremos, mudança de relógio, séries editadas, reconhecimento e recuperação de dias perdidos. Não considerar edição de fuso erro por si só.
- [ ] **A26-03 (alta, revogação e privacidade):** sessão vinculada ao epoch e guard agenda.notify; collect checa epoch antes do commit, mas pending é entregue sem recibo e UI não faz revalidação final antes de notify. Testar stop/restart durante claim e resposta tardia. Contagem agregada preserva conteúdo; manter autorização específica por domínio, não conceder execução por lembrete. eligible_tasks considera estado atual do projeto/dependências mesmo em recuperação histórica; explicitar semântica. Nenhum bypass demonstrado.
- [ ] **A26-04 (completude/contratos):** eventos apenas de dia inteiro, sem horário, exceções de recorrência ou alarmes iCalendar. Importação/exportação preserva subconjunto, não equivalência plena: DESCRIPTION/LOCATION aceitos mas não transferidos ao modelo, fuso e preferências locais não exportados. Explicitar perdas antes da confirmação; validar round-trip, UID duplicado, Unicode e limites. Ampliar formatos somente mediante contrato aprovado.
- [ ] **A26-05 (integração e lifecycle):** #120 (head 307e5656cccc049aa1f0a4aa03f8ae7a0c4e50a7, aberta) estende compromissos e Diário, usa migração 12→13; reconciliar com master schema10 e PRs de migração pendentes. Reutilizar #118 para lifecycle conjunto sem invalidar opção explícita de backend ativo com janela fechada; preservar reautorização após restart, isolamento de perfil e desligamento. Integrar #109/#113/#122 sem iniciar agente ou editar objetivo por evento.
- [ ] **A26-06 (homologação):** #28 relata 512 backend/57 frontend e build Vite em a7678d7, temporizador real e Chromium com ponte IPC de teste; smoke Tauri e systemd real pendentes no HEAD final. Revalidar concorrência, reserva/entrega, recuperação, pausa, limites de histórico, Agenda/Workspace/Planner, permissões, Linux real, iCalendar externo e notificação gráfica. Atualizar documentação distinguindo legado de Foundation; não modificar código legado.

### Evidência executada e limites

Executado Python/SQLite em memória no container, tabela agenda_deliveries com chave (event,day,zone), INSERT OR IGNORE e modelo do esvaziamento de pending antes do recebimento. Resultado: primeira reserva 1, nova contagem após perda simulada da resposta 0, registro durável 1. Três asserções aprovadas. Não importado scheduler nem executado HTTP, threads, systemd ou notificação gráfica. Testes oficiais inspecionados, não executados: fronteiras civis/DST, concorrência, epoch, recuperação, pausa, reinício e dependências de projeto.

Blobs: agenda_events.py b261096bd03c942d9497a192911a8faaab072d7d; agenda_scheduler.py 9ad2e789cb13d5525cb42a85b341ca8461c95aad; agendaCalendar.ts 56a7683e4229cceb7820673df1a344cd95b120e6; AgendaSessionReminders.tsx 2bc309dfb6d2adaa033d49beb4563d9abbb3ae0e; test_agenda_reminders.py d92506848389332ed84eb3b9b544a380e27fa2f2; schema_objects.py d672f2c2e283aa3bd1ae1068744bcd1fac120d12; agenda-scheduler-v1.16.md 84f83f266146ceae0c49728956435ce113a5bf77.

**Parecer:** escopo delimitado de agenda e lembretes presente; seis achados registrados e três asserções isoladas. Não homologado. Sem patch operacional ou merge. Próxima etapa: Maintenance v1.17.0 (#29).


## 35. Auditoria 27 — Maintenance Engine v1.17.0 (#29)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #29, merge d623ae40bf9cc27824ae0246790932c0efc9d49a. Inspeção estática e dois ensaios isolados efetivamente executados em Git/SQLite sintéticos.

| Requisito | Evidência | Estado |
|---|---|---|
| Integridade SQLite | maintenance_check.py | quick_check, objetos/schema, estimativa de espaço, prazo de 1s com progress handler. |
| Backup e recuperação | database_backup.py, resources_api.py | Cópia verificada, publicação exclusiva, lock entre processos, recuperação separada com Guardian parado. |
| Retenção | retention_plan/remove_retained_backup | Revisão vinculada a instância/epoch/metadados, confirmação por arquivo e verificação da cópia protegida mais recente. |
| Monitor | MaintenanceReportPanel.tsx | Consulta opt-in por sessão visível, 5/15/60min, alertas de mudança, uma chamada por vez. |
| Atualizações | maintenance_plan.py, local_update_status.py | Evidências locais, origem/refs/ancestralidade, cache pacman; sem implantação. |
| Automanutenção | #63/#86/#118 abertas | Validação independente, atualização e lifecycle ainda em consolidação. |

### Achados e ações obrigatórias

- [ ] **A27-01 (alta, atualização):** update_plan usa dirty do relatório anterior (validade de até 20min para status local), confirma URL, commits e ancestralidade, mas não recalcula estado do worktree. Ensaio Git descartável confirmou que editar arquivo rastreado após coleta mantém flag limpa armazenada, HEAD/ref e ancestralidade válidos. Revalidar estado real imediatamente antes de apresentar candidato e, sobretudo, antes da implantação; vincular evidência e aprovação ao SHA e estado exatos, não tratar URL como autenticação criptográfica. Plano atual é somente leitura; nenhuma implantação indevida demonstrada. Reconciliar #63.
- [ ] **A27-02 (alta, durabilidade):** copy_database publica hardlink antes de fsync do diretório; retenção executa unlink antes de fsync. Falha posterior pode retornar 503 embora efeito esteja visível. Reconciliar A09/A25, recibos idempotentes e estados de durabilidade incerta; conferir nome/digest e preservar dados, não repetir exclusões automaticamente. Teste histórico de fsync com ENOSPC não demonstra todas as fronteiras de publicação. Exigir testes específicos de falhas após link/unlink, crash e recuperação. Nesta rodada não se repetiu o ensaio de fsync.
- [ ] **A27-03 (alta, integridade semântica):** quick_check e integrity_check não substituem foreign_key_check nem verificação de invariantes entre domínios. Fixture SQLite sintética confirmou ambas retornando ok com referência órfã detectada por foreign_key_check. Não comprova corrupção no banco NEXUS; adicionar verificação de referências aplicável ao schema e integridade lógica entre projetos/memórias/Workspace/Agenda, distinguir compatibilidade, integridade física e consistência lógica. Limites de tempo e autorização preservados.
- [ ] **A27-04 (recuperação integral):** backup cobre SQLite, não Vault, configurações, artefatos, serviços externos ou chaves. Limites de 20 backups/20 recuperações, retenção confere apenas a cópia protegida mais recente; preservar cópias de recuperação e verificar capacidade/destino, WAL, inodes, versões e restauração em instalação descartável. Definir manifesto e recuperação autorizada de conjunto consistente; nunca substituir banco ativo automaticamente. Reconciliar A07/A09/A16/A25/#118.
- [ ] **A27-05 (monitoramento e autodesenvolvimento):** monitor do painel encerra ao ocultar/sair; update_plan consulta o monitor independente, não testa código nem instala atualizações. findings não sinaliza explicitamente todo estado indisponível (por exemplo update unavailable/disabled e pacman unavailable), apesar de texto do relatório indicar indisponibilidade; não anunciar resolução sem evidência suficiente. Consolidar #63/#86 com validação de backend/frontend na inicialização, notificações de falha, orçamento, isolamento, aprovação independente e rollback supervisionado; sem autoaprovação ou alteração de permissões.
- [ ] **A27-06 (homologação):** verificar deadline/cancelamento em SQLite e subprocessos, concorrência, revogação, retenção, recuperação e startup/shutdown, dados simulados e falhas de armazenamento. #29 registra 522 backend/57 frontend e build em a483d37, Chromium com IPC de teste; smoke Tauri e systemd real ficaram pendentes, CI não executou jobs por restrição histórica de cobrança. Revalidar candidato integrado com #43, #63, #118 e #86. Não declarar autoatualização pronta nem certificar master por evidência histórica.

### Evidência executada e limites

Container, Python e Git local sem rede, diretório temporário descartável. Git: commits base/candidato, referência origin/master local, relatório dirty=False, alteração rastreada posterior; git status confirmou modificação, refs permaneceram idênticas e merge-base --is-ancestor passou. SQLite em memória: esquema sintético parent/child com FK órfã, quick_check e integrity_check retornaram ok; foreign_key_check detectou uma violação (3 asserções). Ensaios de predicados/semântica, não importação integral dos módulos NEXUS. Testes oficiais inspecionados, não executados nesta rodada; nenhum dado real, atualização, serviço, build ou smoke.

Blobs: maintenance_check.py 86fd6f9dc25ea949b90717226eb2fa2673d21b87; maintenance_plan.py 3ff3f9dd6b636c850726baed3cd951b0c8d79f0c; database_backup.py 0c1a85bf529e7cc85d3116997586fd004d819d62; resources_api.py 678d5967420ca58bccd8ca267b836c5ab6689382; local_update_status.py 003bdff3169ba61a7d7648235be53b8de27e5869; MaintenanceReportPanel.tsx 53dc887587d97ee9dcdf89ba0d7291f5b5e3691d; test_maintenance_plan.py 74d04484899b9cb3ce7d1cf8fd44aa65994e0b7e; maintenance-v1.17.md a5876309c62134a018dcea9612c14a4bc79c6430. PRs abertas: #63 6a804656efa68792d9cfea0aba29dfcb702d65e2; #86 9c707d429085382055c6b2d2ce9cfd5f6b6d4b85; #118 db647ff08fa2e5939a145b322270b548054b1684.

**Parecer:** manutenção local delimitada presente; seis achados registrados e dois ensaios isolados concluídos. Não homologado. Nenhum patch operacional ou merge. Próxima etapa: Guardian Security v1.18.0 (#30).


## 36. Auditoria 28 — Advanced Guardian v1.18.0 (#30)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #30, merge 33d0e209195cadddb0d1c6a04b875b9803402c5f. Inspeção estática e ensaio isolado de publicação de credencial sintética.

| Requisito | Evidência | Estado |
|---|---|---|
| Política deny-default | guardian.py: Policy/RuntimeGuardian | Ações permitidas, negadas ou sujeitas a aprovação; parada bloqueia ações não isentas. |
| Aprovações | Approval/approve/require | Uso único, ação/escopo/consumidor, epoch, TTL máximo 15/60s, capacidade 100, emissão interna. |
| Parada | set_stopped, guardian_api.py | Event e epoch, marcador e SQLite; erro específico se persistência não confirmada. |
| Auditoria | guardian.py, guardian_api.py | Timestamp/ação/decisão, filtros e cursor, até 100 por página; sem proteção criptográfica. |
| Credencial | local_credentials.py | Diretório privado, arquivo 0600, bloqueios e rotação offline, um backend por perfil. |
| Inputs nativos | local-input/state | Observações de epoch/instance e autorização; não são capabilities. Dependem de enforcement nos consumidores. |

### Achados e ações obrigatórias

- [ ] **A28-01 (alta, durabilidade da credencial):** publish_token substitui api-token antes de fsync do diretório. Ensaio com corpo da função copiado, token sintético e falha injetada apenas no fsync do diretório confirmou OSError propagado apesar de a nova credencial já estar visível; temporário removido e modo 0600 preservado. Rotação pode reportar falha com credencial alterada; tratar estado indeterminado mediante consulta segura da impressão digital, não expor bearer nem repetir automaticamente. Reconciliar A09/A25/A27. Não houve rotação de credencial real nem teste de perda de energia.
- [ ] **A28-02 (alta, parada e persistência):** set_stopped(True) define Event/epoch antes de persistir. Dupla falha de marcador/SQLite retorna estado de persistência não confirmada; reinício não pode depender da memória anterior. Resume persiste stopped=0, remove marcador e sincroniza diretório antes de limpar Event. Testar falhas em cada fronteira, recuperação conservadora e resposta coerente; manter stop prioritário e explícito, sem retorno automático a execução. A04 já registra risco da dupla falha; não duplicar implementação nem alegar bypass observado.
- [ ] **A28-03 (alta, disponibilidade e auditoria):** require abre SQLite em modo rw e insere auditoria mesmo para ações isentas de parada, inclusive health.read e guardian.read; falha de escrita/lock pode impedir diagnóstico quando mais necessário. Auditoria registra allow antes da última verificação de epoch (A04); decisão de acesso não equivale a efeito concluído. Definir caminho mínimo de diagnóstico/parada resistente a falhas sem relaxar autorização, recibos de decisão/resultado, retenção/limites e evidências de adulteração; testar disco cheio e concorrência. Não guardar segredos/escopos sensíveis no log.
- [ ] **A28-04 (alta, enforcement):** aprovação vinculada a escopo/consumidor/epoch protege consumo, não é autorização permanente de efeito; controlador interno continua responsável pela correspondência do recurso e parâmetros. Revalidar no início, durante e antes de publicar efeitos; revisar todos os consumidores (A18/A22/A23/A24/A25/A26). Testar revogação cross-process, troca de instância, concorrência e cancelamento de filhos próprios. Não confundir parada lógica com isolamento do sistema operacional; preservar sandbox e desligamento independente (#40/#60/#86).
- [ ] **A28-05 (fronteira de confiança):** bearer autentica cliente local, não usuário distinto ou aprovação humana independente. Processo do mesmo UID pode ler arquivos privados; rotação não revoga credenciais de provedores. Documentação explicita limite. Consolidar perfis e credenciais isolados, prevenção de egress, identificação de operações privilegiadas, aprovação independente e migração sem copiar segredos; não declarar criptografia integral ou resistência a processo hostil do mesmo usuário. Preservar proteção POSIX e não ampliar privilégios.
- [ ] **A28-06 (homologação):** reexecutar testes de aprovação, expiração, consumo incompatível, parada/retomada, auditoria, rotação, sessão única, autenticação, pesquisa/integração e IPC nativo; incluir falhas de fsync, SQLite indisponível, reinício, concorrência e operação em curso. #30 registra 532 backend/57 frontend, build web, preflight, leitor Rust isolado e Chromium com ponte IPC de teste em b87dba1; smoke Tauri Linux real pendente. Não certifica baseline atual. Revisar conjunto integrado antes do gate de segurança, com testes negativos de todos os motores.

### Evidência executada e limites

Python no container, diretório temporário descartável, corpo de publish_token reproduzido a partir do blob abaixo, unittest.mock.patch em os.fsync somente para descriptor do diretório. 4/4 asserções passaram: erro propagado; conteúdo do token substituído; temporário removido; modo 0600. Nenhum valor de token exibido. Não importado módulo integral, não executados testes oficiais, backend, IPC, sandbox ou máquina do proprietário. Demais achados são inspeção estática; não demonstram exploração.

Blobs: guardian.py 4d19f44304fb8b9a9c8061300b16c7cd22cec711; guardian_api.py 773adb356640ef37cdb754f6a59a75ce5468e3ec; local_credentials.py 291bd7dde26eed20884108bb427db0908363f07f; test_guardian_approval.py 2e0383e1c5b4e99933a748031811af8610128d02; test_guardian_audit_filters.py 18a180f44cc17e6a252aa39d31d8996dc372a17f; test_local_credentials.py b5e29ffa88f4a2675658631180c66e4ebed2d54c; advanced-guardian-v1.18.md 6b2e4de80554321b561b95db9ea7de625da59bad.

**Parecer:** controles delimitados presentes; seis achados registrados e quatro verificações isoladas executadas. Não homologado. Nenhum patch operacional ou merge. Próxima etapa: Personalization & Profiles v1.19.0 (#31).


## 37. Auditoria 29 — Profiles & Personalization v1.19.0 (#31)

**Data:** 03/12/2026. **Baseline:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. **Origem:** #31, merge d0e94255863e21cf1ae9731e7a49ace58e7dc50e. Inspeção estática e ensaio isolado de ambiente temporário realmente executado.

| Requisito | Evidência | Estado |
|---|---|---|
| Sessões nomeadas | scripts/start-profile.py | Reserva loopback 8765, API e desktop juntos, XDG DATA/CONFIG/STATE/CACHE separados, token e banco próprios. |
| Modo privado/offline | start-profile.py, main.py | Diretórios temporários no privado; network.external removida da política de aprovação em ambos. |
| Modos operacionais | intelligence.py | Economy: 512 tokens de saída e 2 threads; performance: contexto 4096 sem roteamento explícito. Não são quotas globais. |
| Armário | avatarPreferences.ts, AvatarPanel.tsx | Perfis de aparência/voz dentro da sessão, não identidades de segurança; JSON v1 validado. |
| Efeitos | profileSounds.ts, ProfileSoundPanel.tsx | WAV mono PCM 16 bits até 2s, consentimento de uso e volume por sessão. |
| Validação | test_profile_session.py, #31 | Teste versionado de isolamento de memória, token e Guardian; evidências históricas não certificam baseline. |

### Achados e ações obrigatórias

- [ ] **A29-01 (alta, política offline):** modo padrão continua balanced; offline/private removem network.external da política, mas não isolam rede no SO nem controlam egress do Ollama compartilhado. Reconciliar A02/A17/A24/A28 e requisito local-first: autorização explícita, identidade de provedor local, verificação de configuração e ausência de egress em testes controlados. Não declarar vazamento observado. Não alterar rede do usuário nesta auditoria.
- [ ] **A29-02 (alta, privacidade):** start-profile.py herda os.environ e troca quatro diretórios XDG, mas não vincula TMPDIR/TMP/TEMP ao diretório privado. Ensaio descartável reproduziu a construção de ambiente e confirmou que subprocesso Python usa TMPDIR externo ao perfil. Limpeza normal do perfil não remove esse diretório externo. Isso não demonstra que algum artefato privado real vazou; testar resíduos de voz, mídia, logs, cache, crash e serviços compartilhados; delimitar temporários próprios, retenção e limpeza segura, sem prometer eliminação física. Reconciliar A23/A24/A27.
- [ ] **A29-03 (alta, lifecycle):** launcher reserva porta e consulta health autenticado; encerra processos diretos via terminate/kill, sem supervisão explícita de grupos de descendentes. Modo privado depende de ExitStack para limpeza normal, SIGKILL não executa cleanup. Reconciliar #118 e #86 sem duplicar launchers: preservar XDG e modos, supervisão de filhos próprios, readiness de schema, recuperação de resíduos e confirmação de desligamento. Não interferir em Ollama ou processos externos.
- [ ] **A29-04 (fronteira de confiança):** separação de dados e credenciais entre sessões não equivale a isolamento de usuários hostis no mesmo UID. Armários compartilham conversa/memória; efeitos sonoros são deliberadamente da sessão, não do Armário. Documentar limites, testar separação efetiva WebKit e persistência, permissões de diretório e migração/exportação, evitar vazamento por logs e serviços comuns. Preservar dados de outros perfis.
- [ ] **A29-05 (recursos e personalização):** economy limita saída e threads, mas mantém context_tokens solicitado pelo roteamento; performance não representa reserva de hardware. Integrar #64 e A07/A17 para orçamento agregado e medição real; testar desempenho/consumo em cenários equivalentes. Armário ainda usa figuras estilizadas, não avatar 3D aprovado (#116); preservar A21 e DA-001. Efeitos WAV têm limite individual, mas playWave não mantém controle dos sources ativos; testar repetição/concorrência, silêncio, mudança de sessão e liberação de recursos, sem alegar falha de áudio observada.
- [ ] **A29-06 (homologação):** #31 relata 535 backend/62 frontend, build/preflight, Chromium e quatro sessões com API real e cliente de teste no HEAD 6427381; smoke Tauri real pendente. Reexecutar testes de perfil, token, modo privado/offline, reabertura, dados temporários, negação de rede, modo econômico, troca de aparência e importação WAV; incluir encerramento anormal e serviços externos simulados. Não certificar isolamento por mera separação XDG. Nenhuma alteração operacional nesta rodada.

### Evidência executada e limites

Container, Python, subprocesso Python real, diretório temporário descartável. Reproduzida a construção do ambiente de start-profile.py com TMPDIR sintético externo e quatro diretórios XDG de modo 0700. 3/3 asserções: diretórios XDG privados; tempfile.gettempdir() do subprocesso aponta ao TMPDIR herdado fora do perfil; limpeza normal remove o perfil, mas não o diretório externo. Não executado launcher integral, API, Tauri, Ollama, áudio, rede ou dados reais. Teste de predicado de ambiente, não reprodução de vazamento. Testes oficiais inspecionados, não executados.

Blobs: start-profile.py 044ca9154c6a81fd4db3ba05e1fa194915744d6b; main.py c75dde0e12233bfa4eb0bb5bd2a3b33de113a5e6; test_profile_session.py 1e9924048cb56db8000288583f83dedce6616137; intelligence.py d7d7a70fd067ce7b0aa013c8f959231aee5316b2; avatarPreferences.ts 229ec988efcb9e744e38d881d61fe52fb21028a4; profileSounds.ts df68ae736df1cebea335643e210e4e0498630492; ProfileSoundPanel.tsx 4e305f6cccd507122ff055b9c1046768c31403df; profiles-personalization-v1.19.md 29be92a10b0c811de66c9ba0ffe4af5335f873c1.

**Parecer:** escopo delimitado de perfis e personalização presente; seis achados registrados, três asserções isoladas aprovadas. Não homologado. Sem patch operacional ou merge. Próxima etapa: Distributed Intelligence v1.20.0 (#32).


## 38. Auditoria 30 — Distributed Computing v1.20.0 (#32)

**Data:** 03/12/2026. **Baseline e merge #32:** 5574f54302ee5ef5d9635f9e4ae696be86fb54be. Inspeção estática e fixture Python/SQLite executada no container.

| Requisito | Evidência | Estado |
|---|---|---|
| Planejamento | computePlacement.ts | Prioridade local, CPU/RAM/VRAM/NPU, digest e custo declarado; sem reserva efetiva. |
| Transporte | compute_api.py | Até 16 peers cadastrados, OpenSSH com chave dedicada, host key estrita, sem forwarding, aprovação Guardian. |
| Workload | compute_worker.py | Protocolo sha256-v1, UUID e 16 MiB sintéticos, sem dados de conversa/modelos. |
| Limites e recibos | compute_worker.py | Um trabalho por executor, 12 novos/min, 10.000 recibos, reserva persistida antes de calcular. |
| Revogação | compute_api.py | Epoch, cancelamento, desconexão e configuração do peer; prazo de 12s no coordenador. |
| Inferência distribuída/federação | #32/#33/#64 | Fora do benchmark atual; não confundir roteamento ou execução remota de teste com inferência multi-nó. |

### Achados e ações obrigatórias

- [ ] **A30-01 (alta, capacidade e continuidade):** run_job preserva reservas interrompidas com elapsed=NULL, sem expiração; limite de 10.000 inclui todas as reservas. Fixture SQLite com 10.000 reservas antigas e interrompidas demonstrou ausência de quota recente, capacidade global esgotada e recibo interrompido preservado. Limite deliberado para impedir reexecução silenciosa, não defeito de deduplicação. Definir ciclo de vida de recibos, retenção auditada e mecanismos de capacidade sem reutilizar identidades; separar recuperável, interrompido e concluído. Não excluir automaticamente evidência.
- [ ] **A30-02 (alta, identidade e revogação):** revoked compara epoch, cancelamento e entrada host/port/user do peer; não fixa identidade criptográfica da chave de host/configuração de credencial ao recibo local. Repetição do UUID é idempotente no mesmo executor, mas não necessariamente após remapeamento do ID do peer ou troca de executor. Vincular solicitação/recibo ao nó autenticado e geração de cadastro; revalidar antes de consumir autorização e receber resultado, exigir nova revisão ao mudar destino. Preservar host key estrita, negação offline e não reenviar dados privados. Nenhuma conexão indevida demonstrada.
- [ ] **A30-03 (alta, evidência):** worker valida digest conhecido dos dados sintéticos; coordenador aceita protocolo, UUID e elapsed_ns positivo dentro do limite, não comprova tempo medido ou capacidade física do nó. SSH autentica endpoint, não atesta execução honesta. Para avaliações, registrar identidade e versão do worker, parâmetros/hardware, origem do recibo, duração total e incerteza. Benchmark CPU não mede NPU/VRAM, latência de inferência ou inteligência. Reutilizar #38/#64 sem promover resultados declarados a evidência verificada.
- [ ] **A30-04 (recursos):** placement avalia capacidade informada, prioriza local e custo relativo, sem reserva, atualização de disponibilidade remota ou coordenação multi-nó. Coordenador limita um benchmark; não constitui quota global compartilhada com geração, mídia ou agentes. Reconciliar A07/A17/A22 e #64; medir carga real, filas, orçamento, falhas e recuperação, sem introduzir inferência distribuída antes dos contratos e autorizações.
- [ ] **A30-05 (completude e continuidade):** #33 aberta descreve federação autenticada, ainda proposta; #64 aberta integra provedores locais, não inferência distribuída. Projetar colaboração opt-in, identidade, proveniência, permissões por tarefa, revogação, compatibilidade, isolamento e recuperação. Não permitir confiança transitiva, replicação não autorizada, compartilhamento automático de memórias ou comando arbitrário. Manter benchmark sintético como contrato independente e limitado; persistir recibo/identidade do trabalho no coordenador para recuperação após reinício, respeitando retenção.
- [ ] **A30-06 (homologação):** #32 relata 542 backend/65 frontend, build/preflight e OpenSSH real em loopback no HEAD bf6eaf8, recuperação de recibo e rejeição de host key incorreta. Smoke Tauri no Linux alvo e medições entre máquinas físicas pendentes. Reexecutar suite no SHA integrado, incluindo interrupção, quota/capacidade, mudança de configuração, perda de resposta/restart, ausência de rede no offline, isolamento da conta do worker e medição real sob autorização. Não confundir loopback histórico com validação física atual.

### Evidência executada e limites

Python no container: cálculo SHA-256 de 64 blocos de 256 KiB zerados, digest igual a EXPECTED; SQLite em memória com DDL equivalente a receipts e 10.000 registros sintéticos antigos elapsed=NULL. 4/4 asserções passaram: digest esperado; zero reservas recentes; limite global alcançado; reserva interrompida mantida. Reprodução de cálculo/consultas, não importação do módulo integral nem execução do protocolo SSH. Testes oficiais inspecionados, não executados nesta rodada. Nenhuma conexão remota, máquina física, credencial real, build ou smoke.

Blobs: compute_api.py ffe6a590cd85194233e30bebb6acf8b333e7f7c6; compute_worker.py 866dc797fc467ec03bfc1402043db5533e591caf; computePlacement.ts ad7fa7a75edb31a72c50dd47f31c7e3df686babd; ComputeBenchmarkPanel.tsx 7e017f66a247fa6538caa4b7cda6ac87cab5e97a; test_compute_jobs.py 5b837d100e93f360716d6c8d91ad1127b721f199; distributed-computing-v1.20.md 5fc8fb42faf89f58685b88d24accf9dc73d06141. PRs abertas consultadas: #33 788c2cad8b91e2fc6a13be6c0cadb94f31299c80; #38 f5acbef8a480668f26d3fe1146d60092cee8c2d9; #64 b2fdf72e2dead4a3da1e7dea44126e859796ce59.

**Parecer:** benchmark distribuído delimitado presente; inteligência distribuída geral incompleta. Seis achados registrados; quatro asserções isoladas aprovadas. Não homologado. Sem patch operacional ou merge. Concluído o inventário individual das 30 etapas v0.1.0–v1.20.0. Próximo passo: consolidar e deduplicar os achados, revisar demais PRs mescladas e issues encerradas contra evidência de código/testes, organizar dependências e plano de correção antes do gate integrado. Não fechar G1–G8 com base nesta inspeção.


## Autodiagnóstico contínuo — decisão aprovada pelo proprietário (05/12/2026)

Substituir a dependência rotineira de ensaios manuais de 72h por observabilidade contínua e investigação supervisionada durante uso real; manter ensaios controlados quando necessários. Não declarar equivalência entre uso cotidiano e carga controlada. O ensaio de 8h é evidência do candidato testado, não certificado da versão final.

### Inventário inicial verificável

No candidato d1894c08f412287e4dfe52edc9e6b362a4a3cbab:
- `apps/backend/nexus/resources.py`: snapshots RAM/swap, cgroup v2, disco/temporários, CPU e GPU; reaproveitar sem replicar coleta.
- `linux_diagnostics.py`: inventário Linux e PID do backend; não acompanha tendências.
- `maintenance_check.py`: quick_check e compatibilidade de schema, somente leitura e prazo delimitado; reaproveitar.
- `maintenance_plan.py`: leitura do status de atualização e validação de refs locais, sem executar candidato.
- `docs/architecture/maintenance-v1.17.md`: monitor opcional vinculado à visibilidade do painel, não garante monitoramento quando fechado.
- `scripts/consolidation/endurance_pilot.py`: ensaio explícito isolado, não supervisor de produção.

A branch `feature/local-ci-self-update` contém `scripts/local-ci/monitor.py`, serviço oneshot/timer de 5 min, descoberta de atualizações offline, journal SQLite e validação separada. Esse diretório não está presente na árvore do candidato acima; não presumir integração nem versão instalada. Unidade offline limita famílias de endereços a AF_UNIX, CPUQuota 25%, MemoryMax 256M e TimeoutStartSec 180. Não remover essas restrições para consultar API TCP nem introduzir fetch periódico não autorizado. Reconciliar serviço com código Foundation e fluxo de atualizações antes de instalar.

### Implementação e aceite (pendentes)

- [ ] Identificar PR/branch canônica do serviço local, contratos de estado e versão instalada. Consolidar uma única responsabilidade de supervisão, sem duplicar launchers, timers ou journal.
- [ ] Telemetria local: reutilizar coletores Foundation, registrar identidade PID/starttime e versão, RSS/FD dos processos próprios e descendentes identificados, latências, erros, filas, recursos e estado do banco. Distinguir métricas do host e do NEXUS, ausência de sensor e intervalos sem amostra. Sem conteúdo de conversas, tokens ou caminhos privados desnecessários.
- [ ] Supervisor de baixo custo: amostragem com orçamento explícito, retenção limitada, registro privado, agregação e controle de concorrência; evitar inferência extra em cada coleta. Não interferir no perfil ativo, serviços externos ou suspensão/desligamento autorizado. Parar quando usuário revogar permissões; não reiniciar contra sua vontade.
- [ ] Detecção de tendências: estabelecer baseline por versão e carga, janela de aquecimento, limites conservadores e persistência da anomalia antes de alertar. Não atribuir automaticamente swap do host a vazamento do NEXUS; diferenciar cache, pressão, crescimento persistente e falta de evidência.
- [ ] Alertas deduplicados: registrar incidente e evidência, notificar somente quando requer ação do proprietário; escalonar falhas de integridade, risco térmico ou segurança. Respeitar Guardian e desligamento.
- [ ] Diagnóstico/correção: reproduzir em fixture ou worktree isolado, preparar patch e testes, apresentar diferenças e riscos para revisão. Sem modificar código ativo, autoaprovar permissões, publicar, fazer merge, instalar atualização ou restaurar dados sem autorização aplicável. Revalidar e preservar rollback; registrar aprendizado com proveniência.
- [ ] Testes determinísticos de tendência, pressão de recursos, indisponibilidade, PID reutilizado, interrupção, retenção, deduplicação, autorização, ausência de egress e sobrecarga. Testar serviço real no Linux alvo, inclusive painel fechado, parada e recuperação. Critérios numéricos de produção a definir com base em evidência e aceite; não aplicar limites de ensaio como política de encerramento do host.
- [ ] Antes da homologação: revisar risco residual, carga representativa, regressões, concorrência, segurança, integridade e recuperação. Exigir 72h se o risco justificar; nenhuma redução de G1–G8 ou das obrigações de retirada controlada do legado.

**Estado:** decisão registrada e inventário estático inicial; monitoramento longitudinal e autocorreção ainda não implementados nesta alteração.


### Evidência nativa e reconciliação do Local CI (#63)

Evidência local do SHA 821d1d35e6fa02f326084bb7e51d8f7b16669f87: [registro da PR #129](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7431683524). Build release, 828 testes backend, 74 frontend, 2 Rust selecionados, 12 harness, smoke 125,835s com duas amostras reais, backend/desktop identificados, revogação de sete rotas, reinício e integridade SQLite aprovados. Não comprova entrega de alerta nativo, tendência prolongada, carga real de inferência nesta versão ou execução de correções.

Comparação estática com #63 no SHA 6a804656efa68792d9cfea0aba29dfcb702d65e2: 26 arquivos scripts/local-ci e módulos de atualização/controladores ausentes do candidato; guardian.py, guardian_api.py, main.py, resources_api.py, schema.py, schema_objects.py e local_update_status.py divergem. Não sobrescrever arquivos nem copiar a branch inteira como resolução de conflitos.

| Área | Obrigação de reconciliação antes de executar candidato |
|---|---|
| Guardian | #129 tem consumidor, TTL, epoch, instance, audit cursor/filtros e publicação protegida; #63 tem stop_generation persistente, controle interprocesso e storage gerenciado. Unificar revogação entre processos, preservar todas as proteções atuais, testar stop/resume rápido, contenção SQLite, reinício e falhas de persistência. |
| Persistência | #129 schema12 e perfil isolado; #63 Guardian estável fora dos dados por release. Migração explícita do estado e auditoria, sem perder stop ou restaurar grants; compatibilidade com backup e rollback. |
| Executor | validate-candidate.py, UpdateController e supervise_unit já existem na #63; manter unidade/transiente, Bubblewrap, quotas e ambiente offline; confirmar identidade e integridade de controlador confiável, aprovação de base/head e cancelamento. Não expor argv a modelos ou API de diagnóstico. |
| Plano de validação | Harmonizar locks, Node22, testes Rust completos, regressões do autodiagnóstico e testes locais de #63; revisão independente do uso de Selenium não integralmente pinado e comando Tauri release sem argumento Cargo --locked no plano antigo. Não certificar checks somente pelo código de saída ou por replay sintético. |
| Evidências | Status local é leitura consultiva, não grant, atestado de código ou validação. Rejeitar JSON ambíguo, dados não finitos, symlink/hardlink e timestamps sem fuso; preservar estado inválido/obsoleto. Journal é histórico, não autorização. |
| Incidentes | Vincular incidente real e causa reproduzida, candidato e patch revisado ao resultado do executor canônico; nenhuma correção validada sem evidência independente e aprovação aplicável. Aprendizado só com proveniência e revisão. |

Estado desta alteração: endurecimento do leitor de evidências e inventário de incompatibilidades. Nenhuma mudança em #63, nenhum serviço instalado ou merge; a reconciliação efetiva de Guardian/schema/controladores permanece bloqueante para autocorreção. Não usar processo alternativo para contornar a dependência. A auditoria e testes de regressão do novo leitor não fecham G1–G8.


### Guardian: compatibilidade interprocesso opt-in

O RuntimeGuardian conserva por padrão o controle de perfil atual. A opção explícita shared_control=True requer banco de segurança já provisionado, diretório privado, arquivo regular privado de proprietário correto, link único e identidade de inode estável. Reutiliza a geração de stop/resume do journal da #63 (MAX id de eventos autorizados), mantém epoch local, consumidor, TTL, uso único, instance, auditoria e publicação de observações. Estado compartilhado e geração são lidos com timeout SQLite delimitado; falha, substituição do banco ou regressão observada da geração bloqueiam operações. Um stop/resume ocorrido entre duas consultas invalida grants e epochs antigos quando a geração avança. Lease interprocesso privado serializa stop/resume e publicação de observações; erro de lease impede confirmação global da parada e conserva o latch local. Falhas de leitura impedem autorização; armazenamento estável não deve sofrer rollback ou prune de auditoria durante uso. Gravação simultânea com código antigo que não usa o lease não é suportada. Não é proteção contra adulteração pelo mesmo UID. Não se habilita shared_control automaticamente em main.py, nem migra banco, nem chama executor: provisionamento estável e migração da #63 ainda precisam de reconciliação e teste nativo. Testes de duas instâncias, subprocesso, revogação não observada, publicação, identidade, regressão, links e permissões foram adicionados; execução local pendente.


### Armazenamento Guardian independente — provisionamento revisado

Reconciliado o formato guardian.db + migration.lock (b'1') da #63 no módulo guardian_storage.py. Separar provision_guardian (operação explícita, fonte e diretório privado de destino existentes, confirmação de quiescência e lease exclusivo não bloqueante da pasta Foundation) de open_guardian (somente abre banco provisionado com shared_control=True). A migração copia apenas guardian_state/guardian_audit, preserva todos os IDs de auditoria, força stop e exige resume explícito inclusive para perfil antes ativo; grants em memória não são copiados. Código legado que não usa o lease também precisa estar encerrado por confirmação do operador. Não cria destino implicitamente, não substitui banco, rejeita symlinks/hardlinks, schema divergente, destino dentro de rollback e publicação parcial; ausência de banco ou marcador inválido não autoriza reset. Publicação em arquivo temporário com fsync e link sem substituição; falha entre banco e marcador exige revisão. Prazo de migração 30s é orçamento cooperativo, não limite absoluto de syscall. Testes descartáveis cobrem auditoria, stop, grants, lock real do backend, ausência de reset, schema, caminhos e interrupção. Sem provisionamento no host, sem alteração de main.py: ainda é preciso reconciliar consumidores que leem guardian_state/audit do nexus.db, backup/restore, timeline e as rotas de manutenção, além de fixar a identidade do launch gerenciado e integrar o executor #63. Não habilitar armazenamento externo parcialmente nem fazer rollback para código que utiliza estado antigo.


### Consumidores do Guardian independente — primeira reconciliação

A timeline usa a origem de auditoria do Guardian efetivamente ativo (guardian.path), com leitura distinta do banco de aplicação quando necessário, sem combinar registros legados duplicados nem cair para a origem antiga quando a segurança está indisponível. A API verifica geração/epoch e mantém a leitura de auditoria permitida durante stop quando a política permite. O backup de dados em modo compartilhado marca a cópia legada guardian_state como stopped, não toca no banco independente e exige schema atual. Recuperação continua criando cópia separada; nunca restaurar guardian.db a partir de backup de aplicação. Backup, recuperação e remoção por retenção usam o mesmo lease curto de publicação autorizada do Guardian, revalidando ação e epoch antes da alteração final. O launcher comum start-profile elimina NEXUS_GUARDIAN_ROOT/NEXUS_MANAGED_RELEASE herdados para não adotar a identidade do ambiente gerenciado. Sete regressões novas cobrem leitura de auditoria, backup, recuperação, revogação e API com store descartável injetado. Não é ativação do backend gerenciado, nem auditoria exaustiva de todos os consumidores: revisar demais pontos de escrita/controle, migração do launcher e compatibilidade com #63 antes de ligar shared_control no startup. Nenhum executor ou serviço ativo é alterado. Falhas de fsync após publicação de backup permanecem pendentes de classificação explícita no gate de recuperação.


### Startup gerenciado — contrato reconciliado no backend

Seleção explícita do Guardian externo através do layout canônico <raiz>/managed/state/<sha>/nexus/foundation e <raiz>/security, com NEXUS_MANAGED_RELEASE e NEXUS_GUARDIAN_ROOT coerentes. Exige diretórios e arquivos privados, dados existentes, marcador de migração concluída, release selecionado por current e approved-release correspondente, sem instalação pendente. Se o layout for gerenciado, a ausência de ambas as variáveis também bloqueia fallback. Perfis privados não adotam segurança gerenciada; padrão gerenciado offline quando não especificado. Backend abre o store provisionado antes de inicializar o schema de aplicação e preserva os leases de credencial existentes. O guardian_state legado fica stopped por compatibilidade defensiva; a autorização continua no store independente. Health autenticado inclui release_sha apenas no startup gerenciado. Não é atestado criptográfico do artefato: a verificação integral continua responsabilidade do launcher confiável #63. O startup permite observar/retomar Guardian parado, sem habilitar ações não isentas; o launcher #63 ainda exige geração ativa antes de lançar. 13 casos novos de lifespan/identidade/falha/isolamento normal. Não houve instalação real. O package-health.py da #63 utiliza somente NEXUS_MANAGED_RELEASE em sandbox e por isso requer adaptação explícita para criar um store e layout descartáveis; não abrir exceção que permita fallback. Launcher/serviços/controladores, teste de empacotamento e integração nativa ainda pendentes. Nenhum merge.


### Reconciliação do launcher e probe de pacote (#63)

Portados do SHA 6a804656efa68792d9cfea0aba29dfcb702d65e2 os controladores launch-managed.py/managed_services.py, verificador release_integrity, duas units e testes respectivos, com ajustes de layout, arquivo privado link único, presença de nexus.db, leitura delimitada e modo offline explícito. Não executar nem instalar units nesta fase. A identidade do artefato continua vinculada ao digest externo confiável; ambiente não é uma autorização ou isolamento de rede. O launcher preserva a verificação de geração antes/depois e não inicia se Guardian estiver parado ou houver instalação pendente. O controlador ainda não é supervisor do executor e não garante revogação de trabalho já em curso; próximos passos incluem integração do executor e lifecycle real.

package-health.py reconciliado para criar layout gerenciado descartável, copiar apenas SQLite do estado já isolado (/data) quando necessário, provisionar Guardian separado e parado dentro do sandbox e verificar /health autenticado com SHA e /guardian/status parado. Não copiar token/segurança reais nem retomar Guardian no probe. O approved-release sintético testa contrato de startup, não aprovação do artefato; a verificação real do digest permanece no controlador externo. O probe não deve ser executado diretamente contra dados reais do host. A montagem read-only /release, sandbox/quotas e preparação de /data seguem o controlador original #63, ainda não portado. 11 testes originais de digest, 14 de serviços com mocks, 5 de contrato launcher/fixture = 30 esperados além dos 221 já aprovados. Testes novos ainda não executados; execução do pacote portátil real, integração de executor e ativação/rollback nativo continuam pendentes. Nenhum serviço instalado ou merge.

### Executor canônico — primeira integração controlada
Portados do SHA 6a804656efa68792d9cfea0aba29dfcb702d65e2 os scripts de validação, plano, sandbox, seed offline, exportação de pacote, acceptance-test e política/supervisor do candidato, com seus testes. Removido o caminho alternativo de supervisão por process group; somente unit transitória com limites preexistentes, Guardian compartilhado, generation/epoch, grant de base/head para consumidor local_update.validate e uso único. Plano fixo inclui todos os testes Rust e release locked, além das verificações backend/frontend/native existentes. Git usa binário fixo, sem replace objects, sem protocolo externo/lazy fetch. Acceptance-test usa Guardian descartável compartilhado, verifica bytes dos helpers contra SHA explícito, e exige relatório privado, fresco, sem chaves duplicadas, unidade correspondente, hash do executor e sequência exata de checks, sem autorização de integração. Não é aprovação de deploy, nem prova independente contra adulteração pelo mesmo UID. Teste real necessita seed offline revisada e systemd/bwrap locais; Selenium ainda é faixa offline não integralmente pinada, Node22 precisa ser verificado no sandbox, orçamento de disco agregado e supervisão de falha/limpeza precisam de revisão. UpdateController produtivo, journal de resultados, publicação, rollback, monitor de discovery e conexão a incidentes não habilitados. Nenhuma API de execução, serviço instalado ou candidato executado neste commit; testes portados e novos aguardam validação.


## Checkpoint de dependências — 06/12/2026

Inventário parcial consultado no GitHub no candidato operacional
`c3f87a4c8f6dad3209939a4d310704bc2fe14af9`, base da PR #129
`5574f54302ee5ef5d9635f9e4ae696be86fb54be`. Atualizações documentais
posteriores não alteram os resultados operacionais anteriores.

| PR | HEAD observado | Estado remoto | Arquivos do diff em comum com #129 | Pendência a verificar |
|---|---|---|---:|---|
| #60 | `c2a65333745b00ecdcf0024214d8b547f004a2f0` | aberta draft | 7/35 | Developer, Git confiável, editor/conflitos, build e instalação |
| #62 | `4f23a6819866b33cf4d38da9c6eb7c8b2ff913bb` | merged | não medido | validar workflows efetivos no candidato |
| #63 | `6a804656efa68792d9cfea0aba29dfcb702d65e2` | aberta draft | 59/77 | monitor/timers, integração do controlador, contratos e autorização |
| #71 | `cfe9b8fa3b3f07f3425daf85c7e97f1752655122` | aberta draft | 8/17 | inventário de legado, importação de agenda e autostart |
| #86 | `9c707d429085382055c6b2d2ce9cfd5f6b6d4b85` | aberta draft | 12/155 | autovalidação startup, sandbox, recuperação, evidências e correções supervisionadas |
| #83 | não disponível | consulta 404 | não medido | identificar registro de design efetivo antes de concluir rastreabilidade |
| #126–128 | consultadas separadamente | abertas draft | fora do escopo v1 | manter roadmaps sem iniciar funcionalidades futuras |

A sobreposição resulta da interseção das listas de arquivos modificados de
cada PR, não de comparação semântica ou inventário de todos os arquivos.
Um arquivo fora do diff pode já existir e não implica ausência do recurso.
Não somar contagens para estimar percentual concluído. O inventário completo
de PRs, issues, requisitos, código legado e evidências continua aberto (G1/G2).

Ordem de reconciliação proposta, sem autorizar merge ou instalação:

1. #63: comparar monitor, timers, journal, modos e autoridade de rede;
   aproveitar os contratos já endurecidos na #129, sem duplicar serviço.
2. #60 e #86: comparar contratos e implementação do Developer e da
   autovalidação; mapear o caminho único de execução, aprovação, cancelamento,
   supervisão e evidência. Não permitir autoaprovação nem chamadas de
   instalação por rotas consultivas.
3. #71: revisar reutilização do legado, migração, agenda, launcher e
   autostart, preservando dados e código até aceite específico.
4. Auditar integração visual e demais PRs da série v1, congelar o
   candidato somente depois de resolver os bloqueios. Executar G1–G8.

Referências de evidência: [v41](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7451364252),
[v43](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7451725554),
[v46](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7451910455).
O fluxo gerenciado está descrito em
[instalação e recuperação](../guides/mvp-installation-recovery.md).
Nenhuma evidência deste checkpoint substitui revisão independente ou
homologação no SHA final.


## Checkpoint de integração Developer — após v48

Base de análise: #129 `789d8c522f9f61f616a0c41d2d307a1a44722250`;
origem Developer #60 `c2a65333745b00ecdcf0024214d8b547f004a2f0`.
A [validação v48](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7457650461)
aprovou 63 testes direcionados, incluindo 17 novos testes de descoberta
remota manual com transporte simulado. A consulta HTTPS real e implantação
persistente permanecem abertas; não habilitar acesso online por esta evidência.

### Bloqueios verificados antes de importar #60

| Contrato | #129 | #60 | Reconciliação necessária |
|---|---|---|---|
| schema.py | SCHEMA_VERSION=12; migrations 6 e 7 criam workspace e workspace_vault | SCHEMA_VERSION=8; migrations 6 e 7 criam developer e developer_runs | Preservar histórico 1–12, introduzir domínios Developer em migração posterior revisada; validar bancos históricos e colisões de versões experimentais; não alterar número ou marcar migração à mão. |
| main.py | managed_identity e open_guardian com segurança independente | RuntimeGuardian no banco de aplicação e inclusão de developer_router | Preservar a composição atual e acrescentar somente rotas/permissões revisadas. |
| developer_controller.py | arquivo ausente | RuntimeGuardian(db, Policy(...)) próprio | Não reconstruir autoridade no banco de aplicação em modo gerenciado; usar identidade e Guardian independente já provisionados. |
| developer_sandbox.py:guardian_ticket | AgentControls.ticket no banco de aplicação; geração persistente no Guardian compartilhado | consulta guardian_state, guardian_audit, agent_availability e agent_availability_epoch no mesmo guardian.path | Separar explicitamente DB de aplicação e DB de segurança; manter ticket de revogação, disponibilidade e geração. Não copiar tabelas de disponibilidade para security/guardian.db. |
| developer_api.py / developer_native_build.py | arquivos ausentes | rotas Developer e empacotamento nativo | Importar seletivamente depois de reconciliar schema, autorização, limites, identidade, registros e testes; não confundir build de projeto externo com release do NEXUS. |

O conflito do ticket é funcional, além de segurança: o Guardian dedicado
valida que sua base contém exclusivamente guardian_state e guardian_audit.
A consulta de disponibilidade de #60 não funciona sobre esse banco.
O controlador legado não deve ser promovido sem essa adaptação.

### Ordem técnica do próximo lote

1. Inventariar domínios Developer e dependências de #60, incluindo os
   contratos com #86. Preservar nomes/objetos SQLite compatíveis,
   numeração histórica, constraints e recuperação.
2. Reutilizar AgentControls.ticket para disponibilidade e a geração
   persistente/epoch do Guardian compartilhado para autorização;
   validar identidade do perfil selecionado e revalidar em operações
   longas, após confirmação e antes de publicar efeitos.
3. Importar componentes de armazenamento, importação/patch, Git e sandbox
   em lotes pequenos; testar negativos, revogação cross-process,
   alteração de disponibilidade, estado histórico e invariantes.
4. Reconciliar API, IPC, UI, permissões e design oficial. Integrar
   autovalidação com o executor Local CI canônico; não expor shell
   genérico, aprovação de si próprio ou instalação pelas rotas de leitura.

Esta análise é parcial, não constitui implementação do Developer nem
aprovação de #60. Os dois bloqueios acima impedem merge direto; não
rebaixar schema ou Guardian para aproveitar código. Manter PR #129 draft.


### Developer — execução fixa supervisionada (v50)

Após [v49](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7457840854),
o candidato integra tarefas fixas git-branches/git-log/git-diff/git-status e
python-tests. O controlador humano `nexus.developer_task_controller` usa
somente a seleção gerenciada, exige terminal interativo e confirmação da
tarefa/workspace/SHA, consome aprovação específica do Guardian independente
e mantém o lease de dados e o lock exclusivo de workspaces. Não é ferramenta
de agente, rota HTTP nem integração IPC. Não instalar ou executar sobre
dados reais antes da homologação.

Bubblewrap monta apenas a árvore admitida em leitura e /usr, usa namespaces
isolados, ambiente limpo e prlimit; serviços transitórios de usuário
têm limites agregados de CPU/memória/processos, deadline, log limitado e
encerramento do cgroup. Alternates, Git worktrees ligados e mounts internos
não são admitidos. Não há shell arbitrário, rede, montagem de dados de
aplicação/Guardian, instalação ou escrita no workspace nesta etapa.
As verificações pressupõem diretórios privados e escritores cooperantes;
não garantem isolamento contra um processo host hostil do mesmo UID.
O código de teste e seu stdout são não confiáveis: contagem positiva
e observação do HEAD limpo antes/depois não são atestado de integridade
imutável ou de qualidade. O registro Developer não autoriza release.
O executor de validação Local CI continua sendo a autoridade separada
para evidências de candidato.

Validação v50: testes do fluxo com adapter simulado e, mediante
`NEXUS_TEST_NATIVE_DEVELOPER=1`, um teste real em repositório sintético
com systemd/Bubblewrap. Nenhum serviço persistente instalado. Esta etapa
não integra importação/patch, escrita Git, builds, API, IPC ou UI da #60.

**Fila de reconciliação:** #119 e #120 usam os mesmos números históricos
de schema de domínios diferentes; ver
[triagem de encerramento](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7457907989).
Não reusar versões conflitantes ou fechar #60/#47/#48 sem completar os
respectivos critérios. A política de encerramento incremental continua
condicionada à implementação integrada, evidências e aceite.


### Developer — preparação de fontes (v51)

A [v50](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458067092)
aprovou 39 testes, inclusive a fixture nativa Bubblewrap/systemd.
A próxima entrega reutiliza o importador de #60 e acrescenta admissão
gerenciada, confirmação vinculada ao SHA-256 do TAR e nome do draft,
aprovação descartável do Guardian, lease de dados, lock exclusivo e
publicação de diretório privado com recibo e hashes dos arquivos.
A importação limita TAR não comprimido a 16 MiB, conteúdo a 8 MiB,
arquivo a 1 MiB, entradas/caminhos a 512; recusa traversal, aliases,
links, metadados .git e entradas especiais. Os arquivos ficam 0600.
O draft fica em source-imports/<name>/source, não em workspaces;
não inicializa Git, não aplica patch, não executa código e não constitui
aprovação para promoção. A verificação de integridade futura deve
recalcular os hashes; o recibo não é uma assinatura ou atestado imutável.
Publicação usa lease curto contra stop do Guardian. Se houver falha
após rename, preservar o draft não executável e revisar antes de
repetir; não sobrescrever. O limite assume escritores cooperantes.
A disponibilidade do agente é reavaliada, não há transação distribuída
com alterações da preferência em outro processo.

**Bloqueio de integração:** o inventário de atualização gerenciada tem
limite próprio de 256 arquivos/diretórios e exige revisão explícita de
cada arquivo não transitório. Drafts podem exceder esse limite; não
excluí-los ou ignorá-los para permitir instalação. Reconciliar política
de armazenamento de workspaces/drafts, backup, recuperação e migração
antes de homologar o fluxo Developer. Ainda não exposto em CLI/API/UI.
Testes v51 verificam importação sintética e revogação; não fecham #60/#47.


### Developer — compatibilidade com backup (v52)

[Checkpoint v51](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458138643):
38 aprovados, 1 fixture nativa omitida intencionalmente, 1,37 s, exit 0.
O inventário de estado agora verifica, antes do snapshot, os mesmos
limites de arquivos/bytes e formato de caminhos do backup: 256 entradas
de estado (incluindo diretórios), 16 MiB por arquivo de configuração,
64 MiB agregados e manifesto de até 1 MiB. O SQLite tem tratamento
separado. Não ampliar limites nem excluir projetos silenciosamente.

O importador usa staging privado fora do estado de release, no diretório
gerenciado. Antes de publicar, verifica o inventário completo incluindo
a árvore proposta sob seu nome final. A publicação continua sujeita à
confirmação, lease e Guardian; exige rename no mesmo filesystem.
Projetos incompatíveis com o backup são recusados, sem publicação.
A capacidade efetiva pode ser menor que o teto original do TAR; arquivos
já existentes e diretórios contam. O ensaio v52 inclui restauração de
arquivos/recibo/diretório vazio, identidade do release preservada e
rejeição de limites, nomes reservados e caminhos incompatíveis.

Esta é uma admissão limitada para drafts, não uma solução definitiva
para repositórios Git grandes. Outros escritores devem respeitar o
inventário, e a atualização ainda exige allowlist explícita dos arquivos.
Uma interrupção abrupta pode deixar staging privado órfão fora do
estado; revisar antes de limpar, nunca tratá-lo como código aprovado.
A estratégia de armazenamento durável e recuperação de workspaces
Git, aplicação de patches e projetos maiores permanece aberta.
Não encerrar #60/#47 nem publicar release baseado apenas neste gate.


### Developer — patches textuais em drafts independentes (v53)

[Checkpoint v52](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458181518):
47/47, 2,94 s, exit 0. Recuperação real de draft sintético comprovada.
O próximo lote reconcilia o contrato de patch textual de #60 com a
admissão e armazenamento gerenciados. Em vez de alterar o índice Git,
prepara uma nova cópia não executável: valida o recibo original por
SHA-256, confere todos os arquivos do manifesto, exige patch com
contexto e offsets exatos, valida o hash do patch e consome autorização
específica do Guardian após confirmação humana. A cópia preserva os
arquivos não alterados e diretórios vazios observados; o hash da lista
de diretórios integra o escopo de confirmação. O recibo registra
parent, hash do recibo anterior, patch e novos hashes de arquivos.
A árvore original é revalidada antes da publicação. O patch também
é preservado como evidência e o inventário prospectivo exige capacidade
de backup para ambas as versões. Não há execução ou escrita Git.

Escopo inicial deliberadamente restrito a alterações de arquivos
existentes com texto UTF-8 terminado em LF, caminhos ASCII seguros,
até 64 arquivos e patch de 256 KiB. Não há criação/remoção de arquivo,
rename, binários, modo executável, correção fuzzy, resolução de conflito,
promoção para workspace ou aprovação de release. O índice Git não é
consultado; cabeçalho de índice opcional é metadado, não prova de blob.
O hash do recibo deve vir de revisão independente. Não é atestado
imutável, não protege contra host malicioso do mesmo UID e não desfaz
uma publicação já consumada antes de revogação. A restauração mantém
os drafts como dados, não como aprovações. Testar alteração, rejeições,
revogação e recuperação antes de ampliar escopo.
Sem integração CLI/API/IPC/UI nesta etapa. #60/#47 permanecem abertas.


### Developer — criação e exclusão textual em drafts (v54)

[Checkpoint v53](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458317410):
68/68, 4,33 s, exit 0. O lote v54 amplia a edição exata de arquivos
textuais existentes para criação e exclusão controladas, usando cabeçalhos
Git new/deleted file mode 100644 e /dev/null. A criação exige caminho
ausente e conteúdo textual não vazio; a exclusão exige remover todo
o conteúdo textual não vazio correspondente. Modificações, criações
e exclusões podem integrar um único patch revisado. Não converter
arquivos em diretórios nem diretórios em arquivos, nem apagar
diretórios implicitamente. O recibo distingue created/deleted/modified.
A árvore original e seu recibo permanecem intactos. O novo draft
continua não executável e sujeito à capacidade de backup e autorização
específica vinculada aos hashes. Sem suporte a binários, renames,
arquivos novos/vazios sem hunks, modos executáveis, Git de escrita ou
promoção para workspace. A aprovação é de preparação de uma cópia,
não de exclusão definitiva, instalação ou release.

Validar casos mistos, colisões, exclusão parcial/errada, revogação,
backup/recuperação e regressões v53. Nenhum teste v54 foi executado
neste registro. #60/#47 seguem abertas.


### Developer — promoção de draft a workspace Git (v55)

[Checkpoint v54](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458352996):
83/83, 6,34 s, exit 0. O lote v55 cria um repositório local novo a
partir de um draft revisado, com confirmação vinculada ao hash do recibo,
diretórios observados e nome do workspace. Usa o Guardian independente,
lease de dados e locks de importação/workspace. Git inicializa sem
templates, em staging privado; escreve blobs a partir dos bytes revisados,
verifica identidade de cada blob, constrói índice/tree sem git add,
cria commit inicial e publica refs/heads/main por CAS. O commit inclui
a referência SHA-256 do recibo original e diretórios. Configuração
global/sistema, hooks, protocolos, manutenção automática e credenciais
herdadas são desabilitados para os comandos fixos. Não há execução
de código do projeto, clone, push, fetch ou alteração de repositório existente.
Arquivos .gitattributes e .gitmodules exigem revisão separada.
Os bytes binários importados também são preservados, não editados pelo patch.

Confere árvore, HEAD, estado limpo, revalida fonte e capacidade de backup
antes do rename de publicação protegido pelo Guardian. Rejeita destino
existente; original não é consumido. Diretórios vazios são preservados
no filesystem/backup, não versionados pelo Git. Cada comando possui
timeout, e a preparação Git tem prazo agregado. A revisão assume host
e ferramentas locais confiáveis, não é isolamento de código de projeto
arbitrário; somente comandos Git fixos sobre repositório recém-criado.
A recuperação mantém bytes e identidade do commit, sem herdar autorização.

O limite de 256 entradas do estado inclui os objetos e metadados Git:
esta primeira promoção atende apenas projetos pequenos. Não ampliar
automaticamente os limites. Testes v55 usam Git real e fixtures
descartáveis; a suíte integrada ainda não foi executada neste registro.
Ainda faltam evolução de workspace existente, branches/reviews/merge,
resolução de conflitos, builds, interface e homologação. Sem encerramento
de #60/#47, merge ou deploy.


### Developer — branch de revisão e commit descendente (v56)

[Checkpoint v55](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458404488):
92/92, 7,12 s, exit 0. Nove casos de Git local e recuperação aprovados.

O lote v56 prepara um workspace independente de revisão a partir de
um workspace original com HEAD simbólico em main, ref base exata e
objetos Git soltos, e de um draft revisado por SHA-256. Não carrega a
configuração Git do original, não copia hooks/índice/remotes e não
executa comandos Git no original. Admite somente objetos soltos
standalone, verifica descompressão limitada, formato, tamanho e SHA-1
de cada objeto, recusa alternates, shallow, packs e metadados externos.
Limites de 256 objetos, 2 MiB por objeto e 16 MiB agregados tanto
comprimidos como expandidos. Git fsck valida a cópia em staging.
A branch main da cópia aponta para o SHA base; review-* aponta para
um commit filho cuja árvore corresponde aos bytes do draft. Não
interpreta conteúdo do projeto. Verifica novamente as entradas e
capacidade de backup antes da publicação protegida pelo Guardian.
Confirmação inclui nomes, branch, base exata, hash do recibo e
diretórios. Sem modificação do workspace original, sem push/fetch
ou merge, sem autorização herdada. Alterações não commitadas no
workspace original não integram a revisão; a referência é o commit
base. O draft selecionado é uma árvore revisada completa, não prova
automática de proveniência de todos os seus arquivos a partir do base.

Escopo restrito a projetos pequenos e Git local standalone; branches
existentes arbitrárias, histórico compactado e atualização in-place
continuam fora desta etapa. O aceite deve incluir testes reais Git
de ancestralidade, revisão rejeitada, revogação, adulteração de
objetos e recuperação das duas branches. Ainda não há merge,
resolução de conflitos ou integração UI/API. Nenhum teste v56
executado neste registro. #60/#47 continuam abertas.


### Developer — merge fast-forward supervisionado (v57)

[Checkpoint v56](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458470750):
101/101, 10,65 s, exit 0. Branches e ancestralidade em Git real aprovadas.

O lote v57 prepara um terceiro workspace independente. Recebe SHA base,
SHA head, branch de revisão e SHA-256 do recibo do draft. Revalida os
refs e os objetos soltos, exige confirmação humana nova e aprovação
de uso único do Guardian vinculada ao escopo. Em staging privado,
reconstrói a árvore dos bytes revisados e confere que o head é um
commit com exatamente um parent igual ao base, com árvore alterada
idêntica à do draft. Não aceita merge divergente, commits com múltiplos
parents ou árvore diferente. Publica main por CAS dentro da cópia,
mantém a branch de revisão apontando para o mesmo head; não recria
o commit. O original e o workspace de revisão não são modificados.
Um recibo histórico em .git/nexus-merge.json registra base/head/tree,
identidade do draft e diretórios. Não é assinatura, aprovação
persistente, prova de testes ou autorização de release.

Revalida entradas e orçamento de backup antes da publicação; o lease
do Guardian serializa a publicação contra stop. Confirmação antiga
ou registro Developer aprovado não substitui confirmação nova.
A revogação não desfaz publicação já consumada. A operação só aceita
workspaces pequenos, objetos soltos e um filho direto; não altera
repositórios externos, não resolve conflitos, não faz push/fetch,
não altera o release ativo, não encerra PRs/issues. O diff visual,
a integração dos registros de revisão com a interface, o tratamento
de conflitos e a homologação de build permanecem pendentes.
Testes v57 incluem Git real, refs obsoletos, recusa/revogação,
árvore incorreta, commit não descendente e recuperação das três
cópias. Ainda não executados neste registro. #60/#47 seguem abertas.


### Developer — resolução supervisionada de conflitos de fontes (v58)

[Checkpoint v57](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458541308):
110/110, 17,95 s, exit 0. Merge fast-forward em cópia independente validado.

O lote v58 compara três drafts distintos selecionados explicitamente
(base, ours, theirs), com recibos SHA-256 verificados. Alterações
iguais ou unilaterais, incluindo remoções, são reconciliadas por arquivo.
Alterações incompatíveis exigem resolução explícita de todos os caminhos
em conflito (texto UTF-8 terminado em LF, vazio ou null para remoção).
O preview vincula os três recibos, diretórios e conteúdos conflitantes
por SHA-256. A confirmação nova inclui identidade do preview, destino
e digest das escolhas; consome autorização específica do Guardian.
Conflitos binários e colisões arquivo/diretório são recusados; preserva
a união dos diretórios. Limites: 64 conflitos, 16 KiB por texto,
orçamento de fontes e backup gerenciado existentes. A publicação
revalida as três entradas e usa staging privado, lease e lock
cooperativo. O quarto draft mantém recibo e resolution.json, sem
modificar as três versões originais. Não autoriza execução nem release.

Esta etapa é reconciliação por arquivo, não merge Git divergente
ou merge automático por linhas. A base é selecionada pelo operador;
não há verificação automática de ancestralidade Git, detecção de
renames ou criação de commit com dois parents. Editor nativo e
integração com índice Git, API/IPC/UI permanecem pendentes.
Os testes v58 cobrem escolhas, exclusão, preview obsoleto,
revogação, adulteração, conflito binário e recuperação das quatro
versões. Ainda não executados no ambiente local. Sem deploy,
merge da PR ou encerramento de #60/#47.


### Developer — merge Git divergente supervisionado (v59)

[Checkpoint v58](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458600812):
121/121, 21,03 s, exit 0. Reconciliação de fontes e recuperação aprovadas.

O lote v59 liga a resolução de três fontes ao histórico Git. Recebe duas
branches de revisão em workspaces distintos, um base comum explícito,
dois heads e recibos de três drafts mais o draft resolvido. Recalcula
preview, escolhas, hashes e árvore resolvida. Admite objetos soltos
verificados dos dois workspaces, rejeita objetos compartilhados com
representações diferentes, limita a união a 256 objetos e 16 MiB
comprimidos (limite expandido de 16 MiB por origem). Em staging privado,
confere que os dois heads são filhos diretos do mesmo base e que as
três árvores Git correspondem aos bytes dos três drafts. Cria um commit
com exatamente dois parents, na ordem ours/theirs, e confere árvore,
HEAD e estado limpo. A confirmação humana nova vincula base, heads,
destino, recibo resolvido e digest de identidade. Aprovação Guardian
não reutilizável; recibo histórico em .git/nexus-merge.json.
Revalida entradas, aplica inventário prospectivo e publicação protegida
pelo Guardian. Nenhum workspace ou draft original é sobrescrito.

Limites: histórico de irmãos diretos, objetos soltos, projetos pequenos,
resolução por arquivo, não merge arbitrário com ancestrais múltiplos,
renames ou conflitos binários. Os comandos Git fixos operam em staging,
não executam o código. A futura interface deve apresentar o diff e a
identidade completa ao operador, não somente hashes. Testes v59
abrangem Git real, pais/ancestralidade, resolução adulterada, refs
obsoletos, árvore parental incorreta, confirmação, revogação e backup.
Ainda não executados localmente neste registro. Não certifica build,
editor nativo, API/IPC/UI, release v13 ou completude da #60/#47.
Sem deploy, merge da PR #129 ou encerramento de registros.


### Developer — compilação Python e artefato offline (v60)

[Checkpoint v59](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458658207):
128/128, 32,54 s, exit 0. Merge Git divergente supervisionado validado.

O lote v60 implementa build Python de código revisado para workspaces
com HEAD em main. Confere o recibo SHA-256, objetos Git soltos e bytes
de cada blob na árvore do commit, sem confiar no diretório de trabalho
como origem do build. Diretórios vazios são vinculados separadamente.
Empacota fontes em TAR determinístico, compila em Bubblewrap/systemd
transitório com Python -I -B e script fixo, sem importar ou executar
módulos do projeto. Somente o diretório de saída descartável é gravável;
sem rede e com limites de CPU/memória/processos/tempo e artefato.
Produz source.tar, bytecode.zip (PYC checked-hash) e manifest.json com
commit/tree, recibo de fonte, versão/magic Python e SHA-256 dos artefatos.
Confirmação explícita e aprovação descartável vinculadas ao build.
Verifica conteúdo esperado do ZIP, integridade dos artefatos e revalida
entradas antes da publicação protegida, sem sobrescrever destinos.
Orçamento de backup gerenciado permanece obrigatório.

Não é wheel, pacote instalável, aplicação executável, certificação de
segurança do código, assinatura criptográfica, prova de testes ou
autorização de instalação. verify_build confere integridade contra
digest independente; não executa bytecode. Python do host dentro de
sandbox, sem dependências externas, projetos pequenos, objetos soltos.
Testes incluem compilação real de fixture sem sandbox por adapter
controlado, sintaxe inválida, revogação, adulteração, backup, e teste
nativo opt-in NEXUS_TEST_NATIVE_DEVELOPER=1. Não confundir testes
simulados com execução nativa. Ainda falta validar o lote no host.
Build C/native, pacote Arch, instalação/desinstalação, revisão visual,
API/IPC/UI e homologação permanecem pendentes. Sem encerramento de
#60/#47, merge da PR #129 ou deploy.


### Developer — compilação nativa C e pacote portátil Linux (v61)

[Checkpoint v60](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458727320):
152/152, 38,24 s, exit 0; compilação Python e workspace read-only
validados com Bubblewrap/systemd reais.

O lote v61 adapta o build nativo de #60 à mesma admissão gerenciada.
Confere draft/recibo e árvore exata do commit em main. Admite main.c
mais até 32 arquivos C ao todo e 64 arquivos C/H, UTF-8 sem NUL,
até 1 MiB agregado. Usa somente fontes C/H selecionadas, em staging
privado, e comando /usr/bin/cc fixo com flags C17 e diretório de
saída isolado. Não executa scripts de build, configurações do projeto,
ou o programa produzido. Compilador e ferramentas locais são
pressupostos confiáveis. Registra versão declarada pelo compilador,
argv e hashes de fontes; duas unidades transitórias compartilham
deadline agregado de 60 s, sem rede, limites de CPU, RAM e processos.
Verifica cabeçalho ELF 64-bit little-endian da arquitetura local,
armazenando program com modo 0600, sem execução. Produz TAR portátil
determinístico com bin/program modo 0755 no arquivo interno, source.tar,
build.log e manifest.json; verifica bytes e hashes contra digest
independente. O pacote não é extraído/instalado automaticamente.
Revalida fontes, objetos e capacidade de backup antes de publicação
sob o Guardian. Não sobrescreve destinos.

Escopo: projetos pequenos em C, bibliotecas padrão disponíveis
no toolchain local, sem Make/CMake, Rust, dependências externas,
cross-compilation ou validação de execução do ELF. Verificação de
cabeçalho e integridade não certifica segurança ou compatibilidade
ABI, e não equivale a pacote Arch instalável. Testes incluem cc real
em fixture via adapter (sem alegar isolamento), recusa, sintaxe
inválida, revogação, adulteração, modo executável, recuperação e
gate nativo NEXUS_TEST_NATIVE_DEVELOPER=1. Ainda não executados
neste registro. Pacote Arch, instalação/desinstalação, integração
CLI/API/IPC/UI, projetos maiores e homologação permanecem pendentes.
Sem deploy, merge da PR ou encerramento de #60/#47.


### Developer — correção do gate nativo C (v62)

[Checkpoint v61](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458817949):
168 aprovados, 1 falha, 42,59 s, exit 1. Python e sandbox read-only
nativos passaram. O gate C real falhou antes do build na consulta
de versão do compilador. O log v61 não preserva exit/log do probe;
a causa exata permanece indeterminada. Uma hipótese é cc atravessar
um link fora da árvore /usr montada no sandbox.

A v62 resolve /usr/bin/cc no host, admite apenas driver gcc/clang/cc
canônico em /usr/bin, arquivo regular root-owned executável sem
escrita por grupo/outros; recusa wrappers e caminhos fora dessa
árvore. Usa o mesmo caminho na consulta de versão e compilação,
vincula-o à confirmação e ao manifesto argv e revalida o destino
antes da publicação. Sem montar /etc, relaxar namespaces,
herdar PATH ou substituir por compilação fora do sandbox.
Falhas de versão e compilação incluem exit code e trecho limitado
de saída escapado. Cinco casos adicionais cobrem identidade,
diagnóstico (falha, vazio, excesso) e escapes. O teste nativo
continua obrigatório; executar novamente com opt-in e -x para
parar no primeiro erro. Nenhuma validação v62 executada no host
neste registro. Não declarar gate C aprovado até resultado real;
não avançar Arch, instalação ou merge da PR.


### Developer — alinhamento de limites FSIZE (v63)

[Checkpoint v62](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7458865586):
16 aprovados, 1 falha, 5,70 s, exit 1, interrupção -x.
O diagnóstico confirma que o probe de versão do cc tentava elevar
RLIMIT_FSIZE de 1 MiB (systemd) para 16 MiB (prlimit), sem privilégio
para elevar o hard limit. A hipótese anterior de symlink não explica
essa falha. A v63 centraliza a política de tamanho de arquivo:
1 MiB para tarefas/probe, 16 MiB para artefatos. Boundary e unidade
transitória usam a mesma política em bytes. O adapter verifica
a presença e correspondência de exatamente um limite FSIZE nos
argumentos de prlimit antes de iniciar systemd. Probe e compilação
C usam boundaries distintos com prazo agregado original de 60 s.
O limite de leitura do log continua 1 MiB. Nenhum aumento de
privilégios ou alteração de namespaces.

Reprodução independente em Linux com ulimit/prlimit: limite
herdado de 1 MiB e pedido de 16 MiB falhou com a mesma mensagem
(exit 1); pares 1/1 e 16/16 MiB passaram (exit 0). Isso confirma
a correção do mecanismo de limite, não o build C isolado completo.
Três novos casos verificam perfil do probe e rejeição de mismatch
nos dois sentidos antes de iniciar serviço; adapter de teste C
também confere limite por perfil. Rodar suíte v63 com gate nativo
opt-in, primeiro a fixture C real e depois regressões completas
no mesmo SHA. Nenhuma validação v63 nativa executada neste registro.
Arch, instalação e homologação continuam bloqueados até aprovação
do gate C. Sem merge da PR, deploy ou encerramento de #60/#47.


### Developer — exportação Arch Linux (v64)

[Checkpoint integrado v63](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7459091600):
177/177, 45,95 s, exit 0, gates C/Python/read-only nativos aprovados.
O log integrado é continuação do teste focal no SHA
2ae72f99d3f69148c13e5bc6c4d64a76ac7f5123; não imprime HEAD novamente.

O lote v64 adapta a exportação Arch da #60 ao build nativo gerenciado,
com recibo independente de SHA-256, ELF x86_64, nome derivado do workspace
e versão vinculada ao commit. Cria TAR restrito com .PKGINFO v2
(xdata = pkgtype=pkg), .MTREE comprimido e um único binário em usr/bin
com diretórios necessários, uid/gid 0 no arquivo, sem scripts de
instalação. Referência de metadados: https://man.archlinux.org/man/PKGINFO.5.en.
Usa zstd fixo, roundtrip com comparação integral do TAR e pacman -Qp
para conferir nome/versão em sandbox offline. O pacman recebe config
/dev/null, DB e log descartáveis em /tmp, sem montar a base do host.
Nenhum comando de instalação, sudo, hook ou execução do binário.
Limites FSIZE alinhados conforme v63; deadline agregado 60 s,
artefatos de até 16 MiB. Confirmação e autorização novas vinculam
manifesto, commit, destino e hash do TAR. Recibo registra digest do
pacote, build e consulta. Revalida build, orçamento de backup e
publica sem sobrescrever sob lease do Guardian.

Exportação local não assinada, não é pacote oficial de distribuição:
não gera .BUILDINFO completo do makepkg, não certifica dependências
ou compatibilidade ABI, usa perfil glibc/x86_64. A consulta pacman
não equivale a instalação nem verifica política de assinatura do host.
verify_package confere integridade a partir de digest externo do
recibo; não reexecuta pacman. Testes com compilador/zstd reais em
fixtures via adapter e consulta simulada não comprovam isolamento;
gate opt-in executa C, zstd e pacman em Bubblewrap/systemd real.
Ainda não executados neste registro. Instalação/desinstalação,
interface e homologação integral pendentes. Sem deploy, merge ou
encerramento de #60/#47.


### Developer — registro de instalação privada e retirada (v65)

[Checkpoint v64](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7459629705):
189/189, 52,02 s, exit 0; quatro gates nativos (Arch/Pacman, C,
Python e read-only). Exportação Arch verificada; instalação sistêmica
não foi testada nem autorizada.

O lote v65 implementa registro privado de instalação inativa de
artefato nativo revisado. Verifica o manifesto por digest independente,
ELF, tamanho e hash do binário. Confirmação humana nova vincula
build, manifesto, commit, digest do binário e nome do destino.
Aprovação de uso único do Guardian para instalação. Staging fora do
estado, cópia 0600, recibo com identidade e activation=not-authorized,
revalidação e inventário prospectivo; publicação por rename sob
lease e locks cooperativos, sem sobrescrever instalações.

Desinstalação exige autorização independente e digest externo do
recibo; recusa arquivos extras, adulteração, links, permissões
executáveis e destino de retirada existente. Move atomicamente o
diretório completo para developer-retired, preservando o artefato
original e os dados retirados. Não há remoção recursiva, eliminação
irreversível, execução do binário ou intervenção no Pacman host.
A retirada não libera espaço. Uma reinstalação idêntica pode
colidir com a retirada anterior; nesse caso recusa nova retirada.
A recuperação por backup conserva arquivos inativos (0600),
não concede autorização de execução. Uma interrupção posterior
ao rename não desfaz publicação já consumada.

Limites: é registro/instalação privada inativa, não instalação
funcional de aplicativo no sistema, launcher, execução supervisionada,
restauração direta de retirada ou integração com pacote Arch.
Instalação/remoção de software externo e gestão de pacotes reais
exigem controller e política próprios. Diretórios de infraestrutura
podem permanecer após recusa por capacidade; orçamento global e
serialização de todos os escritores ainda requerem auditoria.
Quinze novos casos cobrem confirmação, integridade, retirada,
colisões, recuperação e gate nativo com compilador real.
Nenhum teste v65 executado no host neste registro.
CLI/API/IPC/UI, ativação, homologação e #60/#47 continuam pendentes.
Sem merge da PR #129, deploy ou encerramento.


### Developer — execução efêmera supervisionada (v66)

[Checkpoint v65](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7459709328):
204/204, 61,64 s, exit 0; cinco gates nativos, instalação
privada inativa e retirada recuperável aprovados.

O lote v66 implementa run_native para instalações privadas verificadas
por digest independente do recibo e hash dos bytes ELF. A confirmação
humana e autorização descartável developer.run.native vinculam nome,
recibo, commit e binário. Revalida após confirmação, copia somente os
bytes aprovados para staging privado fora do estado, verifica a cópia,
atribui modo 0700 temporário e executa argv fixo /workspace/program.
Sem argumentos arbitrários, shell, bind gravável do host, montagem
do diretório pessoal, GUI, acesso ao registro original ou rede de
host. Bubblewrap usa namespaces, /usr somente leitura, /proc e /dev
privados, /tmp efêmero, ambiente limpo, capacidades removidas;
systemd limita memória, CPU, processos, tamanho de saída, duração
(30 s) e encerra o cgroup no finally. O host/toolchain/kernel são
pressupostos confiáveis; não é certificação de isolamento absoluto.
A instalação permanece 0600 e activation=not-authorized. Uma nova
execução requer nova autorização. O lock impede retirada concorrente
cooperativa durante a execução. A admissão revalida Guardian e agente
durante o polling e antes/depois do efeito. Revogação encerra a unidade,
mas não desfaz ações já executadas. Saída limitada, exit code e hash do
log retornam ao controller; log é dado não confiável e não constitui
prova de correção ou registro persistente de execução.

Quinze novos casos: 12 testes de contrato com adapter simulado de
execução, compilação de fixtures, integridade, autorizações novas,
retirada, código de saída e revogação; três testes nativos opt-in
executam binários reais (exit 0/7, leitura/isolamento da cópia) e
revogam um processo em execução, verificando inatividade do cgroup.
Não executados no host neste registro. Total esperado da suíte
selecionada: 219. A prova nativa não é homologação de todos os
aplicativos. Não há ativação persistente, execução interativa,
launcher, acesso de rede, instalação sistêmica de terceiros,
restauração direta de retirada, CLI/API/IPC/UI ou integração final.
#60/#47 permanecem abertas; sem merge/deploy.


### Developer — inventário de pacotes externos (v67)

[Checkpoint v66](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7459818388):
219/219, 68,36 s, oito gates nativos, incluindo execução com saída
0/7 e revogação real. Log isolado sem HEAD/EXIT_CODE; associação
ao SHA 123e0302bb01f82641bd41e5fdb8b4664fc65a46 contextual.

A v67 acrescenta inventário explícito do banco local Pacman.
Admissão gerenciada, confirmação humana e autorização descartável
developer.apps.inventory; comando fixo /usr/bin/pacman -Q com
configuração /dev/null, dbpath /database e log em /tmp efêmero.
Bubblewrap monta /usr e /var/lib/pacman/local somente leitura,
sem rede de host, diretório pessoal ou configuração do Pacman host.
Não monta bancos de sincronização nem executa hooks/transações.
Valida diretórios canônicos, root-owned, sem escrita por terceiros,
recusa db.lck e compara identidade/metadados da pasta local antes
e depois da consulta. Não equivale a snapshot transacional: alteração
de arquivos internos sem mudança observável dos metadados ou corrida
externa pode escapar dessa verificação. Host e banco root-owned
pressupostos confiáveis. Prazo 30 s, limites compartilhados, até
1 MiB de saída e 10000 registros, parsing estrito, ordenação e hash.
Não publica inventário em disco ou fora do host. Registro de aprovação
pelo Guardian; o resultado retorna somente ao controller.

Dezesseis novos casos (15 contratos simulados/parser, 1 gate nativo
Pacman); o teste nativo verifica presença de pacman sem imprimir
nomes/versões do usuário. Esperados 235 testes na suíte selecionada;
ainda não executados neste registro. Inventário de pacotes inclui
bibliotecas, não apenas aplicativos gráficos; não cobre Flatpak,
AppImage, Steam ou software instalado manualmente. Gestão real de
instalação e remoção de terceiros, dependências, privilégios,
aprovação de plano de transação, rollback e CLI/API/IPC/UI ainda
pendentes. #60/#47 abertas; sem merge/deploy.


### Developer — planejamento de pacotes externos (v68)

[Checkpoint v67](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7459887917):
235/235, 69,62 s, exit 0; nove gates nativos, incluindo inventário
real do Pacman no SHA b7bd0d9053466f158b1644ac8c5cd0d518d6be59.

A v68 acrescenta plan_apps com autorização independente e confirmação
explícita por operação/alvo/digest. Usa exclusivamente Pacman -R ou -U
com --print --print-format "%n %v" no sandbox offline read-only.
Referência: https://man.archlinux.org/man/pacman.8.
Instalação planejada somente a partir de arquivo local do cache
/var/cache/pacman/pkg, com basename restrito, arquivo regular root-owned,
sem links, no máximo 16 MiB, SHA-256 esperado e staging privado.
Sem downloads, refresh, sudo, hooks ou escrita no banco do host.
Consulta o inventário, solicita a prévia e registra versões anterior
e proposta, hashes da saída e identidade do plano. Revalida metadados
do banco e bytes do cache. Prazo agregado 30 s. Recusa pacotes
protegidos conhecidos, alvos extras, dependências recusadas pelo
Pacman e saída inesperada. Não tenta contornar as recusas com flags
de força ou nodeps.

Limites: prévia de um único alvo, sem resolver/download de novas
dependências de repositório, sem cascata, sem certificação de
assinatura, compatibilidade de arquitetura, conflito de arquivos,
impactos de hooks, versão do sistema ou consistência transacional
do banco. Lista de pacotes protegidos não é exaustiva. --print
não equivale a ensaio completo de instalação. Não autoriza execução;
não persiste plano nem modifica o sistema. Cache real root-owned
ainda não coberto por gate nativo específico; três gates novos
usam Pacman real sobre banco sintético descartável e pacote fixture,
incluindo recusa de remoção que quebra dependência. Outros casos
usam adapter simulado. 25 novos testes, 260 esperados na suíte
selecionada, ainda não executados neste registro.
Próximos gates: verificação de assinatura e plano transacional
com política privilegiada separada, rollback/recuperação e aprovação
humana específica antes de qualquer alteração real; CLI/API/IPC/UI.
#60/#47 abertas. Sem merge/deploy.


### Developer — recusa de pacote sem assinatura (v69)

[Checkpoint v68](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7459959470):
23 passed, 1 failed, 1,78 s, exit 1, 236 casos não executados
pela interrupção -x. SHA 57aa73657189301cd5ea22dc2affa5f17e41aca2.
Prévia nativa de remoção passou. A fixture sintética de instalação
não assinada foi corretamente recusada pelo Pacman:
package missing required signature.

A v69 corrige a expectativa incorreta do teste, exigindo recusa
nativa do pacote não assinado, preservação byte a byte dos arquivos
do banco sintético, ausência de instalação/db.lck, consumo da
aprovação e limpeza do staging. Acrescenta um contrato de recusa
por assinatura via adapter. Nenhuma alteração na política de
assinatura, código de produção ou configuração do Pacman.
A suíte focal passa a ter 26 casos; suíte integrada 261 esperados.
Ainda não executados neste registro.

A prévia positiva de instalação permanece NÃO HOMOLOGADA.
O sandbox atual não fornece assinatura destacada nem keyring de
confiança aprovado ao Pacman; não basta que o arquivo tenha
SHA-256 correto. A próxima implementação precisa integrar
validação de assinatura e confiança em ambiente isolado, com
teste positivo assinado e testes negativos de chave não confiável,
assinatura ausente/adulterada, sem enfraquecer a política do host.
O teste de recusa não substitui esse gate. Prévia de remoção com
dependência reversa também aguarda execução, pois v68 parou antes.
Nenhuma instalação real, transação privilegiada, deploy, merge
ou encerramento de #60/#47.


### Developer — prévia assinada com confiança explícita (v70)

[Checkpoint v69](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7459990802):
26/26, 1,79 s, exit 0, SHA c6d99a406132608b4246a4ad13c9ce4f6e2cfa4e.
Três gates nativos aprovados: remoção print-only, recusa de pacote
não assinado e recusa por dependência reversa. Regressão integrada
no SHA v69 não executada.

A v70 acrescenta plan_signed_install, mantendo a recusa de pacote
não assinado do fluxo anterior. Controller humano confiável fornece
bytes da assinatura destacada, chave pública, respectivos SHA-256 e
fingerprint primário de 40 hex maiúsculos, verificado por fonte
independente pelo proprietário. Confirmação e autorização descartável
vinculam todos esses dados, pacote, destino de consulta print-only.
Chaveiro GnuPG descartável privado em staging fora do estado, sem
montar chaveiro, agente ou configuração do usuário. Prévia de
importação, recusa de campos de chave secreta e de chaves primárias
extras/inesperadas; importa apenas chave aprovada, atribui ownertrust
local ao fingerprint e exige uma assinatura binária válida, hash
SHA-256/384/512/224, fingerprint primário correspondente e status
TRUST_ULTIMATE, recusando status de expiração/revogação/erro.
Pacman recebe pacote e assinatura em montagem somente leitura,
chaveiro descartável gravável e configuração fixa SigLevel Required
TrustedOnly e LocalFileSigLevel Required TrustedOnly. Sem alteração
da configuração do host, sem SigLevel Never, download, instalação,
hooks ou privilégio elevado. Captura inventário e prévia, revalida
bytes e estado observável do banco, retorna evidências com hash do
plano e autorização de execução explicitamente falsa. Deadline
agregado de 60 s, limites existentes, limpeza de staging.

Confiança explícita na chave aprovada não equivale a cadeia oficial
Arch/EndeavourOS ou validação de revogações publicadas recentemente;
offline não garante atualidade. O fingerprint deve ser confirmado
por canal confiável; não aceitar confiança sugerida por modelo,
pacote ou assinatura. Não há importação automática de chave de
repositório, assinatura de pacote real do cache validada no host,
persistência de plano, transação, rollback ou execução autorizada.
24 casos novos: 21 contratos/parser, 3 gates nativos com chave de
teste descartável (válido, fingerprint diferente, pacote alterado),
banco ALPM sintético e Pacman real em Bubblewrap/systemd.
GPG independente em Linux confirmou a sequência importação,
ownertrust e VALIDSIG/TRUST_ULTIMATE em fixture; não substitui
gate integrado Pacman. Suíte focal esperada: 50; integrada: 285.
Ainda não executadas no host neste registro. #60/#47 abertas;
sem alteração sistêmica, merge ou deploy.


### Developer — evidências duráveis de recuperação de pacotes (v71)

[Checkpoint integrado v70](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7460103271):
285/285, 71,51 s, exit 0, 15 gates nativos, SHA
11b4b631e3b000f1d1805d5dfe8c0b33838265f8.

A v71 implementa prepare_recovery e verify_recovery. Plano de
alvo único print-only, digest independente fornecido por controller
confiável, campos restritos, instalação somente com evidência
de prévia assinada. O digest não autentica por si só a origem do
plano; nenhum dado vindo de modelo pode conceder confiança.
Congela o plano antes de confirmação; nova autorização de uso
único vincula plano, nome do registro e identidade do pacote anterior.
Consulta novamente inventário real e exige hash idêntico ao
revisado. Para remoção ou mudança de versão, exige pacote anterior
no cache com SHA-256 independente, verifica nome/versão via Pacman
-Qp em sandbox e preserva os bytes em staging privado. Não afirma
assinatura verificada do pacote anterior. Para instalação nova,
registra estratégia de revisão de remoção, sem pacote anterior.
Recusa reinstalação de versão idêntica, plano adulterado,
inventário divergente, pacote anterior incorreto e colisão.
Recibo canônico, inventário e artefato são verificados por hash,
inventário prospectivo de capacidade e publicação por rename
sob lease do Guardian. Mantém dados recuperáveis pelo backup
gerenciado, sem tocar a base de pacotes do host.

reconcile_inventory compara inventário anterior/comportamento
esperado/inventário posterior: unchanged, expected-versions ou
unexpected-versions; nunca certifica filesystem ou saúde do sistema.
Registro não é snapshot transacional, não inclui arquivos de
configuração/hook ou dados de aplicativos, não contém assinatura
verificada do pacote anterior, não autoriza execução e não prova
rollback. Cache de até 16 MiB e limites de estado existentes.
A verificação de assinatura do artefato anterior, recuperação de
estado do sistema (snapshot adequado ao filesystem e teste de
restauração), journal externo ao estado revertido e controlador
privilegiado continuam pendentes antes de operação sistêmica.
Confiabilidade de host/cache e serialização cooperativa são
pressupostos, não proteção contra adversário com mesmo UID.

26 novos casos (25 contratos e 1 gate nativo Pacman com banco
ALPM e pacote sintéticos, sem alteração do host). Total focal 26;
integrado esperado 311, 16 gates nativos. Ainda não executados
neste registro. Sem sudo, instalação ou remoção sistêmica, merge,
deploy ou fechamento de #60/#47.


### Developer — assinatura do pacote anterior de recuperação (v72)

[Checkpoint v71](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7460194748):
26/26, 1,63 s, gate nativo de evidência de recuperação aprovado.
Log isolado sem HEAD/EXIT_CODE, associação contextual ao SHA
faf6269046e7db480a02b923f23d3c4479199b2f. Regressão integrada
v71 pendente.

A v72 extrai a sequência GPG da v70 para helper interno compartilhado
e acrescenta attest_prior/verify_attestation. Valida o recibo
independente de recuperação, SHA-256 e tamanho do pacote anterior.
Autorização descartável developer.apps.recovery.signature vincula
nome, recibo, bytes do pacote, digest da assinatura, digest da chave,
fingerprint primário e destino. Revalida após confirmação e usa
a mesma sequência de prévia/importação/ownertrust/verificação
GnuPG em chaveiro descartável e sandbox offline. Não altera
chaveiros/configuração do host. Registra chave pública, assinatura
destacada e recibo separado com hashes e identidade do pacote/plan.
Recibo original não é reescrito. Revalida conteúdo, orçamento de
backup e publica por rename sob lease do Guardian e locks
cooperativos. Sem sobrescrita, sem reinstalação.

verify_attestation valida integridade histórica vinculada ao
recibo de recuperação e digest externo do comprovante, não
reexecuta verificação criptográfica nem estabelece confiança
atual. A chave precisa ser aprovada por canal independente;
não é cadeia oficial Arch/EndeavourOS, nem garante revogação
atualizada. A assinatura deverá ser revalidada antes de qualquer
uso real. Atestado não autoriza execução, não certifica rollback
nem substitui snapshot/restauração de filesystem e journal
externo ao estado revertido. Sem transação privilegiada.

16 novos casos (13 contratos, 3 gates nativos com chave descartável,
Pacman real em banco sintético e GPG válido/chave divergente/
assinatura inválida). Regressão focal de 92 casos incluindo os
módulos de recuperação, assinatura e planejamento; integrada
esperada 327, 19 gates nativos. Não executados no host neste
registro. #60/#47 abertas, sem merge/deploy.


### Developer — journal independente de intenção e observação (v73)

[Checkpoint v72](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7460250386):
92/92, 10,54 s, exit 0, dez gates nativos, SHA
5f63ea5d9fb515b953ef97f08dc082fca83cf8dd. Regressão integrada
no SHA v72 ainda pendente.

A v73 implementa prepare_intent/observe_intent e verificadores
de recibo. O journal fica em managed/developer-app-journal,
fora do estado versionado Foundation, mas não necessariamente
fora de um snapshot do sistema operacional. Intenção exige
recibo de recuperação com digest independente, atestado da
assinatura anterior quando há pacote anterior, e inventário
atual idêntico ao do plano. Instalação nova não tem pacote
anterior. Autorização descartável específica e confirmação
humana, staging privado, fsync, publicação por rename e lease
do Guardian, sem sobrescrita. A intenção preserva plano e
inventário, release SHA e referências por digest aos recibos;
não copia os artefatos do pacote nem concede confiança nova.

Observação exige autorização independente e consulta real
read-only ao inventário Pacman. Registra em diretório separado
o hash da intenção, inventário observado e comparação:
unchanged, expected-versions ou unexpected-versions.
Uma observação por intenção, sem alteração do registro original.
Limite total de 64 registros (intenções + observações).
Não é uma máquina de estados de execução, não demonstra que
uma transação aconteceu, e não afirma saúde do filesystem.
Campos transaction_started, authorization_to_execute,
system_snapshot_verified e transaction_verified permanecem
falsos conforme o tipo de registro. Sem comandos privilegiados.

A recuperação do estado versionado não inclui o journal.
Isso não garante sobrevivência a rollback do host, perda de
disco ou manipulação pelo mesmo UID. Não há timestamp ou
cadeia de autenticação externa, snapshot de filesystem,
persistência independente de todos os artefatos, revalidação
criptográfica atual do pacote anterior, reconciliação de
transações reais ou execução autorizada. São gates separados.
Capacidade e serialização cooperativa; arquivos remanescentes
de crash podem exigir revisão. Não reutilizar journal como
aprovação de instalação ou remoção.

19 novos casos: 18 contratos e um gate nativo de recuperação
assinada, intenção e observação com Pacman real em banco
descartável, sem transação. Focal esperada 111 casos incluindo
os quatro módulos anteriores; integrada esperada 346 casos,
20 gates nativos. Testes v73 ainda não executados no host.
Próximos: preflight de capacidade de snapshot e restauração
em ambiente descartável, prova de recuperação e política
privilegiada antes de qualquer alteração no host. #60/#47
abertas. Sem merge, deploy ou alteração sistêmica.


### Developer — diagnóstico de armazenamento para recuperação (v74)

[Checkpoint v73](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7460319905):
111/111, 14,94 s, exit 0, onze gates nativos, SHA
20b491e7edadaa3d20e0c576001f086be8019551. Regressão integrada
no SHA v73 ainda pendente.

A v74 implementa inspect_storage, diagnóstico local read-only
sob managed_operation, confirmação humana e autorização
descartável developer.apps.storage.inspect. Lê /proc/self/mountinfo
com limite de 2 MiB/8192 entradas, valida estrutura, decodifica
paths octais, identifica montagem por caminho resolvido e
major:minor observado, recusando mapeamentos ambíguos. Inspeciona
/, /usr, /etc, /var, /var/lib/pacman, /boot, /efi, /boot/efi,
Foundation, Guardian e localização do journal (manager se ainda
inexistente, explicitado por journal_exists). Detecta ferramentas
fixas root-owned sob /usr/bin, sem executar seus binários.
Sinaliza montagens/dispositivos distintos e journal/Guardian
compartilhando dispositivo lógico com áreas do sistema.
Sugere somente candidatos a análise de topologia Btrfs, ZFS
ou LVM; não interpreta presença da ferramenta como capacidade
de snapshot. Revalida bytes da tabela de mounts e autorização,
retorna diagnóstico com SHA-256. Não persiste nem transmite
o inventário. Campos coverage_complete, snapshot_verified,
restore_verified e authorization_to_execute sempre falsos.

Limites: visão do namespace atual, caminhos selecionados, não
inventário exaustivo de montagens internas, topologia de discos,
subvolumes, RAID, LVM thin pools, quotas, criptografia ou
espaço para snapshot. Major:minor distinto não prova separação
física, nem major:minor igual prova cobertura por snapshot.
Boot/EFI e journal externo precisam de cobertura/restauração
separada quando aplicável. Mountinfo estável não garante
consistência de conteúdo. Nenhum snapshot criado ou restaurado.
Nenhum sudo, instalação, alteração de partição ou transação.

19 novos testes (18 contratos e 1 gate nativo de leitura real
do armazenamento). Suíte focal 19; integrada esperada 365,
21 gates nativos. Ainda não executados no host neste registro.
A próxima escolha de mecanismo deve considerar a topologia
real e testar restauração descartável antes de qualquer
habilitação privilegiada. #60/#47 abertas; sem merge/deploy.


### Developer — exercício de restauração de dados em árvore privada (v75)

[Checkpoint v74](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7460367334):
19/19, 0,36 s, exit 0, gate nativo de armazenamento aprovado.
SHA 430f86e1a579d4c72212dc54822a354092610ed3.
findmnt do proprietário: /, HOME e /boot na montagem ext4,
major:minor 259:2. Não comprova topologia completa ou cobertura
de snapshot. Regressão integrada v74 ainda pendente.

Decisão conservadora: não converter filesystem, reparticionar,
nem criar snapshots privilegiados no host. A v75 implementa
restore_drill, exercício de recuperação data-only na montagem
observada do manager, em diretório descartável privado. Confirmação
humana e aprovação descartável developer.apps.restore.drill.
Cria fixture fixa de três arquivos regulares 0600 com diretórios
0700, representando configuração, dados de pacote e metadados
sintéticos ALPM. Usa snapshot_config e recover_config reais com
manifesto SHA-256 independente. Simula alteração, exclusão e
criação de arquivo; recupera em árvore nova, compara arquivos,
diretórios e hashes integralmente e confirma preservação da
árvore danificada. Recusa links, modos inesperados, excesso
de entradas/dados, adulteração, revogação e alteração do mountinfo.
Limpa staging ao finalizar normalmente ou por exceção.
Resultado com digest registra filesystem observado, hashes
antes/durante/depois, fixture_restore_verified=true e
system_snapshot_verified=false, system_restore_verified=false,
authorization_to_execute=false. Nenhum recibo persistente criado.

É exercício real das primitivas de cópia/recuperação em uma fixture,
não restauração do sistema operacional, snapshot ext4, simulação
com Pacman mutável, restauração de arquivos de sistema, proprietários,
ACLs, xattrs, symlinks, hardlinks, dispositivos, boot/EFI ou dados
de aplicações. Não protege de falha física do disco, crash durante
transação ou rollback completo do host. Não concede autoridade
para transação. Para operação privilegiada é necessária recuperação
do sistema independente, com cobertura e teste de restauração
comprovados, incluindo journal e Guardian. Sem sudo ou alteração
de partições.

15 novos testes, incluindo 1 gate nativo com filesystem efetivo.
Focal esperada 34 casos com diagnóstico de armazenamento;
integrada esperada 380, 22 gates nativos. Não executados no host
neste registro. #60/#47 abertas; sem instalação sistêmica,
merge ou deploy.


### Developer — controller de diagnóstico e bloqueio sistêmico (v76)

[Checkpoint integrado v75](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7460536047):
380/380, 82,42 s, exit 0, 22 marcadores nativos, SHA
d228dc153a7183b9573b78b12045c8236b01d812.
Regressão integrada Developer + local_update_state aprovada.

A v76 extrai a admissão terminal gerenciada existente para
open_managed_controller, mantendo a tarefa de workspace e
sua política. Novo módulo developer_apps_controller para
uso humano a partir de instalação gerenciada revisada.
Lista fechada: inventory, preview-remove TARGET, storage,
restore-drill. Política concede developer.execute e apenas
a ação específica de aprovação para a operação selecionada.
Terminal interativo normal-user, confirmação literal YES,
identidade do release e Guardian independente, escopo
explícito, JSON com escape de saída e diagnóstico de recusa.
Comandos system-install/system-remove/system-rollback
incondicionalmente recusados antes de abrir dados, conceder
aprovação ou consultar evidências. Sem executor de transação,
sudo, shell, argumentos livres, API ou autorização por modelo.
Não confundir prévia de remoção com remoção. Resultado com
autoridade de execução inesperada é recusado.

27 novos testes (26 contratos e 1 gate nativo de dispatch
gerenciado para diagnóstico e exercício de restauração).
Focal esperada 61 com armazenamento/restauração; integrada
407, 23 marcadores nativos. Ainda não executados no host.
Gate nativo testa dispatch com Guardian real em perfil de
teste, não instalação empacotada ou terminal TTY real.
O bloqueio é deste controller, não bloqueio global do Pacman
ou de operações manuais de administrador. Não implementa
backup integral do SO, rollback, transações privilegiadas,
cadeia oficial Arch, nem exposição CLI dos fluxos de
assinatura/journal. Próximo: integração dos fluxos restantes
e revisão da política de recuperação antes de ampliar escopo.
#60/#47 abertas. Sem alteração sistêmica, merge ou deploy.


### Developer — controller de evidências de pacotes (v77)

[Checkpoint v76](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7460784986):
61/61, 1,21 s, exit 0, três gates nativos, SHA
575b7c85bbd0e557326dab0d68ae6496bab06d94.
27 novos casos aprovados; regressão integrada v76 pendente.

A v77 amplia developer_apps_controller com cinco comandos
fixos: preview-signed TARGET PACKAGE_SHA (assinatura, chave
pública e fingerprint explicitamente aprovados);
prepare-recovery NAME PLAN_FILE PLAN_SHA (identidade opcional
completa do pacote anterior, exigida pelo núcleo quando
aplicável); attest-prior RECOVERY RECOVERY_SHA NAME (assinatura
e chave); prepare-intent NAME RECOVERY RECOVERY_SHA (atestado
e digest completos quando aplicável); observe-intent NAME
INTENT_SHA. Cada comando seleciona somente a sua ação
específica sob open_managed_controller. Confirmação humana
literal YES e invariantes dos módulos existentes permanecem.
Assinatura, chave e plano são inputs explícitos do operador
em arquivos locais absolutos, canônicos, privados, regulares,
sem symlinks/hardlinks e de capacidade limitada. Assinatura
e chave têm digest independente obrigatório; JSON do plano
é validado contra digest canônico do plano, não hash do
arquivo JSON formatado. Leitura local explícita antecede
a confirmação do escopo criptográfico; nenhuma ação sensível
é aprovada pela mera leitura. Sem transferência de dados,
sudo, shell, execução de argv arbitrário ou API.

Para handoff humano, salvar apenas a linha JSON do resultado
em diretório 0700 e arquivo 0600; a saída de terminal inclui
os prompts. Não há exportação automática para arquivo nem
execução por pipeline sem TTY. Os testes de CLI simulam
a admissão terminal/consentimento, mas o gate nativo usa
Guardian, Pacman e GnuPG reais e um banco ALPM e chave
descartáveis, passando da prévia de remoção até observação
do inventário. Não altera a base do host. A prévia assinada
é coberta por contratos de dispatch e gates nativos anteriores,
não pelo novo handoff nativo. Nenhuma confiança oficial da
distribuição inferida.

20 novos casos (19 contratos e 1 gate nativo de handoff).
Focal controller + evidências + storage + restore-drill:
81 esperados; integrada 427, 24 marcadores nativos.
Ainda não executados no host neste registro.
Bloqueios system-install/system-remove/system-rollback
permanecem incondicionais. Pendentes: recuperação integral
do SO, autorização e controlador privilegiado independentes,
exposição controlada das demais capacidades Developer e
integração API/IPC/UI. #60/#47 abertas; sem merge/deploy.


### Developer — exportação privada de evidências JSON (v78)

[Checkpoint v77](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7460980704):
81/81, 3,02 s, exit 0, quatro gates nativos, SHA
9d5e78e92445f7f892d59c0a9ab980bfc12e81cc.
20 novos casos aprovados. Regressão integrada v77 pendente.

A v78 acrescenta --export NAME aos nove comandos permitidos
do controller de aplicativos, não aos três bloqueados.
Destino fixo managed/developer-app-exports/NAME.json,
nome validado, diretório privado 0700, arquivo 0600, sem
sobrescrita ou caminhos arbitrários. Preflight antes do
dispatch; autorização adicional developer.apps.evidence.export
vinculada ao nome e SHA-256 dos bytes JSON canônicos,
confirmação humana independente e lease do Guardian.
Staging privado, fsync, publicação atômica no-replace
por hardlink seguido de unlink do staging, revalidação do
arquivo final e digest. Limites 64 exportações e 1 MiB por
arquivo; nenhuma rede, sudo ou transação. Arquivo contém
somente o JSON do resultado, sem prompts, e pode servir de
entrada ao prepare-recovery quando for um plano válido.
stdout continua exibindo o resultado; stderr informa path,
SHA-256 e tamanho do arquivo exportado. O hash de arquivo
é distinto do hash canônico interno do plano.

Falha ou revogação na exportação após sucesso da operação
principal informa operation-completed-export-unconfirmed,
exit 1, sem afirmar reversão do efeito anterior ou inexistência
do arquivo. O usuário pode verificar o resultado e a existência
do destino; crash entre link/unlink pode deixar nlink>1,
recusado por verificadores privados. Exportação não autentica
origem de dados, não concede confiança e não é backup
independente do disco ou autorização de execução.
Localização fora do estado versionado não garante sobrevivência
a rollback integral do SO. Sem limpeza automática dos arquivos.

21 novos casos (20 contratos e 1 gate nativo de prévia
Pacman exportada e validada como entrada de recuperação).
Focal v78 com os quatro módulos da v77: 102 esperados;
integrada Developer + local_update_state: 448 esperados,
25 marcadores nativos. Ainda não executados no host.
A política continua bloqueando instalação, remoção e rollback
sistêmicos. Recuperação integral do SO, integração de outras
capacidades Developer e API/IPC/UI permanecem pendentes.
#60/#47 abertas; sem merge, deploy ou alterações sistêmicas.


### Developer — controller de ciclo de vida privado (v79)

[Checkpoint v78](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7461031472):
102/102, 3,94 s, exit 0, cinco gates nativos, SHA
d53df96de27d258198b3921646d6d6961318d309.
21 novos casos aprovados. Regressão integrada v78 pendente.

Novo módulo developer_lifecycle_controller com lista fechada:
build-python WORKSPACE HEAD SOURCE SOURCE_RECEIPT BUILD,
build-native com os mesmos argumentos, package-arch BUILD
MANIFEST TARGET, install-private BUILD MANIFEST TARGET,
run-private TARGET RECEIPT e retire-private TARGET RECEIPT.
Reutiliza os módulos anteriormente validados sem ampliar
seus privilégios, admissão terminal gerenciada, apenas uma
ação específica por invocação, confirmação humana YES e
validação de nomes/SHA-256/SHA de commit. Sem comandos
arbitrários, argumentos de programa, sudo ou instalação
Pacman do host. Empacotamento Arch produz artefato não
assinado e inativo; instalação privada registra bytes
inertes, execução isolada é única, retirada preserva os
bytes em diretório privado. Não autoriza ativação persistente.
Saída JSON escapada; execução com exit não zero retorna
status CLI 1; inconsistência do resultado ou autoridade
sistêmica inesperada é recusada. Exceções não garantem
ausência de efeitos já publicados.

24 novos casos (23 contratos e um gate nativo de compilação
C, empacotamento Arch, instalação privada, execução em
sandbox e retirada). Gate usa fixture revisada, Guardian
real, compilador e ferramentas reais; admissão TTY e
consentimento simulados. Focal 24 esperados; integrada
472 esperados, 26 marcadores nativos. Não executados no host
neste registro. Controller Python ainda validado por dispatch
e gates de build anteriores, não pelo novo handoff C.
Sem exposição HTTP/IPC/UI ou integração de todos os fluxos
de fonte/Git neste controller. Transações sistêmicas continuam
bloqueadas e recuperação integral do SO pendente.
#60/#47 abertas, sem merge/deploy.


### Developer — controller de fontes e Git local (v80)

[Checkpoint v79](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7461085289):
24/24, 1,19 s, exit 0, gate nativo de ciclo de vida privado,
SHA 030178b8f9faf688bb03aa22abbb651015e131c4.
Regressão integrada v79 pendente.

developer_source_controller expõe oito comandos fixos:
import-source, patch-source, preview-conflicts, resolve-conflicts,
create-workspace, prepare-review, merge-review, merge-divergent.
Reutiliza os módulos validados, seleção gerenciada e política
específica por invocação. Prévia de conflitos recebe ação
developer.source.conflicts.preview própria, confirmação vinculada
ao digest das três identidades e verificação de revogação.
Arquivos de entrada absolutos, privados, canônicos e limitados;
arquivo de resolução exige SHA-256 e rejeita chaves JSON
duplicadas. Recibos de rascunhos retornam digest da serialização
exata usada pelo produtor. Nomes e hashes validados, ramos
review-*, sem shell, argumentos Git livres, push, clone remoto,
execução de fontes ou modificação do checkout original.
Saída JSON escapada; falha reportada como operação não
confirmada, não como garantia de ausência de efeitos publicados.

27 novos casos (26 contratos e um gate nativo de importação,
patches, revisão, merge direto, prévia/resolução e merge de dois
pais com Git real). Admissão terminal e consentimento simulados
no gate, Guardian real e fixtures privadas. Focal esperada 27;
integrada Developer + local_update_state esperada 499, com 27
marcadores nativos. Testes v80 ainda não executados no host.
Próximo: regressão integrada e auditoria de cobertura de #60,
incluindo registros DeveloperStore, integração API/IPC/UI,
capacidade e limites. Transações sistêmicas e recuperação
integral do SO continuam não homologadas. Sem merge/deploy.


### Developer — API autenticada de leitura (v81)

[Checkpoint integrado v80](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7461426845):
499/499, 88,56 s, exit 0, 27 marcadores nativos, SHA
bcbfad3c93386f44bd39266e975a1ba7f8802978. +119 casos
desde v75. Escopo Developer + local_update_state aprovado;
não representa homologação integral da Foundation.

A v81 registra quatro rotas GET em /api/v1/developer:
records, records/{id}/history, runs e runs/{id}. Utiliza
a autenticação Bearer e os limites HTTP locais existentes,
com ação developer.read distinta de developer.execute.
Admissão exige identidade gerenciada, Guardian independente,
agente/área habilitados, revisão de disponibilidade válida,
ausência de recuperação pendente e lease compartilhado do
diretório; revalida antes de devolver dados. A política do
backend não recebe developer.execute ou aprovações de
operações Developer. Consultas SQLite mode=ro/query_only,
transação de leitura, sem inicialização de domínio no
caminho de consulta. O Guardian mantém auditoria em seu
banco independente. Paginação limitada (1–100, offset
0–10000), IDs UUID, saída JSON e Cache-Control no-store.
Lista de runs não inclui logs; detalhe verifica SHA-256
e limite de 1 MiB para logs existentes. Integridade do
log não certifica autoria, cobertura ou sucesso dos testes.
Registros e histórico exibem estado persistido; aprovação
histórica não representa autorização de execução. Não
expõe POST de execução, aprovação, edição ou resolução.
Sem alterações no esquema, API de exportação integral,
criação/alteração de registros ou UI/IPC neste checkpoint.

28 novos casos de contrato HTTP com middleware real,
SQLite e Guardian provisionado em fixture, sem servidor
de rede ou frontend real. Inclui autenticação, origem/host,
paginação, logs, recusa de acesso legado, parada/revogação,
agente desativado e ausência de rotas mutantes. Focal
esperada 40 casos (28 API + 12 admissão); integrada esperada
527 casos e 27 marcadores nativos anteriores. Ainda não
executados no host. Próximo: API de gestão de registros
sem autoridade de execução, integração IPC e interface
oficial, com revisão vinculada a identidades exatas.
#60/#47 continuam abertas; recuperação sistêmica permanece
não homologada; sem merge/deploy.


### Developer — gestão restrita de registros (v82)

[Checkpoint v81](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7461499355):
40/40, 2,20 s, exit 0, SHA d9c68f370a48865090c5c8371db3187ea3c49f58.
StarletteDeprecationWarning TestClient/httpx registrado para
revisão conjunta das dependências; não trocar dependência
isoladamente nem suprimir aviso. Integrada v81 pendente.

A v82 adiciona POST /api/v1/developer/records e
POST /api/v1/developer/records/{id}/change, sob ação específica
developer.records.write. Reutiliza transições DeveloperStore
em transações SQLite explícitas, sem mudança de schema.
Criação de issue/review/release somente em draft; transições
HTTP limitadas a open/comment/request_changes/reopen.
Campos extras proibidos, tipos estritos, IDs UUID, limites
de texto, limites cooperativos de 1000 registros e 10000
eventos para estas novas rotas, sem exclusão automática.
Estado esperado comparado dentro de BEGIN IMMEDIATE.
Registro e evento são publicados na mesma transação.
Admissão gerenciada e lease curto do Guardian, rechecagem
antes de commit. BEGIN IMMEDIATE serializa escrita com
preferências do agente. Falha/revogação anterior ao commit
reverte a transação; revogação posterior pode ocultar a
resposta sem desfazer o commit, requer releitura antes de
repetir. Estado esperado não é revisão monotônica nem impede
ABA ou comentários duplicados após perda de resposta.
Limites de campos não constituem limite de bytes do corpo
HTTP antes do parse. Capacidade é restrição destas rotas,
não de todos os escritores históricos. Não expõe aprovação,
encerramento definitivo, binding de refs, merge, execução,
release efetivo ou emissão de token. Registro de release
é apenas rascunho. Backend não recebe developer.execute.

31 novos casos previstos, com middleware HTTP, SQLite
e Guardian em fixture, cobrindo transições, autenticação,
privilégios, limites, estado obsoleto e rollback de registro
mais evento. Focal esperada 71 (31 novos + 40 anteriores).
Integrada esperada 558 e 27 marcadores nativos anteriores.
Ainda não executados no host. Próximo: IPC/UI de metadados
e revisão humana vinculada à identidade real de Git, sem
delegar aprovação ao frontend. #60/#47 abertas; sem merge,
deploy ou transação sistêmica.


### Developer — bridge IPC de metadados (v83)

[Checkpoint v82](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7461588046):
71/71, 3,78 s, exit 0, SHA 8c65d30af2441d985a4d30207e50135be8199e0e.
31 casos novos aprovados, aviso Starlette TestClient/httpx
mantido para revisão das dependências. Integrada 558 pendente.

Novo módulo Rust developer.rs, comando backend_developer
registrado no generate_handler. Lista fechada de seis ações:
records, history, runs, run-detail, create, change.
Mapeamento exclusivo para os seis endpoints Developer em
127.0.0.1:8765/api/v1/developer, cliente existente sem proxy
ou redirects, token obtido pelo leitor privado existente,
timeout de oito segundos. Validação de UUID canônico,
paginação IPC 1–30/offset até 10000, payload com campos
exatos, tipos, limites de texto e ações de metadados
permitidas. Recusa campos de aprovação, caminhos livres,
execução, fechamento definitivo e merge. Sem credencial
devolvida ao JavaScript. Resposta de sucesso limitada a
8 MiB, leitura incremental, JSON com campo explícito
authorization_to_execute=false obrigatório. Erros de
transporte ou status são reportados sem corpo remoto;
reler estado antes de repetir uma escrita não confirmada.
Backend mantém a validação e autorização autoritativas.
Não confundir registro histórico de revisão com aprovação
para executar código. Limite de resposta não é garantia
de limite do payload bruto antes da desserialização Tauri.

Seis testes Rust novos: mapeamento GET/POST, paginação,
validação de campos, recusa de comandos sensíveis e IDs
inválidos, limite/autoridade da resposta, construção de
requisição com token de fixture. Não executados ainda no
host. Nenhuma dependência adicionada, nenhuma alteração
de frontend ou de schema. Gate focal Rust developer::tests
(6 esperados), seguido de regressão Rust completa. Testes
de construção não substituem E2E real IPC/WebKit/backend
empacotado, a validar junto ao painel oficial. Próximo:
painel Developer consumindo somente este bridge, com
estados de erro, revogação, histórico e gestão de registros.
#60/#47 abertas; sem merge/deploy ou transação sistêmica.


### Developer — painel de metadados (v84)

Checkpoint v83: [regressão integrada nativa](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7461801753), 558/558, incluindo 27 casos nativos; log copiado sem SHA/exit explícitos. Aviso Starlette/httpx permanece.

Painel lazy na Órbita Operacional, desmontado ao sair da página. Consulta paginada de registros, histórico e execuções, detalhe com manifesto, SHA e integridade de log reportada pelo backend; criação de rascunhos e transições de metadados restritas. Invoca somente backend_developer, sem fetch externo, credenciais JavaScript, aprovação, execução, merge ou instalação. Estado esperado enviado na alteração. Respostas exigem autoridade explicitamente falsa, paginação e identidade compatíveis; falha limpa dados; geração invalida respostas antigas, consulta periódica de 5 s quando visível, sem reenvio automático de escrita incerta. Revogação é detectada na próxima consulta, não instantaneamente; backend/Guardian continuam autoritativos. Seis testes Vitest de contrato adicionados; build, testes e E2E real ainda pendentes. Sem alteração de dependências, backend ou schema. #60/#47 abertas; sem merge/deploy.


### Developer — smoke nativo integrado (v85)

Checkpoint v84: [frontend 80/80, build aprovado](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7461860910).

Modo focal `apps/desktop/smoke_native.py <binary> --developer-sha <SHA>` reutiliza WebDriver nativo e Uvicorn real com perfil gerenciado temporário, Guardian independente, credencial e bancos descartáveis, ambiente offline e porta 8765 obrigatoriamente livre. Verifica identidade reportada em health, navegação, paginação, criação de revisão, transições restritas, comentário e histórico via UI e confirmação HTTP independente, detalhe de execução com evidência sintética identificada, revogação pelo Guardian e indisponibilidade do agente, recuperação do acesso e ausência de aprovação/ref vinculada. A evidência semeada é sintética, não certifica execução real de testes pelo Developer. O marcador de identidade é fixture, não atesta pacote instalado. Não modifica o perfil principal nem autoriza execução. O modo de smoke anterior permanece disponível. Implementação do teste ainda não executada no host; aprovação depende do log `NATIVE DEVELOPER E2E: PASS` e exit zero. Validação visual humana, pacote instalado e homologação integral permanecem pendentes. Sem merge/deploy.


### Developer — revisão humana vinculada ao Git (v86)

Checkpoint v85: [E2E nativo aprovado](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7461955564). Novo controlador `python -m nexus.developer_human_review RECORD WORKSPACE BRANCH BASE HEAD SOURCE RECEIPT` exclusivamente em terminal interativo de usuário normal, no perfil gerenciado selecionado; não exposto ao frontend, HTTP, agentes ou shell genérico. Exige revisão aberta, verifica fontes e recibo, refs e objetos Git locais, reconstrói árvore em staging descartável e calcula diff binário/textual limitado a 1 MiB exibido com escapes JSON. Confirmação YES vinculada ao digest de evidências (record/history, workspace, branch, base, head, tree, receipt, diff), Guardian e token de uso único. Revalida inputs após confirmação, compara o estado e histórico completos em transação SQLite, persiste binding, aprovação histórica e evento atomicamente. Sem publicação de workspace, execução de fonte, merge ou credencial retornada. Alterações concorrentes cooperativas e mudança de refs invalidam a tentativa; não constitui proteção contra adversário com acesso de escrita ao próprio usuário. Aprovação persistida descreve apenas os hashes revisados, nunca autoriza merge futuro (que continua exigindo confirmação própria). UI continua exibindo estado histórico, sem verificador contínuo de refs. 14 casos focais adicionados (Git real em fixtures, recusa, refs/source alterados, estado ABA, revogação, terminal e CLI). Ainda não executados no host. Sem mudança de schema ou dependências. #60/#47 permanecem abertas; sem merge/deploy.
