# Model Router — execução local e provedores (complemento de #19/#57)

## Operação
O Ollama continua padrão. Chat interativo e agentes com ferramentas continuam usando Ollama. Nos agentes e no Planner, marcar a opção de seleção automática (API: `model: null`) usa perfil revisado de planejamento, contexto 4096 e preferência equilibrada. O modelo manual continua disponível. A recomendação do chat é revalidada dentro do semáforo de geração. O agente fixa a identidade durante o plano; não troca após chamar ferramentas.

O painel do Model Router permite escolher Ollama, llama.cpp ou LocalAI, revisar perfis separados por provedor, obter prévia e executar geração ou embedding mediante confirmação. A geração independente não chama ferramentas, não grava memória e não instala modelos. Tentativas 1–3, limitadas aos candidatos admitidos do mesmo provedor; 1 desabilita fallback. Apenas indisponibilidade de conexão/HTTP 429, 502, 503, 504 ou candidato que deixou de ser admitido permite tentar outro. Não há fallback após revogação, resposta inválida ou em embeddings. O semáforo existente serializa inferência local iniciada pelo NEXUS; não controla processos externos.

## Configuração de servidores alternativos
Servidor já instalado e executado pelo operador, sem acesso externo, escutando exclusivamente em loopback. NEXUS não inicia nem baixa servidores ou modelos. Em `$XDG_DATA_HOME/nexus/foundation` (padrão `~/.local/share/nexus/foundation`), criar `model-llamacpp-identities.json` ou `model-localai-identities.json`, modo 0600, dono do processo:

```json
{"port":8080,"models":{"meu-modelo":"DIGEST_SHA256_REAL_COM_64_CARACTERES_HEXADECIMAIS"}}
```

Substituir o identificador pelo ID retornado por `GET /v1/models`, o digest pelo SHA-256 real do artefato revisado e a porta pela porta local configurada. Portas 8765 e 11434 são reservadas. O arquivo não aceita URLs, symlinks, permissões de grupo/outros ou mais de 100 modelos; mudanças durante a operação invalidam o adaptador. O manifesto é uma atestação local do operador, não comprovação independente dos pesos carregados. Se o servidor informar digest, deve corresponder. A configuração do servidor deve impedir proxy/download externo; loopback sozinho não garante isolamento do próprio servidor. Configure o contexto e os parâmetros do modelo no servidor; a API OpenAI-compatible não comprova contexto efetivo. Identidade anunciada e resposta devem corresponder ao ID configurado.

## API autenticada
Prefixo `/api/v1/model-router`; query `provider=ollama|llamacpp|localai` (padrão Ollama).
- GET /catalog; POST /profiles; POST /profiles/remove; POST /preview: mesmos contratos, catálogos independentes.
- POST /generate: prompt, task, context_tokens, output_tokens, preference, max_attempts (1–3), confirmed=true. Para fixar o modelo, fornecer name e digest juntos e max_attempts=1. Retorna texto, identidade, provedor, tentativas, latência real e observações de RAM/GPU antes/depois, sem atribuição exclusiva ao processo nem medição de pico.
- POST /embed: name, digest, text, context_tokens, expected_dimensions opcional, confirmed=true. Retorna vetor, dimensão, identidade e chave de espaço incluindo provedor, modelo, digest e dimensão. Nenhum fallback; não altera índices de memória existentes. Uma aplicação de memória deve comparar a chave integral antes de consultar ou persistir vetores.
- Guardian exige models.read/resources.read e chat.generate ou models.embed; perfis continuam protegidos por models.configure. Operações são limitadas, sem credenciais externas ou URLs arbitrárias.

## Benchmark local
Preparar JSON com 1–20 objetos `{"prompt":"responda somente 4: 2+2","expected":"4"}`. Com backend ativo e perfil de chat revisado, em apps/backend:
```sh
uv run --locked python -m nexus.model_router_benchmark cases.json --provider ollama --model MODELO --digest DIGEST --confirm
```
Executar separadamente para cada identidade, com dataset e limites iguais. O relatório mede latência real e acerto por correspondência exata do dataset, não qualidade geral; observa RAM e GPU do sistema antes/depois, não pico ou consumo isolado. Não imprime o token nem persiste prompts/resultados.

## Limites e aceitação
- Model Router runtime, catálogo e painel implementados; geração em provedores alternativos é independente do chat interativo e agentes com ferramentas. Não há fallback cruzado entre provedores.
- Índices de memória existentes permanecem intactos; integração de persistência/consulta por espaço vetorial ainda não está demonstrada.
- Identidade informada pelo provedor/operador não impede troca de pesos dentro de um servidor não confiável; recomenda-se isolamento do servidor e configuração local revisada.
- Testes simulados versionados. Executar regressão completa, build desktop e benchmark com os servidores reais no Linux alvo antes de declarar concluído.
