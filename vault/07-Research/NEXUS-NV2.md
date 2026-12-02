# NV2 — pesquisa comparativa e backlog de evolução

Data: 2026-12-01. Pedido explícito do fundador: comparar NEXUS inteiro (implementado e planejado) com três projetos e registrar tarefas com prefixo [NV2]. NV2 é identificador de backlog, não release ou geração NX.

Referências:
- https://github.com/Alishahryar1/free-claude-code (interoperabilidade, resiliência e eficiência de contexto; README declara AGPLv3, revisão de licença antes de reutilizar código).
- https://github.com/ggml-org/llama.cpp (MIT; inferência GGUF, hardware, cache, gramáticas e desempenho).
- https://github.com/anomalyco/opencode (MIT; Developer, sessões, modos de agentes e ferramentas).

## Tarefas criadas
| Issue | Implementação | Prioridade proposta |
|---|---|---|
| #88 | Gateway local interoperável de modelos e protocolos | P1 |
| #89 | Roteamento resiliente entre provedores autorizados | P1 |
| #90 | Contabilidade de tokens, quotas e orçamento por tarefa | P1 |
| #91 | Compactação semântica e otimização do contexto | P1 |
| #92 | Biblioteca GGUF e ciclo de vida de modelos locais | P1 |
| #93 | Aceleração adaptativa CPU, GPU Intel e offload híbrido | P1 |
| #94 | Gerenciamento de slots, KV cache e sessões de inferência | P2 |
| #95 | Geração estruturada por gramáticas e schemas | P1 |
| #96 | Benchmark de decodificação especulativa e presets de inferência | P2 |
| #97 | Sessões persistentes de desenvolvimento com retomada e ramificação | P1 |
| #98 | Indexação inteligente e navegação de código local | P1 |
| #99 | Instruções de projeto versionadas e workflows reutilizáveis | P2 |
| #100 | Orquestração de subagentes com modos de investigação e implementação | P1 |
| #101 | Checkpoints de edição com undo e redo verificáveis | P2 |
| #102 | CLI e integração IDE por protocolo de agentes local | P2 |

Roadmap mestre: https://github.com/jej3zin/NEXUS/issues/103. Cada issue tem escopo incremental, referências, dependências e critérios de aceitação. Prioridades propostas pelo assistente, não calendário aprovado.

## Direção
Consolidar dependências #64, #60, #86, #63 e #37; melhorar contratos de geração, orçamento/contexto e GGUF; fortalecer Developer, indexação e subagentes; otimizar cache e hardware com benchmarks; expandir interfaces opcionais. Antes de implementar, confirmar cobertura atual para evitar duplicar trabalho existente. Não fazer cópia indiscriminada de código externo, dependência obrigatória de nuvem, promessa de tokens gratuitos, bypass de cotas ou alteração de Guardian. Preservar DA-001 e excluir legado do escopo. Nenhuma issue concede autorização de merge, instalação ou implantação.
