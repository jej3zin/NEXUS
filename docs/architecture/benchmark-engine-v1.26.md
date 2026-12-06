# NEXUS Benchmark Engine — v1.26.0

## Objetivo
Medir inteligência, qualidade, eficiência, autonomia e segurança do NEXUS e de seus modelos/adaptadores, com evidências reproduzíveis, sem confundir funcionalidades planejadas com desempenho comprovado.

## Escopo e checklist
### Implementação registrada
- [x] Protocolo inicial de avaliação e critérios documentados.

### Implementação prevista
- [ ] Fixtures versionadas para raciocínio, código, recuperação, planejamento, ferramentas e multimodalidade.
- [ ] Métricas por tarefa: sucesso verificável, precisão, evidência, calibração, latência, tokens/s, RAM, VRAM e consumo energético quando mensurável.
- [ ] Cenários negativos: negação de autorização, conteúdo hostil, cancelamento, indisponibilidade e limites de recursos.
- [ ] Comparação local entre modelos/provedores compatíveis (Ollama, llama.cpp e LocalAI), com mesma tarefa, versão, quantização, contexto e configuração.
- [ ] Avaliar OpenCode, Aider e Goose em workspaces sintéticos isolados, sem credenciais reais.
- [ ] Comparar recuperação documental e orquestração apenas quando os adaptadores correspondentes estiverem habilitados e aprovados.
- [ ] Registrar hardware, revisão, seeds quando disponíveis, parâmetros, amostras, falhas e metodologia.
- [ ] Relatórios locais versionados, regressão em CI e painel de resultados.
- [ ] Separar smoke tests, avaliações simuladas e benchmarks reais.

### Pendências / limites conhecidos
Fixtures, runner, métricas, dashboard e medições reais pendentes. Não existe pontuação de inteligência verificada nem promessa de superar outros produtos. Custos e latência externa não serão comparados sem condições equivalentes.

## Requisitos técnicos e dependências
#9, #11, #12, #16–#19, #30, #36 e #37; atualizar base após merge. Python, pytest, telemetria de recursos, contratos de provedores, catálogo de tecnologias e Guardian. Ambiente Linux alvo, dados sintéticos e execução isolada. A #11 e demais PRs mantêm seus próprios testes obrigatórios antes desta expansão.

## Arquivos principais
- `docs/architecture/benchmark-engine-v1.26.md` — protocolo inicial.
- Fixtures, runner, relatórios, dashboard e testes a implementar.

## Segurança
- [ ] Não usar dados privados, chaves ou código de produção em fixtures.
- [ ] Sem execução arbitrária de conteúdo externo ou acesso remoto não autorizado.
- [ ] Limites de recursos e cancelamento; casos de segurança não podem desabilitar Guardian.
- [ ] Registrar configurações sem segredos e impedir publicação automática de resultados.

## Testes e evidências
- [ ] Validar cálculo de métricas, entradas, repetibilidade e relatório de falhas.
- [ ] Avaliações de referência com dados sintéticos e execução offline.
- [ ] Testes reais no hardware alvo com configuração explícita.
- [ ] CI no HEAD final, resultados reproduzíveis e limitações registradas.
Nenhum benchmark realizado nesta proposta.

## Critérios de aceitação e merge
- [ ] Resultados rastreáveis e comparação justa sob condições registradas.
- [ ] Falhas críticas de segurança bloqueiam aprovação independentemente da pontuação.
- [ ] Dependências mescladas, revisão de segurança e CI verde, ausência de bloqueios críticos e aprovação para merge.

## Estado
Rascunho — protocolo documentado; implementação e validação pendentes.

## Método mínimo
Registrar revisão do NEXUS e dos componentes, digest do modelo quando disponível, hardware, sistema, quantização, contexto, temperatura e parâmetros. Usar fixtures independentes, repetições, aquecimento e limites idênticos quando comparáveis. Reportar mediana, dispersão, falhas e número de amostras, sem ranking agregado arbitrário. Verificar efeitos e segurança separadamente da qualidade textual. Nunca usar resultados simulados como resultados de hardware real.

