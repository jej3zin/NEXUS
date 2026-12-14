# Matriz de disposicao do legado - Foundation V1

Baseline homologado: `de973ba35963dae8ddc26e722188da3709104aae`.

Referencias: issues #54 e #71; PQD-001.

A classificacao registra destinos tecnicos e testes relacionados.
Nao certifica equivalencia individual de todos os casos historicos.

## Evidencias

- R33: validacao confiavel, smoke nativo e pacote aprovados.
- R34: pacote de 247 MB integro, sem diretorio app/.
- R35: porta 8000 sem listener; backup SQLite integro.
- Branch de recuperacao: release/v1-validated-r33.

## Matriz por arquivo

| Arquivo | Disposicao | Destino | Evidencia relacionada |
| --- | --- | --- | --- |
| `app/backend/agent_lifecycle.py` | Revisão residual | AgentTasks, ProjectStore, AdvancedMemory | test_agents.py, test_projects.py, test_advanced_memory.py |
| `app/backend/agent_worker.py` | Revisão residual | AgentTasks, ProjectStore, AdvancedMemory | test_agents.py, test_projects.py, test_advanced_memory.py |
| `app/backend/agents/__init__.py` | Runtime substituido | nexus/main.py, local_credentials.py, Guardian | test_health.py, test_http_integration.py, test_local_credentials.py |
| `app/backend/agents/archivist.py` | Revisão residual | AgentTasks, ProjectStore, AdvancedMemory | test_agents.py, test_projects.py, test_advanced_memory.py |
| `app/backend/agents/executor.py` | Adaptado | agent_tools.py, agent_planning.py, projects.py, Guardian | test_agent_tools.py, test_agent_planning.py, test_projects.py, test_guardian.py |
| `app/backend/agents/planner.py` | Adaptado | agent_tools.py, agent_planning.py, projects.py, Guardian | test_agent_tools.py, test_agent_planning.py, test_projects.py, test_guardian.py |
| `app/backend/agents/tool_policy.py` | Adaptado | agent_tools.py, agent_planning.py, projects.py, Guardian | test_agent_tools.py, test_agent_planning.py, test_projects.py, test_guardian.py |
| `app/backend/auth.py` | Runtime substituido | nexus/main.py, local_credentials.py, Guardian | test_health.py, test_http_integration.py, test_local_credentials.py |
| `app/backend/developer_engine.py` | Adaptado | developer_patch.py, developer_conflicts.py, developer_source_controller.py | test_developer_patch.py, test_developer_conflicts.py, test_developer_source_controller.py |
| `app/backend/intelligence_engine.py` | Adaptado | advanced_memory.py, memory_graph.py, memory_vectors.py, semantic.py | test_advanced_memory.py, test_memory_graph.py, test_memory_extensions.py |
| `app/backend/knowledge_engine.py` | Adaptado | advanced_memory.py, memory_graph.py, memory_vectors.py, semantic.py | test_advanced_memory.py, test_memory_graph.py, test_memory_extensions.py |
| `app/backend/main.py` | Runtime substituido | nexus/main.py, local_credentials.py, Guardian | test_health.py, test_http_integration.py, test_local_credentials.py |
| `app/backend/maintenance.py` | Adaptado | maintenance_check.py, maintenance_plan.py, linux_diagnostics.py, resources.py | test_maintenance_check.py, test_maintenance_plan.py, test_linux_diagnostics.py, test_resources.py |
| `app/backend/retrieval_engine.py` | Adaptado | advanced_memory.py, memory_graph.py, memory_vectors.py, semantic.py | test_advanced_memory.py, test_memory_graph.py, test_memory_extensions.py |
| `app/backend/scheduler.py` | Adaptado | agenda_scheduler.py, agenda_events.py, daily_journal.py | test_agenda_reminders.py, test_agenda_import.py, test_daily_journal.py |
| `app/backend/shared_intelligence.py` | Adaptado | agent_tools.py, agent_planning.py, projects.py, Guardian | test_agent_tools.py, test_agent_planning.py, test_projects.py, test_guardian.py |
| `app/backend/system_inventory.py` | Adaptado | maintenance_check.py, maintenance_plan.py, linux_diagnostics.py, resources.py | test_maintenance_check.py, test_maintenance_plan.py, test_linux_diagnostics.py, test_resources.py |
| `app/backend/test_agent_lifecycle.py` | Regressao mapeada | Suite oficial Foundation | test_agents.py, test_projects.py |
| `app/backend/test_agent_worker.py` | Regressao mapeada | Suite oficial Foundation | test_agents_persistence.py, test_projects.py |
| `app/backend/test_auth_storage.py` | Regressao mapeada | Suite oficial Foundation | test_local_credentials.py, test_guardian_storage.py |
| `app/backend/test_chat_memory_context.py` | Regressao mapeada | Suite oficial Foundation | test_intelligence.py, test_memory_extensions.py |
| `app/backend/test_developer_engine.py` | Regressao mapeada | Suite oficial Foundation | test_developer_patch.py, test_developer_conflicts.py |
| `app/backend/test_executor_security.py` | Regressao mapeada | Suite oficial Foundation | test_agent_tools.py, test_guardian.py |
| `app/backend/test_executor_task_recommendations.py` | Regressao mapeada | Suite oficial Foundation | test_agent_tools.py, test_agent_planning.py |
| `app/backend/test_intelligence.py` | Demonstracao substituida | Testes de inteligencia com provedores simulados | test_intelligence.py, test_compatible_workflows.py |
| `app/backend/test_local_api_boundary.py` | Regressao mapeada | Suite oficial Foundation | test_http_integration.py, test_health.py |
| `app/backend/test_maintenance.py` | Regressao mapeada | Suite oficial Foundation | test_maintenance_check.py, test_linux_diagnostics.py |
| `app/backend/test_planner_recommendations.py` | Regressao mapeada | Suite oficial Foundation | test_agent_planning.py, test_project_planning.py |
| `app/backend/test_scheduler.py` | Regressao mapeada | Suite oficial Foundation | test_agenda_reminders.py, test_daily_journal.py |
| `app/backend/test_shared_intelligence.py` | Regressao mapeada | Suite oficial Foundation | test_agents.py, test_agent_constellation.py |
| `app/backend/test_web_intelligence.py` | Regressao mapeada | Suite oficial Foundation | test_research.py, test_research_transport.py |
| `app/backend/test_workspace.py` | Regressao mapeada | Suite oficial Foundation | test_workspace_api.py, test_workspace_collections.py |
| `app/backend/vector_engine.py` | Adaptado | advanced_memory.py, memory_graph.py, memory_vectors.py, semantic.py | test_advanced_memory.py, test_memory_graph.py, test_memory_extensions.py |
| `app/backend/web_intelligence.py` | Adaptado com restricoes | research.py, research_api.py, knowledge_retrieval.py | test_research.py, test_research_transport.py, test_knowledge_retrieval.py |
| `app/backend/workspace.py` | Adaptado | workspace_collections.py, workspace_api.py, WorkspaceNotesPanel | test_workspace_collections.py, test_workspace_api.py, smoke_native.py |
| `app/frontend/README-desktop.md` | Referencia historica | API Foundation 8765, IPC autenticado e guias atuais | test_http_integration.py, smoke nativo R33 |
| `app/frontend/index.html` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |
| `app/frontend/package-lock.json` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |
| `app/frontend/package.json` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |
| `app/frontend/src-tauri/Cargo.lock` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |
| `app/frontend/src-tauri/Cargo.toml` | Ponte substituida | Tauri Foundation, IPC local, lifecycle.rs e tray.rs | Cargo, smoke nativo R33, lifecycle R16 |
| `app/frontend/src-tauri/build.rs` | Ponte substituida | Tauri Foundation, IPC local, lifecycle.rs e tray.rs | Cargo, smoke nativo R33, lifecycle R16 |
| `app/frontend/src-tauri/capabilities/default.json` | Ponte substituida | Tauri Foundation, IPC local, lifecycle.rs e tray.rs | Cargo, smoke nativo R33, lifecycle R16 |
| `app/frontend/src-tauri/gen/schemas/acl-manifests.json` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |
| `app/frontend/src-tauri/gen/schemas/capabilities.json` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |
| `app/frontend/src-tauri/gen/schemas/desktop-schema.json` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |
| `app/frontend/src-tauri/gen/schemas/linux-schema.json` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |
| `app/frontend/src-tauri/icons/icon.png` | Referencia visual | Identidade oficial do Foundation | Validacao visual definitiva dos icones pendente |
| `app/frontend/src-tauri/icons/icon.svg` | Referencia visual | Identidade oficial do Foundation | Validacao visual definitiva dos icones pendente |
| `app/frontend/src-tauri/src/lib.rs` | Ponte substituida | Tauri Foundation, IPC local, lifecycle.rs e tray.rs | Cargo, smoke nativo R33, lifecycle R16 |
| `app/frontend/src-tauri/src/main.rs` | Ponte substituida | Tauri Foundation, IPC local, lifecycle.rs e tray.rs | Cargo, smoke nativo R33, lifecycle R16 |
| `app/frontend/src-tauri/tauri.conf.json` | Ponte substituida | Tauri Foundation, IPC local, lifecycle.rs e tray.rs | Cargo, smoke nativo R33, lifecycle R16 |
| `app/frontend/src/App.tsx` | Interface substituida | apps/desktop/src/main.tsx, style.css e paineis oficiais | Vitest e smoke nativo R33 |
| `app/frontend/src/api.ts` | Referencia historica | API Foundation 8765, IPC autenticado e guias atuais | test_http_integration.py, smoke nativo R33 |
| `app/frontend/src/main.tsx` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |
| `app/frontend/src/styles.css` | Interface substituida | apps/desktop/src/main.tsx, style.css e paineis oficiais | Vitest e smoke nativo R33 |
| `app/frontend/src/vite-env.d.ts` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |
| `app/frontend/tsconfig.json` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |
| `app/frontend/vite.config.ts` | Toolchain substituida | Toolchain e lockfiles oficiais de apps/desktop | Instalacao offline e build R33 |

