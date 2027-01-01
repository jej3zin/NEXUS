# R13 — tempo e tokens nas delegações

31/12/2026, horário de Brasília. NEXUS A01/A02, PR #167, feature/operational-autonomy-a01-a02-r1. Base R12 08900df24e013bed3813ad0a27ebea02d0e1abd0. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5. SHA da candidata e CI registrados na PR.

## O que se mede

A R12 contava entradas de Dots por projeto. A R13 acrescenta medições locais no planejamento de especialistas, incluindo Dots e consultas com ferramentas. O orçamento de admissões, a aprovação e os recibos continuam independentes das medições.

- agent_planning mede com relógio monotônico cada chamada ao provedor, da preparação imediata do pedido até a leitura e validação da resposta ou erro. O tempo inclui espera e processamento local do protocolo. Exclui a fila, a seleção do modelo, a execução das ferramentas, o aceite humano e a gravação da medição. Uma tarefa com várias rodadas gera várias observações. As comparações sintéticas e os pareceres determinísticos ficam fora da conta.
- agent_usage recebe exclusivamente números e o identificador da tarefa. A fonte dos tokens é o envelope final do Ollama com modelo correspondente ou o campo usage da resposta validada pelo adaptador local model_compatible para llama.cpp e LocalAI. Campos ausentes, negativos, booleanos, fracionários ou além dos limites aceitos ficam indisponíveis. Zero informado é preservado. Não se usam tamanho do texto ou limites do perfil para estimar consumo. Nenhuma mensagem, nome de modelo, argumento de ferramenta ou credencial é incluído na tabela.
- agents e project_evidence apresentam as medições pelos contratos de leitura existentes. O resumo do especialista usa as chamadas retidas desse agente. A consulta do projeto vincula medições às execuções de Dots validadas e visíveis na seleção. Mantém o limite anterior de 50 vínculos no relatório. Os recibos não mudam com a retenção de métricas.
- SpecialistEvidence, DelegationHistory e DelegationSummary usam InferenceUsage para exibir totais, cobertura de cada contador e taxa de saída. A taxa divide a soma de tokens de saída pelo tempo acumulado apenas das chamadas que informaram saída. Duas chamadas com 10 e 18 tokens em 1 e 3 segundos dão 7 tokens/s. Uma terceira sem contador altera o tempo total, preservando a taxa. É desempenho de ponta a ponta das chamadas e não comprova qualidade da proposta ou velocidade interna da GPU.

## Persistência e recuperação

schema e schema_objects fazem a migração transacional 22 → 23 na candidata. A tabela agent_inference_usage preserva até 2.000 medições globais. Não há preenchimento retroativo. O histórico antigo continua utilizável. A gravação ocorre ao sair da chamada, inclusive durante falha ou cancelamento tratado. Bloqueio de escrita, erro de armazenamento ou morte abrupta do processo podem deixar lacunas. Falha de gravação gera aviso sem dados privados e preserva o fluxo original de segurança. Esses dados não constituem um extrato vitalício nem são usados para conceder permissões.

Para voltar à R12, encerrar os executores da candidata e usar uma cópia íntegra anterior no esquema 22. Não reduzir manualmente a versão do banco. Restaurar uma cópia antiga deixa de fora as alterações feitas após sua criação. Não restaurar ou substituir o Guardian independente. Nenhuma base de usuário foi migrada.

## Validação local

Linux e Python 3.12, workspace parcial descartável. Saída 0 nos comandos abaixo em apps/backend com pytest temporário.

```bash
python -m compileall -q nexus tests
python -m pytest -q tests/test_{agent_basic_admission,agents_persistence,agent_ownership,agent_planning,dot_dispatch,project_dot,project_coordination,projects,project_persistence_readiness,inference_admission,specialist_benchmark,dot_preflight,model_router_execution,agent_budget,model_router,schema,agent_usage}.py --tb=short
```

269 aprovações, dois avisos de compatibilidade AnyIO/pytest e Starlette/httpx. Em cópia temporária dos módulos de interface, node_modules/.bin/tsc --noEmit e npm test com saída 0 e 27 aprovações. Cobertura de múltiplas rodadas, contadores parciais e inválidos, erro, cancelamento, recusa anterior ao envio, truncamento, retenção, isolamento por especialista, consulta HTTP por execução, estabilidade de recibo, ponderação e compatibilidade de relatórios anteriores.

Ensaio adicional com código de esquema e fila da R12, banco SQLite descartável e cópia pela API sqlite3.Connection.backup. Uma tarefa sintética em fila manteve sua identidade e estado após a migração para 23 e após a restauração da cópia 22 em outro caminho, verificada pela R12. Saída 0. Também foi verificada a reversão da transação diante de uma tabela incompatível. Provedores e amostras de hardware simulados.

## Continuidade

Não foram alterados Guardian, PQD-001, Launcher, instalação ativa ou ensaios em curso. Sem ativação de Mission, merge ou deploy. Próximo passo recomendado é comparar os contadores recebidos com uma execução local supervisionada de modelo real, em ambiente descartável autorizado e separado da resistência. Verificar também atualização e recuperação pelo fluxo oficial de instalação antes de integrar.

## Revalidação de migrações

O primeiro CI em ad892c7b31464330994eb4c9745258233d43377c encontrou cinco verificações de versão fixadas em 22 nos testes de Knowledge e permissões persistentes. Reproduzidas as cinco falhas. Os testes de atualização desde 16, 17, 18, 19 e 21 agora partem sem a nova tabela, verificam a versão corrente e exigem a tabela de medições vazia. Um caso adicional desde a versão 22 confere os metadados de uma permissão existente e sua revogação pelo Guardian independente após a atualização. Suíte acima ampliada com tests/test_dot_persistent_permissions.py e tests/test_knowledge_chunk_migration.py, 282 aprovações, dois avisos e saída 0.

Em ensaio descartável adicional, outro escritor SQLite reteve o banco. A gravação da medição expirou em aproximadamente 151 ms, gerou aviso sanitizado e não inventou dados. Após liberar a escrita, a medição seguinte foi persistida. Verificação de esquema aprovada.
