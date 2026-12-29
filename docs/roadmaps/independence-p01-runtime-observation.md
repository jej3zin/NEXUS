# Independência operacional — checkpoint P01 R1 (28/12/2026, BRT)

## Escopo e base verificável

Prioridade exclusiva: independência operacional em oito pilares. Automação recorrente já ativa (cadência horária confirmada na configuração atual), sem iniciar outros trabalhos. Este checkpoint é um incremento do Pilar 01, não uma release, homologação nem aprovação de promoção.

- Base master observada: `f22ff27e81def5618ca5b9a7497e82228ead199c` (merge #156). PR #155 e #156 constam mescladas; evidência histórica anterior à integração não substitui revalidação da base.
- Branch isolada: `feature/independence-p01-runtime-observation`.
- `apps/backend/nexus/main.py`: blob `df371b62cffa2a89716e1a6ca77af97ae665f52a`, coincide com o checkpoint histórico recuperado, não modificado.
- `apps/backend/nexus/operational_capabilities.py` baseline `aff0a99e7d7df0f64c9a44fce2cea94bcb4e294c`, candidata `0905a53fd3e5cbcccab08507fe7a8a1e86bba5f2`.
- `apps/backend/tests/test_operational_runtime_observation.py` nova, blob `47de575624733eee6e96c64a6fcaf0a1d22ba227`.
- Fontes de revisão: AGENTS.md, AGENT-HANDOFF.md, Constituição, PQD-001, nexus-mission.md, main.py, intelligence.py, knowledge_scheduler.py, operational_capabilities.py e testes existentes. Não ler dados do usuário, Vault privado ou HDs.

## Lacuna e correção

A existência de `app.state.knowledge_scheduler` não prova que a thread de revisão esteja rodando. No baseline, a mesma mensagem de capacidade era exibida com worker inicializado mas desabilitado, encerrando ou inativo. A FAQ/status, grounding do chat, prompt geral e contexto dos especialistas agora diferenciam:

- presença do componente;
- restrições do modo da sessão;
- observação limitada do worker: não confirmado, desativado por configuração, encerramento solicitado, thread não ativa ou thread viva;
- funcionamento das demais capacidades não verificado;
- autorização, saúde, revisão ativa e trabalho concluído: **não** inferidos da presença ou da liveness.

Somente inspeção dos campos fixos `enabled`, `closed` (Event) e `thread` (Thread); sem consulta a status mutável, sessão/epoch, report, DB, Guardian, modelo, rede, start/pause/tick, APIs ou nova política. Estado reobservado a cada snapshot; rechecagem de shutdown durante a amostra. Liveness é observação pontual e não garantia de disponibilidade futura. Modo privado continua bloqueando revisão agendada; resultado não concede autoridade.

## Evidência de desenvolvimento (Python 3.12.16)

Checkout parcial isolado via blobs exatos e verificação com `git hash-object`. Não é checkout integral. Na raiz temporária com pacote `nexus` e testes:
- `PYTHONPATH=. python3 -B -m unittest discover -s tests -v`: baseline de 13 testes com falhas esperadas, exit 1 (inclui subtests); candidata **13/13 PASS**, exit 0.
- Casos utilizam Thread/Event reais sem iniciar scheduler de produção: ausente, desconhecido, desabilitado, não iniciado, vivo, terminado, shutdown durante a amostra, modo privado/desconhecido, coerência entre chat/FAQ/grounding/agentes, não divulgação e ausência de efeitos.
- Duas funções puras do teste existente `test_operational_capabilities.py` (blob `3b0a58b8a39119c16a978118df72da6831adb1dc`), executadas por AST sem imports pytest/FastAPI, uma situação ausente e três modos: 4 cenários PASS, exit 0. Isto não equivale ao módulo de integração original.
- `ast.parse` dos dois arquivos alterados/adicionados: PASS.
- Auditoria local: contratos de permissão/publicação e admissão permanecem nos chamadores existentes; nenhuma alteração em Guardian/intelligence/main. Revisão independente, pytest integral, CI, teste no Launcher, contenção real e homologação permanecem pendentes. pytest indisponível nesta sessão; nenhum ensaio físico executado.

## Matriz de continuidade

| Pilar | Estado verificável neste checkpoint |
|---|---|
| 01 Autoconhecimento operacional | Incremento implementado e regressão dirigida PASS; ainda não homologado. |
| 02 Autodesenvolvimento Developer/Local CI | Evidências históricas parciais; requalificação no candidato integrado pendente. |
| 03 Aprendizado contínuo baseado em evidências | Implementações existentes; verificar fim a fim e proveniência. |
| 04 Autorreparação e recuperação | Revisar execução segura e recuperação real, pendente comprovação integral. |
| 05 Eficiência adaptativa CPU/GPU/RAM/SSD/modelos | Verificar métricas e desempenho real no hardware alvo. |
| 06 Integração completa | Base contém módulos e merges, mas falta matriz integrada e homologação. |
| 07 Independência tecnológica | Demonstração fim a fim sem dependência externa obrigatória ainda pendente. |
| 08 Resistência 8h/24h/72h | Ensaios exigidos ainda não comprovados neste candidato; respeitar autorização e limites. |

Estimativa anterior de 64% do plano não foi recalculada sem critérios e evidências suficientes. Nenhum pilar recebe homologação por este incremento.

## Próximo checkpoint

Revisar CI e regressão de integração da candidata exata; se base divergir, reconciliar antes de alteração. Em P01, aproveitar evidências do preflight já autorizado do provedor local e do monitor operacional existente, sem probes adicionais pelo chat e sem confundir metadados observados com inferência concluída. Auditar disponibilidade real do Developer/Local CI, memória e revisão só por meios autorizados, com estados desconhecidos explícitos. Tratar bloqueios de maneira segura e não duplicar trabalho.

Rollback: não promover a branch; preservar master, instalação ativa, bancos, Guardian, HDs e permissões. Não fazer merge/deploy nem iniciar serviços ou ensaios longos sem gates e autorização específica.

---

## P01 R2 — autoconhecimento do provedor (28/12/2026, BRT)

**R1 validado no CI do SHA exato** `472160f36caad072b2d9842e214ff54603725290`: NEXUS Foundation (run 52432829418) SUCCESS; NEXUS validation (run 52432829499) SUCCESS. O workflow Foundation incluiu backend, frontend, Rust, build e smoke; não realizar atribuição de homologação física no Launcher. PR #157 permanece draft e master intacta. O R2 parte desse HEAD, sem sobrepor builds na mesma candidata.

### Incremento implementado

Antes, o chat passava por catálogo/metadados ou rota revisada, mas não transformava essa evidência em fato operacional limitado do próprio NEXUS. Agora, somente depois do preflight já existente, o contexto do modelo identifica, por lista fixa, Ollama, llama.cpp ou LocalAI e a natureza da verificação. A consulta determinística de status recebe o mesmo tipo de evidência somente depois das rechecagens no stream, com aviso inequívoco de que não houve inferência neural nessa resposta. Um caso desconhecido não é promovido a disponível, nem ecoa entrada arbitrária.

- Nenhuma nova requisição, endpoint, probe, leitura de arquivo, banco, execução, persistência, modelo de fallback ou alteração de privilégios. O orçamento do prompt continua calculado após todas as instruções.
- Não emitir nome de modelo, digest, metadata bruta, URL, porta ou conteúdo de usuário no diagnóstico. Para provedor compatível, exigir a rota revisada existente. A observação vale apenas para esta requisição e não comprova disponibilidade futura, proveniência do modelo, saúde integral, execução concluída ou autorização para outra tarefa.
- Os checks existentes de admissão, compatibilidade, identidade, Guardian, revogação, conexão e publicação continuam no mesmo fluxo. Provedor ausente/remoto, mudança de rota ou revogação não produzem sucesso.

### Arquivos e evidência (Python 3.12.16)

| Arquivo | Blob candidato |
|---|---|
| apps/backend/nexus/intelligence.py | `762c0ffa729f8254e4a4fee9e4fbde632afd6bdc` |
| apps/backend/nexus/operational_capabilities.py | `6c1918b1f408451a53af1c5b39e0fd7431d8eeac` |
| apps/backend/tests/test_chat_provider_awareness.py | `152ee59ce00b9c51958f16a3a9286cefb86f5538` |
| apps/backend/tests/test_operational_capabilities.py | `ad1a64674410639bfb8dfc4c83f4db5f23b86a39` |
| apps/backend/tests/test_intelligence.py | `0923f4c5c78daa0b7004213f9860ec60f9b0736c` |

Validação em área de trabalho parcial isolada, com blobs da candidata R1 conferidos por git hash-object:
- `PYTHONPATH=. python3 -B -m unittest discover -s tests -p test_chat_provider_awareness.py`: 6/6 PASS, código 0; baseline R1 falha por ausência do novo renderizador.
- `PYTHONPATH=. python3 -B -m unittest discover -s tests -p test_operational_runtime_observation.py`: 13/13 PASS, código 0 (regressão R1).
- Fixture local separada com FastAPI TestClient real e `intelligence.router`/renderizadores da candidata, HTTP Ollama MockTransport, provedores compatíveis/Guardian e dependências alheias simulados: 10/10 PASS, código 0; baseline R1 exit 1. Verificou fluxo normal, status sem geração, quantidade e sequência exata dos checks existentes, provedor ausente/remoto/alterado, revogação, negação de leitura do Guardian, rota Ollama revisada, llama.cpp/LocalAI, rechecagem final e orçamento economy (2048 ctx/512 saída). A fixture parcial não é execução do app completo, banco real, Guardian real ou inferência nativa; houve aviso de depreciação Starlette TestClient do ambiente auxiliar. Os cenários de integração correspondentes foram adicionados aos testes reais do repositório; pytest integral não foi executado localmente nesta revisão.
- AST de todos os arquivos Python alterados e testes PASS. `git diff --no-index --check` sobre cada alteração: sem erros de espaço. Revisão local da ordem do preflight e da publicação; revisão independente e CI do novo HEAD pendentes.

### Retomada

R1: ambos os workflows PASS; R2: candidata implementada/testada parcialmente, PR #157 draft. Não confundir CI verde com homologação física ou pilar concluído. O status dos oito pilares permanece igual à matriz anterior, sem elevar percentuais com base em contagem de testes.

Próximo incremento do P01: conferir checks do R2 exato; integrar evidência limitada do monitor operacional existente (frescor/estado, sem iniciar coleta nova ou expor relatório privado) e revisar capacidade real do Developer/Local CI por observações já autorizadas. Preservar as proteções, instalação ativa, HDs, master e os demais pilares. Rollback: não promover candidata; restauração de qualquer base requer procedimento autorizado.

---

## P01 R2.1 — correção de regressão do contrato de sessão (29/12/2026, BRT)

O CI integral do R2 no HEAD `f3ba850db02dfaaf908b42e3c6685bea9c2bed9a` falhou nos workflows Foundation (52434251032) e validation (52434251044). Em ambos, os logs do backend registraram **4 failed, 4224 passed, 37 skipped, 1277 subtests passed**. Desktop/frontend dos runs concluíram SUCCESS. R2 não homologado.

### Causa verificada

Os quatro testes abaixo comparam a lista inteira de mensagens do chat. O helper `standard_system()` em `apps/backend/tests/test_chat_session.py` omitia a nova linha fixa de evidência do provedor R2, embora a resposta de geração e as demais mensagens coincidissem nos diffs do CI:

- `test_chat_history_without_memory_lookup`;
- `test_chat_style_is_allowlisted_and_preserves_memory_instruction`;
- `test_image_attaches_only_to_current_user_turn`;
- `test_text_document_uses_local_text_model_and_is_not_resent`.

Ajuste: incluir a expectativa literal independente do renderizador, preservando ordem e igualdade integral das mensagens, histórico, dados não confiáveis e anexos. Nenhuma asserção removida ou relaxada. Não alterar o runtime ou a política. Não atribuir a hipótese de regressão exclusivamente à fixture sem nova CI completa.

### Evidência e candidato

- Arquivo modificado: `apps/backend/tests/test_chat_session.py`, baseline `0f4029a56ae5357784a897be41bde3915e7eb6f8`, candidato `ceb0f83f9515ed85bf7177ce74be881a0f983df8`.
- Python 3.12.16, checkout parcial: executar os quatro corpos reais dos testes e os helpers `session`, `standard_system`, `png_fixture` extraídos por AST no roteador real FastAPI, usando HTTP MockTransport e estado/memória/Guardian simulados, código real de anexos e preflight. Baseline 4/4 falham, exit 1; R2.1 4/4 PASS, exit 0. AST PASS. Nenhum pytest integral local ou teste real do Guardian/Launcher; aviso de depreciação TestClient do ambiente auxiliar.
- Os blobs de `intelligence.py` e `operational_capabilities.py` permanecem exatamente os validados parcialmente no R2. Outros testes e arquivos de runtime inalterados.
- Repetir CI nos dois workflows no novo SHA. R2.1 ainda não homologado. Não promover nem fazer merge.

### Próximo passo e contenção de risco

Manter P01 R3 (observação limitada de estado/frescor do monitor, sem coletar amostras ou expor métricas/relatórios) como próximo incremento após a revalidação do R2.1. Evitar ampliar o contexto durante a correção ou confundir uma fixture PASS com evidência integral. A matriz dos oito pilares e a estimativa histórica permanecem sem alteração. Preserve master, instalação ativa, HDs, Guardian e autorizações.

---

## P01 R3 — estado/frescor do monitor operacional (29/12/2026, BRT)

**R2.1 CI revalidada no commit exato** `0c9014dbc191a5f13e09042d603abf2727cf41ee`: Foundation (52438072278; backend e desktop SUCCESS) e validation (52438072283; backend e frontend SUCCESS). PR #157 continua draft, base master observada `f22ff27e81def5618ca5b9a7497e82228ead199c`. A revisão R2.1 está validada em CI, não homologada no Launcher.

### Lacuna e critérios

O estado do monitor existente inclui métricas e evidências restritas. Uma amostra anterior não prova a saúde do sistema nem a disponibilidade atual. O R3 deve oferecer só uma categoria fixa, atual, no diagnóstico determinístico explícito de status, sem incluir telemetria nos prompts ordinários ou chamar o relatório completo. Respeitar as mesmas permissões de leitura da API do monitor, revogação, modo privado e disponibilidade; nenhuma nova amostra, acesso a históricos, investigação, modelo, ação automática ou alteração de política. No caso de leitura negada, revogada, indisponível ou desconhecida, nunca alegar frescor.

### Implementação e contenção

- `Trends.freshness()` reutiliza o mesmo limite de atualidade do relatório existente (MAX_GAP, 150 s inclusive; relógio regressivo é stale); o formato e os sinais da API de recursos permanecem intactos. `OperationalMonitor.awareness_state()` observa configuração, shutdown, liveness, epoch, indisponibilidade e frescor; não serializa Sample, não chama report/history/collector e não lê conteúdo de amostra além do timestamp. Lock do monitor em try-acquire, caso ocupado retorna desconhecido. Não esperar worker, coletar, persistir telemetria ou iniciar serviços.
- Apenas na publicação determinística do status (inclusive provedor alternativo após os checks R2) entram as categorias fixas. Admissão auditada por `resources.read` e `linux.diagnostics.read` como na API existente e lease de publicação Guardian com `chat.generate` e ambas as leituras; rechecagem de interrupção e política. Auditoria segue comportamento existente do Guardian; indisponibilidade de audit/control retorna diagnóstico não consultado. O modo privado não consulta o monitor. Texto desconhecido não é ecoado. Não acrescenta prompt, chamada ao provedor, autorização, relatório bruto ou métrica, nem infere saúde ou ausência de alertas.
- Auditei o próximo ponto: Developer/Local CI não é sinônimo de `app.state.agents` inicializado. `developer_startup` registra integridade diagnóstica e declara `authorization_to_execute=False`; `managed_operation` exige identidade gerenciada, Guardian independente, schema/diretório, disponibilidade do agente, política e rechecagens de geração/epoch. Não confundir sucesso do StartupValidation com prontidão de execução. A leitura de startup/Local CI pela conversa deverá respeitar as permissões e o contexto correspondente, sem invocar managed_operation ou consultar DB de execução por rotina. Implementação e homologação desse ponto pendentes (R4 ou revisão seguinte).

### Evidências, limites e arquivos

Ambiente Python 3.12.16, árvore parcial isolada com blobs exatos conferidos, sem pytest instalado e sem acesso ao Launcher. Testes direcionados efetivamente executados:
- `PYTHONPATH=. python3 -B local_monitor_fixture.py`: 10/10 PASS, exit 0; classe OperationalMonitor, Trends, Sample e renderizador reais, Policy e imports de coleta, investigação e história simulados, Thread/Event reais sem loop de produção. Testa estado, limites, época, negação, disputa de lock, shutdown, categoria fixa e contrato do report.
- `PYTHONPATH=. python3 -B local_monitor_route_fixture.py`: 8/8 PASS, exit 0; roteador FastAPI real, HTTP MockTransport, Guardian e monitor de estado simulados; baseline R2.1 exit 1, sete casos com falhas (oito asserções incluindo subtest; diagnóstico ainda não existia), um caso de ausência no prompt já aprovado. Testa escopo das duas leituras, modo privado, revogação durante observação, falha da auditoria, prompt normal e provedor alternativo. Aviso de depreciação de TestClient no ambiente auxiliar.
- R1 worker: 13/13 PASS; R2 renderizador: 6/6 PASS; R2 fixture de rota: 10/10 PASS; todos exit 0. Testes de integração com app/Guardian reais incluídos no repositório, ainda não executados localmente; CI R3 pendente.
- AST de Python alterado PASS; revisão local de lock ordering, revogação, minimização de dados e ausência de nova coleta. Sem benchmark de contenção no Launcher, revisão independente, teste físico ou homologação. Leases/auditoria do Guardian preexistentes permanecem; não afirmar latência zero.
- Blobs candidatos:
  - `apps/backend/nexus/operational_monitor.py` — `07e94fca21644f83cc41c5ba5b7c10be191b7b17`
  - `apps/backend/nexus/operational_capabilities.py` — `55c7c46cb1c0064b7c1f66842693bcaae1e6142c`
  - `apps/backend/nexus/intelligence.py` — `672053229916b97befb6d3b934319dde7800574b`
  - `apps/backend/tests/test_operational_capabilities.py` — `73caa699bd9168a394a32a598091dda2683d5c5e`
  - `apps/backend/tests/test_monitor_awareness.py` — `f311ec551c2d5af111972f11c8396ed1047d78d1`.

### Continuidade

P01: R1/R2.1 CI verde, R3 implementado/testado parcialmente, aguardar CI R3; homologação integral em aberto. P02–P08 inalterados em relação à matriz persistente acima, estimativa histórica 64% não recalculada; nenhum pilar certificado por contagem de testes.

Próximo incremento após CI R3 verde: autoconhecimento do Developer/Local CI (R4) e estado de prontidão distinguindo diagnóstico, disponibilidade gerenciada, execução e autorização. Não sondar dados privados, executar Local CI sem autorização, duplicar componentes nem abrir frente nova. Caso CI falhe, corrigir apenas o achado antes de avançar. Preservar master, Guardian, HDs e instalação ativa; rollback sem promover candidata, sem merge/deploy.

---

## P01 R4 — autoconhecimento Developer e Local CI (29/12/2026, BRT)

**R3 validada no CI do SHA exato** `051933932fddb98efe7fa37897fdaa8846fcbb02`: Foundation (52442186379; backend e desktop SUCCESS) e validation (52442186360; backend e frontend SUCCESS). Base master observada `f22ff27e81def5618ca5b9a7497e82228ead199c`, PR #157 draft, sem homologação no Launcher.

### Lacuna, critérios e implementação

O registro de capacidades associava Developer à existência de `app.state.agents`, que não prova sequer a inicialização do diagnóstico Developer. No candidato, a presença refere-se ao componente `developer_startup`; o contexto de agente e o status o identificam como diagnóstico, não prontidão. O FAQ de fluxo continua explicando as operações e limites, com ausência explícita de confirmação. Gramática estrita adiciona consultas diretas ao estado do Developer/Local CI, sem capturar instruções, conteúdo citado ou pedidos mistos. A informação dinâmica fica restrita ao status determinístico explícito após preflight/rechecagens existentes, não injetada em prompts neurais ou especialistas.

- `StartupValidation.awareness_state(epoch)` lê exclusivamente categorias internas fixas, configuração, identificação de release ausente na inicialização (sem divulgar SHA), shutdown, liveness quando pendente/em andamento, época e relógio monotônico. Lock em try-acquire, desconhecido se ocupado. Nenhuma leitura de row/report, histórico, checks, banco, workspace, identidade de arquivo, approval, service ou execução.
- Resultado concluído só ganha marca efêmera de epoch/frescor após a saída bem-sucedida da admissão existente; reset/revogação limpa marca, resultado vencido ou de outra época não é atual. Limite conservador: RECHECK_INTERVAL existente de 6h (inclusive); relógio regressivo invalida frescor. Estado running requer mesmo epoch; não comprova conclusão. Diagnóstico histórico permanece com schema original e `authorization_to_execute=False`; resultados recentes nunca comprovam disponibilidade atual, ações realizadas ou autorização de execução.
- Consulta explícita usa admissão auditada `guardian.read` e `developer.read` (interseção conservadora das leituras existentes), lease Guardian com ambas e `chat.generate`, rechecagem de interrupção e revogação antes de publicar. Modo privado não consulta. Política de `developer.execute` recebe apenas categoria allowlisted, não é consumida como aprovação nem usada para tentar execução. Em negação, indisponibilidade da auditoria ou estado não reconhecido, abster-se/retornar desconhecido.
- Nenhuma chamada a `managed_operation` pelo chat, nenhum novo probe, start, processo, banco de execução, coleta de histórico, acesso a HDs, ampliação de escopo ou alteração de Guardian/Local CI. O fluxo de startup existente continua passando pelo mesmo controlador. Não reportar status do executor, verificação de projeto, teste ou execução quando não observados.

### Validação e revisão

Ambiente Python 3.12.16; árvore parcial por blobs exatos verificados. Sem pytest instalado, sem acesso ao Launcher. Comandos executados, todos exit 0 na candidata:
- `PYTHONPATH=. python3 -B local_developer_fixture.py`: 10/10 PASS; arquivo real de testes unitários, classe StartupValidation e renderizadores reais, Thread/Event reais sem execução do loop e managed_operation/probe/persist/imports externos simulados. Abrange presença correta, categorias, fechamento, epoch (em andamento e concluído), frescor, invalidação na saída da admissão, contenda, estado malformado, privacidade e gramática.
- `PYTHONPATH=. python3 -B local_developer_route_fixture.py`: 11/11 PASS; router FastAPI real, estado e Guardian simulados, HTTP MockTransport/provedor alternativo simulado; baseline R3 exit 1 (10 casos falham, 11 asserções incluindo subtests; um caso de ausência no prompt já passava). Exercita status geral/dedicado, escopo de leitura, revogação/cancelamento, modo privado, falha de auditoria, categoria desconhecida, ausência de leitor, política de execução separada e ausência de consulta em FAQ comum/prompt neural. A fixture parcial não equivale a integração do Guardian ou execução nativa.
- Regressões R1 13/13, R2 renderizador 6/6 e rota 10/10, R2.1 quatro corpos reais de testes de sessão por AST/fixture parcial 4/4, R3 monitor 10/10 e rota 8/8. Total dirigido **72/72 PASS** (21 R4 + 51 anteriores), sem confundir subtest com teste da suíte integral; aviso de depreciação TestClient no ambiente auxiliar.
- AST dos arquivos Python PASS; revisão local de revogação, fluxo de publicação, lock ordering, orçamento de prompt (sem inserir relatório dinâmico) e não divulgação. Novo teste de epoch após stop/resume do Guardian independente em fixture gerenciada real e integração do chat com app real incluídos para a CI; não executados localmente. Sem benchmark Launcher, revisão independente, teste físico ou homologação.
- Blobs candidatos:
  - `apps/backend/nexus/developer_startup.py` — `7b89514007b5c032f920a9fe3cdcccfbf3096628`
  - `apps/backend/nexus/operational_capabilities.py` — `1700cd6f3dba00c5513b2eddb1798eef211dfdfc`
  - `apps/backend/nexus/intelligence.py` — `9642c33d55c1d0651ccfff976abdcd359136b705`
  - `apps/backend/tests/test_developer_awareness.py` — `6ed7627b1d36c130801e0347dc36e3e3b7aa01ae`
  - `apps/backend/tests/test_developer_startup.py` — `2a142bcf5f14724b842977ef0e2d5fe72fab31ef`
  - `apps/backend/tests/test_operational_capabilities.py` — `b2e4a5daba3be51c9db15c0be7185f6bccb966a7`.

### Continuidade

P01: R1/R2.1/R3 CI verde; R4 implementado e testes dirigidos PASS, CI R4 pendente. P01 ainda não homologado. P02–P08 como matriz anterior; estimativa histórica 64% não recalculada nem certificada.

Após CI R4 verde, próximo R5: auditar lacunas remanescentes do P01 (memória/aprendizado e evidência do uso real na sessão, sem ler dados privados ou acrescentar sondagens); verificar também se o contrato de autoconhecimento já contempla os subsistemas necessários. Não duplicar armazenamento/infraestrutura nem promover um componente apenas por existir. Em caso de falha da CI, corrigir e revalidar antes de avançar. Preservar PR draft, master, Guardian, instalação e HDs; não executar Local CI real, instalar, mesclar ou publicar release sem autorização específica. Rollback: não promover candidata.

---

## P01 R5 — evidência de memória e conhecimento na requisição (29/12/2026, BRT)

**R4 validada no CI do SHA exato** `f659bb9027adbd2aacee37c616d829bc7f18eca5`: Foundation (52445017140; backend e desktop SUCCESS), validation (52445017144; backend e frontend SUCCESS). A candidata R5 foi preparada e testada em área local separada enquanto a CI R4 concluía o build/smoke desktop; nenhum novo workflow foi iniciado nessa fase. Base master observada `f22ff27e81def5618ca5b9a7497e82228ead199c`. PR #157 continua draft, sem homologação física.

### Lacuna e critérios

A presença dos armazenamentos e o contexto geral não provam que a resposta recebeu trechos. O chat já possui consulta explícita à memória, recuperação lexical opcional de conhecimento aprovado e recuperação semântica opcional; não repetir esses fluxos. Um retorno vazio (inclusive query sem termos úteis) não comprova ausência de registros, e falha lexical não deve ser confundida com inexistência de evidência semântica. O diagnóstico determinístico de status/memória/aprendizado não consulta as bases: deve declarar isso.

### Implementação

- `request_reference_context()` renderiza somente categorias fixas da requisição após os fluxos existentes: memória explícita não solicitada, sem trechos ou com trechos fornecidos; conhecimento automático desativado em modo privado, não admitido, sem trechos, com trechos ou leitura lexical indisponível (mesmo com eventual recuperação semântica). Valores inconsistentes ou não reconhecidos ficam não confirmados; nenhum texto, ID, caminho, consulta ou dado de usuário é inserido nesse novo fato.
- A evidência entra nas instruções confiáveis **antes** do cálculo do orçamento de contexto; o envelope JSON de trechos, histórico, anexos e streaming existentes permanecem intactos. Não diz que o modelo utilizou os trechos, que houve busca abrangente, que a base está vazia ou que houve treinamento. Nota de falha opcional agora explicita que a falha é lexical; não contradiz eventuais referências fornecidas pela via semântica.
- Rechecagens de interrupção imediatamente antes/depois da busca explícita de memória evitam persistir no fluxo de preparação após revogação. Permissões/limites originais preservados; modo privado bloqueia recuperação automática, mas memória explicitamente pedida e autorizada continua com o comportamento existente. Status determinístico informa ausência de consulta/trechos sem sondar os armazenamentos. Nenhum acesso extra à memória, ao conhecimento, ao histórico, ao HD, ao provedor ou ao índice semântico; não alterar Guardian ou bases.

### Validação e revisão

Python 3.12.16, árvore parcial com blobs exatos, sem pytest instalado e sem Launcher. Comandos/ensaios efetivamente executados:
- `PYTHONPATH=. python3 -B -m unittest discover -s tests -p test_chat_reference_awareness.py`: 6/6 PASS exit 0 (renderizador puro, estados fixos e abstenção).
- `PYTHONPATH=. python3 -B local_reference_route_fixture.py`: 11/11 PASS exit 0 (router FastAPI, wrapper real de recuperação, review_hint real, Guardian/armazenamentos/provedores simulados, recuperação semântica simulada). Baseline R4 exit 1, 9/11 falham pela ausência do fato de referência e do diagnóstico; as 2 negativas de autorização/revogação já passavam. Confere contagem de consultas, memória vazia/com trechos, conhecimento fornecido, falha lexical, privado, negação, revogação, status sem consulta, eventual recuperação semântica e provedor alternativo.
- 72/72 regressões anteriores (R1 13, R2 6+10, R2.1 sessão 4 corpos reais por AST/fixture parcial, R3 10+8, R4 10+11) exit 0. Fixture de mensagem exata atualizada com frase literal independente do renderizador, preservando igualdade e ordenação.
- 9/9 cenários dos testes reais de `test_knowledge_chat_context.py` executados por AST sem pytest, incluindo cinco exceções, referências, negação e envelope; exit 0. Total dirigido 98/98 PASS; verificação adicional de orçamento economy com componentes inicializados simulados PASS: num_ctx 2048, num_predict 512, num_thread 2, 3430 caracteres de instruções do sistema; não equivale a benchmark/tokenizador real.
- AST dos Python alterados PASS; revisão local de estados, rechecagens, orçamento e não divulgação de detalhes. Testes de integração com app/Guardian e armazenamento descartável reais incluídos para CI, incluindo semântica mockada após falha lexical; não executados localmente. Aviso de depreciação TestClient do ambiente auxiliar, sem homologação física ou auditoria independente.
- Blobs candidatos:
  - `apps/backend/nexus/intelligence.py` — `f314d8fc59b53affd792deabb3cfe90cc3c14bf1`
  - `apps/backend/nexus/operational_capabilities.py` — `6e89b72e72436c82d20d8542337e8aa0056b9322`
  - `apps/backend/nexus/knowledge_chat_context.py` — `9f2fb6fac7fee0cab800b012c147f3a3cd307119`
  - `apps/backend/tests/test_chat_reference_awareness.py` — `76dddd9741391068c9b33f820123f72685b44590`
  - `apps/backend/tests/test_chat_session.py` — `94c13d045c404bae53ff377398c89884cf15e088`
  - `apps/backend/tests/test_approved_knowledge_chat.py` — `611101cef7738cbae7296945ad03d7ff264c242a`
  - `apps/backend/tests/test_knowledge_chat_context.py` — `b45924df3ad2cbc54626fe8e5f0555a99b214d31`.

### Continuidade

P01 R1/R2.1/R3/R4 CI verde; R5 implementada e teste parcial PASS, CI R5 pendente. P01 sem homologação integral. P02–P08 conforme matriz histórica; não recalcular a estimativa inicial de 64% sem critérios comprovados. Após CI R5 verde, realizar auditoria de encerramento técnico P01 (R6): confrontar requisitos de autoconhecimento com evidências reais e elaborar protocolo reproduzível de aceitação da candidata congelada, reaproveitando os mecanismos de homologação existentes. Corrigir lacuna comprovada se houver; evitar prolongar P01 por refinamentos não essenciais. Se a homologação no Launcher exigir presença, preservar o bloqueio e seguir com trabalho seguro de P02 Developer/Local CI em candidata isolada, sem alegar P01 homologado. Se CI falhar, corrigir e revalidar antes de promoção. Preserve master, instalação ativa, HDs e Guardian; não fazer merge, deploy, execução nativa ou instalação sem autorização específica.

---

## P01 R6 — matriz de encerramento e protocolo de aceite (29/12/2026 BRT)

Candidato de runtime congelado: `65e90722d236be95b576dda6d3c36708805f3b8e`; base `f22ff27e81def5618ca5b9a7497e82228ead199c`. PR #157 aberta, draft, sem comentários na consulta. Foundation 52446486067 e validation 52446486062: completed/success no SHA exato. Revisão documental do AGENTS, handoff, Constituição, PQD-001, Mission, registro de capacidades, script validate-foundation.sh, inventário dos 17 arquivos da PR e nomes dos testes de capacidades/monitor/Developer. Não constitui revisão independente integral do diff.

| Requisito P01 | Evidência candidata | Gate restante |
|---|---|---|
| Identidade da aplicação distinta do modelo, limites e modo | operational_capabilities.py; test_operational_capabilities.py | Conferência independente e interface real |
| Presença distinta de execução, revisão periódica | R1; test_operational_runtime_observation.py | Estado real do worker |
| Provedor observado sem alegar inferência | R2/R2.1; test_chat_provider_awareness.py, test_chat_session.py | Provedor local real |
| Monitor: frescor, revogação, privacidade | R3; test_monitor_awareness.py e integração de status | Observação real no alvo |
| Developer: diagnóstico distinto de prontidão e autorização | R4; test_developer_awareness.py, test_developer_startup.py | Diagnóstico gerenciado real; execução pertence ao P02 |
| Memória e aprendizado: evidência por requisição, sem alegar treino | R5; test_chat_reference_awareness.py, test_approved_knowledge_chat.py, test_knowledge_chat_context.py | Sessão real com dados sintéticos |
| Não ampliar autoridade ou divulgar dados | testes negativos dos incrementos, CI verde | Revisão independente de diff e isolamento |

### Protocolo reproduzível (não executado nesta rodada)

1. Revisor distinto do autor confirma SHA/base, diff completo, testes negativos, ordem de admissão/revogação, minimização de dados e ausência de regressões conforme PQD Q01–Q10. Se houver achado, corrigir e recongelar; não autoaprovar.
2. Operador autorizado prepara checkout descartável do SHA acima em sandbox real, sem montagem da instalação ativa, Vault pessoal, HDs ou credenciais; rede bloqueada, dependências previamente disponíveis e verificadas, perfil e bancos sintéticos. Não iniciar caso isolamento ou dependências não estejam disponíveis. Confirmar `git rev-parse HEAD` e `git status --porcelain` (limpo).
3. Com ambiente de testes já provisionado no checkout isolado, executar a suíte existente:
   ```sh
   cd apps/backend
   .venv/bin/python -m pytest -q tests/test_operational_capabilities.py tests/test_operational_runtime_observation.py tests/test_chat_provider_awareness.py tests/test_chat_session.py tests/test_monitor_awareness.py tests/test_developer_awareness.py tests/test_developer_startup.py tests/test_chat_reference_awareness.py tests/test_approved_knowledge_chat.py tests/test_knowledge_chat_context.py tests/test_intelligence.py
   .venv/bin/python -m pytest -q
   ```
   Registrar exit codes e contagens. O script existente scripts/validate-foundation.sh inclui uv sync/npm ci e, com --native, instalação de dependência e build/smoke; não executá-lo indiscriminadamente offline ou no sistema ativo. Reutilizá-lo apenas em sandbox autorizado com dependências e caches preparados e egress bloqueado; falha de dependência é bloqueio, não PASS.
4. Em instância descartável autorizada no Launcher, usando a interface existente, perguntar “Quais são suas capacidades?”, “Qual é o status do Local CI?”, “Você tem memória local?”, “Como funciona sua revisão de conhecimento?” e “Qual é a data de corte do seu treinamento?”. Comparar com estado observado independentemente. Repetir nos modos offline e privado; testar provedor indisponível, revisão inativa, monitor sem amostra recente e diagnóstico Developer não confirmado quando esses estados puderem ser produzidos pelos controles existentes sem tocar produção. Nenhuma alegação positiva sem evidência; ausência de estado reproduzível fica não testada.
5. Usar somente registros sintéticos autorizados para distinguir memória não solicitada, vazia e com trechos; conhecimento automático privado/não admitido/vazio/com referências. Confirmar por testes instrumentados existentes que não há consultas extras. Verificar revogação e negação por controles Guardian da instância descartável, nunca enfraquecer política. Status determinístico não é prova de inferência, saúde ou autorização.
6. Registrar ambiente, SHA, resultados por caso, falhas, tempos observados, limitações e evidência sanitizada; revisão independente e aceite humano obrigatórios. Comparação de desempenho/isolamento real permanece pendente quando não medida. Rollback: descartar somente sandbox autorizado; não promover, instalar, mesclar ou alterar produção. Se base/runtime mudar, revalidar evidências afetadas.

### Estado e continuidade

Nesta rodada: consultas GitHub e auditoria documental; zero testes locais novos, nenhuma execução Launcher, nenhum código de runtime alterado. CI R5 confirmada, protocolo preparado, P01 aguardando revisão independente e homologação física; não declarado concluído. O commit documental posterior não substitui o SHA de runtime congelado nem herda automaticamente checks próprios. P02 pode avançar em candidata isolada após conferir sobreposições, sem promover P01. P03 aprendizado, P04 recuperação, P05 eficiência, P06 integração, P07 independência tecnológica, P08 resistência: pendentes de comprovação integral, conforme matriz anterior. Estimativa histórica 64% mantida. Próximo: inventariar Developer/Local CI e evidências existentes, selecionar lacuna concreta P02 sem duplicação. Nenhum merge/deploy.
