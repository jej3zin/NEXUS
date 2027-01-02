# R11 — orçamento compartilhado da inferência de especialistas

31/12/2026, horário de Brasília. NEXUS A01/A02, PR #167, branch feature/operational-autonomy-a01-a02-r1, base R10 8a96217df2d172ebe69c3a26c79e93591d7a751f. PR #166 preservada em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0. SHA final e resultados do CI na PR.

## Decisão

O semáforo de geração da R10 era local ao processo. A trava por tarefa da R10 permitia executar tarefas diferentes em processos diferentes. A R11 estende o limite de uma inferência de especialista por vez aos processos cooperantes que usam o mesmo banco local. Isso limita a demanda simultânea sem definir cotas novas por projeto. A admissão continua dependente do Guardian, da identidade do modelo, das permissões e da reserva G6 aplicável.

- agent_budget e project_activity compartilham uma trava de sistema estável, privada, identificada pelo caminho canônico do banco. agent_planning, agents_api e specialist_benchmark usam reserva exclusiva. O prazo monotônico do perfil abrange a prévia de despacho do Dot, as rodadas, as ferramentas e a verificação antes de publicar. O encerramento pode levar mais tempo para concluir a limpeza.
- inference_admission protege a preparação e a transmissão HTTP do chat com uma trava de leitura. Um chat admitido impede outro processo de começar uma delegação. A reserva ocupada devolve 409 ao especialista antes de consumir a revisão, conceder permissão ou enfileirar o Dot. Uma tarefa normal fica em fila. Se o especialista já começou, o chat recebe 429 e pode ser solicitado novamente. Não há preempção, repetição automática ou fila por prioridade. Parada, cancelamento e revogação ficam fora dessa trava.
- A quantidade de threads solicitada ao Ollama respeita o menor valor entre perfil e capacidade efetiva inteira. CPU explicitamente desconhecida ou inferior a um núcleo impede admissão. Amostras antigas sem campo de CPU usam um trabalhador. A reserva de RAM do roteador é o maior valor entre 512 MiB e o mínimo de RAM disponível do perfil. A estimativa do modelo precisa caber além dessa margem. O roteador mantém a margem existente de 256 MiB na VRAM de uma única GPU. dot_preflight e model_router_execution aplicam o mesmo critério do model_router.
- agents e projects usam RAM efetiva, incluindo limites de cgroup, também na execução determinística. Falta de memória antes da admissão preserva a tentativa formal. Os recibos e a validação do projeto continuam separados da consulta do Dot.

## Evidências locais

Linux, Python 3.12, cópia parcial isolada. Em apps/backend com as dependências de teste disponíveis, ambos os comandos terminaram com código 0.

```bash
python -m compileall -q nexus tests
python -m pytest -q tests/test_{agents_persistence,agent_ownership,agent_planning,dot_dispatch,project_dot,project_coordination,projects,project_persistence_readiness,inference_admission,specialist_benchmark,dot_preflight,model_router_execution,agent_budget,model_router}.py --tb=short
```

223 aprovações, dois avisos de compatibilidade envolvendo AnyIO/pytest e Starlette/httpx. Na primeira rodada, três casos de test_projects dependiam da RAM do host. O ambiente local não expõe o limite efetivo. Os testes de sucesso agora fornecem uma amostra suficiente e casos específicos verificam recusa com RAM efetiva baixa ou desconhecida.

test_agent_budget cobre dois processos com SQLite e travas reais, morte do filho descartável, concorrência com avaliação, perda de memória, prazo, cancelamento e substituição de trava. test_dot_dispatch e test_inference_admission verificam admissão antes da criação de permissão e o fluxo HTTP do chat. Inferência, relógio avançado e amostras de hardware simulados nos cenários correspondentes. Sem teste físico com Ollama ou GPU.

## Limites e continuidade

Trata-se de admissão cooperativa. Não há medição de consumo acumulado por missão, imposição de quotas pelo kernel ou garantia sobre uso real do provedor. Modelos explícitos sem catálogo não possuem estimativa revisada de VRAM. Provedores alternativos administram seus próprios trabalhadores. Outros clientes, rotas de inferência fora deste escopo, bancos distintos e executores antigos podem competir pelo hardware. Não remover o arquivo .specialist-inference durante o uso. O arquivo vazio pode permanecer após o encerramento. No Windows os leitores são serializados, sem homologação.

Sem migração, alteração de Guardian, PQD-001, Launcher ou instalação ativa. Sem ativação de Mission, merge ou deploy. Para reverter, encerrar todos os executores da candidata e retirar a R11 em conjunto. A R10 perde a exclusão entre inferências de tarefas distintas. Próximo passo recomendado é medir a disputa entre chat e especialistas com modelo local no EndeavourOS, em ambiente autorizado separado do ensaio de resistência, e revisar evidências de recusa sem conteúdo privado.
