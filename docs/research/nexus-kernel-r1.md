# NEXUS Kernel — Núcleo lógico do Foundation e integração modular (R1)

Data: 31/12/2026. Estado: proposta documental de arquitetura futura, não implementada nem homologada. Complementa [arquitetura](nexus-architecture-and-skills.md), [Skills](nexus-skills-lifecycle-r1.md), [Evolution](nexus-evolution-r1.md), [Veritas](nexus-veritas-r1.md), [Sovereign](nexus-sovereign-r1.md), [AEGIS](nexus-aegis.md), [NexusNet](nexus-nexusnet-r1.md) e [Atlas](nexus-atlas-r1.md). A independência operacional do NEXUS permanece a prioridade exclusiva.

## 1. Decisão de arquitetura

Kernel significa núcleo lógico mínimo de coordenação do NEXUS, não um kernel de sistema operacional, uma nova distribuição Linux, um driver privilegiado ou uma reescrita do Foundation. Também não é sinônimo de um LLM particular, processo monolítico ou serviço que precise executar como root. Deve reaproveitar os contratos e componentes atuais verificados, evitando duplicar Guardian, PQD-001, memória, runtime de tarefas, auditoria e orquestração.

O README do ramo padrão consultado nesta etapa documenta Foundation como versão oficial para uso local, backend FastAPI em apps/backend, desktop React/Tauri em apps/desktop, API local documentada em loopback e banco SQLite. Isso é referência documental, não auditoria detalhada do código nem confirmação de todos os comportamentos atuais. Rust/Python/Tauri/React/SQLite e inferência local permanecem como base; não migrar para Blood ou outra tecnologia automaticamente.

## 2. Responsabilidades mínimas propostas

| Responsabilidade | Função |
| --- | --- |
| Lifecycle | Coordenar início, parada, estados, dependências essenciais e degradação segura |
| Configuration | Ler configuração versionada, validar compatibilidade, aplicar mudanças autorizadas |
| Capability Registry | Descobrir capacidades reais e contratos de módulos/ferramentas, sem presumir disponibilidade |
| Task Orchestration | Coordenar objetivos, etapas, limites, dependências e delegações |
| Model Adapter | Selecionar modelos disponíveis e substituíveis conforme qualidade, recursos e autorização |
| Memory Interface | Acesso mediado e autorizado ao conhecimento e estado persistente |
| Policy Enforcement Interface | Consultar/enforçar decisões Guardian/PQD-001 no caminho efetivo de execução, sem política paralela |
| Events and Receipts | Registrar eventos, resultados, erros e recibos usando trilhas existentes |
| Resource Budget | Aplicar limites por tarefa e componente, priorizar estabilidade do núcleo |
| Health and Recovery | Expor estado verificável, detectar falhas e permitir recuperação sob controle autorizado |

A lista descreve responsabilidades lógicas. Não implica criar dez novos serviços. O núcleo não deve integrar diretamente funcionalidades criativas especializadas, rede pública, edição de vídeo, verificação factual completa, observabilidade pesada ou plugins opcionais como dependências obrigatórias.

## 3. Separação entre planos e fronteiras

- Controle humano e política: proprietário autorizado, Guardian/PQD-001 e controles independentes do LLM. Autorização granular, revogação, menor privilégio, recibos e negação por padrão de operações fora de escopo.
- Coordenação: Kernel recebe objetivos e coordena operações autorizadas; não concede privilégios a si mesmo nem assume que uma proposta do modelo equivale a comando autorizado.
- Inteligência: modelos locais ou externos autorizados, planejamento e avaliação. Saídas dos modelos são propostas/dados não confiáveis para operações privilegiadas.
- Dados: memória, biblioteca, SQLite, artefatos, proveniência e conhecimento sob escopo de acesso; separar credenciais, dados privados, dados temporários e conteúdo não confiável.
- Execução: ferramentas, plugins, Dots e conectores com capacidades delimitadas, isolamento apropriado, validação de argumentos e resultados, interrupção e recibos.
- Experiência: interface React/Tauri e outras interfaces autorizadas. A interface representa estado real; sinalizar falhas, pendências e indisponibilidade sem confundir solicitação com sucesso confirmado.

