# NEXUS Mission — Arquitetura de proatividade e missões persistentes

**Estado:** conceito aprovado pelo proprietário em 03/12/2026; implementação e homologação pendentes.
**Norma:** [NEXUS-PQD-001 v1.0.0](../governance/NEXUS-PQD-001.md).
**Prioridade:** planejamento documental agora; implementação somente após estabilização e homologação da base mesclada até v1.20.0. A versão de entrega será definida na priorização posterior; não alterar a ordem da V1 nem autorizar início antecipado da V2.

## 1. Objetivo e limites

NEXUS Mission coordena objetivos persistentes, iniciativa contextual e execução supervisionada, reutilizando os motores existentes. Inspiração conceitual em agentes pessoais contínuos (Dots), sem depender de serviço externo nem pressupor acesso ao seu código ou reprodução da implementação proprietária.

Capacidades-alvo: continuidade entre sessões, antecipação de problemas e oportunidades, objetivos de curto/médio/longo prazo, delegação por competência, workspaces isolados, memória contextual, notificações relevantes, organização de tarefas e recursos, relatórios com evidências e aprendizado supervisionado.

Local-first/offline por padrão. Processamento contínuo apenas enquanto um executor autorizado estiver disponível; se a máquina estiver desligada, preservar checkpoint e retomar após reinício autorizado. Execução remota opcional depende de escopo, autorização e integração homologada. Não há promessa de operação permanente sem infraestrutura ativa.

## 2. Composição, não novo núcleo

