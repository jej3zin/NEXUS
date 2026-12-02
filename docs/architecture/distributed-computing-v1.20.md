# NEXUS Distributed Computing — proposta v1.20.0

## Objetivo
Distribuir processamento entre dispositivos e recursos computacionais autorizados.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Inventário de CPU, GPU, NPU e capacidades de nós autorizados
- [ ] Agendamento de trabalhos por recursos, custo e política local-first
- [ ] Identidade e autenticação de nós, comunicação criptografada
- [ ] Limites de concorrência, transferência mínima de dados, cancelamento e quotas
- [ ] Recuperação de falhas, compatibilidade de modelos e benchmarks controlados
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #31 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/distributed-computing-v1.20.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Nenhum nó recebe acesso implícito a dados ou comandos; sem descoberta invasiva, instalação remota automática, propagação ou uso de recursos sem consentimento.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Simulação de nós heterogêneos, perda de conexão, revogação, dados inválidos, limites e recuperação sem duplicação.
- [ ] Testes unitários, integração, segurança e regressão.
- [ ] Smoke test controlado no ambiente alvo, quando aplicável.
- [ ] CI verde no HEAD final, com SHA e links dos resultados.

Nenhum teste funcional executado nesta proposta.

## Critérios de aceitação e merge
- [ ] Escopo aprovado e funcionalidades comprovadas ponta a ponta.
- [ ] Casos negativos e limites de segurança validados.
- [ ] Dependências mescladas, revisão concluída, CI verde e ausência de conflitos ou bloqueios críticos.
- [ ] Aprovação para merge.

## Estado
Rascunho — proposta pós-MVP; implementação pendente.

## Simulação de alocação local

Em **Monitor → Planejamento de computação**, informe requisitos de CPU,
RAM e VRAM e simule a escolha de um nó. O Foundation prioriza o dispositivo
local com as métricas do Monitor. Para VRAM, considera a maior capacidade
livre de uma única GPU detectada. Capacidade desconhecida não atende a
um requisito positivo. Até 20 perfis de outros nós podem ser declarados
manualmente e entram na simulação somente quando selecionados.
Se mais de um perfil atender, vale a ordem do cadastro.

Perfis são estimativas locais e não contêm endereços ou credenciais.
A simulação só sugere um nó. Conexão, autenticação de nós, reserva de
capacidade e execução de trabalhos são etapas pendentes.

O resultado mostra o horário da simulação e explica cada exclusão. Os
requisitos insuficientes exibem os valores exigidos e disponíveis.
Métricas desconhecidas e perfis fora da simulação aparecem separadamente.
