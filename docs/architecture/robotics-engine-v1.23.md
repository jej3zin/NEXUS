# NEXUS Robotics Engine — proposta v1.23.0

## Objetivo
Integrar robótica supervisionada e atuadores autorizados, com segurança física independente da IA.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Contratos de dispositivos, sensores e comandos permitidos
- [ ] Simulação e validação de movimentos antes de qualquer atuação física
- [ ] Limites físicos de velocidade, força, área e duração definidos por responsáveis técnicos
- [ ] Confirmação humana, intertravamentos independentes, parada de emergência e estado seguro
- [ ] Telemetria, auditoria, testes de falha e integração por adaptadores
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #34 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/robotics-engine-v1.23.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Simulação por padrão; nenhum controle direto irrestrito, bypass de intertravamentos, atuação de alto risco sem supervisão ou resistência à parada; segurança física avaliada por especialista antes de habilitar hardware.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Simuladores, limites, comandos inválidos, falha de comunicação, intertravamentos e parada; testes físicos apenas em ambiente controlado após avaliação de risco.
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

## Simulador de grade no Foundation

Em **Pulso Vital → Simulador de robótica**, monte um percurso virtual a
partir da origem de uma grade 8 × 8. Marque até 32 obstáculos e adicione
até 64 passos cardinais ou de espera. Uma falha opcional interrompe o
percurso antes do passo escolhido. O mapa mostra o traçado percorrido
e a última posição aceita.

O comando Tauri `simulate_grid` consulta o endpoint autenticado
`POST /api/v1/robotics/grid-simulation` sob a ação `robotics.simulate`.
O contrato v1 devolve coordenadas desde a origem, número de passos
concluídos e motivo de parada. Sair da grade, tocar obstáculo, perder
telemetria, abrir o intertravamento ou acionar a parada simulada mantém
a última coordenada aceita. A operação calcula no máximo 64 passos em
memória. Integração física e validação experimental continuam pendentes.
