# R12 — recusas de recursos, prioridades e limite de consultas

31/12/2026, horário de Brasília. NEXUS A01/A02, PR #167, feature/operational-autonomy-a01-a02-r1, base R11 1bfe9c0a2618757ff11f95a42e7cd39fd9fa8311. PR #166 preservada em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0. SHA final e CI registrados na PR.

## Operação

A R11 coordenava inferências simultâneas, mas uma sequência de novos consentimentos podia repetir consultas indefinidamente. O plano já possui um limite aprovado de tentativas. A R12 usa o mesmo valor numérico como teto separado de consultas de Dots daquele projeto. A decisão é conservadora e requer revisão antes da integração. Por exemplo, um plano com limite 2 admite até duas consultas e mantém suas duas tentativas formais. Nenhuma das contagens concede autoridade.

- project_dot, agents e agents_api conferem a capacidade antes da prévia, na confirmação e dentro da transação SQLite que insere o vínculo. Cada admissão confirmada na fila conta uma vez, inclusive se depois houver falha, cancelamento ou interrupção. Prévia, recusa anterior à inserção e transação revertida não gastam o saldo. A última consulta admitida continua válida para as verificações normais de execução e publicação. Pausar, retomar ou reiniciar não recompõe o saldo. Os vínculos anteriores à R12 também contam.
- project_evidence e a auditoria de delegações do desktop apresentam o uso e o saldo do projeto na última consulta autorizada. O cálculo usa os vínculos persistidos, independentemente da janela de 50 itens e dos 2.000 eventos ou vínculos recentes. A interface valida os números e aceita relatórios anteriores sem esse campo. A leitura continua exigindo projects.read e agents.read.
- projects e ProjectsPanel dão preferência no lote sugerido aos marcos pendentes e suas cadeias de pré-requisitos. Critérios de desempate incluem quantidade de dependentes diretos que ficariam prontos após aceite, menor número de tentativas e chave estável. O limite do lote e a seleção explícita do proprietário prevalecem. A validação inicial verifica a maior exigência de RAM entre especialistas do lote sequencial. Cada execução volta a verificar recursos antes de registrar a tentativa.
- agent_budget, agent_planning, dot_preflight, model_router_execution, specialist_benchmark e as rotas de especialistas distinguem pressão de memória, CPU, disputa, expiração e limites de execução. A auditoria existente do Guardian recebe decision=deny e ações no formato agents.budget.OPERAÇÃO.MOTIVO. Exemplos úteis para consulta são agents.budget.plan.vram, agents.budget.dot.busy, agents.budget.preview.advisory e agents.budget.batch.ram. A verificação inicial genérica usa resources. Uma rejeição de política mantém seu próprio evento. A R12 não copia metas, modelos, caminhos, mensagens de exceção, credenciais ou identificadores de tarefas. Falha de gravação mantém o bloqueio e gera aviso sanitizado, sem prometer um recibo durável se o banco estiver indisponível.

## Verificação isolada

Em apps/backend na cópia parcial Linux com Python 3.12 e pytest temporário, comandos com saída 0.

```bash
python -m compileall -q nexus tests
python -m pytest -q tests/test_{agents_persistence,agent_ownership,agent_planning,dot_dispatch,project_dot,project_coordination,projects,project_persistence_readiness,inference_admission,specialist_benchmark,dot_preflight,model_router_execution,agent_budget,model_router}.py --tb=short
```

234 aprovações e dois avisos de compatibilidade AnyIO/pytest e Starlette/httpx. Na cópia temporária dos módulos de interface e testes associados, node_modules/.bin/tsc --noEmit e npm test com saída 0 e 23 aprovações. SQLite e Guardian reais em bases descartáveis. Hardware e inferência simulados.

- Duas conexões independentes disputaram o último saldo. Uma inserção venceu. Fechamento dos responsáveis e descarte do histórico de eventos não restituíram o saldo.
- Uma consulta continuou contabilizada depois de 2.000 vínculos alheios. Retomada após falha manteve o bloqueio da prévia sem nova chamada ao provedor e permitiu a execução formal autorizada separadamente.
- Testes de RAM insuficiente para o segundo especialista, prioridade por dependência e escolha explícita. Testes de auditoria separada, falha de gravação, recusa de política, CPU, RAM, VRAM, concorrência e diferença entre prazo interno e timeout do provedor.

## Limites e continuidade

O acumulado mede entradas de Dots por projeto. Não soma segundos, tokens reais ou energia, nem cria uma missão persistente. A prioridade ordena sugestões, sem preempção nem ativação de agendamento. O cálculo depende do histórico íntegro de vínculos e do JSON do SQLite, com custo linear. Um registro ilegível ou de titularidade indeterminada pode bloquear novas consultas em todos os projetos até revisão. O relatório formal continua acessível. Não apagar vínculos para liberar saldo. O controle é cooperativo entre versões compatíveis.

Sem migração ou modificação de Guardian, PQD-001, Launcher, instalação ativa ou ensaio independente. Sem merge ou deploy. Para reverter, parar os executores da candidata e retirar a R12 em conjunto. A R11 conserva os vínculos, mas perde os limites e a auditoria novos. Próxima validação física, quando autorizada, deve conferir uma recusa controlada e a recuperação do chat com modelo local em ambiente isolado no EndeavourOS.

## Revalidação da recusa

O CI de 91c84a1c83deedea22529996348d1b9faad5fb79 encontrou uma falha em test_agent_basic_admission.py. A tentativa de auditar uma recusa por RAM com um controlador mínimo, sem atributos de persistência, substituía a exceção original por AttributeError. Falha reproduzida com o teste original. A correção trata a indisponibilidade do registro dentro do trecho de auditoria e preserva a recusa e a fila. Repetição da suíte acima com tests/test_agent_basic_admission.py incluído e sem alterar o teste, 236 aprovações, dois avisos e saída 0.

Ensaio adicional com oito processos, SQLite descartável e sincronização por barreira em memória. Em cada uma das 25 rodadas, uma admissão para o último saldo e sete recusas, sem consumir tentativa formal. O primeiro dispositivo de sincronização do ensaio exigia socket indisponível e foi substituído antes de medir.
