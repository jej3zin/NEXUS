# R29 — validação dos recibos após a leitura SQLite

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master f22ff27e81def5618ca5b9a7497e82228ead199c. Última revisão confirmada R28 em 59d3d9162bcd8f5fdf8fc18b3bcb482d5704e2aa. Cópia parcial isolada, sem checkout Git. Fontes editadas conferidas contra o SHA base. A PR registra o SHA candidato e as evidências do CI.

## O que mudou

- Em apps/backend/nexus/projects.py e nexus/project_evidence.py, a leitura reúne o estado do projeto, eventos, execuções candidatas, medições, saldos e perfis na mesma transação. Todos os cursores são consumidos antes do fechamento da conexão. O cálculo do checkpoint, a validação das transferências formais e dos vínculos dos Dots, os recibos SHA-256 e a consolidação por especialista ocorrem depois. A conferência das reservas pelo cálculo de saldos continua dentro da transação, inclusive a verificação das liberações.
- A captura é interna a uma única consulta. Pode conter resultados privados e vínculos ainda sem validação. Não é armazenada em cache, registrada nem publicada. Em nexus/agent_usage.py foi atualizado o comentário sobre o momento de coleta. Somente uma execução validada pode receber os campos permitidos de uso e reserva no relatório. A consolidação continua cobrindo até 60 admissões válidas, incluindo as que saíram da janela de 50 detalhes. O caminho de diagnóstico para propriedade ambígua continua limitado.
- A leitura exige projects.read e agents.read, mantém o bloqueio do Guardian e a época inicial até a autorização final. Uma escrita posterior à captura é observada na próxima consulta. Uma parada seguida de retomada impede que a consulta anterior publique o relatório.

## Cobertura

Em apps/backend/tests, test_project_coordination.py e test_project_dot.py usam um escritor SQLite com timeout zero durante a validação. O primeiro altera a fonte formal. O segundo remove o primeiro evento e a medição e muda o perfil durante a validação de um Dot. Ambos exigem o relatório anterior completo e os efeitos da alteração na leitura seguinte. Outro caso verifica que um vínculo inconsistente não publica identificador nem medição. O teste de leitura sem gravações passou a chamar a captura explicitamente.

Em test_delegation_contention.py, a pausa dentro do SQLite continua exercitando uma transação de leitura aberta. Uma nova variante suspende dois processos durante a validação fora da transação. Ela verifica acesso exclusivo imediato, autorização e auditoria de acesso da API local, revogação externa e recuperação. Em test_project_audit_resilience.py a prova de revogação após a montagem usa a nova assinatura da função interna.

## Medições comparativas

Linux, Python 3.12.16. Ensaio temporário pareado com o mesmo banco para as duas revisões em cada série. Três séries por modo, alternando a ordem R28/R29 a cada par. Cada revisão teve dois aquecimentos e 20 leituras medidas por série. Medianas das três séries em milissegundos. O p95 de cada série é a 19ª amostra em ordem crescente. O intervalo BEGIN até o retorno de close é um limite superior para a duração da trava de leitura. A chamada inclui o Guardian local e exclui HTTP e interface.

| Diário | Revisão | Transação mediana | Transação p95 | Chamada mediana | Chamada p95 |
|---|---|---:|---:|---:|---:|
| DELETE | R28 | 3,694 | 4,100 | 4,374 | 4,761 |
| DELETE | R29 | 1,517 | 1,731 | 4,392 | 5,011 |
| WAL | R28 | 3,844 | 4,235 | 4,627 | 5,130 |
| WAL | R29 | 1,596 | 1,973 | 4,549 | 5,632 |

Cada série usa ProjectDotTests com 60 Dots concluídos, resultado sintético de 4.000 caracteres por execução, medições de 20 e 2 tokens e 2.000 eventos de projeto. Os relatórios completos foram iguais à referência R28, inclusive após quatro mudanças cumulativas de teste. Foram removidos os eventos de fila e as medições, depois alterados os objetivos e invalidados os vínculos. Verificações de integridade e chaves estrangeiras passaram nos seis bancos. A mediana da transação caiu cerca de 59% em DELETE e 58% em WAL. A duração total variou pouco e seu p95 aumentou em ambas as amostras. Os números desta execução não são comparáveis diretamente com os da sessão anterior.

## Execução local e limites

Comandos em apps/backend, com saída 0 nas execuções finais.

```bash
python -m compileall -q nexus tests
PYTHONPATH=.:tests python -m unittest test_project_dot test_project_coordination
PYTHONPATH=.:tests python -m unittest test_project_dot test_project_coordination test_dot_dispatch test_dot_persistent_permissions test_dot_preflight test_projects_api
PYTHONPATH=.:tests python /tmp/r29bench.py
PYTHONPATH=. python /tmp/r29http.py
```

A base passou nos 58 casos iniciais. Com os três testes novos, a R28 retornou 1 com dois erros de banco ocupado. Na R29 os 61 casos passaram e a seleção ampliada passou em 84 casos descobertos pelo unittest. Um aviso de descontinuação do TestClient foi observado. O pytest estava ausente e a instalação temporária externa foi recusada pela revisão automática. A suíte pytest completa depende do CI. Os dois roteiros em /tmp são auxiliares locais descartáveis. Para repetir as verificações no ambiente do repositório com as dependências de teste, executar a suíte do backend e o ensaio existente tests/benchmark_delegation_lock.py para o perfil DELETE.

O primeiro ensaio HTTP retornou 1 porque o diretório de segurança estava dentro da árvore da origem de recuperação. O ensaio corrigido separou as duas árvores no perfil descartável. Uvicorn em loopback com porta efêmera, dois processos com controle independente e API local, em DELETE e WAL. Com a validação suspensa, uma conexão obteve acesso exclusivo imediato. A consulta sem credencial recebeu 401 e as consultas autenticadas de saúde e dos dois projetos receberam 200 com os relatórios esperados. O Guardian revogou as duas publicações em cada modo e as consultas posteriores reproduziram os recibos. A preparação dos projetos usou RAM sintética de 4 GiB e nenhuma inferência.

A captura SQL prolongada ainda pode bloquear a escrita em DELETE. O bloqueio do Guardian permanece compartilhado dentro do serviço. Sem mudança de esquema, permissões, Guardian, PQD-001, Launcher, instalação ativa ou PRs #166 e #168. Sem merge ou deploy. Homologação física pendente. Próximo passo sugerido após CI e revisão independente é medir o custo e a memória da captura com reservas liberadas e históricos incompletos. Para desfazer a etapa, reverter somente o commit R29 na branch de trabalho e reexecutar a suíte. Não há migração de dados.
