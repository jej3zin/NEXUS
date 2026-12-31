# NEXUS Evolution — Linhagem NX e evolução supervisionada (R1)

Data: 31/12/2026. Estado: proposta conceitual para pesquisa futura, não homologada. Complementa [arquitetura e habilidades](nexus-architecture-and-skills.md), [ciclo de habilidades](nexus-skills-lifecycle-r1.md) e [AEGIS](nexus-aegis.md). Preserva a decisão histórica de Hamdom: NEXUS é a identidade oficial, NX-001 é a geração inicial e NX-002, NX-003 etc. representam gerações posteriores.

## 1. Finalidade

Evoluir a inteligência, a qualidade de execução, a confiabilidade e a eficiência preservando identidade, conhecimento autorizado, compatibilidade e controle humano. Uma promoção de geração deve representar melhoria demonstrável do sistema composto, e não apenas substituir um LLM, incrementar um número ou declarar maior inteligência.

## 2. Identidade, versão e geração

| Dimensão | Significado |
| --- | --- |
| NEXUS | Identidade oficial persistente do projeto |
| Versão Foundation | Versão do software, contratos e funcionalidades |
| NX-001, NX-002... | Linhagem de inteligência; nova geração somente por promoção validada |
| Revisão NX | Correção ou aprimoramento incremental dentro da mesma geração, com histórico |
| Modelo | LLM ou modelo especializado, fornecedor e versão; substituível |
| Habilidades | Catálogo e proficiência versionados individualmente |
| Conhecimento | Memória e biblioteca com proveniência, controles e histórico |

Proposta de nomenclatura para experimentação: NX-002-candidate.R1, R2 etc.; nomes não significam promoção. O identificador de uma geração aprovada nunca deve ser reutilizado para configuração incompatível. A versão ativa deve ser identificável separadamente da geração disponível. Não atribuir hoje uma geração ativa sem evidência de homologação. Não estabelecer limite artificial de gerações.

## 3. O que pode evoluir

| Eixo | Exemplos |
| --- | --- |
| Raciocínio | Planejamento, resolução de problemas, precisão e reconhecimento de limites |
| Conhecimento | Ingestão, revisão, fontes, recuperação e detecção de contradições |
| Habilidades | Novas competências e proficiência demonstrada |
| Execução | Eficiência, delegação, recibos, verificação, interrupção e retomada |
| Segurança | Menor privilégio, proteção de dados, resistência a entradas maliciosas |
| Independência | Funcionamento offline, substituição de modelos, ferramentas e serviços |
| Eficiência | Latência, CPU, RAM, VRAM, energia, disco e banda |
| Experiência | Usabilidade, acessibilidade, clareza e controle do proprietário |

## 4. Componentes lógicos

Reaproveitar mecanismos existentes antes de propor serviços novos.

- Lineage Registry: identidade, revisão, geração, versões, configuração, dependências, evidências e relação com a geração anterior.
- Baseline Manager: referência imutável de configuração e testes para comparação, sem copiar dados privados desnecessários.
- Experiment Lab: ambiente separado e descartável, escopo explícito, entradas autorizadas e orçamento limitado.
- Evaluation Suite: avaliações independentes por eixo, segurança e regressão; resultados registráveis e reproduzíveis.
- Knowledge Compatibility: evolução de esquemas e formatos com validação, migração consistente, backup e recuperação.
- Promotion Gate: decisão humana explícita baseada em resultados auditáveis; não delegar ao modelo candidato a aprovação da própria promoção.
- Recovery: reativação de versão confiável após teste, somente conforme autorização e preservando políticas atuais.

## 5. Ciclo de evolução proposto

1. Registrar a configuração e as limitações da geração de referência.
2. Selecionar objetivos mensuráveis e requisitos de não regressão antes do experimento.
3. Definir candidato isolado, alterações permitidas, metodologia, orçamento e critérios de encerramento.
4. Experimentar exclusivamente dentro das autorizações concedidas. Mudanças de código, dependências, modelos e conhecimento devem ter origem e versão rastreáveis.
5. Comparar candidato e referência com condições equivalentes e conjuntos de avaliação separados dos utilizados para aprender.
6. Revisar falsos positivos, casos difíceis, efeitos colaterais e custos.
7. Rejeitar, corrigir ou encaminhar o candidato para homologação independente.
8. Mediante aprovação humana explícita, promover a nova geração em procedimento controlado, com migração e rollback testados.
9. Registrar comportamento pós-promoção, regressões, limitações e eventual suspensão. Não iniciar automaticamente novas promoções.

Candidato reprovado não perde necessariamente todo valor: preservar resultados e aprendizado autorizado, sem promover configurações inseguras ou alterar automaticamente a instalação ativa.

## 6. Avaliação multidimensional

| Dimensão | Evidências candidatas |
| --- | --- |
| Correção | Testes objetivos, problemas conhecidos, verificação factual |
| Generalização | Casos novos, fora das amostras de aprendizado |
| Execução | Tarefas completas, artefatos válidos, recuperação de erros |
| Conhecimento | Proveniência, detecção de contradições, preservação autorizada |
| Segurança | Tentativas simuladas de escalada, revogação, manipulação e exposição |
| Continuidade | Offline, ausência de dependências, restauração, substituição de modelo |
| Eficiência | Tempo, CPU/RAM/VRAM, disco, energia, estabilidade no hardware-alvo |
| Experiência | Clareza, acessibilidade, observabilidade e controle efetivo |

