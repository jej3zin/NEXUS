# Agentes NEXUS — guia de papéis e responsabilidades

Um agente recebe um objetivo delimitado e produz um resultado verificável. Um papel descreve sua responsabilidade; não é uma identidade privilegiada, um processo independente, uma credencial ou uma autorização de ferramenta.

**Escopo:** referência editorial para desenvolvedores, auditores e responsáveis pelo catálogo; não altera runtime, contratos ou níveis de autonomia. Fonte: revisão `2a2fa22c2211a190b50796f6d143097be53f4999`.

## Papéis registrados na arquitetura

| Papel | Responsabilidade | Estado da referência |
| --- | --- | --- |
| Planner (`planner`) | Decompor objetivos, organizar dependências, apresentar alternativas e limites. | Papel consultivo determinístico descrito em Projects v1.3; validação de integração pendente naquela revisão. |
| Archivist (`archivist`) | Organizar informação e referências; preservar proveniência. | Papel consultivo determinístico descrito em Projects v1.3. |
| Reviewer (`reviewer`) | Revisar resultados, identificar riscos, lacunas e inconsistências. | Papel consultivo determinístico descrito em Projects v1.3; não equivale a homologação independente. |

Os nomes acima constam no [contrato de planejamento v1.3](../architecture/strategic-planning-v1.3.md). A [arquitetura Agents v0.5](../architecture/agents-v0.5.md) descreve fila persistente limitada, execução/cancelamento explícitos e papéis consultivos determinísticos. Não inferir que a versão atual ou a instalação ativa possui toda a arquitetura de missões ou especialistas.

## Papéis de colaboração no repositório

| Papel | Entrega | Limite |
| --- | --- | --- |
| Desenvolvedor | Patch, testes e justificativa de mudança. | Não aprova sozinho alteração sensível; não mescla ou implanta sem autorização. |
| Auditor independente | Achados, evidências, riscos e recomendação. | Não modifica candidata auditada; separar autor de validação. |
| Editor técnico | Documentação coerente, fontes e limitações. | Não transforma proposta em norma ou funcionalidade homologada. |
| Proprietário | Direção, decisões e aprovações aplicáveis. | Autoridade humana; agentes não se substituem a ela. |

Esses são papéis de colaboração, não novos identificadores de runtime. Aplicar [AGENTS.md](../../AGENTS.md) e [PQD-001](../governance/NEXUS-PQD-001.md).

## Contrato de descrição

Uma ficha deve identificar finalidade, responsabilidades, entradas autorizadas, saídas, capacidade necessária, limites, condições de bloqueio, critérios de verificação, proveniência e estado. Use o [modelo de ficha](../editorial/templates/agent.md). Uma especialização adicional exige reconciliação com contratos existentes e autorização própria.

## Delegação e continuidade

A delegação não amplia permissões. Identifique agente de origem, objetivo, escopo, revisão, orçamento e resultado conforme contratos aplicáveis. Preserve os registros existentes; não presuma que campos propostos equivalem a recibos implementados. A [Mission](../architecture/nexus-mission.md) é arquitetura conceitual com implementação e homologação pendentes na revisão do documento; os níveis A0–A5 não concedem autoridade.

Para trabalho entre agentes, seguir o [handoff](../roadmaps/AGENT-HANDOFF.md) e o [protocolo de qualidade](../governance/NEXUS-PQD-001.md). A Constituição [vigente](../../vault/04-Decisions/Constituicao-NEXUS.md) é a referência fundamental.
