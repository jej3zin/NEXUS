# R14 — limites acumulados de consultas de Dots por projeto

31/12/2026, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho na branch feature/operational-autonomy-a01-a02-r1 sobre master. Base R13 d9660b85194aa5159273aa16d9ed97e424e36c44. SHA candidato e resultados de CI registrados na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Uso e escopo

Em um novo plano, o responsável pode incluir nos metadados um ou ambos os limites. Exemplo para até dez consultas, duzentos e quarenta segundos acumulados e doze mil tokens de entrada e saída somados.

```json
{"max_attempts": 10, "dot_time_seconds": 240, "dot_tokens": 12000}
```

- São inteiros de 1 a 7.200 segundos e de 1 a 276.480 tokens, respectivamente. Os máximos correspondem a 60 entradas com o maior perfil atual. Campo omitido mantém a dimensão sem teto acumulado adicional. O limite de admissões da R12 continua independente, assim como as tentativas formais.
- Os limites pertencem ao ID do projeto e fazem parte do checkpoint. Pausar e retomar preserva os débitos. Uma revisão vinculada gera outro projeto com saldo próprio. O editor copia os limites para revisão humana e os preserva ao gerar uma prévia. O modelo continua impedido de defini-los. Planos antigos não recebem campos novos nem precisam de recálculo.
- A regra se aplica aos Dots textuais Ollama vinculados explicitamente ao projeto. Não alcança consultas avulsas, comparações, chat ou tarefas formais. As permissões, o aceite, os recibos, a parada e a revogação permanecem independentes.

## Admissão e auditoria

projects e project_dot_budget validam os campos. agents_api e project_dot verificam a capacidade antes da prévia e do envio. agents revalida sob BEGIN IMMEDIATE e grava tarefa, vínculo e reserva na mesma transação. A prévia não consome saldo. As recusas passam pela auditoria existente de agent_budget com códigos dot_time, dot_tokens ou dot_ledger.

Cada entrada compromete até o menor valor entre o saldo temporal e o prazo do perfil. agent_planning encurta o prazo monotônico existente, cuja origem inclui a preparação do envio. Para tokens exige-se cobertura do contexto mais a saída do perfil, 4.608 no padrão. Um saldo positivo menor pode impedir outra admissão. O contexto aprovado permanece intacto. O limite é cooperativo no cliente e não garante desligamento físico instantâneo do modelo.

agent_usage concilia uma vez, junto com a medição da R13. O débito temporal final é a duração observada da chamada, em microssegundos. Com os dois contadores válidos o débito de tokens é a soma. Com dados incompletos mantém-se pelo menos a reserva integral de tokens. Um excesso observado entra na conta, com saldo mínimo de zero. Os dados brutos da R13 continuam distinguindo zero de valor desconhecido. Cancelamento anterior à medição, término abrupto ou falha de gravação mantêm a reserva integral, sem reembolso automático. Isso pode antecipar o bloqueio. Uma reserva ausente ou sem correspondência com um vínculo impede novas admissões.

project_evidence agrega os débitos fora das janelas de 50 vínculos e 2.000 medições. O relatório requer leitura de projetos e especialistas. ProjectsPanel, DelegationHistory e delegations conferem e mostram saldo, alertas a partir de 80%, reservas sem medição e tokens exigidos pelo perfil antes da seleção e na auditoria. A leitura é uma fotografia. O servidor revalida a capacidade ao admitir.

## Validação isolada

Linux e Python 3.12, módulos parciais da candidata, dados sintéticos, SQLite real, Guardian local de teste, amostras de hardware e provedor simulados. Em apps/backend com pytest temporário, saída 0 nos dois comandos.

```bash
python -m compileall -q nexus tests
python -m pytest -q tests/test_{agent_basic_admission,agents_persistence,agent_ownership,agent_planning,dot_dispatch,project_dot,project_coordination,projects,project_persistence_readiness,inference_admission,specialist_benchmark,dot_preflight,model_router_execution,agent_budget,model_router,schema,agent_usage,dot_persistent_permissions,knowledge_chunk_migration}.py --tb=short
```

291 testes aprovados, dois avisos de compatibilidade AnyIO/pytest e Starlette/httpx. Uma execução ampliada anterior teve 292 aprovações e uma falha de importação em test_agent_controls.py porque nexus.agenda_api está fora da cópia parcial. A cobertura da aplicação completa depende do CI. Em cópia temporária dos módulos de interface, node_modules/.bin/tsc --noEmit e npm test com saída 0 e 29 aprovações.

test_project_dot cobre validação estrita, última reserva concorrente, isolamento, cancelamento, reinício, retenção, escrita indisponível, perda do registro, débito duplicado, contagem parcial, excesso, troca de perfil, interrupção pelo prazo, recusa HTTP antes da consulta ao provedor e migração incompatível. delegations.test e DelegationBudget.test conferem consistência, avisos, saldos insuficientes e compatibilidade.

## Migração e retorno

schema e schema_objects acrescentam project_dot_reservations no esquema 24. Uma linha por admissão limitada, sem conteúdo da consulta. Em ensaio Python separado com os módulos de esquema e fila da R13, criação de banco 23 descartável, cópia via sqlite3.Connection.backup, atualização para 24 e restauração em outro arquivo com a R13 tiveram saída 0. Conferidos o esquema, a identidade, o estado da tarefa e os contadores anteriores.

Para retornar à R13, parar os executores da candidata e usar uma cópia íntegra anterior no esquema 23. Não reduzir a versão manualmente. Uma restauração perde alterações posteriores à cópia. Preservar o Guardian independente. Nenhuma migração na instalação ativa, alteração no Launcher, Guardian ou PQD-001, ativação de Mission, merge ou deploy. Próximo passo de homologação em ambiente descartável autorizado é verificar o tempo de interrupção e os contadores com modelo local real e validar o ciclo de atualização e recuperação pela instalação oficial, sem interferir na resistência.
