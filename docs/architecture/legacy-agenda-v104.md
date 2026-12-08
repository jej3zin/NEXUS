# v104 — recuperação da Agenda legada

Base: candidato central v103 `640cb7b6244d2af7b294a9c6ec354e22bfef6669`. Origem histórica: PR #71 `cfe9b8fa3b3f07f3425daf85c7e97f1752655122`.

Restaurar arquivo inerte de lembretes e histórico, separado de agenda_collection, agenda_deliveries e scheduler. Importação manual de snapshot SQLite explícito; origem somente leitura; destino Foundation existente e compatível; transação única, deduplicação por ID e rejeição de conflito, tabela incompatível, views de origem, triggers inesperados e limites. O arquivo opcional mantém schema_version 13; backups SQLite incluem a tabela. Não ativar notificações nem transformar registros importados em eventos atuais. API autenticada e protegida por agenda.read, paginação por ID. A UI e o IPC serão reconciliados separadamente. Não desligar serviço antigo nem apagar dados/legado nesta etapa. Testes locais pendentes. Limites: 10.000 registros por tipo e 16 KiB por payload; nenhum certificado de migração do banco real.


## Reconciliação dos 17 arquivos históricos da #71

- Importador, API, testes e interface ausentes: restaurados em v104; R2 34/34, R3 100/100 e smoke com registros sintéticos.
- main.py, main.rs, AgendaPanel.tsx e system.rs: registro do router/IPC adaptado à arquitetura atual (IPC em workspace.rs, sem substituir comandos existentes).
- integration_credentials.py idêntico; teste histórico de link único/entrada completa presente em test_integrations.py.
- resources_api.py, test_resources.py e ResourcesPanel.tsx: cache GPU 5s, teste de revogação e suspensão de polling quando oculto já presentes; acrescentada revalidação de política ao publicar status.
- style.css: identidade DA-001 existente; retirado primeiro de dois blocos textualmente idênticos, preservado o último.
- README, guia e install-autostart.sh: adaptados ao modo independente explícito, mantendo controlador gerenciado separado; R4 42/42 com systemctl simulado.
- Não equivale à conclusão integral da PR histórica. Dados reais, scheduler de lembretes importados, tray, transição systemd real, retirada do legado e homologação final ainda exigem gates específicos. Não executar remoções ou implantação nesta auditoria.