A fronteira de confiança não é definida pela localização do processo ou pela marca de um modelo. Cada operação privilegiada passa pela aplicação efetiva da política, inclusive tarefas compostas e delegadas.

## 4. Integração dos módulos planejados

| Módulo | Integração proposta | Dependência essencial? |
| --- | --- | --- |
| Guardian / PQD-001 | Autorização, revogação, auditoria, aplicação de políticas e recibos | Controles essenciais a preservar |
| Sovereign | Identidade, privacidade, chaves, dados, portabilidade e controle humano | Garantias fundamentais; não implica serviço novo |
| AEGIS | Isolamento, defesa, monitoramento e recuperação | Garantias de segurança essenciais; ferramentas ampliadas opcionais |
| Veritas | Validação de evidências, memória, fontes e contradições | Qualidade do conhecimento; serviço separado não obrigatório |
| Skills | Catálogo, resolução de capacidades, avaliação e composição | Contrato essencial para recursos usados; especializações opcionais |
| Evolution | Linhagem NX, experimentos, comparação e promoção supervisionada | Processo de evolução separado do runtime crítico |
| NexusNet | Comunicação, sincronização e colaboração P2P | Opcional, desligado por padrão |
| Atlas | Visualização de conhecimento e topologia autorizada | Opcional; pode falhar sem derrubar núcleo |
| Library/Knowledge | Armazenamento e recuperação de conhecimento permitido | Acesso conforme configuração e disponibilidade |

Não há dependência obrigatória de rede pública, conta de fornecedor ou modelo único para as funções locais que não requerem tais recursos. Descrever limitações reais quando uma capacidade não estiver disponível. Um problema num módulo opcional não deve automaticamente bloquear o funcionamento local restante.

## 5. Contratos e compatibilidade

Cada módulo/capacidade proposta deve declarar identidade e versão, entradas/saídas, esquema, operações, permissões necessárias, efeitos, dependências essenciais/opcionais, estado, limites de recursos, regras de rede, tratamento de segredos, origem/licença, cancelamento, recuperação, erros, métricas e critérios de compatibilidade. Validar entradas e saídas; preservar compatibilidade onde possível; migrações incompatíveis exigem plano, autorização e restauração testada.

Usar interfaces simples e contratos versionados antes de adotar arquitetura distribuída, barramento complexo, microserviços ou bancos adicionais. Avaliar comunicação em processo, IPC ou API local conforme isolamento e necessidades reais. A existência de uma API em loopback não prova que está autenticada ou livre de vulnerabilidades; não confiar apenas no endereço de rede. Nenhum módulo deve acessar armazenamento ou segredos por atalhos incompatíveis com os controles.

## 6. Ciclo operacional proposto

1. Inicialização autorizada: verificar configuração, dependências, integridade necessária, estado do armazenamento e controles de política; falhar de modo seguro quando garantia essencial não estiver disponível.
2. Descobrir recursos e capacidades realmente disponíveis, classificando módulos opcionais ausentes, degradados ou desativados.
3. Receber intenção, identificar escopo e resultado, resolver método compatível e estimar recursos.
4. Planejar tarefas e dependências, solicitar decisões do Guardian conforme política; não confundir autorização de planejamento com execução.
5. Executar via caminho controlado, com identificadores e recibos rastreáveis, limites, isolamento proporcional e cancelamento. Delegações não ampliam alcance ou privilégios.
6. Validar artefatos e resultados, registrar estado confirmado, falhas e pendências; não inventar sucesso ou recibo.
7. Persistir somente dados e conhecimento autorizados; manter consistência transacional apropriada e gestão de retenção.
8. Encerrar ou retomar operações apenas sob política e estado vigente. Revogações devem impedir novos passos afetados; reconciliação de estados após falha distingue efeito concluído, pendente e desconhecido.

Estados propostos de tarefa: planejada, aguardando autorização, autorizada, em execução, pausada, concluída, falha, cancelada, revogada, bloqueada e efeito indeterminado. A transição considera evidência de execução e confirmação, não texto gerado por modelo. Retentativas somente quando idempotentes ou reconciliadas, sem duplicar efeitos externos; nunca usar retry automático para contornar negação.

## 7. Falhas e degradação

