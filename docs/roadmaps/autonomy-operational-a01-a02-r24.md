# R24 — auditorias simultâneas e parada do Guardian sob carga

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master (f22ff27e81def5618ca5b9a7497e82228ead199c). Último checkpoint R23 em e9ddb8c57bd860e69ebc3f97dafcb334cca12ff3. SHA candidato e CI registrados na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Resultado

Nos 18 cenários de dez segundos, as 10.206 consultas medidas devolveram os relatórios esperados. Com dois leitores no mesmo backend, a mediana do tempo de consulta subiu de 18,17 ms para 436,90 ms com 100 mil linhas pré-carregadas. O aumento do histórico afetou a consulta nos três modos. A duração da parada variou entre séries e não acompanhou esse aumento de forma consistente.

| Leitores | Linhas iniciais | Consultas/s | Mediana (ms) | p95 (ms) | Parada (ms) | Recusa de todos (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Um | 0 | 105,9 | 8,31 | 19,15 | 3,23 | 9,71 |
| Dois no mesmo backend | 0 | 89,3 | 18,17 | 51,64 | 8,43 | 24,68 |
| Dois em processos separados | 0 | 133,7 | 12,54 | 30,24 | 13,16 | 20,40 |
| Um | 100.000 | 5,5 | 172,60 | 240,48 | 10,68 | 12,00 |
| Dois no mesmo backend | 100.000 | 4,2 | 436,90 | 773,08 | 4,79 | 17,74 |
| Dois em processos separados | 100.000 | 5,0 | 386,20 | 584,31 | 11,06 | 16,67 |

A maior duração observada para confirmar a parada foi 43,02 ms. O maior intervalo do pedido até a última recusa verificada foi 149,00 ms. Ambos ocorreram com processos separados, sem pré-carga. Três consultas retornaram com sucesso no intervalo entre pedido e confirmação. Nenhum sucesso foi observado após a confirmação durante a parada. A hora de retorno por si só não determina quando o Guardian autorizou a publicação.

- 30 de 30 consultas iniciadas explicitamente após a confirmação foram recusadas.
- 18 de 18 relatórios preparados antes da parada foram rejeitados na tentativa de publicação após a retomada.
- 48 de 48 novas leituras após a retomada recuperaram os relatórios originais.

## Como o ensaio separa os eventos

O arquivo apps/backend/tests/test_delegation_contention.py usa dois projetos sintéticos do ensaio nativo de delegações. Cada um tem dois recibos formais e um consultivo. Os seis identificadores precisam ser distintos. Cada consulta bem-sucedida é comparada com o relatório completo do respectivo projeto. O acesso passa pelo método ProjectStore.delegation_evidence e pelo armazenamento canônico do Guardian. Somente o processo controlador pode parar e retomar o serviço.

1. Um processo de teste suspende um relatório depois da montagem e antes da autorização final de publicação. A suspensão é controlada pelo ensaio e preserva a verificação real do Guardian.
2. Os demais leitores consultam continuamente, sem intervalo programado. Há uma referência de um leitor, dois leitores em threads no mesmo backend e dois leitores em processos separados. Nos dois últimos casos, cada leitor acompanha um projeto distinto.
3. O controlador solicita a parada. A coluna de parada mede a duração de set_stopped(True). Depois do retorno, cada leitor faz outra consulta, que precisa falhar por falta de autorização para projects.read. A coluna de recusa mede desde o pedido de parada até o fim da última dessas consultas, incluindo sinalização, espera e execução. O ensaio confere a geração, o evento de parada permitido, as negativas e o estado parado.
4. Após a retomada, o ensaio libera o relatório suspenso. A publicação precisa falhar por mudança da autorização, mesmo com o serviço novamente disponível. Cada leitor, inclusive o que aguardou a retomada, deve recuperar o relatório original em nova consulta. O cenário termina com conferência do esquema e da integridade dos dois bancos.

Somente consultas iniciadas e concluídas dentro da janela de carga entram na vazão e nos tempos. Os valores da tabela são medianas de três séries por cenário. Cada p95 foi calculado pela posição de ordem superior de 95% dentro da respectiva série. O histórico inicial indica linhas de acesso pré-carregadas depois da retomada. A preparação e as consultas normais continuam acrescentando eventos. O tempo do relatório inclui fila, autorizações e leitura dos recibos. Não mede transporte HTTP, renderização, inferência ou tempo de reação humana.

## Reprodução

Linux, Python 3.12.16 e SQLite 3.55.0, em apps/backend. O ensaio usou uma cópia parcial com conferência dos módulos principais contra a R23. O pytest 9.2.0 estava em /tmp/r23pytest. Na preparação dos projetos, a amostra de RAM efetiva é sintética, de 4 GiB, pois o ambiente local não expõe essa medida. Não há alteração da telemetria durante as consultas. Com as dependências de desenvolvimento do repositório, basta usar PYTHONPATH=. para o ensaio.

```bash
python -m compileall -q nexus tests
PYTHONPATH=/tmp/r23pytest python -m pytest -q tests/test_{agent_basic_admission,agents_persistence,agent_ownership,agent_planning,dot_dispatch,project_dot,project_coordination,projects,project_persistence_readiness,inference_admission,specialist_benchmark,dot_preflight,model_router_execution,agent_budget,model_router,schema,agent_usage,dot_persistent_permissions,knowledge_chunk_migration,project_audit_resilience,guardian_read_cost,delegation_contention}.py --tb=short
PYTHONPATH=.:/tmp/r23pytest python tests/test_delegation_contention.py
```

Compilação e regressão local com saída 0, 329 testes aprovados e dois avisos de depreciação de dependências. Os dois testes novos usam 7.204 entradas prévias e uma janela de 100 ms, sem limiar de desempenho. A execução direta do arquivo foi repetida três vezes com saída 0 em ordem fixa, totalizando 180 segundos de carga. O ensaio exploratório anterior foi excluído por ainda não distinguir retornos após a confirmação.

## Limites e continuidade

O primeiro protótipo suspendeu uma transação de leitura antes de inicializar o outro serviço. A escrita de recuperação de ProjectStore encontrou o banco de projetos bloqueado. O ensaio agora termina a inicialização de cada serviço antes de suspender o relatório. Em uma verificação complementar local em diretórios descartáveis (`PYTHONPATH=.:tests:/tmp/r23pytest python /tmp/r24-startup.py`, saída 0), uma leitura suspensa antes da publicação coincidiu com a abertura de um segundo ProjectStore. No banco de projetos em modo DELETE, a abertura retornou SQLITE_BUSY após cerca de 0,5 s nas duas tentativas. Em WAL, as duas aberturas ocorreram com a leitura suspensa. Liberada a leitura, a reabertura, os recibos e a integridade foram confirmados nos dois modos. O roteiro temporário não integra a suíte. O diagnóstico não autoriza mudança de modo no produto. Nenhum limite de espera, permissão ou bloqueio do produto foi alterado.

O ensaio usa perfis descartáveis, sem índice experimental, com o esquema protegido original. São janelas curtas em um ambiente compartilhado. Não há garantia de latência máxima, medição de resistência de longa duração ou homologação física. Escopo restrito aos testes e a este registro, sem alteração do Guardian, PQD-001, Launcher, instalação ativa ou ensaios externos. Sem merge ou deploy. Para reverter, retirar o commit R24 da candidata. Próximo passo sugerido para um perfil descartável é testar a inicialização concorrente com uma auditoria em curso e verificar recuperação, preservação dos recibos e ausência de execução duplicada.
