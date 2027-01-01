# Recursos e independência tecnológica — visão técnica por domínio

**Referência editorial:** revisão `f7f71bccb15803e35e3f47d225d95d433c246ff7`. A independência operacional é um objetivo verificável, não uma consequência de usar um modelo local ou possuir múltiplos provedores. Este guia não altera requisitos de homologação.

## Camadas de independência

| Camada | Evidência documental | Estado e limite |
| --- | --- | --- |
| Núcleo local | [Foundation](../../README.md) | Backend e desktop locais; configuração e requisitos dependem da revisão e ambiente. |
| Telemetria | [Resources v0.7](resources-v0.7.md) | CPU, RAM, armazenamento e NVIDIA opcional; amostra desconhecida é null, não zero. Não é garantia de capacidade. |
| Admissão | Resources v0.7 descreve piso histórico de 512 MiB disponíveis e margem efetiva cgroup v2 | Admissão não reserva RAM. cgroup v2 ilegível impede admissão na implementação descrita; sem limites visíveis ou não v2 conserva a condição física anterior. Não controla cgroup de Ollama externo ao backend nem estabelece quotas entre perfis. |
| Seleção de modelo | [Model Router v1.7](model-router-v1.7.md) | Catálogo Ollama local, nome/digest e perfis revisados; preferência, contexto e estimativas. Perfil/recomendação não é benchmark medido, alocação ou garantia de ausência de OOM. |
| Alternativas | [Complemento Model Router](model-router-completion.md) | Registro histórico de #64 inclui Ollama, llama.cpp e LocalAI com escopo delimitado; não certifica a candidata atual nem implica compatibilidade universal. |
| Computação distribuída | [Distributed Computing v1.20](distributed-computing-v1.20.md) | Planejamento de perfis e benchmark SHA-256 de 16 MiB sintéticos mede CPU; não realiza inferência distribuída, provisão de modelos ou transferência de conversas. |
| Manutenção | [Self-Maintenance v1.0.1](self-maintenance-v1.0.1.md) | Limpeza confirmada e allowlisted no Foundation, preview/apply com revisão do plano; não equivale a manutenção autônoma do SO ou recuperação integral. |
| Continuidade | [NCP-001](../roadmaps/NCP-001.md) | Roadmap de independência; proposta de prova adicional não é gate normativo sem decisão aplicável. |

## Recursos: conceitos que não são equivalentes

- **Telemetria:** observação de recursos, com falhas e valores desconhecidos representados.
- **Estimativa:** previsão baseada em perfil/modelo, não medição de consumo real.
- **Admissão:** decisão de permitir ou negar conforme critérios do contrato, sem garantir disponibilidade futura.
- **Alocação/reserva:** mecanismo próprio; não presumir que exista com base em limiares de admissão.
- **Benchmark:** resultado para carga e ambiente específicos, não prova de capacidade genérica.

No registro de computação distribuída, cadastro de perfil não concede conexão. Execução remota exige confirmação e autorização de uso único para destino e trabalho; offline e privado negam autorização. A repetição do UUID no mesmo executor recupera recibo persistido; reserva interrompida sem recibo gera conflito e exige decisão do operador. Não generalizar isso para semântica exactly-once de todas as operações.

## Verificação de independência

Em trabalhos autorizados, registrar modelo e digest, CPU/GPU/RAM/VRAM e espaço real, revisão, dependências locais, comportamento offline, interrupção, recuperação e resultado da carga. Separar simulação e teste real. Não pressupor compatibilidade com a RTX 2050 de 4 GB ou qualquer hardware sem medição adequada. Não promover resultado de CI a homologação física do Launcher.

A prioridade de estabilização da V1, a Constituição [vigente](../../vault/04-Decisions/Constituicao-NEXUS.md), o [PQD-001](../governance/NEXUS-PQD-001.md) e o Guardian prevalecem.
