# NEXUS Creative Intelligence — proposta v1.10.0

**Leitura por recorte:** o checklist inicial descreve a proposta ampla. A seção posterior “Roteiro de ideias implementado” registra um incremento determinístico de três perspectivas, sem geração por modelo, consulta de fontes ou persistência. A implementação desse recorte não homologa a proposta integral. O texto histórico abaixo permanece preservado.

## Objetivo
Produzir alternativas criativas e explorar hipóteses dentro de objetivos autorizados.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Geração diversificada de ideias com restrições
- [ ] Curiosidade contextual orientada por lacunas de conhecimento
- [ ] Exploração limitada por orçamento, prioridade e permissões
- [ ] Avaliação de novidade, viabilidade e evidência
- [ ] Revisão e integração com Research, Cognition e Learning
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #21 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/creative-intelligence-v1.10.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Não confundir criatividade com factualidade ou emoção; não explorar fontes ou executar experimentos sem autorização.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Fixtures de geração, avaliação de hipóteses, diversidade, limites de exploração e rejeição de dados não confiáveis.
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

## Roteiro de ideias implementado

A rota autenticada `POST /api/v1/cognition/ideation` e o painel Roteiro de
Ideias aceitam um objetivo de até 500 caracteres e até cinco restrições
de 200 caracteres. O Guardian exige `cognition.analyze`. A resposta apresenta
três perspectivas fixas para exploração humana: simplificar, recombinar
recursos e inverter uma premissa. Cada perspectiva traz uma pergunta e
um critério de revisão.

Este recorte organiza a sessão de ideação sem gravar o objetivo, chamar
modelos ou consultar fontes. Geração de ideias pelo modelo, avaliação de
novidade e integração com pesquisa e aprendizado continuam pendentes.
