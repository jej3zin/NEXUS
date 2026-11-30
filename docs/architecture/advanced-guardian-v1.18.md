# NEXUS Advanced Guardian — proposta v1.18.0

## Objetivo
Aprimorar proteção defensiva, privacidade, criptografia e permissões granulares do sistema.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Políticas por identidade, ferramenta, recurso, duração e risco
- [ ] Gestão segura de credenciais e chaves com rotação e revogação
- [ ] Proteção de dados em repouso e trânsito conforme modelo de ameaça
- [ ] Validação de entradas, integridade, isolamento e proteção contra conteúdo malicioso
- [ ] Auditoria rastreável, análise defensiva de vulnerabilidades e testes de segurança
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #29 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/advanced-guardian-v1.18.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Somente sistemas autorizados; negar por padrão, impedir escalada, não registrar segredos, manter stop independente e evitar operações ofensivas autônomas.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Testes de negação, revogação, vazamento, corrupção, isolamento, rotação de chaves e recuperação.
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

## Auditoria com filtros

O painel Guardian filtra eventos por decisão e ação exata. A API de auditoria
local continua exigindo autenticação e `guardian.read`. Os filtros são
aplicados antes do limite, para localizar decisões antigas mesmo entre
eventos recentes de outros tipos. As políticas e permissões não mudam.
Criptografia, rotação de chaves e políticas granulares seguem pendentes.

**Carregar eventos anteriores** percorre a auditoria com os filtros
aplicados, em lotes de até 100 registros. A API usa o identificador
mais antigo já exibido como limite exclusivo, mantendo a ordem mesmo
quando novos eventos chegam. Uma falha na consulta da auditoria é
exibida separadamente do estado de bloqueio.

Se a parada bloquear o processo mas o Guardian não conseguir confirmar
a gravação no SQLite nem no marcador de parada, a API retorna HTTP 503
com um código específico. O desktop distingue esse estado de uma falha
de comunicação e mantém o aviso até uma nova parada confirmada ou uma
retomada confirmada.

**Política de permissões** mostra a regra configurada e o efeito do
estado de bloqueio no momento da consulta. A visão exige autenticação
local e `guardian.read`. Ela omite credenciais, escopos e aprovações
individuais. Consultar a política não concede acesso nem altera regras.