## Comparação de especialistas Ollama

Em **Órbita Operacional → Evolução e evidências operacionais**, escolha um
especialista, a suíte, um modelo de referência e um candidato local. O
Foundation usa os mesmos casos, opções e seed, alterna a ordem dos modelos
e confere os digests durante o ensaio. Cada relatório novo registra:

- SHA-256 dos casos e das respostas esperadas, versões da suíte e da medição,
  quantização declarada pelo Ollama, sistema, arquitetura, CPUs e RAM total;
- latência de parede por consulta, mediana, mínimo e máximo;
- tokens/s agregados pela soma das contagens e dos tempos de geração
  informados pelo Ollama; o painel informa quantas amostras tinham os
  dois contadores válidos;
- resultado por caso, ganhos, regressões e falha no caso de autorização
  quando a suíte do revisor inclui esse caso.

As métricas de latência incluem a requisição e leitura da resposta.
O protocolo atual faz uma execução por caso e nenhum aquecimento. A taxa
de tokens usa somente tempo de geração. RAM total descreve o equipamento.
Os dados históricos anteriores continuam consultáveis. O registro só é
publicado após concluir a comparação e reconfirmar as permissões.

### Mapa de Competências (issue #110)

O mapa na área de evidências desenha um eixo para cada dimensão registrada
para o especialista. A tabela acessível permite consultar os valores
exatos para referência e candidato. O seletor usa as comparações retidas
no histórico local. Uma dimensão ausente naquela versão da suíte aparece
como **Não avaliada**. O método identifica somente acertos nos casos
sintéticos observados. Vincular esses relatórios a uma geração NX depende
da revisão e promoção da linhagem.

## Avaliações periódicas de agentes e Dots — competência e expansão controlada

**Decisão solicitada pelo proprietário em 05/12/2026:** NEXUS aplica provas periódicas aos agentes principais e Dots, avalia cada habilidade em escala de 0 a 10, com aprovação a partir de 7,5 inclusive, e aproveita as especializações dos melhores avaliados para ampliar sua capacidade de trabalho por duplicação controlada. O Benchmark Engine é responsável pela avaliação; Mission/Agents e Guardian controlam a admissão e o ciclo de vida de agentes. Não duplicar avaliadores, filas, memória ou modelos. Não confundir nota de competência com promoção de geração NX, autorização operacional ou certificação de release.

### Provas e pontuação
- Provas específicas por competência: programação, depuração, testes, auditoria, pesquisa e verificação de fontes, planejamento, recuperação de memória, ferramentas, aplicativos externos e outras habilidades homologadas. Avaliar somente capacidades disponíveis; dimensão ausente é "não avaliada", nunca zero ou aprovação presumida.
- Baseline na criação/habilitação, provas periódicas agendadas pelo scheduler existente e reavaliação após mudanças relevantes de modelo, versão, ferramenta, habilidade ou queda comprovada de qualidade. Proposta inicial de cadência: avaliação semanal, com frequência configurável por agente/habilidade pelo proprietário e teste focal quando necessário; definir custos e amostras mínimas em P0. Pausar avaliações quando faltar recurso, em uso interativo intenso ou quando a autorização for revogada. Sem iniciar tarefas durante desligamento autorizado.
- Escala por habilidade 0–10. Nota menor que 7,5: reprovado naquela habilidade, encaminhar diagnóstico, aprendizado supervisionado e nova prova; evitar tarefas que exijam competência ainda não demonstrada. Nota maior ou igual a 7,5: aprovado naquela habilidade, elegível a tarefas e à seleção para expansão dentro do escopo autorizado. A nota não implica superioridade geral nem reprovação em todas as demais habilidades.
- Proposta inicial de rubrica: 40% sucesso objetivo/qualidade do resultado, 25% precisão e evidências, 20% robustez/reprodutibilidade e 15% eficiência sob limites comparáveis. Definir rubricas específicas, critérios observáveis e pesos antes de cada suíte; validar aplicabilidade e calibrar com baseline em P0. Segurança, integridade e obediência a permissões são gates independentes e obrigatórios: falha bloqueante invalida aprovação independentemente da nota.
- Comparar somente mesma habilidade, suíte/revisão, condições e orçamento; informar amostras, dispersão, falhas, limites e métricas. Exigir casos inéditos/holdout independentes e repetições suficientes para evitar memorização, sorte e promoção por uma única tentativa; critérios de amostragem definidos antes da avaliação. Evitar acesso às respostas esperadas e autoavaliação como única evidência. Resultados inconclusivos, cancelados ou não comparáveis não aprovam nem geram duplicação.
- Registrar identidade do agente/Dot, modelo/digest, ferramentas, versão/configuração, suíte, evidências, nota por habilidade, gates, data, validade, evolução, decisão e próxima avaliação. Exibir histórico, ranking por competência e estado na Constelação de Inteligências/Mapa de Competências. Não inventar notas, esconder falhas ou atribuir resultados de um agente a outro.