## Pendencias antes da retirada

- Revisar prioridade, reservas e recuperacao de tarefas.
- Comparar arquivamento automatico legado com revisao supervisionada.
- Verificar identidade visual oficial.
- Confirmar disposicao dos dados nao importados.
- Revisar equivalencia dos cenarios historicos relevantes.
- Testar instalacao e rollback do candidato definitivo.
- Obter autorizacao explicita para retirada.

Nenhum arquivo legado ou dado pessoal foi removido nesta etapa.
Os testes prolongados de 8h e 72h permanecem adiados.

## R37 - Revisao residual de agentes e memoria

- Recuperacao de tarefas interrompidas: validada.
- Dependencias e aceite de resultados: validados.
- Reivindicacao concorrente exclusiva: validada.
- Revogacao e controle dos agentes: validados.
- Revisao, duplicatas e protecao de memorias: validadas.

A arquitetura atual substitui a fila e o worker legados
por tarefas supervisionadas, projetos e revisao de memoria.

Diferencas que exigem aceite do proprietario:

- Nao restaurar o worker legado de tres segundos.
- Nao restaurar a reserva antiga por heartbeat de 120 segundos.
- A prioridade numerica da fila antiga nao foi portada.
- A analise automatica de pares do Archivist legado nao
  constitui paridade integral com AdvancedMemory.

Nenhum desses comportamentos deve ser declarado implementado
quando apenas substituido ou parcialmente equivalente.

A retirada do legado continua condicionada ao aceite.

## R39 - Retirada autorizada

- Aceite do proprietario recebido em 14/12/2026.
- Substituicao do worker legado pela arquitetura supervisionada.
- Prioridade numerica e evolucao do Archivist permanecem melhorias futuras.
- Remocao limitada aos 59 arquivos versionados do legado.
- Historico Git, backups e bancos de dados preservados.
- R38: 146 testes aprovados.
- Icones originais oficiais indisponiveis; identidade visual final pendente.
- Testes de instalacao e rollback do candidato definitivo pendentes.
- Homologacao integrada obrigatoria antes da publicacao.

A retirada do codigo nao equivale a exclusao de dados.
