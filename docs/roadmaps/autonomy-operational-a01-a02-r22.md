# R22 — custo das verificações simultâneas de delegações

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master. Base R21 em 32154ce27ca2b5d6c7e0a2f6d38e4f40a4e35d40. SHA candidato e resultados do CI na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Resultado

Em uma hora simulada, com Sinergia e um Dot do mesmo projeto abertos com três segundos de diferença, cada painel recebeu 451 confirmações nas duas revisões. A R22 fez 450 leituras a menos. As duas consultas manuais permaneceram independentes. As demais foram agrupadas por projeto.

| Cenário | Leituras R21 | Leituras R22 |
|---|---:|---:|
| Um painel | 451 | 451 |
| Dois painéis do mesmo projeto | 902 | 452 |
| Dois painéis de projetos diferentes | 902 | 902 |

A contagem inclui a abertura e a verificação no fim do intervalo. O relógio de teste avançou até 3.603 segundos desde a primeira abertura. Em seguida os painéis foram fechados e o relógio avançou mais um minuto. Não restaram temporizadores.

## Medição do backend

Os volumes do cenário de mesmo projeto foram reproduzidos em sequência acelerada com ProjectStore e Guardian de teste em bancos SQLite separados. Cada execução começou com um arquivo de segurança novo. A leitura exigiu projects.read e agents.read e produziu exatamente dois registros de acesso. Em cada série o relatório permaneceu idêntico e a integridade do banco de segurança foi conferida.

| Medida por série | 902 leituras | 452 leituras |
|---|---:|---:|
| Registros de acesso | 1.804 | 904 |
| Crescimento do arquivo SQLite do Guardian | 108 KiB | 56 KiB |
| Tempo de CPU do processo, mediana | 8,164 s | 3,747 s |
| Tempo decorrido, mediana | 8,228 s | 3,781 s |

Seis séries por volume, com inversão de ordem. As reduções observadas foram de 49,89% nas leituras e entradas, 48,15% no crescimento do arquivo e 54,10% no tempo de CPU acumulado. O custo por leitura depende de carga, disco e cache. A CPU mede a repetição das consultas no processo Python e a conferência dos relatórios. O tamanho do arquivo reflete páginas SQLite. Não mede escrita física, consumo de energia, tempo de pintura ou custo do transporte. A medição não equivale a uma hora de uso no hardware de destino.

## Implementação e controles

- Em apps/desktop/src, auditSchedule.ts agrupa somente verificações automáticas já agendadas no mesmo projeto e transporte local. Ao disparar o primeiro temporizador, o grupo sai da lista antes da leitura. Uma nova abertura não recebe respostas em andamento ou armazenadas.
- DelegationHistory.tsx e auditFreshness.ts mantêm seleção, filtragem, assinatura da vista, cancelamento e prazo por painel. Uma verificação pode ser antecipada para coincidir com a outra. A cadência normal de 8 s e o prazo máximo de 15 s da R21 permanecem. Uma resposta negativa chega aos dois observadores ativos. O fechamento de um painel não encerra o outro.
- auditSchedule.test.ts e auditFreshness.test.ts cobrem contagens, isolamento de projetos e transportes, expiração independente, perda de eventos e reabertura durante uma verificação. smoke_delegation_isolation.py amplia a validação nativa de retenção com os dois painéis abertos. O recibo formal precisa continuar disponível após a perda do evento do Dot.
- benchmark_delegation_reads.py reproduz os volumes no backend, em perfil temporário. Nenhuma entrada do Guardian é removida ou alterada. Leituras manuais, tentativas e decisões de autorização permanecem separadas.

## Reprodução e evidência local

Em apps/desktop, a compilação com `python -m py_compile benchmark_delegation_reads.py smoke_delegation_isolation.py smoke_native.py` retornou 0. Para reproduzir os volumes com a verificação normal dos recursos do ambiente, executar no ambiente Python do backend.

```bash
python benchmark_delegation_reads.py 902 452 452 902 902 452
python benchmark_delegation_reads.py 452 902 902 452 452 902
```

O ambiente local não informa RAM efetiva. As duas sequências foram executadas com `PYTHONPATH=.:../backend python /tmp/r22/local-replay.py` e os mesmos argumentos, com uma amostra de RAM de 4 GiB apenas na criação dos dois projetos sintéticos. Ambas retornaram 0. As medições usaram SQLite e controle compartilhado do Guardian reais, sem inferência.

Em /tmp/r20-ui, cópia parcial isolada, `node_modules/.bin/tsc -p tsconfig.audit.json` e `node_modules/.bin/vitest run` retornaram 0. Foram 89 aprovações, 59 do repositório e 30 verificações temporárias, incluindo a comparação com a R21. O ensaio nativo e o build integral dependem do CI.

## Continuidade

Sem mudança no backend instalado, Guardian, PQD-001, Launcher, esquema ou ensaios externos. Sem merge ou deploy. Para retornar à R21, reverter o commit desta revisão. Próxima verificação sugerida em instalação descartável no equipamento de destino, medindo uso sustentado, latência e crescimento do arquivo com históricos maiores.
