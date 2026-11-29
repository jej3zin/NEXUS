# NEXUS Advanced Autonomy — proposta v1.12.0

## Objetivo
Aprimorar iniciativa contextual, submetas autorizadas e propostas de melhoria supervisionadas.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Níveis de autonomia por tarefa, risco, duração e orçamento
- [ ] Iniciativas proporcionais aos objetivos explícitos e sugestões de submetas
- [ ] Avaliação prévia de efeitos, permissões e necessidade de aprovação
- [ ] Propostas de melhorias testadas em ambiente isolado e aprovadas antes da aplicação
- [ ] Versionamento, revisão e rollback de configurações autorizadas; parada independente
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #23 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/advanced-autonomy-v1.12.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Sem automodificação irrestrita, autoproliferação, escalada de privilégios, alteração autônoma de objetivos principais ou resistência a desligamento; sem execução contínua por padrão.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Testes de limites de autonomia, alterações proibidas, revogação, aprovação, sandbox e rollback.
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

## Revisão de proposta implementada

O painel Revisão de proposta consulta a rota autenticada
`POST /api/v1/projects/autonomy-preview` com a permissão `projects.read`.
A entrada consiste em um objetivo, um orçamento de até 120 minutos e até
três etapas distintas de revisão, documentação ou verificação. A prévia
compara o total estimado com o orçamento informado e apresenta uma pergunta
por etapa para revisão humana.

A API rejeita categorias e campos desconhecidos. O cálculo usa apenas o
conteúdo fornecido, sem criar projetos, iniciar tarefas ou gravar a proposta.
Orçamentos de execução, iniciativas, isolamento e rollback continuam pendentes.

## Histórico de revisão

A rota local autenticada `/api/v1/projects/autonomy-review` consulta a
última revisão com `projects.read` e registra ou restaura uma versão com
`projects.propose` e confirmação explícita. O SQLite guarda até 50 versões,
sem sobrescrever as antigas. Restaurar uma versão anterior grava uma nova
revisão. Propostas acima do orçamento e revisões desatualizadas são
recusadas. Registrar ou restaurar uma proposta não cria nem inicia tarefas.
