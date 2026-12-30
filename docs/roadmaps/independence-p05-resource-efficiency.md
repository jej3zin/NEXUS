# Independência P05 R1 — eficiência adaptativa e admissão conservadora

Checkpoint 30/12/2026 BRT. Base master `f22ff27e81def5618ca5b9a7497e82228ead199c`. P01–P04 têm candidatos em drafts separados; P04 R4 HEAD b3e180d201e3c31b9d37094c1f83d667b210b9ae, Foundation 52676260103 e Validation 52676260111 aprovados. P03 R2 local do Codex não incorporado. Nenhuma homologação física, merge, deploy, alteração de Guardian/PQD-001 ou da instalação ativa.

## Inventário e critério

Reutilizar `resources` e API (RAM física/efetiva, swap, storage/tmp/inodes, CPU/GPU), `inference_reservation` e middleware de admissão, `model_router`, execução/runtime/benchmark de modelos, admissão de imagens e scanner, limites Developer. Não criar outro gerenciador. O orçamento estimado de modelo já reserva 512 MiB RAM e 256 MiB VRAM e usa RAM efetiva; não é reserva real nem medição de pico.

R1: não confundir hierarquia não suportada com ausência de limite; reconhecer controlador memory v1 mesmo quando existe associação v2, sinalizar unsupported e impedir admissão se capacidade efetiva desconhecida. Manter a telemetria física e o comportamento em v2 válido, incluindo outras associações v1 sem controlador memory. Preservar compatibilidade da interface com amostras históricas sem effective_ram; amostras atuais sempre fornecem esse campo. Sem alterações de cgroup, serviços, políticas, modelo instalado ou orçamento fixo.

## Evidências

Python 3.12.16, código real de resources/model_router/schema_objects e dependências stdlib em workspace isolado. Arquivos de associação e limites cgroup sintéticos, sem configurar cgroups do host. Comando equivalente: `PYTHONPATH=<árvore-backend> python apps/backend/tests/test_cgroup_independent_admission.py`. Base exit 1: sete métodos, quatro falhas (v1 puro, híbrido v2 sem limite, híbrido com limite, ausência de hierarquia suportada). Candidato exit 0: 7/7 métodos; admissão geral e roteamento de um perfil CPU sintético corretamente bloqueados quando RAM efetiva desconhecida; cgroup v2 válido limita RAM, mantém capacidade quando não limitado e não confunde controlador CPU v1 com memory. Sem inferência real, GPU medida ou benchmark de desempenho; não alegar ganho em latência ou consumo.

Decisão conservadora: instalações sem hierarquia v2 suportada ficarão bloqueadas para operações que dependem de RAM efetiva, em vez da antiga suposição de RAM física. Telemetria física continua disponível. Suporte correto a cgroup v1 exige leitor de mounts/limites próprio e validação; não implementado aqui. Ainda não se observa limite de provedor em processo/cgroup externo (ex. Ollama) nem se garante alocação.

A revisão está restrita ao incremento; P01–P04 e principais PRs de consolidação não alteram resources.py. PR histórica #63 possui testes antigos de recursos; não integrar automaticamente. CI integral, revisão independente e testes físicos pendentes.

## Retomada

Confirmar Foundation e Validation no SHA exato. Auditar pressão/limites suaves de memória, recursos efetivos de CPU, admissão de GPU e validade de perfis sob mudança de carga; priorizar lacunas reproduzíveis, evitar consumo desnecessário e não alterar modelos/instalação local. Benchmarks no Launcher (RTX 2050 4 GB e CPU) somente na segunda fase, com parâmetros fixados, RAM/VRAM reais, tempo por tarefa, concorrência, revogação e fallback offline; medir baseline e candidato antes de afirmar otimização. P05 em andamento; não homologado.

## R2 — Revalidação da amostra final de RAM/VRAM (30/12/2026 BRT)

Base R1 `e4dc3adaf94881616f19bb21063fcf6353831840`; Foundation 52678249177 e Validation 52678249073 ainda em execução ao iniciar a revisão. Manter HEAD R1 congelado até terminar CI; candidato R2 separado, não executar builds concorrentes da mesma PR. Conferir o HEAD e o resultado antes de promover R2 à #161.

Lacuna: generate_local revalida o perfil pinado, depois coleta uma nova amostra de RAM e GPU para métricas, porém ignora a redução de margem dessa amostra. Queda de RAM efetiva, RAM desconhecida, queda de VRAM ou VRAM indisponível nessa janela permitiam chamar o provedor, apesar de já haver evidência de capacidade insuficiente. A correção compartilha o critério de rejeição do roteador e avalia a última amostra existente antes do envio. Reutiliza 'no_longer_admitted' e orçamento de fallback pré-existente; sem adicionar sondagens, ampliar tentativas, alterar identidade, política, reserva ou tempo limite. Não parar processos ou mudar modelos/configuração do host. Não equivale a reserva atômica real; pressão pode mudar após amostragem, alocação do provedor externo e perfil CPU/GPU continuam estimativas. Embedding/planejamento não têm essa amostra extra e não foram alterados.

Evidência local: Python 3.12.16, funções reais `check`, `guarded`, `candidates`, `retryable`, `generate_local` extraídas por AST dos dois SHAs, imports de resource/model_router reais, provider/Guardian/catalog/telemetria sintéticos e sem inferência/rede/GPU real. Base exit 1: quatro falhas, um controle positivo. Candidato: 5/5 métodos PASS, incluindo fallback CPU para perfil GPU não mais admitido, RAM efetiva insuficiente/desconhecida e VRAM insuficiente/desconhecida; controle estável preserva exatamente cinco amostras de RAM e cinco de GPU por geração bem-sucedida no fixture. Regressões R1: 7/7 PASS. Testes novos importam o runtime completo no CI (`tests/test_model_router_final_admission.py`), não a extração AST. CI integral e benchmark físico pendentes. Sem sobreposição direta P01–P04; PR histórica #64 toca os dois módulos, reconciliar antes de integração.

Próximo: verificar CI R1; caso passe, promover R2 por fast-forward com lease na branch feature/independence-p05-resource-efficiency e verificar CI específico. Caso falhe, investigar e não ignorar resultados. Prosseguir com auditoria de CPU/pressão de memória e métricas de roteamento, sem homologação física antes de P01–P08.
