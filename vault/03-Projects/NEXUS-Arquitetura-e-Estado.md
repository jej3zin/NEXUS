# Arquitetura e estado do NEXUS Foundation

Snapshot de referência: 2026-12-01, master observado em ec3a4b5eb96bf1c7d8bd869c977b86d787b0b345. Não é status em tempo real. A árvore e a documentação foram examinadas na análise NV2, não todos os arquivos de todas as branches.

## Arquitetura
Desktop Tauri 2/Rust + React/TypeScript/Vite; backend modular Python/FastAPI; SQLite para estado transacional, FTS5 e índices semânticos locais/reconstruíveis; Markdown para narrativa portável. Ollama como integração inicial; llama.cpp/LocalAI e outros adaptadores substituíveis. Comunicação local autenticada, contratos versionados, eventos, logs, permissões, orçamento, cancelamento e auditoria. O frontend não é fronteira de segurança. Módulos e agentes não acessam dados fora da autorização.

## Estado em master
- Core, Guardian, memória CRUD, busca, chat local, aprendizado supervisionado, agentes e Skills, recursos, pesquisa, integrações, cognição/metacognição, planejamento, memória avançada, Model Router inicial, diagnósticos Linux, projetos, criatividade e backtest possuem módulos/recortes e testes.
- Design e UX espectral, controles de agentes, grafo, identidade/avatar, timeline e outras telas têm incrementos integrados. Existência de módulo não implica aceitação completa de seu roadmap.
- README oficial separa Foundation (`apps/`) de legado (`app/`); não excluir nem expandir legado sem decisão específica. Inventário/reaproveitamento #54, transição #71.

## Trabalho em andamento na data
- #60 / #47: Developer local, Git, issues, revisões, builds, releases, sandbox; integrar validações pendentes e não depender de GitHub.
- #64: contratos de provedores, geração/embeddings, Ollama/llama.cpp/LocalAI, fallback delimitado, integração de chat/agentes/Planner; não confundir branch aberta com master.
- #63 / #62: CI local, atualização e migração de validações; aprovações, evidências e rollback necessários.
- #39 / #86: autodesenvolvimento supervisionado e migração para Foundation; não integrar as duas de maneira independente.
- #82: correção de timeout estratégico. #87: fluxos funcionais UX e validação nativa. #83: sincronização de design oficial global.
- #40: isolamento de plugins de terceiros; #43: validação nativa.
- #76–80: base compartilhada, impressão espectral/linhagem/selo, Atlas, Gênese e Motor Econômico; escopo econômico não autoriza transações.

## Roadmap existente
#27 Workspace, #28 Agenda, #29 Maintenance, #30 Guardian avançado, #31 perfis, #32 computação distribuída, #33 federação, #34 multiplataforma/dispositivos, #35 robótica, #36 registro de tecnologia, #37 adaptadores, #38 benchmarks, #39/#86 autodesenvolvimento. #53 Neural Lab/MEE. Voz/visão e demais módulos já integrados parcialmente continuam sujeitos a critérios de aceitação. #88–103 formam backlog NV2, não versão lançada.

## Critérios de conclusão
Escopo funcional aprovado; revisão de arquitetura e licenças; testes unitários, integração, negativos e nativos quando necessários; CI/evidência vinculada ao SHA; segurança fail-closed, migração de banco, recuperação, documentação e UX oficial. Relatar bloqueios. Não converter uma PR fechada em alegação de implementação integral sem confirmar merge e cobertura real.