| Falha simulada | Comportamento esperado a validar |
| --- | --- |
| Modelo indisponível | Informar estado e usar alternativa autorizada se suficiente; funções independentes seguem |
| Conector/serviço externo ausente | Preservar funções locais; não simular resposta remota |
| Plugin com erro ou consumo excessivo | Limitar/interromper o plugin e isolar a falha |
| Guardian ou política essencial indisponível | Negar operações privilegiadas sem decisão verificável, preservar controles de parada |
| Revogação durante delegação | Cancelar tarefas afetadas conforme política; não inventar confirmação remota |
| Banco/dados inconsistentes | Evitar escrita destrutiva; recuperar apenas com procedimento autorizado e backup consistente |
| Falta de espaço/memória | Reduzir tarefas opcionais, informar e preservar estabilidade; parada segura se necessário |
| Interrupção abrupta | Recuperar estado verificável; não repetir efeitos desconhecidos sem reconciliação |
| Desligamento solicitado | Parar tarefas e serviços conforme política; não reativar clandestinamente |
| Incompatibilidade de versões | Bloquear módulo incompatível, comunicar e manter configuração confiável quando possível |

Não prometer disponibilidade absoluta. Controles críticos de parada e recuperação precisam funcionar sem decisão do modelo. A recuperação não pode restaurar autorizações revogadas ou dados retirados legitimamente. SQLite deve usar mecanismos de consistência apropriados, e backups/migrações precisam de restauração validada.

## 8. Gestão adaptativa de recursos

Hardware de referência: EndeavourOS, Intel i5-13420H e RTX 2050 com 4 GB de VRAM. Preferir serviço mínimo, carregamento sob demanda, tarefas sequenciais ou concorrência limitada por orçamento, modelos substituíveis e opções de CPU. Distinguir RAM, VRAM, disco, tempo, energia, CPU e banda, com medições reais. Módulos gráficos ou tarefas criativas pesadas não devem disputar recursos indiscriminadamente com inferência. Propor perfis de baixo consumo, normal e processamento autorizado intensivo somente após avaliação.

Critérios candidatos: latência local, consumo ocioso, tempo de inicialização, pico de memória, recuperação, taxa de falhas, comportamento com dependências ausentes e impacto em inferência. Nenhuma meta numérica ou ganho foi medido neste registro.

## 9. Validação e ordem de desenvolvimento futura

| ID proposto | Pesquisa | Resultado esperado |
| --- | --- | --- |
| KRN-01 | Inventário do Foundation e das etapas de independência | Mapa de responsabilidades, dependências, código e evidências, sem duplicações |
| KRN-02 | Contratos mínimos e compatibilidade | Interfaces versionadas e consumidores identificados |
| KRN-03 | Ciclo de vida e estados | Início, parada, falhas e recursos indisponíveis verificáveis |
| KRN-04 | Integração da política e delegações | Guarda efetiva de operações, revogação e recibos, sem bypass |
| KRN-05 | Portabilidade de modelos | Identidade e memória autorizada preservadas em troca validada |
| KRN-06 | Resolução de capacidades opcionais | Falha de módulo não essencial não paralisa núcleo |
| KRN-07 | Persistência, consistência e recuperação | Reconciliação de efeitos e restauração testadas |
| KRN-08 | Orçamento adaptativo | Medições no hardware-alvo e isolamento de cargas |
| KRN-09 | Integração modular e interface | Estado real, erros, compatibilidade e controles do proprietário |
| KRN-10 | Validação de independência total | Cenários offline, perda de serviços, substituição de modelos, falhas, restauração e desligamento autorizado |

A matriz deve separar capacidade documentada, implementada, testada e homologada. Antes de iniciar, auditar funcionalidades que possam já estar sendo desenvolvidas pela prioridade ativa para não criar duplicação. Critérios críticos de segurança ou perda indevida de dados não podem ser compensados por ganhos de desempenho ou novas funcionalidades.

## 10. Limites e consolidação

Este documento consolida a visão conceitual dos módulos anteriores, sem substituir especificações atuais do Foundation e sem autorizar refatoração, infraestrutura, novos processos, instalação, execução de testes, alteração do Guardian/PQD-001, Launcher, PRs/SHAs em homologação, instalação ativa, merge ou deploy. A próxima etapa documental sugerida é um índice mestre das propostas futuras, com dependências e critérios para retomar após a independência. Nenhuma implementação foi realizada.
