# R18 — resistência da auditoria de delegações

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master. Último checkpoint R17 em 983aee4b367df6c6e53dd499c741d611c7194823. SHA candidato e CI registrados na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Escopo

Este registro e apps/backend/tests/test_project_audit_resilience.py. SHA-256 do teste a844312a957da244ca69a2157094704e1d49919a6c2f507b79931a8bba721579. Sem mudança de runtime, esquema, permissões ou configuração. Cada cenário usa um banco temporário com esquema 26 e um Guardian independente de teste. Processos POSIX iniciados por spawn e sincronizados por mensagens. Os testes encerram apenas seus próprios filhos.

## Critérios observados

- Queda entre a gravação de uso e o commit. Um processo detinha cinco tarefas em fases distintas e já havia concluído outra. O segundo executor não recuperou tarefas vivas. Depois da queda recuperou cinco, uma única vez. As duas reservas anteriores ao envio foram liberadas. A chamada sem medição confirmada conservou a reserva integral. A medição parcial conservou a reserva de tokens. As seis admissões permaneceram debitadas. Saldo consumido de 9.260 tokens e 120.006.000 µs, com apenas 44 tokens efetivamente medidos. Recibo concluído igual ao digest calculado no teste, inclusive após reabertura.
- Dois processos disputaram os últimos 4.608 tokens. Houve uma admissão e uma recusa por saldo. O cancelamento anterior ao envio permitiu nova admissão sem apagar a primeira.
- Crescimento com Dots avulsos. O leitor conferiu a última visão confirmada durante cada transação e o novo relatório após cada lote. Com 1.997 eventos posteriores, os três eventos da execução inicial ainda sustentaram seu recibo. Com 1.998 e 1.999, o detalhe indicou lacuna e omitiu o recibo. Com 2.000 vínculos posteriores, o detalhe saiu da janela. A contabilidade e o consolidado sobreviveram ao descarte das medições e eventos. Uma execução posterior obteve recibo próprio.
- Parada e retomada do Guardian de teste por outro processo entre a leitura e a publicação. O relatório antigo foi recusado. Uma consulta nova recuperou o mesmo conteúdo autorizado.
- Durante uma gravação exclusiva, DELETE recusou a leitura com SQLITE_BUSY. WAL retornou a última visão confirmada. Depois da queda, a inicialização gravável do backend recuperou o relatório original, sem a tabela ou as alterações não confirmadas.

## Diagnóstico do ensaio

Na preparação, a política mínima da fixture omitiu agents.run, exigido na aprovação do projeto. Corrigido somente no teste. O primeiro ensaio ampliado de oito casos teve sete aprovações, uma falha e um erro na limpeza, saída 1. Em DELETE, o escritor aguardava o leitor após modificar o lote inteiro. A gravação podia exigir acesso exclusivo antes do commit, impedindo a própria leitura esperada. A interrupção deixou um journal que a verificação somente leitura não podia recuperar. A inicialização gravável no banco afetado recuperou 9.601 vínculos, 22 tokens e 2.000 µs, com integridade e chaves estrangeiras conferidas, saída 0.

A sincronização agora ocorre após o primeiro vínculo de cada lote. O caso separado de bloqueio exclusivo exige a recusa em DELETE e testa a recuperação nos dois modos. Não foram ampliados timeouts nem suprimidas exceções no produto. A rota de delegações traduz erros SQLite em HTTP 503 conforme inspeção de projects_api.py. A suíte nova consulta a camada de persistência diretamente.

## Reprodução local

Linux, Python 3.12.16 e SQLite 3.55.0. Cópia parcial isolada do backend, pytest temporário em /tmp/r18pytest. Comandos em apps/backend.

```bash
python -m compileall -q nexus tests
PYTHONPATH=/tmp/r18pytest python -m pytest -q tests/test_{agent_basic_admission,agents_persistence,agent_ownership,agent_planning,dot_dispatch,project_dot,project_coordination,projects,project_persistence_readiness,inference_admission,specialist_benchmark,dot_preflight,model_router_execution,agent_budget,model_router,schema,agent_usage,dot_persistent_permissions,knowledge_chunk_migration,project_audit_resilience}.py --tb=short
PYTHONPATH=/tmp/r18pytest NEXUS_AUDIT_STRESS_ROUNDS=490 python -m pytest -q tests/test_project_audit_resilience.py --tb=short --durations=10
```

Compilação e regressão com saída 0. Foram 320 testes aprovados em 30,00 s com dois avisos de dependências. Execução ampliada com saída 0, dez aprovações em 49,52 s e um aviso de dependência. Em cada modo, 503 lotes adicionaram 100.000 vínculos avulsos entre duas execuções do projeto. Foram 1.006 leituras intercaladas por modo, além das verificações inicial e final. O padrão da suíte adiciona 2.400 vínculos por modo. Conferidos esquema, integrity_check e foreign_key_check em cada banco ao final.

## Limites e continuidade

O ensaio usa processos e SQLite reais. Objetivos, resultados, contadores, duração das chamadas e massa histórica são sintéticos. As inserções em lote exercitam os índices e gatilhos sem simular 100 mil inferências. A queda do processo não cobre perda de energia ou falha física do armazenamento. O bloqueio exclusivo pode causar indisponibilidade temporária. O teste não comprova duração de horas nem desempenho no desktop de destino.

Nenhum acesso à instalação ativa, Launcher, bancos pessoais ou ensaios externos. Guardian e PQD-001 preservados. Sem merge ou deploy. Para reverter apenas esta revisão, retirar o teste e este registro. Não há migração nova. Próximo passo recomendado em ambiente isolado é conferir a resposta HTTP e a interface ao perder e recuperar a leitura de delegações, inclusive após revogação. A homologação física permanece separada.
