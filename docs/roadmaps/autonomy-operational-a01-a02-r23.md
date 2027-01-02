# R23 — custo da consulta do Guardian durante a auditoria de delegações

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master (f22ff27e81def5618ca5b9a7497e82228ead199c). Último checkpoint R22 em 18fb58e2350e5871573cdba8c5cbbe05bd2f15b4. SHA candidato e CI registrados na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Decisão

Manter o esquema oficial. A consulta compartilhada procura o maior ID de parada ou retomada permitida. O custo observado depende de quantas entradas vieram depois dessa decisão. A leitura dos recibos dos especialistas gera auditorias de acesso a projetos e agentes, o que aumenta esse intervalo.

O índice parcial experimental reduziu o trabalho da consulta nos históricos longos. A abertura oficial em guardian_storage exige exatamente as duas tabelas canônicas e recusou ambos os índices. Ativar qualquer um deles impediria reabrir o banco pelo fluxo testado. Os experimentos de SQL usam apenas bancos sintéticos descartáveis. Nenhuma instância de controle usou o esquema experimental. Escopo limitado a este checkpoint e a apps/backend/tests/test_guardian_read_cost.py.

## Experimento

O ensaio extrai o SQL de RuntimeGuardian._shared_snapshot e compara o esquema atual com dois índices experimentais. O parcial contém IDs das decisões permitidas de parada ou retomada. O completo contém ação, decisão e ID de todos os eventos. O planejador escolheu os índices sem imposição. A tabela traz instruções da máquina virtual do SQLite 3.55.0 na primeira execução medida, antes de ANALYZE.

| Distribuição | Atual | Parcial | Completo |
|---|---:|---:|---:|
| Vazio | 28 | 27 | 51 |
| 7.204 leituras sem controle | 28.844 | 27 | 51 |
| 14.404 leituras sem controle | 57.644 | 27 | 51 |
| 100 mil leituras sem controle | 400.028 | 27 | 51 |
| Parada e retomada antes de 100 mil leituras | 400.036 | 30 | 58 |
| Parada e retomada depois de 100 mil leituras | 36 | 30 | 58 |
| 100 mil controles alternados antes de 100 mil leituras | 400.036 | 30 | 58 |

Uma repetição adicional do SQL na mesma conexão reproduziu os valores de 28.842 e 57.642 da R22, duas instruções a menos. Após ANALYZE, na série com uma retomada antiga e 100 mil leituras, os totais foram 400.036, 30 e 59. A contagem depende da versão e do plano. Os testes evitam limites fixos de tempo e de instruções.

### Uma parada e uma retomada seguidas de 100 mil leituras

| Medida | Atual | Parcial | Completo |
|---|---:|---:|---:|
| Mediana do SQL em µs | 9.781,52 | 7,04 | 10,04 |
| Percentil 95 em µs | 11.596,28 | 7,93 | 11,36 |
| Páginas adicionais em bytes | 0 | 4.096 | 3.063.808 |
| Criação em ms | — | 9,95 | 61,49 |
| Inserção de 5 mil leituras em lote em ms | 6,12 | 6,68 | 12,01 |

Três séries de 48 combinações cada, em ordem fixa, com 40 consultas cronometradas por combinação após aquecimento, sem contador ativo. Cada célula resume a mediana das três séries. O lote inclui a confirmação da transação após ANALYZE. Com 100 mil controles e 100 mil leituras, o espaço extra subiu para 1.150.976 e 6.385.664 bytes. Com a última retomada no fim do histórico, a mediana atual já foi de 7,39 µs.

A conexão ficou aberta nas medições. Os tempos variam com cache e carga do ambiente compartilhado. Não incluem abertura do arquivo a cada consulta, verificação de identidade, marcador de parada, lease de publicação, interface ou transporte. Não permitem extrapolar o ganho para o NEXUS instalado. Não houve comparação de concorrência entre processos, durabilidade após falha ou homologação física.

## Reprodução e verificação

Em apps/backend, cópia parcial isolada, Python 3.12.16. O pytest 9.2.0 foi disponibilizado em diretório temporário. Comandos com saída 0, o último repetido três vezes.

```bash
python -m compileall -q nexus tests
PYTHONPATH=/tmp/r23pytest python -m pytest -q tests/test_{agent_basic_admission,agents_persistence,agent_ownership,agent_planning,dot_dispatch,project_dot,project_coordination,projects,project_persistence_readiness,inference_admission,specialist_benchmark,dot_preflight,model_router_execution,agent_budget,model_router,schema,agent_usage,dot_persistent_permissions,knowledge_chunk_migration,project_audit_resilience,guardian_read_cost}.py --tb=short
PYTHONPATH=.:/tmp/r23pytest python tests/test_guardian_read_cost.py
```

Em ambiente com dependências de desenvolvimento do projeto, basta usar PYTHONPATH=. para executar o ensaio. A regressão local teve 327 aprovações e dois avisos de depreciação de dependências. Sete testes novos cobrem os resultados de geração e estado, IDs com lacunas, negativas, transações revertidas, integridade SQLite, rejeição dos índices e revogação. Duas instâncias oficiais em armazenamento temporário canônico confirmaram a recusa de acesso durante a parada e de publicação com autorização anterior, inclusive quando a parada e a retomada ocorreram entre duas observações.

## Continuidade

Sem alteração de runtime, permissões, histórico real, Guardian, PQD-001, Launcher, instalação ativa ou ensaios externos. Sem merge ou deploy. Reverter apenas o commit R23 remove o ensaio e este registro. Nenhuma migração a desfazer.

Próxima avaliação sugerida em perfil descartável com o esquema atual, medindo a latência de ponta a ponta da consulta de delegações e da revogação sob leituras concorrentes. Qualquer evolução do formato protegido depende de decisão explícita do proprietário, revisão independente, compatibilidade entre versões, recuperação e reversão verificadas.
