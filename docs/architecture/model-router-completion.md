# Model Router — execução local e provedores (complemento de #19/#57)

> Registro histórico recuperado da PR #64, HEAD `b2fdf72e2dead4a3da1e7dea44126e859796ce59`. Os comandos, contratos e resultados abaixo descrevem aquela entrega; não constituem certificação do candidato atual da PR #129. Para a arquitetura vigente, consulte também `model-router-v1.7.md`, os contratos atuais e os registros de aceitação por SHA. O antigo `router_schema.py` não é restaurado: o candidato usa `schema_objects.py` e migrações centrais 10/11.

## Operação
O Ollama continua padrão. Chat interativo e agentes com ferramentas aceitam Ollama, llama.cpp e LocalAI; os provedores alternativos exigem seleção de perfil revisado e manifesto local. O modo manual original permanece Ollama. Nos agentes e no Planner, marcar a opção de seleção automática (API: `model: null`) usa perfil revisado de planejamento, contexto 4096 e preferência equilibrada. O modelo manual continua disponível. A recomendação do chat é revalidada dentro do semáforo de geração. O agente fixa a identidade durante o plano e a revalida antes e depois de cada chamada; não troca após chamar ferramentas. Os adaptadores compatíveis convertem chamadas de função para o dispatcher existente, limitam a uma por resposta e rejeitam nomes não oferecidos, argumentos inválidos e IDs repetidos. O chat alternativo envia histórico e instruções existentes, sem streaming de tokens: a resposta é entregue como um chunk NDJSON após conclusão. O planejamento estratégico exige JSON válido e não executa o plano.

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
- POST /embed: name, digest, text, context_tokens, expected_dimensions opcional, confirmed=true. Retorna vetor, dimensão, identidade e chave de espaço incluindo provedor, modelo, digest e dimensão. Nenhum fallback; não altera índices de memória existentes. A memória avançada agora utiliza espaços versionados próprios e compara a chave integral antes de consultar ou persistir vetores. A API de embeddings independente não altera índices.
- Guardian exige models.read/resources.read e chat.generate ou models.embed; perfis continuam protegidos por models.configure. Operações são limitadas, sem credenciais externas ou URLs arbitrárias.

## Benchmark local
Preparar JSON com 1–20 objetos `{"prompt":"responda somente 4: 2+2","expected":"4"}`. Com backend ativo e perfil de chat revisado, em apps/backend:
```sh
uv run --locked python -m nexus.model_router_benchmark cases.json --provider ollama --model MODELO --digest DIGEST --confirm
```
Executar separadamente para cada identidade, com dataset e limites iguais. O relatório mede latência real e acerto por correspondência exata do dataset, não qualidade geral; observa RAM e GPU do sistema antes/depois, não pico ou consumo isolado. Não imprime o token nem persiste prompts/resultados.

## Memória avançada
No painel de memória avançada selecione o provedor e carregue os perfis revisados de embeddings instalados. Escolha perfil e contexto; reconstruir gera vetores de até 64 memórias ativas recentes (prefixo máximo de 4000 caracteres), dimensão até 2048 e no máximo quatro espaços persistidos. Busca híbrida combina ranking lexical/relacional com similaridade cosseno somente no mesmo espaço. A chave inclui provedor, versão de processamento, nome/digest, contexto, prefixo e dimensão. O cache novo usa tabela separada do legado. Reconstrução transacional substitui apenas o espaço escolhido após verificar snapshot, identidade e permissões. Atualizações de conteúdo, exclusão e arquivamento invalidam os vetores em todos os espaços. Limpeza explícita remove caches derivados, não memórias. APIs legadas sem digest no Ollama continuam compatíveis, mas a interface nova utiliza o caminho revisado.

