# R31 — conferência das reservas liberadas na auditoria de delegações

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master f22ff27e81def5618ca5b9a7497e82228ead199c. Último checkpoint R30 em 9bded2d5f56036aa7142c34ed9663b9b8d62f058. Cópia parcial isolada, sem checkout Git. Módulos e testes editados conferidos contra a base. SHA candidato e CI na PR.

## Decisão

Com 60 liberações, a mediana do cálculo de saldo na R30 foi de 0,724 ms em 1,482 ms de captura no modo DELETE e 0,731 ms em 1,495 ms no WAL. A consulta relia vínculos, tarefas, liberações e presença de medições que a auditoria já havia capturado. O ensaio de perfil usou 30 leituras após dois aquecimentos por modo.

- Em apps/backend/nexus/project_dot_budget.py, a soma bruta e a conferência de propriedade das reservas continuam no SQLite. O cálculo final desconta apenas liberações comprovadas. O mesmo código valida os valores, o estado, a ausência de resultado e de medição, a identidade da revisão e os resumos do vínculo e do objetivo. Nenhum detalhe de liberação é publicado se uma das verificações falhar.
- Em nexus/project_evidence.py, a auditoria usa todas as execuções capturadas até o limite de admissão, mesmo fora dos 50 detalhes visíveis. Confere a contagem e o projeto de cada reserva. Somente as fases de liberação trazem o horário adicional. A validação das liberações ocorre após o fechamento da leitura. Se o histórico já exceder o limite do plano, a janela de diagnóstico pode ser incompleta e a consulta integral original continua em uso.
- Em nexus/projects.py, os perfis são lidos na mesma revisão dos saldos. Os requisitos de tokens só entram na resposta quando o saldo final é válido. O Guardian conserva as verificações de acesso e a autorização final. A admissão continua consultando e validando o registro atual dentro da própria transação de escrita. O relatório não concede crédito nem autorização de execução.

## Medições

Linux, Python 3.12.16, SQLite 3.55.0. Mesmo roteiro da R30, bancos descartáveis independentes, sem inferência. Três séries por revisão, modo e cenário. Cada série inclui duas leituras de preparação, 20 leituras cronometradas, cinco medições de memória Python separadas e 20 escritas com sobreposição forçada. A tabela mostra a mediana das medianas, em milissegundos. O intervalo de BEGIN até close limita superiormente a duração da trava de leitura. A chamada inclui o Guardian local e exclui a interface e HTTP.

| Modo e cenário | Transação R30 | Transação R31 | Chamada R30 | Chamada R31 |
|---|---:|---:|---:|---:|
| DELETE completo | 1,758 | 1,754 | 5,325 | 5,398 |
| DELETE incompleto | 1,550 | 1,617 | 3,756 | 3,857 |
| DELETE 60 liberações | 1,848 | 1,207 | 3,801 | 3,705 |
| WAL completo | 1,918 | 1,821 | 5,641 | 5,520 |
| WAL incompleto | 1,688 | 1,564 | 4,053 | 3,841 |
| WAL 60 liberações | 1,928 | 1,278 | 3,916 | 3,774 |

Com 60 liberações, a transação ficou 34,7% mais curta em DELETE e 33,7% em WAL. A confirmação concorrente em DELETE caiu de 3,246 para 2,804 ms na mediana. Na R31, as 180 primeiras tentativas com sobreposição forçada em DELETE retornaram SQLITE_BUSY e concluíram na segunda tentativa do ensaio. Em WAL, as 180 concluíram na primeira. A R30 teve as mesmas contagens. O bloqueio de uma leitura prolongada em DELETE continua possível.

Houve variação nos demais cenários. No histórico completo em DELETE, a mediana dos p95 de confirmação passou de 3,584 para 8,344 ms. Em mais oito séries alternadas por revisão, com 20 confirmações cada, foi de 3,396 para 3,567 ms. O pico inicial não se repetiu. O ensaio local não comprova ganho geral de latência. O pico de alocações Python com 60 liberações subiu de 274,4 para 275,6 KiB. A memória viva antes da autorização caiu de 143,0 para 142,5 KiB. No cenário completo, limitar a captura do horário às liberações reduziu o pico do protótipo de 584,7 para 580,6 KiB, ante 581,6 KiB na R30.

## Verificações e reprodução

Em apps/backend, comandos finais com saída 0.

```bash
python -m compileall -q nexus tests
PYTHONPATH=.:tests python -m unittest test_project_dot test_project_coordination test_dot_dispatch test_dot_persistent_permissions test_dot_preflight test_projects_api
PYTHONPATH=. python tests/benchmark_delegation_memory.py
```

Em tests/test_project_dot.py, cinco regressões cobrem uma escrita no momento da verificação de uma liberação, uma medição parcial fora da janela, reservas trocadas entre projetos com contagens iguais, exclusão de outro escritor durante a admissão e histórico acima do limite. Com os três primeiros casos na base, saída 1 por banco ocupado durante a validação. A primeira versão do caso acima do limite esperava recusa por capacidade usando uma referência vencida e terminou com saída 1. O caso corrigido verifica primeiro a recusa pelo checkpoint e depois a recusa por capacidade com a nova referência. A seleção final passou em 91 testes locais do unittest. O CI da PR cobre a suíte completa.

Auxiliares temporários executados com PYTHONPATH=.:tests python, saída 0.

- /tmp/r31profile.py mediu a captura. /tmp/r31stats.py e /tmp/r31finalstats.py resumiram as séries. /tmp/r31tail.py repetiu a verificação de latência em DELETE. A base foi carregada a partir de /tmp/r31base, com a origem dos módulos conferida.
- /tmp/r31compare.py comparou 222 pares de relatórios sobre os mesmos bancos em DELETE e WAL. Incluiu conclusões, históricos incompletos, liberações e misturas de reservas mantidas e liberadas. As alterações de teste em limites, medições, vínculos, identidade, resultados, fases e reservas usaram restauração por backup SQLite antes de cada caso. Todos os pares coincidiram. Integridade e chaves estrangeiras passaram.
- /tmp/r31revocation.py confirmou a disponibilidade de uma escrita exclusiva durante a validação de liberações e acionou parada e retomada externas nesse intervalo. Nos dois modos, a autorização final rejeitou a publicação antiga. Uma leitura nova reproduziu o relatório de referência.

Sem mudanças de esquema, diário, espera, permissões ou política do Guardian. PQD-001, Launcher, instalação ativa e PRs #166 e #168 preservados. Sem merge ou deploy. Homologação física pendente. Reverter apenas o commit R31 na branch de trabalho e repetir os testes para desfazer a etapa. Próximo passo sugerido após revisão independente é medir a contenção sob carga mista de leituras e admissões sem impor sobreposição, preservando a serialização das escritas.