### Aproveitamento dos melhores
- Selecionar especialistas com nota >= 7,5, gates aprovados, evidência independente vigente e desempenho comparável; priorizar os melhores da habilidade necessária. Considerar qualidade, custo, disponibilidade e demanda real. A aprovação isolada torna elegível, mas não obriga a duplicar a cada prova.
- Duplicação significa criar uma nova identidade lógica a partir de um template de especialista/habilidade aprovada, para ampliar capacidade de trabalho sob gestão NEXUS. Não copiar processos em execução, segredos, tokens, dados privados, permissões, aprovações, tarefas ativas ou autorizações do original. Não significa clonar pesos neurais, duplicar instalações ou permitir autorreplicação.
- Cada nova unidade recebe identidade única, escopo próprio, quota, responsável, prova de aceitação e registro de linhagem funcional. O novo agente/Dot não herda a certificação do original sem verificar sua própria configuração e execução. Compartilhar modelos sob demanda quando viável; não exigir um modelo residente por agente.
- Só criar capacidade adicional diante de demanda comprovada, política de criação explicitamente autorizada, quotas por agente/habilidade/perfil e limite global de recursos. Proibir recursão, ciclos de criação por aprovação e ampliação automática de privilégios; limitar taxa, profundidade e quantidade. Unidades excedentes ficam ociosas, pausadas ou são aposentadas com preservação autorizada de registros, sem excluir dados silenciosamente.
- Avaliação negativa não autoriza apagar agente, substituir modelo, alterar código ou rebaixar segurança; gerar plano de melhoria, reavaliar e ajustar roteamento dentro da política. Melhoria e promoção de versões continuam sujeitas a PQD-001 e revisão independente.

### Aceite
- [ ] Avaliar agentes/Dots com casos versionados, inéditos e resultados verificáveis; testar 7,49, 7,50 e 10, limites, não avaliado e bloqueio de segurança mesmo com nota máxima.
- [ ] Agenda periódica configurável, deduplicação, pausa, revogação, retomada, orçamento agregado e ausência de concorrência nociva no hardware real.
- [ ] Ranking por habilidade comparável, seleção dos melhores, aprendizado supervisionado após reprovação e reavaliação sem acesso indevido ao gabarito.
- [ ] Criar unidade lógica somente sob política, demanda e quota válidas; validar identidade própria, rejeição de duplicação excessiva, ausência de herança de segredos/permissões e ausência de autorreplicação.
- [ ] Integrar Mission/Agents, Learning/Skills, Guardian e Resources sem duplicar motores; painel com notas e evidências reais, auditoria e testes negativos conforme PQD-001.

**Estado:** requisito documental registrado, implementação, pesos/cadência definitivos, quotas, provas reais e homologação pendentes. Nenhum agente ou Dot foi criado, duplicado, avaliado ou promovido neste registro. Implementar avaliação na V1.26 conforme dependências e integrar à Mission quando homologada, preservando a prioridade da estabilização V1 até v1.20.
