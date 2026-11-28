# NEXUS Model Router — proposta v1.7.0

## Objetivo
Selecionar e carregar modelos locais conforme tarefa, recursos e qualidade.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Contratos de provedores LLM e embeddings substituíveis
- [ ] Catálogo de modelos e capacidades, quantização e contexto
- [ ] Roteamento por precisão, latência, RAM/VRAM e política de privacidade
- [ ] Carregamento sob demanda, concorrência e fallback seguro
- [ ] Benchmark no hardware alvo e troca de modelo sem perda de dados
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #18 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/model-router-v1.7.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Provedor remoto somente mediante autorização explícita; não baixar ou instalar modelos sem controle; evitar OOM.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Mocks de provedores, indisponibilidade, troca de modelo, admissão VRAM e benchmark Linux.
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
