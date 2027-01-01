# Conciliação documental R4

**Base consultada:** `2a2fa22c2211a190b50796f6d143097be53f4999`. Escopo: identificar ambiguidades de leitura entre documentos de arquitetura e roadmaps, separar estados históricos de capacidades atuais e preparar revisão por domínio. Nenhuma alteração de runtime, política normativa, gate ou aprovação.

## Pontos de conciliação

| Referências | Ambiguidade a evitar | Encaminhamento |
| --- | --- | --- |
| [Agents v0.5](../architecture/agents-v0.5.md) / [Projects v1.3](../architecture/strategic-planning-v1.3.md) | Papéis consultivos e execução explícita não são scheduler autônomo. Projects descreve tarefas manuais, skills pinadas e papéis consultivos; não prova autonomia geral. | Padronizar papéis no [guia](../agents/README.md), mantendo contratos separados. |
| [Learning v0.6](../architecture/learning-v0.6.md) / [Skills v1.2](../architecture/skills-evolution-v1.2.md) | Aprender ou sugerir skill não autoriza promoção ou ativação. Avaliação por fixtures não prova correção semântica geral. | Preservar aprovação humana, proveniência e ciclo de vida separado; [catálogo editorial](../skills/README.md). |
| [Guardian v0.4](../architecture/guardian-v0.4.md) / [Guardian v1.18](../architecture/advanced-guardian-v1.18.md) | O histórico inicial de aprovação/stop não deve ser tratado como garantia de término imediato nem como auditoria inviolável. A revisão posterior descreve escopo e vencimento diferentes por operação. | Usar a norma e os contratos da candidata específica; preservar documentos históricos e limites reportados. |
| [Resources v0.7](../architecture/resources-v0.7.md) / [Model Router v1.7](../architecture/model-router-v1.7.md) | Telemetria, limiar de admissão e estimativa de memória não são reserva de recursos nem garantia contra falhas. | Distinguir medição, estimativa, admissão e alocação real; não consolidar valores por extrapolação. |
| [Advanced Autonomy v1.12](../architecture/advanced-autonomy-v1.12.md) / [Mission](../architecture/nexus-mission.md) | Proposta de autonomia e conceito aprovado de Mission não são ativação integral nem autorização de implementação. | Reutilizar Projects/Agents/Agenda/Guardian; manter prioridade de independência e reconciliar com candidata atual antes de alterar escopo. |
| [Integration v0.8](../architecture/integration-v0.8.md) / [Skills v1.2](../architecture/skills-evolution-v1.2.md) | Registro de plugin e catálogo de skills são contratos distintos. Manifesto ou descrição não concede execução arbitrária ou rede. | Não unificar registros nem permissões sem projeto e validação específicos. |
| [NCP-001](../roadmaps/NCP-001.md) / [PQD-001](../governance/NEXUS-PQD-001.md) | Prova adicional de independência proposta não equivale a gate normativo automaticamente vigente. | Manter PQD-001, preservar snapshots e solicitar decisão explícita para mudança de gate. |
| [Handoff histórico](../roadmaps/AGENT-HANDOFF.md) / PRs operacionais | Um checkpoint de 13/12/2026 não certifica estado atual, nem notas de transferência concedem autoridade. | Consultar SHAs e evidências atuais no trabalho de auditoria; não reescrever o registro. |

Os itens são ambiguidades de interpretação documental, não defeitos confirmados do software. Nenhuma alteração de arquitetura ou prioridade foi inferida. A revisão de contratos reais, execução e testes exige evidência própria.

## Próximos lotes
1. Rever documentos de segurança, recursos e integração por domínio, com comparação das revisões canônicas.
2. Organizar cognição, memória, modelos e planejamento sem duplicar motores.
3. Revisar interface, agenda, manutenção, perfis e biblioteca.
4. Separar especificações vigentes e propostas de checkpoints históricos; não apagar nem reescrever evidências.
5. Reconciliar documentos de pesquisa de branches isoladas antes de eventual integração; nenhuma integração automática.
6. Traduzir os índices e modelos públicos após estabilização da fonte; preservar status e termos normativos.
