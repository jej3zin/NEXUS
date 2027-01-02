# R25 — inicialização de projetos durante a auditoria de delegações

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master (f22ff27e81def5618ca5b9a7497e82228ead199c). Último checkpoint R24 em 0b41877324ee1e2dbe0d18b0b008a14325f16fc3. SHA candidato e resultados do CI registrados na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Causa e correção

A R24 encontrou SQLITE_BUSY na abertura de um segundo ProjectStore durante uma auditoria suspensa. Havia dois projetos concluídos. No modo DELETE, uma reprodução mínima com SQLite 3.55.0 mostrou que até um BEGIN IMMEDIATE seguido de COMMIT sem alterações aguardava a liberação do leitor e falhava após cerca de 0,5 s. Encerrar essa transação vazia com ROLLBACK liberou a reserva imediatamente.

Em apps/backend/nexus/projects.py, a abertura mantém a trava de atividade do projeto e o BEGIN IMMEDIATE. Na mesma transação, consulta as tarefas em execução e, se não houver nenhuma, verifica se existe projeto ativo. Somente quando ambas as condições estão ausentes, encerra a transação antes de qualquer escrita. A decisão continua protegida contra escritores concorrentes. A reversão se limita à transação vazia da conexão recém-aberta.

Se houver projeto ativo ou tarefa em execução sem responsável, o caminho de recuperação continua obrigatório. Pausa, registro de interrupção e liberação da tarefa ocorrem na mesma transação. Uma escrita necessária ainda pode retornar SQLITE_BUSY quando o leitor persiste em DELETE. A falha é propagada, sem confirmar alterações parciais e sem repetir a execução. Um executor vivo mantém sua trava. O prazo de espera, o modo do banco e as autorizações permanecem iguais.

## Testes

Cinco casos em apps/backend/tests/test_delegation_contention.py ampliam o ensaio da R24.

- Em DELETE e WAL, outro processo segura a leitura de um relatório já montado. Duas aberturas consecutivas conferem ambos os projetos, com quatro recibos formais e dois consultivos. Uma parada e uma retomada invalidam o relatório suspenso. A nova consulta recupera o original. As tabelas de projetos, eventos, fila e vínculos permanecem iguais.
- Em DELETE, três casos exigem recuperação real. São um projeto ativo com tarefa pendente, um projeto ativo com tarefa abandonada e um projeto pausado com tarefa ainda marcada em execução. O leitor impede a confirmação. A comparação do estado antes e depois da falha verifica a reversão integral. Liberado o leitor, duas aberturas confirmam o mesmo estado, as mesmas tentativas e uma única interrupção por tarefa abandonada. Nenhum recibo é emitido para a tarefa sem resultado.

Em apps/backend, Linux, Python 3.12.16, SQLite 3.55.0, cópia parcial conferida nos arquivos alterados contra a R24. Dependências de teste temporárias. Os projetos e as tarefas são sintéticos, com amostra de RAM de 4 GiB apenas na preparação dos projetos da R24. Sem inferência.

```bash
PYTHONPATH=/tmp/r25pytest python -m pytest -q tests/test_delegation_contention.py -k "startup or required_recovery" --tb=short
python -m compileall -q nexus tests
PYTHONPATH=/tmp/r25pytest python -m pytest -q tests/test_{agent_basic_admission,agents_persistence,agent_ownership,agent_planning,dot_dispatch,project_dot,project_coordination,projects,project_persistence_readiness,inference_admission,specialist_benchmark,dot_preflight,model_router_execution,agent_budget,model_router,schema,agent_usage,dot_persistent_permissions,knowledge_chunk_migration,project_audit_resilience,guardian_read_cost,delegation_contention}.py --tb=short
```

Na base, após corrigir a referência à tabela de eventos e a permissão de aprovação do projeto sintético no teste, a seleção retornou 1 com quatro aprovações e uma falha na abertura ociosa em DELETE. Na revisão final, a seleção retornou 0 com cinco aprovações. Compilação e regressão retornaram 0 com 334 testes aprovados e dois avisos de depreciação de dependências. A regressão inclui a recusa de execução concorrente quando o responsável está vivo e a recuperação após encerramento do processo.

