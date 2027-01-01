# R21 — validade de recibos com a auditoria aberta

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master. Base R20 em 025984a053c05f3f5ece74b83c57e41b990f0dc7. SHA candidato e CI na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Comportamento

A R20 podia manter um recibo na tela após a perda dos eventos que o sustentavam. O checkpoint do projeto não incorpora a retenção global de eventos dos Dots.

- Em apps/desktop/src/auditFreshness.ts, a abertura continua manual. Enquanto a consulta permanecer aberta e visível, o painel solicita nova leitura local a cada 8 segundos em condições normais, sem sobrepor verificações automáticas da mesma série. Cada resposta passa pelas permissões existentes do backend e pela validação e seleção da R20. Uma comparação da representação JSON da seleção permite renovar somente uma visão idêntica.
- Em DelegationHistory.tsx, a mudança das evidências, a falha de leitura, a negativa de acesso ou a expiração descartam o relatório inteiro, inclusive o conteúdo recolhido. O usuário precisa consultar novamente para ver a nova situação. Fechar, ocultar, mudar de seleção ou atualizar manualmente invalida a série anterior. A resposta tardia não reabre a auditoria.
- O prazo de 15 segundos conta desde o início da última leitura confirmada, ou da primeira solicitação enquanto pendente. A combinação de hora civil e relógio monotônico verifica o tempo transcorrido também ao retornar de uma suspensão. A série termina após uma falha, sem tentativa automática de recuperação.
- O intervalo e o prazo são parâmetros desta revisão. Uma mudança externa pode permanecer visível até a próxima verificação. Suspensão do sistema e bloqueio da thread da interface podem atrasar temporizadores. A verificação acrescenta leituras do projeto e registros normais de acesso do Guardian. Não executa tarefas, concede permissão, chama modelos nem gasta admissões de Dots.

## Verificação

- auditFreshness.test.ts acrescenta 12 verificações com relógio controlado. Incluem mudança de estado com recibo igual, saída da janela, perda de um evento com checkpoint igual, indisponibilidade, revogação, suspensão e respostas atrasadas.
- Em apps/desktop, `python -m py_compile smoke_native.py smoke_delegation_isolation.py` e `PYTHONPATH=.:../backend python /tmp/r21-check.py` retornaram 0. O segundo comando executou o auxiliar temporário em banco descartável. RAM simulada apenas na preparação local, pois a RAM efetiva estava indisponível. Dois projetos, seis recibos iniciais e 1.995 tarefas sintéticas canceladas de outro especialista. O gatilho SQLite manteve os 2.000 eventos mais recentes. A primeira execução perdeu apenas o evento inicial e seu recibo. O estado formal, as admissões, o checkpoint e o relatório do outro projeto permaneceram iguais. Integridade e chaves estrangeiras conferidas.
- Em /tmp/r20-ui, cópia parcial atualizada do desktop, `node_modules/.bin/tsc -p tsconfig.audit.json` e `node_modules/.bin/vitest run` retornaram 0. Foram 76 aprovações em oito arquivos. Delas, 24 são verificações temporárias em React e jsdom com IPC simulado. Os relatórios antes e depois da retenção vieram do banco de teste.
- smoke_native.py e smoke_delegation_isolation.py verificam no desktop descartável a mudança de checkpoint, a parada do Guardian e a saída de um evento com o painel aberto, sem clicar para atualizar. O ensaio de retenção ocorre após as verificações da fila original e usa somente tarefas terminais sintéticas do perfil de teste.

## Limites e continuidade

A leitura periódica limitada ao painel aberto substitui a leitura exclusivamente manual da R20. O encerramento da série interrompe a publicação e os temporizadores. Uma requisição já recebida pelo backend pode terminar. Não há serviço novo, persistência de recibos no cliente, migração ou mudança de backend. Sem alteração de Guardian, PQD-001, Launcher, instalação ativa ou ensaios externos. Sem merge ou deploy.

Para retornar à R20, reverter o commit desta revisão. A homologação no equipamento de destino continua separada. Próximo passo recomendado é medir o custo das leituras simultâneas e o crescimento da auditoria de acesso durante consultas prolongadas.
