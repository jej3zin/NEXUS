# R32 — parada compartilhada sob contenção do SQLite

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho na branch feature/operational-autonomy-a01-a02-r1, base master f22ff27e81def5618ca5b9a7497e82228ead199c. Checkpoint anterior R31 em 5997178525a03e958d84b5f1ea41ed4d0b714d22. SHA desta proposta e resultados do CI na PR. Workspace parcial isolado sem checkout Git. Fontes do Guardian, armazenamento e API conferidas na revisão de partida.

## Problema e decisão

Na [primeira validação da R31](https://github.com/jej3zin/NEXUS/actions/runs/53221387031/job/164812627704), duas leituras foram negadas, mas a geração da parada permaneceu em 2. O aviso não identificava o erro SQLite. A repetição passou. Com um escritor mantido na base descartável, reproduzi a lacuna em DELETE e WAL. Na R31, uma retomada bem-sucedida podia remover a única evidência da parada e deixar apenas guardian.resume no banco.

A proposta em apps/backend/nexus/guardian.py mantém a política e a precedência do bloqueio local e do marcador.

- O controle compartilhado repete a gravação uma única vez após SQLITE_BUSY, com a mesma trava de controle, nova verificação de identidade e a espera SQLite original de 150 ms por tentativa. O aviso final indica classe e código do erro, sem conteúdo da exceção. Os leitores continuam sem efeitos de escrita na consulta de estado e de geração.
- Se a gravação continuar indisponível, o marcador mantém a parada. O contador persistido pode permanecer antigo durante esse intervalo. Consultar o estado continua obrigatório. Não há serviço em segundo plano ou retomada automática.
- Sob a autorização existente de retomada, BEGIN IMMEDIATE protege a conferência do marcador e do estado. Um marcador regular, vazio, privado, do mesmo usuário e sem outro vínculo, com estado SQLite ainda em execução, comprova uma parada efetiva pendente. O controlador registra guardian.stop antes de guardian.resume na mesma transação. Uma parada já registrada não é duplicada. Um marcador inseguro impede a retomada.
- O marcador só é removido após a confirmação da transação. Em falha da gravação da retomada, os dois registros são revertidos e a parada permanece. A política de autorização, o formato das tabelas, a API e o modo de diário permanecem iguais.

Como no provisionamento, o horário de uma parada recuperada indica o instante de registro, sem reconstruir a hora do pedido. O aviso de recuperação distingue esse caso no log. As linhas SQLite usam as ações e decisões existentes. O marcador representa o estado efetivo, sem contagem de pedidos repetidos. Um marcador remanescente após uma interrupção entre o commit e a remoção também mantém a parada. A operação do sistema de arquivos e o commit do SQLite não são atômicos entre si.

## Verificação

Em apps/backend, com Python 3.12.16 e SQLite 3.55.0, apenas em bancos descartáveis.

```bash
python -m compileall -q nexus tests
PYTHONPATH=.:tests python -m unittest test_guardian_stop_recovery test_project_dot test_project_coordination test_dot_dispatch test_dot_persistent_permissions test_dot_preflight test_projects_api
```

Saída 0 nos dois comandos. 99 testes aprovados. Oito em tests/test_guardian_stop_recovery.py cobrem leitor bloqueando o commit, escritor em DELETE e WAL, reabertura e revogação de aprovação e publicação antigas, falha entre os eventos, saída do processo controlador e retomada ocupada, retomada repetida, erro não repetível e marcador inválido. Na R31, cinco dos seis casos iniciais falharam (saída 1), inclusive repetindo sem exigir o novo diagnóstico de erro. A suíte pytest integral fica a cargo do CI.

Ensaio local auxiliar com PYTHONPATH=.:tests python /tmp/r32profile.py, saída 0. Cinco bancos independentes por combinação, mediana em ms. Um segundo controlador leu o estado assim que o marcador ficou visível, com sondagem local a cada 0,5 ms. O tempo de retorno inclui a coordenação do ensaio. Valores ilustrativos, sem garantia de prazo em hardware real.

| Diário | Escritor | Parada observada | Retorno |
|---|---|---:|---:|
| DELETE | Livre | 1,01 | 1,02 |
| DELETE | Solto após 190 ms da observação | 0,99 | 205,93 |
| DELETE | Retido até o retorno | 1,01 | 303,56 |
| WAL | Livre | 1,07 | 1,16 |
| WAL | Solto após 190 ms da observação | 1,05 | 206,26 |
| WAL | Retido até o retorno | 0,98 | 303,55 |

Nas dez ocorrências com liberação intermediária, a geração avançou antes do retorno. Nas dez com retenção prolongada, o marcador assegurou o bloqueio e a geração só avançou na retomada explícita. Os 30 históricos terminaram com uma parada e uma retomada após a referência inicial.

PYTHONPATH=. python /tmp/r32stress.py, saída 0. Adaptação local do ensaio de tests/test_delegation_contention.py para unittest, com 7.204 eventos prévios, 100 ms de carga e 15 rodadas por modo. Na série final, 172 leituras no modo compartilhado e 236 com processos independentes. As 60 sondagens de parada e os 30 relatórios antigos foram recusados. As 90 consultas novas recuperaram os relatórios esperados. Os auxiliares temporários não são dependências do repositório.

## Continuidade

Revisão independente e homologação física pendentes. Conferir no ambiente alvo o custo da segunda espera, o registro tardio e a recuperação após interrupção. O ensaio não cobre queda física de energia. Sem alteração do PQD-001, Launcher, instalação ativa, PR #166 ou #168. Sem merge ou deploy. Para desfazer a proposta, reverter apenas o commit R32 na branch de trabalho, preservar os marcadores e o histórico e reexecutar os testes. Não restaurar o banco de segurança.