### Verificações locais adicionais

Roteiros temporários executados com PYTHONPATH=.:tests:/tmp/r25pytest python e saída 0. Os tempos são observações locais sem limites de desempenho impostos à suíte.

| Ensaio | DELETE | WAL |
|---|---:|---:|
| Aberturas ociosas com leitura suspensa | 100/100 | 100/100 |
| Mediana da abertura | 1,81 ms | 1,83 ms |
| Percentil 95 | 2,79 ms | 4,38 ms |
| Rodadas com quatro aberturas simultâneas e uma tarefa abandonada | 20/20 | 20/20 |

O diagnóstico /tmp/r25-isolate.py separou a abertura do componente das operações SQL. Em /tmp/r25-repeat.py, cada abertura consultou os dois relatórios e o processo leitor manteve sua transação até a revogação. O tempo inclui somente o construtor de ProjectStore. Em /tmp/r25-race.py, quatro threads iniciaram aberturas simultâneas com conexões próprias por rodada. O estado final registrou exatamente uma interrupção, preservou a tentativa original e manteve a fila dos especialistas intacta. Esses roteiros complementares não integram o CI.

## Limites e continuidade

Esta revisão trata da inicialização de ProjectStore. A inicialização completa do backend inclui outras escritas, como manutenção de esquema e retenção. Falhas em outras etapas, resistência de longa duração e homologação física no equipamento de destino permanecem fora desta evidência. Próxima verificação sugerida em perfil descartável é medir a inicialização completa com auditoria concorrente, separando as escritas necessárias de confirmações vazias.

Sem migração, alteração do Guardian, PQD-001, Launcher, instalação ativa ou ensaios externos. Sem merge ou deploy. Para retornar à R24, reverter o commit desta revisão na candidata. Isso reintroduz a disputa observada em DELETE.

## Revalidação após o primeiro CI

No commit f961a65dc906422ab0aedf2a8fc28d8c71031ea7, os cinco casos da R25 passaram. O [Foundation inicial](https://github.com/jej3zin/NEXUS/actions/runs/53160199527) falhou no aquecimento de um leitor independente da R24. O Guardian informou SQLite 5 (banco ocupado) e recusou a publicação. O processo encerrou antes de informar que estava pronto. Essa indisponibilidade do armazenamento de segurança é distinta da confirmação vazia de ProjectStore no banco de projetos.

O ensaio agora aquece cada leitor separadamente e só inicia a carga concorrente após todos confirmarem a leitura inicial. A fase medida continua simultânea, sem tolerar erros anteriores à parada. Um sexto teste força o bloqueio exclusivo do banco de segurança descartável entre a montagem e a publicação do relatório. Confere recusa, indisponibilidade da geração durante o bloqueio, mudança de época e recuperação em uma consulta nova. A indisponibilidade temporária continua possível sob contenção. Nenhum erro de controle é ignorado ou repetido automaticamente.

Em apps/backend, a repetição da compilação e da suíte acima retornou 0 com 335 aprovações e os mesmos dois avisos. O arquivo test_delegation_contention.py passou nos oito casos. Em verificação complementar com `PYTHONPATH=.:tests:/tmp/r25pytest python /tmp/r25-warmup.py`, saída 0, dez rodadas de 350 ms com dois processos independentes e 7.204 entradas iniciais completaram leituras em ambos os processos, duas recusas após parada e três recuperações por rodada. Em `PYTHONPATH=.:tests:/tmp/r25pytest python /tmp/r25-release.py`, saída 0, doze auditorias em DELETE liberaram a leitura durante a confirmação de uma recuperação necessária. Cada uma preservou o relatório e uma única interrupção. Os roteiros complementares são temporários.

Para retornar à R24 após essa revisão de testes, reverter primeiro o ajuste do ensaio e depois a correção de ProjectStore. O SHA final e a revalidação do CI constam na PR.
