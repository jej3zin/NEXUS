# NEXUS Linux Execution Engine — proposta v1.8.0

## Objetivo
Realizar operações Linux autorizadas por ferramentas estruturadas e isoladas.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Inventário de capacidades e ferramentas de arquivos, processos e aplicativos
- [ ] Contratos de argumentos, diretórios permitidos e operações somente leitura por padrão
- [ ] Execução mediada pelo Guardian com aprovação proporcional ao risco
- [ ] Sandbox Linux, limites de recursos, timeout e cancelamento
- [ ] Prévia de alterações, confirmação de ações críticas, registro de resultados e recuperação
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #19 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/linux-execution-v1.8.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Sem shell arbitrário, sudo automático ou acesso irrestrito; bloquear caminhos fora do escopo e não repetir operações irreversíveis.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Testes em diretórios temporários, travessia de caminhos/symlinks, isolamento, negação, timeout e efeitos duplicados.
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