## Evidências isoladas (29/11/2026)
- Cópia exata de routed_memory_vectors.py verificada pelo blob Git 3c49a409f15457c49d61c76426f682b805570434: compilação Python e quatro grupos de verificações passaram. SQLite real; dependências de Guardian, recuperação e provedor substituídas por harness local. Isolamento por provedor/contexto/dimensão, revogação preservando índice, triggers de atualização/exclusão/arquivamento e reconstrução/busca.
- Cópia exata de model_compatible.py verificada pelo blob Git 10034f7e861e281ff0bfc02bf64020de19e7e903: compilação Python e seis grupos de verificações passaram (três por provedor). HTTPX MockTransport; descoberta, geração, embeddings, allowlist de ferramentas, JSON incompleto, resposta com identidade divergente, recusa de redirect externo e permissões do manifesto. Identidade/inteiro isolados; sem servidor real.
- Testes versionados de memória roteada, API e fluxos alternativos ainda não executados na suíte integral. GitHub Actions no head 4a99acdac277d76d190aa67cc83d069e2bf45396: runs 46297399992 e 46297399986 falharam sem steps/logs disponíveis. Ambiente de revisão não consegue resolver github.com para clonar repositório privado.

## Limites e aceitação
- Modelos/servidores alternativos precisam estar configurados e isolados pelo operador. Manifesto atesta identidade declarada, não comprova pesos efetivos. Contexto e parâmetros efetivos dependem do servidor; embeddings alternativos não oferecem garantia uniforme de não truncamento. Modelos que não implementem o contrato de tools/JSON são rejeitados, sem fallback inseguro.
- Fallback automático continua limitado à geração independente, antes de retornar saída, dentro do provedor selecionado; chat e agentes não trocam silenciosamente o modelo confirmado ou fixado.
- Recursos são estimativas, não reserva de hardware exclusiva. Benchmark observa RAM/VRAM antes/depois, não pico.
- Regressão integral, build Vite/Tauri, smoke Linux e benchmarks com Ollama, llama.cpp e LocalAI reais são requisitos de validação final. Não declarar pronto nem fazer merge com base somente no harness isolado.


## Revalidação em worktree com commit fixo

A execução real de aceitação usa `python -m nexus.model_router_live_check` em `apps/backend`. Requer `--expected-commit` (SHA completo, worktree sem alterações rastreadas), `--model`, `--digest`, `--ram-mib`, `--quantization`, `--confirm`. Para revalidar somente seleção, agente e Planner, adicione `--planning-only`. Para a rodada completa forneça também `--embed-model`, `--embed-digest`, `--embed-context`, `--dimensions` e estimativas de RAM/quantização. Para provedores alternativos, informe `--provider` e `--manifest-dir` com manifesto privado revisado, servidor já ativo em loopback e identidades disponíveis. O runner não instala nem inicia servidores, não autoriza rede externa, não usa o banco principal, registra as ferramentas efetivamente despachadas e confirma que a prévia do Planner não persiste um projeto. Perfis CPU são estimativas de admissão, não seleção física do dispositivo. Resultados e traceback são dados sintéticos de teste. Benchmark usa três casos exatos, não mede inteligência geral nem pico de recursos. O runner não substitui testes de segurança, CI/sandbox nem smoke nativo.

### Histórico confirmado
- HEAD e1ea4ad: mantenedor reportou 342 backend + 4 frontend, Vite, Cargo, Tauri release, lockfiles e smoke geral aprovados. Ollama real: 7/9 verificações aprovadas; agente excedeu orçamento de ferramentas e Planner atingiu timeout de leitura. Benchmark 3/3 exact match, mediana 4909,28 ms; embedding 768 dimensões e recuperação de uma memória aprovados.
- HEAD 4b061f9: após correções, 20 testes direcionados e 347 backend aprovados (8,26 s, dois avisos). Repetição real em 044dbda não pertence à PR #64 e não valida as correções.
- Merge de atualização 08acc64: incorpora master bad8f43 (controles de agentes, grafo de memória, reações de chat), preserva o limite de três chamadas e as verificações de revogação. Nenhuma mudança em master. A regressão e inferência real devem ser executadas novamente no HEAD final, incluindo build e smoke nativo; não reutilizar evidência como aprovação de código modificado.
