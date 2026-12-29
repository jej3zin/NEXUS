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