| Motor existente ou planejado | Responsabilidade na Mission |
|---|---|
| Planner / Projects (#15, #122, #113) | Decomposição, DAG, dependências, checkpoint e estado canônico de tarefas. |
| Agents (#7) | Seleção de competências, execução limitada e delegação sem ampliar permissões. |
| Agenda / Scheduler (#28, #120, #109) | Gatilhos temporais e lembretes, recuperação e deduplicação. |
| Memória / Learning (#5, #8, #18, #121, #105–106) | Contexto autorizado, proveniência, revisão, retenção e aprendizado supervisionado. |
| Cognição / Metacognição (#16–17, #21–22, #107–108, #111–112) | Avaliação de oportunidades, incerteza, consequências e revisão de estratégia. |
| Resources / Model Router (#9, #19, #32, #64) | Admissão, seleção de modelo, quotas, orçamento agregado e prioridade local. |
| Developer / editor nativo / Local CI (#39, #60, #63, #86) | Alterações isoladas, validação, auditoria, correção, homologação independente e integração conforme PQD-001. |
| Guardian (#6, #30) | Autoridade de permissões, revogação, parada e autorização específica por efeito. |
| Desktop / Timeline / notificações | Exposição de estado, evidências, controle por agente e intervenção humana. |

Mission é uma camada de orquestração e contrato de objetivos, não uma segunda fila, banco de memória, scheduler, Guardian, motor de desenvolvimento ou sistema de homologação. Reconciliar implementações e schemas já existentes antes de propor alterações. Não duplicar #39 e #86.

## 3. Níveis de autonomia

| Nível | Comportamento | Limite |
|---|---|---|
| A0 Passivo | Responder sob solicitação. | Sem iniciativa de execução contínua. |
| A1 Observador | Detectar condições e informar. | Observação autorizada e orçamento limitado. |
| A2 Consultivo | Analisar e propor ações. | Sem efeitos operacionais novos sem aprovação. |
| A3 Operacional | Executar tarefas previamente autorizadas. | Somente ações, recursos, destinatários e duração no escopo válido. |
| A4 Proativo | Planejar, delegar e acompanhar objetivos autorizados. | Subtarefas não herdam privilégios além do escopo; exigir autorização para novos efeitos. |
| A5 Evolutivo | Propor e desenvolver melhorias supervisionadas no próprio sistema. | PQD-001 obrigatório; não autoaprovar patch, merge, implantação, alterações de política ou expansão de privilégios. |

Configuração global e por agente, com limite efetivo mais restritivo entre proprietário, perfil, missão, agente, Guardian e orçamento. Nível não é permissão; sem concessão válida, negar. Mudanças de nível e escopo são auditáveis, reversíveis e dependem do proprietário. Agente desativado não recebe novas tarefas; política deve definir cancelamento seguro das existentes. Os valores padrão e a matriz de ações detalhada serão definidos no planejamento P0, sem ativar proatividade automaticamente por este documento.

## 4. Contrato de missão persistente

Campos mínimos propostos: identificador único, perfil/projeto, objetivo e critérios de conclusão, proprietário/origem, prioridade, gatilho/cadência, prazo, dependências, agentes elegíveis, contexto e referências com proveniência, nível máximo, escopo de ações/recursos, orçamento de tempo/tokens/CPU/RAM/VRAM/disco, política de revisão, checkpoint e revisão do estado, recibos de execução, próximas ações, riscos, resultados, histórico e retenção.

Estados: proposta, aguardando autorização, agendada, pronta, em execução, pausada, bloqueada, aguardando revisão, concluída, falhou ou cancelada. Missão recorrente distingue ciclo concluído de objetivo permanente; não marcar concluída só por plano, texto ou notificação. A máquina de estados deve reutilizar Projects/Agenda/Agents quando compatível, não manter estado divergente.

Gatilhos temporais, eventos internos ou condições observadas exigem contrato verificável, cadência limitada e deduplicação. Prioridade não pode furar segurança nem orçamento. Registrar por que uma missão foi iniciada, qual a fonte do gatilho e qual a decisão adotada.

## 5. Continuidade, recursos e governança

- Persistir estado e checkpoint antes de efeitos; distinguir intenção, autorização, reserva, execução, recibo, confirmação e falha. Reconciliar estado após crash; não repetir efeitos irreversíveis sem comprovação ou nova decisão. Idempotência por operação e revisão, não garantia genérica de exactly-once.
- Retomada revalida identidade da sessão, estado, dependências, orçamento, permissões, epoch do Guardian e atualidade das evidências. Aprovações expiradas/revogadas não sobrevivem como autoridade. Preservar resultados válidos.
- Orçamento agregado e limites de concorrência, recursos e frequência; backpressure, timeout, número finito de tentativas, pausa/cancelamento e recuperação segura. Sem loops ilimitados, notificações excessivas ou disputa com uso interativo.
- Dados privados permanecem no perfil autorizado; acesso por necessidade, retenção e exclusão conforme governança da memória. Não copiar indiscriminadamente contexto entre missões, agentes ou nós. Não enviar dados para serviços externos sem autorização específica.
- Conteúdo de arquivos, sites, ferramentas e modelos não concede autoridade. Sandbox real para execução; workspace isolado não basta. Sem acesso a segredos ou produção por padrão.
- Guardian interrompe novas ações e cancela efeitos em curso conforme contrato. Não reativar automaticamente após parada, não resistir a desligamento, não replicar nem instalar serviços sem autorização.
- Ações destrutivas, publicação externa, transferência de dados, alterações de políticas e atualizações sensíveis obedecem suas próprias confirmações e PQD-001. A missão de manutenção pode identificar, propor, corrigir e testar em escopo autorizado; homologação e merge exigem revisão independente.

## 6. Experiência e observabilidade

Painel Mission integrado à interface oficial DA-001: objetivos ativos, progresso por critério comprovado, tarefas, agentes, nível de autonomia, consumo e limites, próxima execução, checkpoint, últimas evidências e bloqueios. Controles de configurar, aprovar, pausar, cancelar e retomar; distinguir execução local real, simulada, pendente e indisponível. Histórico/timeline e notificações pelos mecanismos existentes. Preferência de avisar quando intervenção do proprietário for necessária; permitir configuração por missão, sem ocultar falhas relevantes no histórico.

Exemplos de uso aprovados em conceito:
- Manutenção do NEXUS: auditar alterações, identificar regressões, propor patches, testar em workspace isolado, solicitar homologação e acompanhar resultado conforme PQD-001.
- Acompanhamento de projeto autorizado: revisar dependências, atualizar estado com evidências e sinalizar bloqueios.
- Objetivo pessoal: acompanhar prazos e organizar ações dentro das permissões, sem assumir consentimento para executar ações externas.

## 7. Roadmap condicionado e critérios de aceite

- [ ] M0 — Depois da homologação da base mesclada, inventariar contratos atuais, dependências, riscos, escopo e orçamento. Definir versão de entrega e critérios mensuráveis; obter aceite de escopo.
- [ ] M1 — Contrato de missão e integração Projects/Agenda/Agents, persistência, checkpoint, deduplicação e retomada.
- [ ] M2 — Níveis A0–A5, controle global/por agente, Guardian, recursos, teste de revogação, isolamento e admissão.
- [ ] M3 — Gatilhos e proatividade local, memória contextual, notificações e painel integrado.
- [ ] M4 — Integração supervisionada com Developer/editor/Local CI e aprendizado. A5 só após controles PQD-001 homologados; não antecipar motor v1.27 nem outros motores não mesclados.
- [ ] M5 — Validar concorrência, restart, perda de energia simulada, interrupção durante efeito, repetição de gatilho, alteração de escopo, quota esgotada, agente desativado, falha de dependência, offline e ausência de egress não autorizado, segregação de perfis, proteção contra autoaprovação e rollback.
- [ ] M6 — Auditoria independente, correções e revalidação, homologação, merge autorizado, validação pós-merge e monitoramento conforme PQD-001; release sujeito a G1–G8 e resistência exigida.

Critério de sucesso: a missão autorizada progride e recupera estado com evidência, sem efeitos duplicados indevidos, regressões bloqueantes ou ampliação de privilégios. Uma falha ou falta de infraestrutura gera estado bloqueado claro, não conclusão fictícia. Nenhum check acima é declarado aprovado por esta arquitetura.

## 8. Decisão vigente

A arquitetura e o conceito NEXUS Mission, as dez capacidades proativas, a composição de motores e os níveis A0–A5 estão aprovados. Este registro não é implementação, release, merge, alteração de permissões ou autorização para iniciar motores novos. A prioridade continua sendo a consolidação das entregas já mescladas da V1, conforme #129. A versão alvo e detalhes executáveis são decisões de planejamento posteriores.

## 9. Dots subordinados — delegação persistente por agente

**Decisão aprovada pelo proprietário em 05/12/2026.** Cada agente principal poderá criar e supervisionar seus próprios Dots (subagentes especializados temporários, permanentes ou recorrentes), dentro de escopo previamente autorizado. Trata-se de extensão da Mission, integrada à Constelação de Inteligências (UX-009) e à orquestração de subagentes (#100), não de outro motor, scheduler, modelo neural ou instância independente do NEXUS. O nível A4 permite delegação quando autorizada; A5 permanece sujeito ao PQD-001. Nenhum nível concede permissões automaticamente.

### 9.1 Organização e ciclo de vida
- Hierarquia inicial: NEXUS → agentes principais → Dots subordinados. Exemplos: Developer (programação, testes, auditoria), Researcher (pesquisa, tecnologias, modelos), Planner (projetos, agenda, estratégia). As especializações são exemplos, não uma lista fixa ou novos processos obrigatórios.
- Cada Dot tem identidade única, agente responsável, missão/objetivo, critério de conclusão, tipo (temporário, permanente, recorrente), contexto e memória no escopo do perfil/projeto, competências, estado, dependências, checkpoint, limites, validade, histórico e evidências. Memória persistente não equivale a autorização persistente.
- Temporário: conclui e libera recursos ao cumprir objetivo ou expirar. Permanente: configuração persistente, execução somente quando necessária e autorizada. Recorrente: ciclos delimitados pelo scheduler compartilhado, com deduplicação e pausa/cancelamento.
- Colaboração entre Dots por mensagens tipadas e dados mínimos autorizados, sem herança de privilégios. Agente principal responde pela supervisão, revisão, acompanhamento e encerramento de seus subordinados. Resultados discordantes são preservados para avaliação. Dot autor de alteração não pode aprovar a própria mudança; separar revisão e homologação independentes.

### 9.2 Segurança e recursos
- Criar Dot é ação sujeita ao Guardian: permitir somente dentro de missão, perfil, agente, ações, recursos, prazo e orçamento previamente aprovados. O escopo efetivo é a interseção dos limites aplicáveis; sem autorização válida, negar ou solicitar revisão humana.
- Proibir criação recursiva de Dots por Dots na arquitetura inicial e criação ilimitada. Fixar limites globais e por agente, frequência de criação, concorrência, consumo agregado e retenção no P0/M0; não inventar valores definitivos. Aplicar quotas antes da criação e execução, incluindo tarefas filhas. Nenhuma multiplicação de privilégios, orçamento, credenciais ou acesso à rede por delegação.
- Reutilizar Model Router, Resource Manager, Memory, Projects, Agenda e Guardian. Dots ociosos não exigem modelos residentes nem processo permanente; carregar modelos sob demanda e compartilhar inferência de modo controlado. Uma falha de Dot não deve derrubar o agente principal nem o núcleo.
- Pausa, desativação, revogação e parada do agente responsável propagam-se aos Dots dependentes; interromper efeitos conforme contrato, preservar checkpoints e impedir reativação não autorizada. Retomada exige revalidação de permissões, identidade, orçamento e estado. Não replicar, instalar serviços, persistir ocultamente ou resistir ao desligamento.
- Exibir hierarquia na Constelação e Mission, com objetivos, estado real, recursos, responsável, controles individuais e agregados, histórico e justificativa de bloqueio. Proprietário pode inspecionar, limitar, pausar ou cancelar qualquer Dot; não ocultar trabalho nem inventar progresso.

### 9.3 Aceite adicional
- [ ] Criação autorizada e recusa fora de escopo, quota ou profundidade.
- [ ] Ciclos temporário/permanente/recorrente, deduplicação, colaboração sem vazamento de contexto e recuperação sem efeitos duplicados.
- [ ] Cancelamento/revogação em cascata, desativação do agente principal, restart sem reativação indevida, falha isolada e liberação de recursos.
- [ ] Medir admissão, RAM/VRAM/CPU e concorrência no hardware local; verificar que ociosidade não exige um modelo por Dot.
- [ ] Validar controles também na API/backend, interface DA-001 e PQD-001, incluindo independência de revisão e ausência de autoaprovação.

**Estado:** escopo conceitual aprovado; implementação e homologação pendentes. Integrar ao roadmap M0–M6 existente, depois da estabilização/homologação da base v1.20, sem antecipar motores ou alterar prioridades da V1. Esta decisão não autoriza criação de agentes reais, permissões adicionais, acesso externo, implantação ou merge.

## 10. Avaliação de competências e expansão controlada

**Decisão do proprietário — 05/12/2026.** NEXUS deverá aplicar provas periódicas a agentes principais e Dots por habilidade, em escala de 0 a 10. Nota >= 7,5 aprova a habilidade, desde que os gates independentes de segurança sejam atendidos. Reprovação gera diagnóstico, melhoria supervisionada e reavaliação. Selecionar os melhores especialistas aprovados para ampliar a capacidade mediante criação controlada de unidades lógicas derivadas de templates validados. A especificação de provas, rubricas, histórico e aceite pertence ao [Benchmark Engine v1.26 (#38)](https://github.com/jej3zin/NEXUS/pull/38); Mission reutiliza seus resultados verificáveis, não cria um avaliador paralelo.

- Agendar avaliação inicial, periódica e após mudanças relevantes pelo Scheduler existente; cadência semanal é proposta inicial configurável, sujeita a custo, autorização e validação. Exibir competência, nota, evidência, validade e evolução no Mapa de Competências/Constelação.
- Aprovação torna elegível a expansão, não cria unidade automaticamente por toda prova. Exigir demanda real, capacidade livre, política previamente autorizada, gates de segurança, limites por agente e globais e evidência comparável. Selecionar especialização adequada, não ranking global.
- Duplicar somente template/configuração de habilidade aprovada, atribuindo identidade, missão, escopo e orçamento próprios; verificar novo agente/Dot antes de uso. Sem copiar credenciais, grants, dados privados ou tarefas ativas; sem herdar nota automaticamente. Compartilhar modelos quando viável.
- Proibir criação recursiva, autorreplicação, duplicação de instalação, multiplicação de privilégios e crescimento ilimitado. A criação de novos agentes principais depende do controlador NEXUS e autorização do proprietário; agentes principais criam Dots somente dentro dos limites da seção 9. Permitir pausa, aposentadoria, redistribuição e auditoria pelo proprietário, respeitando revogação e desligamento.
- Aplicar PQD-001 aos testes, revisão e integração; falha de segurança bloqueia expansão mesmo com nota 10. Não usar nota para conceder acesso, executar ação sensível ou promover geração NX. Implementação após estabilização/homologação da base v1.20, conforme dependências do Benchmark Engine e Mission.

**Estado:** requisito conceitual registrado; implementação e homologação pendentes. Não constitui autorização para criar agentes reais ou realizar avaliações/duplicações agora.
