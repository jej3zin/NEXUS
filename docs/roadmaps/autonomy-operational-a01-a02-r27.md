# R27 — recuperação da auditoria de delegações no desktop

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02, PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master f22ff27e81def5618ca5b9a7497e82228ead199c. Último checkpoint R26 em 8b89959ff9b65e21714350ea03945a2c2421e5d6. Cópia parcial isolada, sem checkout Git. Arquivos de trabalho conferidos contra a R26 pelo SHA. SHA da candidata e resultados da integração vinculados na PR.

## Escopo e comportamento

O perfil local com SQLite em DELETE ainda pode responder 503 durante contenção prolongada de escrita. A mudança cobre a recuperação da interface e preserva o registro de acesso obrigatório.

- Em apps/desktop/src/auditSchedule.ts e auditFreshness.ts, a indisponibilidade ou negação de acesso invalida as consultas anteriores do mesmo projeto e transporte. O controle mantém a ordem de envio e as funções de cancelamento, sem cache de relatórios. A verificação pendente mantém a idade da evidência exibida. Uma resposta tardia de uma consulta encerrada é descartada. Uma leitura mais nova já validada permanece válida. Mudança de evidência ou de seleção continua restrita ao painel afetado.
- Em DelegationHistory.tsx, o botão de atualização fica indisponível durante a verificação periódica. A falha remove os dados e o horário, inclusive em detalhes recolhidos. Após 503, cada painel exige uma ação explícita para voltar. Tentativas do mesmo projeto que aguardam na fila compartilham uma leitura após até 200 ms de espera programada. Cada seleção é validada separadamente. Uma nova tentativa após o envio inicia outra leitura. Aberturas comuns continuam imediatas e independentes. O intervalo de 8 s e o limite de 15 s desde o envio da última leitura válida continuam em vigor.
- Em auditSchedule.test.ts, sete casos adicionais cobrem concorrência, cancelamento, isolamento, atraso e ausência de repetição automática. Em apps/desktop/smoke_native.py e smoke_delegation_isolation.py, o cenário de recuperação usa o controle de nova tentativa e verifica a retirada dos dois recibos diante de uma trava exclusiva no banco descartável. Ao recuperar apenas o painel formal, o Dot deve continuar sem recibo até a própria consulta.

## Evidências locais

Linux, Node 24.24.0, Vitest 4.1.12. Em apps/desktop, python -m py_compile smoke_native.py smoke_delegation_isolation.py retornou 0. Em /tmp/r27-ui, com cópia das fontes disponíveis e dependências temporárias, foram executados os comandos abaixo.

```bash
node_modules/.bin/tsc -p tsconfig.audit.json
node_modules/.bin/vitest run src/auditSchedule.test.ts
node_modules/.bin/vitest run src/r27.dom.test.tsx
node_modules/.bin/vitest run
```

Na base, 59 testes passaram. Com os primeiros cinco casos novos e o código da R26, o teste do agendador retornou 1 com cinco falhas e sete aprovações. Na candidata, os quatro comandos retornaram 0. O agendador passou em 14 casos. A compilação cobriu o componente, os testes e as dependências importadas. A execução conjunta teve 67 aprovações em nove arquivos, incluindo um ensaio temporário em React StrictMode com jsdom, relógio simulado e IPC substituído. Esse ensaio verificou clique duplo, retirada dos dois recibos e do horário, recuperação compartilhada, bloqueio de atualização durante a verificação e descarte após pagehide. O ensaio e sua dependência ficaram fora da branch. Os demais 66 testes pertencem ao recorte local do repositório.

## Limites e continuidade

O CI da PR deve conferir a compilação completa e a execução nativa, inclusive PROJECT AUDIT RETRY, revogação e retenção. A homologação física no EndeavourOS permanece pendente. Sem mudanças em backend, Guardian, PQD-001, Launcher, instalação ativa ou PRs #166 e #168. Sem merge ou deploy.

Próximo passo técnico sugerido após o CI e a revisão independente é medir a duração das leituras em DELETE com histórico volumoso e identificar onde reduzir o tempo de retenção da leitura preservando a consistência do relatório. Para desfazer esta etapa, reverter apenas o commit R27 na branch de trabalho e reexecutar os testes. Não há migração de dados.
