# R19 — falha e recuperação da auditoria no desktop

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master. Base confirmada R18 em 5b2fc943533e65e94f83db9d35b0659df9abdfc2. SHA candidato e resultados do CI registrados na PR. Preservadas #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Comportamento

Na R18, o painel já retirava os registros ao atualizar e era desmontado na troca de seleção. O desktop convertia indisponibilidade e recusa de acesso na mesma mensagem. Não era possível fechar uma consulta pendente.

- apps/desktop/src-tauri/src/agents.rs distingue HTTP 401 e 403 de HTTP 503 somente na leitura de delegações. Nenhum corpo de erro segue para o painel.
- apps/desktop/src/DelegationHistory.tsx identifica cada pedido em memória. Fechar a auditoria, ocultar o documento ou desmontar a seleção invalida a leitura. O retorno de um pedido descartado não publica dados, dispara aviso ao projeto nem encerra o indicador de uma leitura mais recente. O horário e o relatório são substituídos em conjunto. A falha do pedido atual continua invalidando as recomendações do projeto até atualização do próprio projeto.
- apps/desktop/smoke_native.py amplia o modo --project-recovery. Com um recibo formal já conferido no perfil temporário, verifica a remoção dos dados durante o bloqueio exclusivo de SQLite, a indicação de indisponibilidade, a recusa durante a parada do Guardian de teste e a nova consulta após retomada. Também fecha a auditoria com uma leitura pendente. Compara o relatório final, as tentativas e a fila. O teste usa o backend do próprio perfil descartável, em porta previamente verificada.
- Este checkpoint registra o escopo e os limites da revisão.

## Evidências locais

Cópia parcial do desktop conferida com a base. Node 24.24.0, Vitest 4.1.12. Ambiente temporário em /tmp/r19-ui, sem alterar dependências do repositório. Comandos e resultados com saída 0.

- Em apps/desktop, `python -m py_compile smoke_native.py`.
- Na cópia, `npm install --ignore-scripts --no-save --no-package-lock --no-audit --no-fund --fetch-retries 1 jsdom@26.1.0`. Aviso de dependência transitiva obsoleta.
- `node_modules/.bin/tsc -p tsconfig.audit.json` com a configuração do desktop limitada aos testes presentes, ProjectsPanel e importações transitivas.
- `node_modules/.bin/vitest run` com 37 aprovações em seis arquivos. Nova execução com oito ensaios temporários de React em jsdom, 45 aprovações no total. A primeira execução ampliada falhou em seis casos porque a tarefa sintética concluída não tinha campo de integridade. A amostra foi corrigida para no_handoff sem alterar a validação do produto.

Os oito ensaios adicionais usaram IPC simulado para forçar respostas fora de ordem, erros, troca de seleção, fechamento e ocultação. Ficam fora das dependências permanentes. O teste nativo versionado e a compilação completa dependem do CI.

## Limites e continuidade

A leitura segue sob demanda. A tela aberta não recebe notificação instantânea de uma revogação externa. A próxima consulta revalida o acesso. A retomada não restaura o relatório anterior. Fechar descarta a resposta no desktop e não interrompe a requisição já recebida pelo backend. Nenhum comando novo, repetição automática ou mudança de política.

Sem alterações de Launcher, Guardian, PQD-001, esquema, instalação ativa ou ensaio externo. Sem merge ou deploy. Para reverter a R19, reverter o commit da revisão com seus três arquivos do desktop e este registro. Próxima verificação sugerida nas consultas individuais de Sinergia e de Dots, alternando seleções durante leituras pendentes. Homologação física separada do CI.
