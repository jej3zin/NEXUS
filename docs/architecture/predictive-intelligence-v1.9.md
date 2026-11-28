# NEXUS Predictive Intelligence — proposta v1.9.0

## Objetivo
Antecipar problemas e avaliar cenários por previsões probabilísticas e consciência situacional autorizada.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Registro de sinais observáveis, fontes e horizonte temporal
- [ ] Estimativas probabilísticas, cenários alternativos e intervalos de incerteza
- [ ] Detecção de mudanças e alertas de risco com limites
- [ ] Avaliação retrospectiva, calibração e revisão de previsões
- [ ] Integração com recursos, projetos e planejamento
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #20 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/predictive-intelligence-v1.9.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Sem vigilância invasiva; coleta consentida e mínima; nenhuma previsão concede autorização para agir.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Backtests sem vazamento temporal, sinais incompletos, falsos alarmes, calibração e revogação de fontes.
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
