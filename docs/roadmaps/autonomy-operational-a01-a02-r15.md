# R15 — recuperação de reservas de Dots interrompidos

31/12/2026, horário de Brasília. NEXUS V1.4 A01/A02, PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master. Base R14 455b4fedd8f224b8d8bcbb174a489b2d6099fb64. SHA candidato e CI registrados na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Decisão operacional

A R14 cobrava a reserva integral sempre que faltava a medição final. A R15 distingue as interrupções comprovadamente anteriores ao envio. A recuperação é automática, sem permissão nova, sem reenvio, sem alterar o recibo e sem devolver a admissão da R12. Aplica-se somente aos Dots vinculados a projetos com limites acumulados.

| Evidência | Tratamento de tempo e tokens |
|---|---|
| Tarefa ativa com reserva | Mantém os recursos comprometidos |
| Cancelamento, interrupção ou falha com prova de que o envio não começou | Libera uma vez os recursos reservados |
| Envio iniciado sem medição final ou reserva anterior à R15 sem prova | Mantém a reserva integral |
| Chamada medida, mesmo com cancelamento | Reconcilia a duração e os tokens segundo a R14. Contagem incompleta mantém pelo menos a reserva de tokens |
| Liberação incompatível com o vínculo, a tarefa ou o consumo registrado | Indisponibiliza o saldo e bloqueia novas admissões |

## Implementação

- schema e schema_objects criam o domínio project_dot_dispatch na migração SQLite 24 → 25. agents registra a fase pendente e o resumo SHA-256 do vínculo junto com a admissão. Uma transição única decide entre início de envio e término anterior ao envio. O gatilho de término opera na mesma transação que encerra a tarefa, inclusive por indisponibilidade do especialista e recuperação de um executor abandonado. A recuperação existente exige disponibilidade da trava da tarefa. A idade da reserva não autoriza liberação.
- agent_planning e project_dot_budget registram o início de envio antes de entrar na chamada, com BEGIN IMMEDIATE, conferência do estado em execução, reserva, projeto, vínculo e revisão. Se a gravação falhar, o provedor não é chamado. O controle da tarefa e do Guardian é revisto após a gravação. A fase iniciada indica que o envio se tornou possível. Uma queda antes do primeiro byte ainda pode reter o saldo. É uma escolha conservadora.
- A conciliação de medições só aceita uma reserva iniciada e ainda aberta. A liberação preserva a reserva original e é descontada uma vez no cálculo do saldo. Não existem operações de crédito cumulativo. O limite de consultas permanece independente. O resumo do vínculo verifica correspondência e não protege contra substituição arbitrária de toda a base.
- project_evidence, delegations e DelegationHistory apresentam contagem, motivo, horário e valores das liberações e distinguem retenções após início das de origem incerta. As permissões de leitura anteriores permanecem necessárias. O relatório individual mantém a janela existente de 50 vínculos. O total usa o histórico de reservas do projeto. Nenhum texto de consulta ou resposta foi acrescentado ao registro.

## Evidências locais

Linux e Python 3.12, cópia parcial em ambiente isolado, SQLite real e Guardian de teste. Provedor e hardware simulados. Em apps/backend, pytest temporário, ambos os comandos com saída 0.

```bash
python -m compileall -q nexus tests
python -m pytest -q tests/test_{agent_basic_admission,agents_persistence,agent_ownership,agent_planning,dot_dispatch,project_dot,project_coordination,projects,project_persistence_readiness,inference_admission,specialist_benchmark,dot_preflight,model_router_execution,agent_budget,model_router,schema,agent_usage,dot_persistent_permissions,knowledge_chunk_migration}.py --tb=short
```

299 aprovações, dois avisos AnyIO/pytest e Starlette/httpx. test_project_dot inclui disputa entre cancelamento e envio, proprietário ativo, retomada repetida, falha de escrita, vínculo alterado, cancelamento com medição, transição irreversível, preservação das reservas legadas e migração incompatível. Em cópia temporária da interface, node_modules/.bin/tsc --noEmit e npm test com saída 0, 32 aprovações. delegations.test e DelegationBudget.test verificam estados, contagens incompatíveis e apresentação do saldo.

Ensaios Python adicionais com dados sintéticos e saída 0 no controlador.

- Processos independentes encerrados intencionalmente com os._exit(73) após transição para execução. Na reabertura da versão 25, antes do início do envio foram liberados 6 segundos e 4.608 tokens. Após o registro de início, os dois valores permaneceram comprometidos. Uma segunda recuperação não alterou a conta.
- Banco separado criado com os módulos da R14, cópia via sqlite3.Connection.backup antes de atualizar para 25 e restauração da cópia 24 em outro caminho. O esquema e a reserva interrompida foram preservados nos dois testes, sem fabricar prova de ausência de envio.
- Sessenta consultas canceladas antes do envio, com remoção dos eventos temporários. O relatório mostrou 50 vínculos e 60 liberações. O débito de recursos ficou em zero. A 61ª entrada foi recusada pelo limite de consultas.

## Limitações e retorno

Não há reembolso retroativo nem por simples ausência de medições. Para atualizar ou reverter, encerrar todos os executores da candidata antes de trocar versões. Para retornar à R14 usar cópia íntegra anterior compatível com o esquema 24, sem reduzir manualmente a versão. Uma restauração perde mudanças posteriores à cópia. Preservar o Guardian independente. Sem alteração na instalação ativa, Launcher, Guardian, PQD-001 ou ensaios externos. Sem ativação de Mission, merge ou deploy.

Próxima validação em ambiente descartável autorizado com modelo real e instalador oficial. Comparar a interrupção antes e durante o envio com os contadores locais do provedor e confirmar o histórico após reiniciar. Não inferir que o modelo parou fisicamente a partir do estado da fila.
