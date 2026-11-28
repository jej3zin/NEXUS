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
