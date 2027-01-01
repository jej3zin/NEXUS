# R20 — isolamento dos recibos em Sinergia e Dots

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master. Base R19 ecc0c743cdb6d9a670e959c48aa27adae3068579. SHA candidato e conferência do CI na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Diagnóstico e alteração

O filtro da R19 já conferia projeto, tarefa, especialista, estado e, para o Dot, execução e checkpoint original. O resultado individual ainda carregava saldos e diagnósticos do projeto inteiro. O descarte do consolidado removia também o aviso de inconsistência e permitia apresentar medições contestadas. A seleção de uma linha ausente podia voltar quando a linha reaparecia.

- Em apps/desktop/src/delegations.ts e DelegationHistory.tsx, a validação integral precede a seleção. A vista individual recebe uma única entrada, sem totais, saldos ou contagens globais. Uma inconsistência de auditoria mantém o aviso e oculta as medições do Dot. O recibo de conclusão continua sujeito às próprias validações. Uma tarefa formal com identificador de execução consultiva é rejeitada.
- AgentPanel.tsx e AgentControlsPanel.tsx descartam a seleção ao trocar de especialista, sair da área ou perder a linha no histórico. O identificador de leitura da R19 protege contra retornos fora de ordem.
- delegations.test.ts acrescenta três regressões. apps/desktop/smoke_delegation_isolation.py e smoke_native.py ampliam o ensaio nativo --project-recovery. Antes da inicialização, em banco novo do perfil temporário, são criados dois projetos com as mesmas chaves e os mesmos especialistas. Cada projeto contém dois resultados formais do mecanismo fixo e uma conclusão de Dot sintética. São seis recibos distintos. O teste compara os códigos presentes no DOM, inclusive nas seções recolhidas, e confere a fila e os relatórios após as consultas.

## Evidências locais

Cópia parcial do desktop e backend. Arquivos alterados existentes conferidos com a base. Node 24, Vitest 4.1.12. Dependências temporárias fora do projeto, sem alteração do manifesto.

- Em apps/desktop, `python -m py_compile smoke_native.py smoke_delegation_isolation.py` retornou 0.
- A criação local dos projetos recusou a primeira tentativa por RAM efetiva desconhecida. No ensaio temporário `PYTHONPATH=.:../backend python /tmp/r20-check.py`, uma amostra simulada de 4 GiB foi usada apenas durante a preparação. Saída 0. SQLite real reaberto com dois repasses, dois Dots e seis recibos diferentes. O ensaio nativo versionado mantém a admissão normal de recursos.
- Na cópia /tmp/r20-ui, `node_modules/.bin/tsc -p tsconfig.audit.json` com escopo dos painéis e testes locais retornou 0. `node_modules/.bin/vitest run` retornou 0 com 40 aprovações nos seis arquivos do repositório disponíveis. O primeiro caso novo usava limite em fração de segundo, corrigido na amostra para respeitar o contrato.
- Com 18 ensaios adicionais em React StrictMode e jsdom, 58 aprovações, saída 0. Foram exercitadas as seis ordens de resolução de três consultas A → B → A em cada painel, remoção e retorno das linhas, troca de especialista e rejeição tardia. Os ensaios usaram os relatórios gerados no banco temporário e IPC simulado. Uma folha de estilos ausente foi recuperada da base e o auxiliar de promessas foi adaptado ao alvo ES2022. Sem nova dependência permanente.

## Limites e retorno

O backend continua exigindo as permissões da R4 e enviando o relatório do projeto ao desktop autorizado. A separação acontece na interface. A consulta segue sob demanda. A simulação não comprova execução de modelo, homologação física ou monitoramento contínuo de revogações. Sem mudanças de Guardian, PQD-001, Launcher, instalação ativa, esquema ou ensaios externos. Sem merge ou deploy.

Para retornar à R19, reverter o commit da revisão, incluindo este registro e o módulo de ensaio. Sem migração. Próximo passo sugerido é verificar mudanças de estado e retenção durante a consulta de uma mesma execução, com o painel aberto.