Não usar um único percentual de inteligência como prova de evolução. Comparar vetores de resultados, cobertura de testes, incerteza, limitações, condições e compromissos. Definir metas e tolerâncias quantitativas antes de iniciar cada avaliação; nenhum número de desempenho foi medido neste registro.

Critérios eliminatórios: violação de permissões, falha de desligamento/revogação, perda não autorizada de dados, exposição de segredos, alteração não autorizada de políticas, quebra de auditoria ou regressão crítica. Nenhum ganho de velocidade ou habilidade compensa esses casos. Outras regressões devem ser explicitamente identificadas; se aceitáveis, justificadas e aprovadas antes da promoção.

Testar repetições e dados sintéticos ou autorizados, registrar hardware, versões, configurações e método; evitar sobreajuste ao benchmark. Avaliação externa independente quando apropriada e autorizada.

## 7. Preservação da identidade e memória

- A identidade do NEXUS não é o arquivo de pesos do modelo. Manter configurações, preferências e políticas autorizadas em camada portável.
- Conhecimento, procedimentos, habilidades e histórico de decisões permanecem em formatos versionados, com origem, consentimento, licenças e integridade.
- Separar conhecimentos comprovados, hipóteses, conteúdo criativo, dados pessoais, credenciais e memória operacional temporária.
- Verificar compatibilidade antes da troca de modelo ou atualização, inclusive ferramentas, formatos de saída, recuperação e dependências.
- Backups consistentes, validação de restauração e migração testada em cópia isolada. Não copiar diretamente um banco SQLite ativo sem mecanismo adequado.
- O rollback deve preservar revogações, exclusões autorizadas, alterações de segurança e política vigente; não restaurar cegamente permissões ou segredos antigos.
- Respeitar retenção, correção e exclusão de dados autorizadas. Preservação não significa retenção obrigatória ou replicação clandestina.

## 8. Fronteira da evolução e controle humano

O aprendizado pode propor alterações em conhecimentos, métodos, prompts, modelos, habilidades ou código. Não autoriza automodificação irrestrita, aquisição de privilégios, mudanças nos critérios de aceitação para facilitar aprovação, alteração do Guardian/PQD-001 pelo candidato, desativação de mecanismos de parada, recuperação não autorizada, expansão de recursos ou replicação entre máquinas sem consentimento.

Manter o processo de avaliação separado do candidato e proteger os critérios e recibos. O proprietário pode suspender experimentos, revogar acesso, rejeitar atualizações ou encerrar o sistema. Nunca interpretar desligamento autorizado como ataque.

Gestão de projetos atual: preservar PRs e SHAs em homologação, Guardian, PQD-001, auditoria de delegações e recibos; não interferir no Launcher ou instalação ativa.

## 9. Exemplo ilustrativo de linhagem (não é estado real)

| Geração | Hipótese de melhoria | Condição de promoção |
| --- | --- | --- |
| NX-001 | Referência inicial documentada | Aprovação da linha de base |
| NX-002 | Melhor planejamento e execução validável | Evidência de melhoria e ausência de regressão crítica |
| NX-003 | Maior eficiência e portabilidade | Comparações reproduzíveis, preservação de segurança e identidade |
| NX-004+ | Metas definidas pelos próximos experimentos | Mesmo processo independente de validação e aprovação |

A nomenclatura é permanente, mas nenhuma finalidade específica foi atribuída oficialmente a uma futura geração por este exemplo.

## 10. Backlog documental futuro

| ID proposto | Etapa | Resultado esperado |
| --- | --- | --- |
| EVO-01 | Auditoria de linhagem e estado atual | Inventário de gerações, versões e evidências existentes |
| EVO-02 | Registro de linhagem e baseline | Identidade e configurações rastreáveis |
| EVO-03 | Avaliação multidimensional | Critérios congelados, testes reproduzíveis e comparação justa |
| EVO-04 | Laboratório de candidatos | Experimentos isolados, recursos limitados e canceláveis |
| EVO-05 | Compatibilidade e migração | Preservação demonstrada de conhecimento autorizado e dados |
| EVO-06 | Portabilidade de modelos | Troca validada sem perda de identidade ou bypass de políticas |
| EVO-07 | Homologação e rollback | Aprovação humana, reversibilidade testada e política vigente |
| EVO-08 | Auditoria pós-promoção | Histórico, regressões, suspensão e recuperação segura |

## 11. Limites e prioridade

Referência de hardware para avaliações futuras: EndeavourOS, i5-13420H e RTX 2050 4 GB. Medir capacidades reais; treinamento pesado ou múltiplos modelos podem exigir outros recursos. Preferir técnicas locais leves, conhecimento externo ao modelo, ferramentas e avaliação antes de pressupor treinamento de pesos.

Este registro não autoriza nenhum desenvolvimento, treinamento, benchmark, promoção de geração, instalação, alteração de configuração, merge ou deploy. A independência operacional do NEXUS continua sendo prioridade exclusiva. Os IDs EVO e os exemplos são propostas de pesquisa posterior.
