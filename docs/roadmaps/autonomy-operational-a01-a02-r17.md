# R17 — desempenho da auditoria de delegações

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02, PR #167 em rascunho na branch feature/operational-autonomy-a01-a02-r1 sobre master. Base R16 15a412546b24c2a0ce510dadfda293c8e6a59250. SHA candidato e CI registrados na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Alterações

A R16 percorria todos os vínculos para contar admissões e voltava a percorrê-los para consolidar por especialista. O detalhe e o consolidado também validavam as mesmas execuções separadamente.

- schema_objects.py e schema.py acrescentam cinco índices SQLite e conferem suas definições. A classificação do vínculo é compartilhada entre o índice, project_dot.py e project_evidence.py. Vínculos avulsos têm proprietário SQL nulo. Texto vazio identifica propriedade ambígua e impede novas admissões mesmo fora da janela visível.
- project_dot.py consulta pelo projeto e verifica separadamente se existe algum vínculo de propriedade desconhecida. project_evidence.py busca em conjunto os vínculos do projeto, o estado das tarefas, as reservas e o registro de envio. Uma única validação e uma leitura das medições alimentam as duas visões na mesma transação. Não há cache entre consultas.
- Mantidos os limites de 60 admissões por projeto, 50 detalhes e as janelas globais independentes de 2.000 vínculos e eventos. Os cortes são por posição na ordenação mesmo quando há lacunas nos identificadores. Uma inconsistência de propriedade ou excesso de admissões conserva a leitura diagnóstica limitada da R16, sem validar o consolidado. Recibos e permissões continuam com as regras anteriores.

## Medições sintéticas

Linux, Python 3.12 e SQLite 3.55.0. Bancos locais descartáveis. Para cada tamanho, o mesmo projeto com 60 entradas, incluindo cancelamentos, interrupções, medições completas e parciais. Acrescentados 0, 2.000, 20.000 ou 100.000 Dots avulsos posteriores. Cópia 25 da R16 e cópia migrada para 26 na R17. Alternância da ordem das versões em 13 pares, duas rodadas de aquecimento descartadas. Mediana de 11 observações da função evidence em conexões de leitura abertas e estado do projeto já carregado.

| Vínculos totais | R16 em ms | R17 em ms | Redução |
|---:|---:|---:|---:|
| 60 | 10,101 | 4,841 | 52,08% |
| 2.060 | 28,038 | 3,970 | 85,84% |
| 20.060 | 81,577 | 2,902 | 96,44% |
| 100.060 | 416,942 | 4,683 | 98,88% |

Relatórios serializados com ordenação das chaves idênticos em cada par. Os três maiores cenários empurram os vínculos do projeto para fora da lista detalhada, mas preservam o consolidado. O custo de abrir o aplicativo, carregar o projeto, obter autorização, renderizar e acessar um disco frio fica fora da medição. O cache e a carga da máquina afetam as medianas. Não há promessa de latência no equipamento de destino.

## Validação

Em apps/backend, cópia parcial e pytest temporário, saída 0 nos comandos abaixo. 310 testes aprovados e dois avisos de compatibilidade AnyIO/pytest e Starlette/httpx.

```bash
python -m compileall -q nexus tests
python -m pytest -q tests/test_{agent_basic_admission,agents_persistence,agent_ownership,agent_planning,dot_dispatch,project_dot,project_coordination,projects,project_persistence_readiness,inference_admission,specialist_benchmark,dot_preflight,model_router_execution,agent_budget,model_router,schema,agent_usage,dot_persistent_permissions,knowledge_chunk_migration}.py --tb=short
```

test_project_dot.py cobre cortes globais com lacunas, proprietário ambíguo antigo, evento fora da retenção, uso do índice e uma validação por vínculo. test_schema.py cobre atualização, índice incompatível, reversão transacional e ausência de índice obrigatório. EXPLAIN QUERY PLAN confirmou busca por dot_owner_idx na contagem e na consulta do projeto. Os limites globais ainda exigem percorrer até 2.001 posições.

Ensaio Python adicional em modo de leitura com planos limitados e sem limites acumulados. Foram comparados 248 relatórios completos durante transições, descarte das medições e eventos e alterações inválidas de objetivo e vínculo. Igualdade com a R16 em todos, inclusive 3.392 comparações de recibos presentes, com repetições entre consultas. Saída 0.

## Atualização e retorno

A migração transacional 25 → 26 cria índices de proprietário, eventos por tarefa, medições por tarefa, reservas por projeto e eventos estratégicos por projeto. Os índices exigem espaço e manutenção em cada gravação correspondente. No banco de 100.060 vínculos o arquivo cresceu 983.040 bytes após a migração. A criação inicial depende do tamanho e da velocidade do armazenamento. Requer SQLite com funções JSON disponíveis para o índice.

Antes de atualizar a candidata, parar os executores e preservar cópia íntegra da versão 25. Para retornar à R16, usar essa cópia e os componentes correspondentes. A restauração perde modificações posteriores à cópia. Não reduzir a versão manualmente nem substituir o Guardian independente. Verificado o retorno por sqlite3.Connection.backup em caminho separado. Uma verificação adicional abriu inicialmente a cópia 25 com o módulo da R17 devido ao diretório corrente e a rejeitou. Repetida a partir do diretório da R16, com conferência da versão e do relatório serializado, saída 0.

Sem alteração de Launcher, instalação ativa, Guardian, PQD-001 ou ensaios externos. Sem merge, deploy ou ativação de Mission. Próxima homologação recomendada em instalação descartável autorizada, medindo atualização, gravações e consulta completa no desktop com dados representativos.
