# NEXUS Advanced Memory & Retrieval — proposta v1.6.0

## Objetivo
Completar a memória híbrida, recuperação relacional e integração bidirecional com Obsidian.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Entidades, relações, proveniência e grafo de conhecimento
- [ ] Índice vetorial local reconstruível e busca híbrida textual/semântica/relacional
- [ ] Memórias episódica, semântica, pessoal, operacional e arquivada
- [ ] Sincronização Markdown/Obsidian com conflitos e versões
- [ ] Consolidação, deduplicação, retenção, esquecimento adaptativo e exclusão autorizada
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #17 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/advanced-memory-v1.6.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Preservar decisões aprovadas; não apagar automaticamente conhecimento antigo; excluir cópias e índices conforme autorização; dados locais.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Persistência, reconstrução do índice, edição externa, conflitos, exclusão e migração/rollback.
- [ ] Testes unitários, integração, segurança e regressão.
- [ ] Smoke test controlado no Linux alvo, quando aplicável.
- [ ] CI verde no HEAD final, com SHA e links dos resultados.

Nenhum teste funcional executado nesta proposta.

## Critérios de aceitação e merge
- [ ] Escopo aprovado e funcionalidades comprovadas ponta a ponta.
- [ ] Casos negativos e limites de segurança validados.
- [ ] Dependências mescladas, revisão concluída, CI verde e ausência de conflitos ou bloqueios críticos.
- [ ] Aprovação para merge.

## Estado
Rascunho — proposta pós-MVP; implementação pendente.

## Implementação inicial
Metadados aditivos, memória canônica existente sem alteração de conteúdo ou migração destrutiva. Camadas episódica, semântica, pessoal, operacional, procedural e arquivada; registros antigos permanecem não classificados. Revisão monotônica de metadados, confirmação e controle otimista. Proteção de arquivamento de registros fixados ou originados de aprendizado aprovado; não modifica política de exclusão da API legada nesta etapa. Grafo local de relações explícitas entre memórias com proveniência fornecida, não inferência factual; limpeza transacional de metadados e relações ao excluir memória pela tabela original. Busca lexical e expansão relacional de um salto sobre até 500 registros recentes; não é ainda busca vetorial. Arquivados são omitidos apenas da busca avançada por padrão; demais consumidores legados não mudam. Revisão por data UTC e duplicatas exatas (até 500 registros) são sugestões, sem exclusão automática. Limites 2.000 metadados e 2.000 relações. Integração vetorial, sincronização Obsidian, proteção de exclusão legada, resolução de conflitos e validação integral permanecem pendentes. Sem merge.
