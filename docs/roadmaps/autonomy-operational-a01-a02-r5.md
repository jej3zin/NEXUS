# Autonomia operacional A01/A02 R5 — consulta de delegações no desktop

31/12/2026, Brasília. PR #167, feature/operational-autonomy-a01-a02-r1, base R4 c5ad96de45501b4a7529863c1310deab88748139. PR #166 preservada.

## Uso

- Em Workspace, abra um projeto e escolha **Consultar delegações** antes do histórico recente. Expanda uma tarefa formal ou execução consultiva para conferir eventos, fontes, tentativas e o recibo disponível. Falhas e históricos incompletos abrem em destaque.
- Na central de especialistas, selecione uma transferência em Sinergia para consultar a tarefa formal. Em Tarefas do especialista, selecione um Dot ligado ao projeto para consultar aquela execução.
- **Atualizar auditoria** faz nova leitura. A hora indica a consulta local. Fechar ou mudar de seleção descarta os registros da tela. Mudanças externas podem acontecer entre consultas. Reabra o projeto se o checkpoint divergir.

## Contrato e testes

O comando backend_projects ganhou somente GET de delegations com chave e objeto vazios. A consulta exige as permissões da R4. A interface filtra o relatório do projeto na memória por tarefa, especialista e estado, incluindo UUID de execução e checkpoint original para Dot. Nenhum armazenamento local novo, execução implícita ou promoção de resultado. Os limites de retenção e de comparação SHA-256 da R4 continuam válidos.

Validação isolada em cópia parcial. TypeScript estrito no módulo, testes e painel de projetos, Vitest (6 casos), Vite e python -m py_compile smoke_native.py retornaram 0. Chromium local sem binário utilizável. Teste React em jsdom com respostas geradas pelas fixtures SQLite da R4 e ponte simulada retornou 0 para respostas invertidas, seleção, recibos e fechamento. O smoke nativo acrescentado cobre consulta sem consumo de tentativa e retirada do registro após mudança externa do checkpoint.

Próximo passo é conferir CI integral no SHA publicado e homologação física posterior sob autorização. Sem mudança de Guardian, PQD-001, Launcher, esquema ou instalação ativa. Reversão por Git do commit R5. Sem merge ou deploy.
