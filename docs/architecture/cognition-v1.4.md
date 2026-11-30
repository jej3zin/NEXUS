# NEXUS Cognition Engine — v1.4.0

## Implementação delimitada
- Raciocínio simbólico: evidências com fontes declaradas, posições favoráveis/contrárias, conflitos explícitos. Sem verificação independente.
- Modelo causal binário (24 nós, 4 pais), AND/OR/NOT, raízes hipotéticas; intervenção substitui equação, observa baseline e alternativa. Abstenção por observação incompatível. Não descobre relações causais.
- Atualização bayesiana de evento único, prior e likelihoods fornecidos; probabilidade de evidência zero causa abstenção.
- Abstração taxonômica: 40 conceitos, até 80 relações is-a e 80 propriedades booleanas. Fecho transitivo, herança explícita, ciclos rejeitados, conflito ou ausência de propriedade causa abstenção. Não presume verdade nem resolve exceções automaticamente.
- Proposta neural: Ollama local sem ferramentas; JSON estrito de método/payload validado pelo motor simbólico. Limite de 2.000 caracteres de pergunta, 32 KiB de resposta, 60 s, admissão de recursos, sem persistência ou ações. Revisão humana obrigatória.
- Casos locais revisados (100), cálculo no servidor, até cinco referências por caso incluindo ao menos um aprendizado aprovado, SHA-256 de conteúdo, nota e confirmação. Pesquisa é opcional, não equivale a evidência verificada; vínculo significa associação declarada pelo revisor, não prova de suporte semântico. Consulta revalida permissões e hashes; referências removidas/incompatíveis impedem uso. Exclusão explícita do caso; não remove a fonte.
- Previsões prospectivas registradas separadamente (500), por coorte definida pelo usuário. Resultado booleano declarado em operação posterior, imutável após resolução. Brier e erro esperado de calibração (ECE) em cinco bins fixos, mínimo 20 resolvidas/coorte; pendentes informadas. Resultados são autodeclarados, podem ter viés de seleção e não comprovam previsão anterior ao evento. Não há ajuste automático ou garantia de calibração futura; campo calibrated permanece falso. 
- Planner: prévia pode selecionar caso revisado; envia apenas diagnóstico fixo de método, conflito/abstenção, ID e flags, não conteúdo bruto ou fontes. Risco obrigatório acrescentado ao resultado; sem mudança de objetivo, execução ou aprovação automática.
- Painel Linux: entradas JSON, propostas locais, casos, previsões, resolução e métricas; Planner aceita UUID de caso. IPC fixo local. 

## Contratos
POST /api/v1/cognition/{evidence,simulate,estimate,abstract,propose}; GET /records; POST /cases; GET /cases/{UUID}; POST /cases/{UUID}/delete; POST /forecasts; POST /forecasts/{UUID}/resolve; GET /scores/{cohort}. Mutações e modelo requerem confirmed=true; autenticação e Guardian herdados. Operações e limites fixos. Nenhuma rede externa ou execução de código; não promove memória nem resultados a fatos. A persistência é explicitamente solicitada, não automática. 

## Verificação
apps/backend: uv run --locked pytest -v tests/test_cognition.py tests/test_cognition_extended.py tests/test_cognition_neural.py tests/test_cognition_api.py.
Validação completa Foundation, CI, Ollama real, Tauri e smoke Linux ainda requerem execução comprovada. Limites escolhidos para este incremento; não se trata de inteligência causal geral ou de calibração comprovada em produção. #10–#15 devem cumprir gates antes de integração; sem merge/tag/publicação nesta etapa.
