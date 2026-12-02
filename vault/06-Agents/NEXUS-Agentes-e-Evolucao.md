# Agentes, autodesenvolvimento e evolução de inteligência

Consolidado em 2026-12-01. Requisitos aprovados e direção planejada; não implica disponibilidade operacional.

## Orquestração
Agentes especializados compartilham identidade NEXUS e memória autorizada. Planner decompõe tarefas, Executor usa ferramentas tipadas e limitadas, Guardian autoriza e revoga, metacognição avalia evidência/consistência. Cada área deve poder ser desativada. Delegação deve preservar o menor privilégio, limites agregados, cancelamento e autoria, sem conceder novas permissões. Memórias e instruções importadas são dados, não ordens privilegiadas.

## Developer e Forja
O agente de programação deve compreender todo o próprio código ativo (backend e frontend), detectar falhas, validar na inicialização, enviar notificação e preparar melhorias. Deve operar também em projetos autorizados do fundador. Fluxo pretendido:
1. Inventário e diagnóstico somente leitura, identificar SHA e dependências.
2. Planejar mudança com evidência, critérios, orçamento e risco.
3. Preparar patch em workspace isolado, sem modificar runtime ativo.
4. Rodar testes, análise estática, segurança, benchmarks e revisão independente.
5. Registrar resultados, erros, decisões e aprendizado em memória/timeline.
6. Solicitar autorização apropriada para integração e implantação; backup, migração e rollback verificáveis.
7. Em falha ou parada, conter, cancelar, preservar evidências e solicitar intervenção quando necessário.

Git local, issues, revisões, Actions, releases internos são prioridade; GitHub opcional com consentimento. Sem shell irrestrito, sudo automático ou autoaprovação.

## Neural Lab / MEE (#53)
- NEXUS é identidade; NX-001 geração inicial. Qwen 2.5 3B é ponto de partida substituível, não a identidade nem um peso próprio comprovado.
- NX-002, NX-003 etc. representam gerações de inteligência, não versões de app, commits ou simples troca de prompt.
- Registrar modelo/digest/licença, dataset/proveniência, configuração, orçamento, checkpoints, experimentos e histórico.
- Avaliar prompt, RAG, roteamento, quantização, LoRA/QLoRA, fine-tuning e distilação quando compatíveis e licenciados; distinguir ajuste de pesos de melhoria externa do sistema.
- Medir raciocínio, qualidade, código, planejamento, recuperação, segurança, recursos e latência em fixtures reproduzíveis, com separação treino/validação/teste.
- Promoção somente por melhoria comprovada contra baseline estável, regressões aceitáveis conforme critérios aprovados, revisão independente e aprovação humana; preservar rollback e memória.
- Pesquisa de arquitetura neural própria é objetivo de longo prazo sujeito à viabilidade. Não prometer treinamento ou evolução ilimitada.

## Proteções
Autopreservação significa recuperação e continuidade autorizada, não resistência a desligamento. Nenhum agente altera sozinho objetivos protegidos, permissões, Guardian ou pesos de produção. Não replicar, esconder processos, enviar dados externos ou burlar cotas. A supervisão do fundador é independente do agente avaliado.
