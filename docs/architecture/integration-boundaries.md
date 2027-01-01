# Integração e limites entre componentes

**Referência editorial:** revisão `f7f71bccb15803e35e3f47d225d95d433c246ff7`. Mapa de responsabilidades, não especificação de endpoints novos nem afirmação de que todo o fluxo está implementado.

| Componente | Responsabilidade própria | Não deve ser confundido com |
| --- | --- | --- |
| Guardian | Autorizar, negar, revogar e controlar parada. | Modelo, planejador, descrição de agente ou credencial externa. |
| Resources | Observar e subsidiar admissão de recursos. | Reserva universal de CPU/RAM/VRAM ou garantia de disponibilidade. |
| Model Router | Selecionar modelo/provedor conforme catálogo, perfil, tarefa e limites; executar somente contratos previstos. | Aprovação de ferramenta, benchmark universal ou inferência distribuída. |
| Integration | Registro/manifestos e adaptadores delimitados. | Instalação ou execução arbitrária de plugins. |
| Research / Learning | Captura e proposta revisável com proveniência. | Permissão genérica de navegação ou promoção automática de conhecimento. |
| Memory | Informação persistente, revisão e recuperação autorizadas. | Fonte infalível de conhecimento ou política de autoridade. |
| Agents / Skills / Projects | Tarefa, operação declarativa e grafo de trabalho, nos contratos aplicáveis. | Três implementações de uma mesma fila ou ampliação de permissões. |
| Mission | Conceito de orquestração de objetivos persistentes reutilizando motores. | Nova autoridade, scheduler duplicado ou runtime integralmente homologado. |

## Referências técnicas

- [Guardian v1.18](advanced-guardian-v1.18.md) · [Resources v0.7](resources-v0.7.md) · [Model Router v1.7](model-router-v1.7.md)
- [Integration v0.8](integration-v0.8.md) · [Research v1.1](research-learning-v1.1.md) · [Learning v0.6](learning-v0.6.md) · [Memory v1.6](advanced-memory-v1.6.md)
- [Agents v0.5](agents-v0.5.md) · [Skills v1.2](skills-evolution-v1.2.md) · [Projects v1.3](strategic-planning-v1.3.md) · [Mission](nexus-mission.md)

## Critérios de conciliação

Quando houver integração proposta, verificar identidade e versão do contrato, autoridade por ação, entrada/saída, estado e proprietário do registro, dependências, efeitos, limites de tempo/recursos, interrupção, reexecução, resultado e evidência. Tratar dados externos e respostas de modelo como dados não confiáveis. Não presumir idempotência geral ou reversão de efeitos.

Usar [PQD-001](../governance/NEXUS-PQD-001.md) e revisão por SHA. Se uma capacidade existir em outro motor, reconciliar antes de propor novo componente. Quando não houver evidência de integração, registrar pendência em vez de declará-la funcional.
