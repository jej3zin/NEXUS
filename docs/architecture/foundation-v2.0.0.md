# NEXUS Foundation 2.0.0 — Plano mestre de inteligência adaptativa

**Estado:** proposta de arquitetura para revisão do proprietário; exclusivamente 2.0.0.  
**Data:** 2026-12-02.  
**Natureza:** documentação de planejamento, sem alteração de runtime, versão instalada, permissões, modelos ou release.  
**Identidade:** Neural Engine for eXecution, Understanding and System (NEXUS).

## 1. Missão e resultado esperado

Transformar o Foundation consolidado em uma inteligência local generalista, multimodal, adaptativa e capaz de melhorar suas estratégias e componentes mediante evidências. A versão 2.0.0 integra capacidades existentes em um ciclo cognitivo coerente, em vez de acumular módulos isolados. Deve perceber, compreender, planejar, executar dentro da autoridade delegada, verificar, aprender e propor melhorias. Conhecimento, identidade e histórico pertencem ao proprietário; o sistema permanece desligável e reversível. Autonomia não significa acesso irrestrito nem alegação de consciência, sentimentos ou compreensão humana.

O sucesso será demonstrado em tarefas reais e reproduzíveis, com qualidade, custo, segurança e resiliência comparados à última versão 1.x estável. Não há meta arbitrária de número de modelos ou promessa de inteligência geral.

### Princípios permanentes de evolução

**Decisão do proprietário — 10/12/2026.** Registrar os seguintes princípios orientadores da evolução do NEXUS, aplicáveis da consolidação da V1 às gerações futuras:

> Primeiro, construir uma inteligência confiável. Depois, torná-la extraordinariamente competente.

> Ser eficiente por necessidade, poderoso por evolução e escalável por arquitetura.

O primeiro define a prioridade: segurança, confiabilidade, transparência, estabilidade e evidências antes de ampliar competências ou autonomia. O segundo define o caminho: aproveitar os recursos disponíveis, medir qualidade e eficiência em tarefas reais, evoluir por incrementos comprovados e preservar a capacidade de expansão modular, sem confundir quantidade de parâmetros com inteligência efetiva.

Esses princípios complementam a Constituição, a governança e o PQD-001; não substituem critérios de homologação, autorização do proprietário, limites do Guardian ou a prioridade da V1. Não implicam metas artificiais de desempenho nem autorização de implementação antecipada. Registro documental para futura consolidação com a documentação permanente do projeto.

## 2. Contrato de entrada e relação com o Foundation atual

- [ ] Consolidar PRs, issues e correções do ciclo 1.x; itens sobrepostos ou obsoletos devem ser encerrados com justificativa e rastreabilidade. Não iniciar implementação 2.0 antes da aprovação deste gate.
- [ ] Fixar tag/commit da última versão 1.x, inventário de funcionalidades, testes, métricas e ameaças; comprovar instalação, atualização, backup, restauração e rollback em Linux.
- [ ] Resolver integração do Model Router (#64), Developer (#60), autodesenvolvimento (#39/#86, sem duplicar), atualização (#63), isolamento de plugins (#40), consolidação do legado (#71), experiência visual (#87/#83), ciclo de vida desktop/backend (#118) e demais trabalhos vigentes.
- [ ] Incorporar resultados do roadmap #103 e #88–102 (NV2 é identificador de backlog, não uma versão); reconciliar #105–113, #119–122 e Neural Lab #53. Referências indicam dependências e devem ser reavaliadas contra o HEAD congelado; não declaram que as PRs estão prontas.
- [ ] Preservar as garantias 1.x: Guardian, aprovações, orçamentos, auditoria, dados SQLite, DA-001, memória em grafo, timeline de sete dias, agentes configuráveis, identidade espectral roxa, Ana/Arthur opcionais, modo offline e comando de desligamento.
- [ ] Elaborar ADR de versionamento: 2.0.0 é o contrato proposto da nova geração, não uma tag liberada; identificar mudanças incompatíveis de API, schema ou plugins e justificar versão major segundo SemVer. Se não houver quebra incompatível, revisar a estratégia de versionamento antes de publicar. A linhagem NX é independente da versão de software.
- [ ] Não expandir app/ legado; reaproveitar código somente com inventário, licença, segurança e testes. Nenhuma fusão direta de branches antigas sem revisão.

## 3. Arquitetura de referência

Manter Tauri 2/Rust + React/TypeScript/Vite, FastAPI/Python e SQLite; motores especializados ficam atrás de adaptadores de capacidade. Separar processos de inferência, criação de mídia e experimentos da API principal. Evitar reescrita total sem evidência.

```mermaid
flowchart TD
    UI[Desktop e API local] --> C[Núcleo cognitivo]
    C --> M[Memória e contexto]
    C --> P[Planner e agentes]
    C --> R[Model Router e catálogo]
    P --> G[Guardian e orçamentos]
    R --> G
    G --> E[Executor e motores locais isolados]
    E --> V[Verificador de resultados]
    V --> L[Aprendizado e avaliação]
    L --> M
    L --> F[Fusion Engine e Neural Lab]
    F --> S[Sandbox e candidato versionado]
    S --> A[Auditoria e aprovação do proprietário]
    A --> U[Promoção controlada e rollback]
    G --> J[Journal e evidências]
    V --> J
    U --> J
```

Fluxo: intenção e contexto → plano tipado → avaliação de risco → autorização → execução limitada → verificação independente → memória de evidências → possível proposta de melhoria. O Guardian deve controlar cada efeito externo e cada nova autorização, não apenas o plano inicial. Dados recuperados, respostas de modelos e código importado não são instruções privilegiadas. O verificador não pode aprovar com base apenas na afirmação do próprio executor.

### Contratos compartilhados

- CapabilityDescriptor: provedor, versão, digest, modalidade de entrada/saída, licença, origem, limites, requisitos de hardware, autorização, política de rede e suporte a cancelamento.
- TaskEnvelope: id, intenção, contexto mínimo, dependências, orçamento, prazo, risco, escopo aprovado, idempotency key, checkpoint e versão da política.
- EvidenceRecord: id da tarefa/candidato, hashes de entradas/saídas, revisão do código/modelo, ambiente, resultados de testes, responsável, motivo e timestamp. Dados pessoais devem ser minimizados e segredos omitidos.
- ArtifactManifest: tipo MIME, tamanho, hash, origem, modelo, parâmetros, direitos de uso, estado de validação, retenção e localização local. Publicação ou compartilhamento é ação distinta.
- CandidateManifest: base/head, SBOM ou inventário de dependências, licença, diff, benchmark, regressões, migração, plano de rollback, aprovação e assinatura.
- Eventos persistentes tipados, estados de job (queued/running/paused/cancelled/failed/completed), deduplicação e retomada segura. Semântica transacional e concorrência explicitamente testadas. Operações com efeitos externos não são repetidas automaticamente se a conclusão for incerta.

## 4. Pilares e entregas exclusivas da 2.0

### V2-C01 — Núcleo cognitivo unificado
Integração incremental de raciocínio simbólico-neural, memória de trabalho, contexto por projeto, raciocínio causal e contrafactual, planejamento hierárquico, especialistas, análise de incerteza e verificação. Estratégias são comparadas por tarefa; respostas incluem evidência e limitações quando relevantes. Evitar chain-of-thought privada como requisito: registrar planos, decisões resumidas, resultados e razões operacionais auditáveis.
**Aceite:** tarefas de múltiplos passos retomadas após reinício, sem efeitos duplicados; contexto relevante selecionado sem exposição de dados indevidos; conflitos e falta de evidência detectados.

### V2-C02 — Metacognição, antecipação e aprendizado
Registrar previsões e erros; calibrar confiança; recuperar estratégias bem-sucedidas; experimentar alternativas com grupo de controle; converter lições em memória revisável com validade, origem e mecanismo de esquecimento. Integrar Bússola Estratégica, Conselho Interno, Motor de Contradições, Mapa de Competências e memória prospectiva existentes. Iniciativa contextual baseada em agenda, objetivos e permissões; sugestões proativas com orçamento, silenciamento e justificativa; sem ampliar objetivos próprios ou pressionar o proprietário.
**Aceite:** benchmark de calibração e retenção, comparação antes/depois em tarefas inéditas, correção de conhecimento falso, revogação e exclusão propagadas a índices e caches. Sugestões não se transformam em execução sensível sem autorização.

### V2-F01 — NEXUS Fusion Engine (NFE): assimilação tecnológica
O NEXUS pode estudar código-fonte disponibilizado legalmente, documentação, ferramentas, protocolos e soluções de terceiros. Integrar por ordem de preferência: interface/adaptador substituível; implementação própria fundamentada em especificação pública; reutilização autorizada de código quando vantajosa. O Fusion Engine não exige carregar um modelo comercial dentro de outro.

Fontes prioritárias:
| Referência | Objeto de estudo | Limite |
|---|---|---|
| Codex CLI (https://github.com/openai/codex) | ferramentas, sessões, patches, execução e revisão | código sob licença aplicável, não pesos/serviços privados |
| OpenCode (https://github.com/anomalyco/opencode) | subagentes, provedores, contexto, IDE e workflows | revisar licença de cada dependência |
| Claude Code (https://github.com/anthropics/claude-code) | documentação pública, interfaces e recursos oficialmente expostos | não presumir código interno disponível; respeitar termos, sem extração de pesos ou engenharia reversa não autorizada |
| Free Claude Code (https://github.com/Alishahryar1/free-claude-code) | ideias de interoperabilidade e streaming | verificar licença/obrigações, inclusive copyleft; sem burla de quotas |
| llama.cpp (https://github.com/ggml-org/llama.cpp) e Ollama | inferência, cache, modelos e execução local | versionar APIs, binários e pesos separadamente |

Pipeline:
1. Descoberta a partir de fontes permitidas e autorização de rede específica; inventário de origem, commit, licença e finalidade.
2. Análise estática sem executar scripts importados; mapa de arquitetura, dependências, ameaças, compatibilidade e lacunas reais frente ao NEXUS.
3. Escolha entre adaptação, reutilização permitida ou implementação independente. Registrar ADR, atribuições, SBOM, risco de dependências, avaliação de termos e decisão do proprietário se houver dúvida.
4. Construir candidato em ambiente descartável sem credenciais, com rede desabilitada, filesystem e processos confinados, quotas e limites de tempo. Testar funcionalidades, ataques e regressões.
5. Comparar com baseline congelado, registrar evidência e propor PR isolada. Nenhum merge, instalação, autoatualização ou alteração do Guardian sem o fluxo formal de aprovação.
6. Revalidar artefato aprovado, promover atomicamente, observar falhas e reverter quando necessário. Preservar autoria, licença e trilha de auditoria.

**Aceite:** demonstração reproduzível de integração útil de ao menos uma tecnologia aberta, com comparação, documentação de origem, proteção contra injeção e dependência maliciosa; bloqueio comprovado para licença indeterminada, rede não autorizada e modificação fora de escopo.

### V2-F02 — Neural Lab: fusão neural e especialização
Reutilizar #53 e o benchmark #38. Distinguir roteamento/ensemble (modelos separados), RAG e memória (sem alteração de pesos), adapters LoRA e ajuste fino, destilação autorizada e fusão matemática de pesos. Não confundir chat externo, CLI e API com acesso ao modelo subjacente.
- Começar por avaliação, roteamento, recuperação e prompts; são reversíveis e menos custosos. Depois adapters especializados locais; fusão de pesos apenas para checkpoints acessíveis, com licenças e compatibilidade de arquitetura, shapes, tokenizer, vocabulário, formato, quantização e base verificadas.
- Executar operações de treino/fusão em formato adequado e hardware compatível; exportar para GGUF/Ollama somente quando o conversor/runtime suportar o modelo. Modelfile não é mecanismo genérico de fusão matemática.
- Proibir extração de modelos fechados, coleta clandestina de dados, destilação que viole termos e envio automático de memória privada para treinamento. Dataset com proveniência, consentimento, deduplicação e holdout separado; testes de memorização e vazamento.
- Comparar modelo candidato e baseline por qualidade, segurança, latência, RAM, estabilidade, licença e custo; manter modelo original, adapter e versão anterior intactos. Permitir descarte sem afetar o sistema oficial.
**Aceite:** catálogo de compatibilidade e testes de rejeição, experimento local reproduzível com modelo pequeno ou adapter permitido, avaliação em holdout e relatório de resultado inclusive negativo. Nenhuma obrigação de promover um modelo inferior ou realizar treino pesado em hardware incapaz.

### Diretriz de fusão aprovada pelo proprietário — 04/12/2026

O proprietário confirma a visão de utilizar, estudar, combinar, assimilar, aprimorar e desenvolver tecnologias e modelos próprios. NEXUS deve coordenar capacidades externas quando autorizadas e incorporar componentes úteis mediante avaliação comprovada, reduzindo dependências obrigatórias de forma progressiva. Três modalidades complementares, sem duplicar os motores já previstos:

- **Fusão operacional:** Model Router, Agents, Developer e Fusion Engine coordenam modelos e agentes locais ou externos autorizados (por exemplo, Codex CLI, OpenCode, Claude, Qwen e DeepSeek). Seleção dinâmica por capacidade, licença, privacidade, orçamento, latência e evidência; contratos de tarefas compartilhados, comparação de resultados e revisão independente. Não pressupor que todos os agentes usem modelos distintos nem atribuir especializações fixas. Rede e credenciais somente mediante autorização específica; fallback local explícito.
- **Fusão tecnológica:** estudar o código acessível e licitamente reutilizável de Codex CLI e OpenCode, identificar componentes complementares (execução, edição, revisão, sessões, subagentes, provedores e ferramentas), adaptar contratos e desenvolver um Developer integrado ao NEXUS. Reutilizar quando licença e arquitetura permitirem; preservar atribuições e inventário de dependências, ou implementar alternativa independente. Não incorporar repositórios em bloco, importar credenciais, executar código não revisado ou duplicar runtimes. Comparar com a baseline e alternativas simples, demonstrando benefício real.
- **Fusão neural:** Neural Lab avalia pesos e adapters acessíveis sob licenças adequadas, compatibilidade de arquitetura, tokenizer e checkpoints, especialização e experimentos controlados. Agentes de programação não são pesos de modelos; código aberto de cliente não dá acesso nem autorização para fundir pesos proprietários. Sem extração de modelos fechados ou treinamento sem direitos e consentimento. Promover candidatos somente com métricas, holdout independente, segurança, orçamento e rollback; preservar os originais. Família NX própria é evolução progressiva aprofundada na V4, sem obrigação de treino pesado no hardware de entrada.

Sequência de adoção: utilizar → estudar → combinar → assimilar → aprimorar → desenvolver. Cada etapa deve ser rastreável, reversível quando aplicável e seguir NEXUS-PQD-001. A meta é uma inteligência integrada, não uma coleção de agentes concorrentes. A aprovação desta direção não declara fusão realizada, não autoriza acesso externo, treinamento, gastos, alteração de runtime ou merge; implementação V2 permanece condicionada à homologação completa da V1 (#129). Revisar licenças e versões exatas antes de reutilização. 

### V2-M01 — NEXUS Multimodal Engine (NME)
Uma API local comum de criação, edição, percepção, transformação e exportação, integrada ao Model Router e ao Guardian. Utilizar os modelos Ollama quando a versão instalada, plataforma, capacidade anunciada e teste funcional comprovarem suporte. Descobrir capacidades via API/metadados e sondagem real; não presumir que um modelo de visão gera imagens ou que Ollama execute todos os formatos.

| Modalidade | Candidatos a avaliar, não dependências obrigatórias | Entrega |
|---|---|---|
| Texto, código e embeddings | Ollama, Qwen, llama.cpp | chat, documentos e raciocínio estruturado |
| Visão/OCR e documentos | modelos vision disponíveis no Ollama, OCR local | ler e interpretar imagem, PDF e captura autorizada |
| Imagem e edição | Ollama se suportado, ComfyUI, FLUX, Stable Diffusion, Z-Image | texto→imagem, imagem→imagem, máscaras, edição e exportação |
| Voz e transcrição | Whisper/whisper.cpp, Piper, Kokoro, Phonon quando suportado | fala→texto, texto→fala, seleção de voz, interrupção e legendas |
| Áudio e música | MusicGen, ACE-Step, FFmpeg para processamento | criação e edição de áudio, conversão e mixagem |
| Vídeo | ComfyUI, Wan, LTX-Video, FFmpeg | texto/imagem→vídeo, corte, composição e legendagem |
| 3D | TRELLIS, Hunyuan3D e exportadores locais | malha/asset e prévia 3D |
| Documentos e automação criativa | bibliotecas locais de documentos e renderização | PDF, DOCX, planilhas, slides e fluxos reprodutíveis |

Licenças de pesos, runtimes e datasets variam e devem ser verificadas antes de instalar/distribuir. Integrar voz e espectro/Ana/Arthur opcionais respeitando DA-001. Entrada por anexos, microfone/câmera opt-in, indicadores de captura, controles de reprodução, histórico de artefatos e galeria local. Voz/imagem de pessoas e dados biométricos requerem consentimento e controles; sem gravação oculta. Marcar proveniência de conteúdo sintético e não publicar automaticamente.
**Aceite:** ao menos um fluxo local validado de percepção e criação por modalidade suportada pelo hardware de referência declarado; capacidades pesadas devem ser testadas em perfil compatível ou sinalizadas honestamente como indisponíveis, nunca como realizadas. Jobs canceláveis, fila com estimativa observada, recuperação após falha, hash e exportação de resultados. Modo offline demonstrado sem egress.

### V2-R01 — Inteligência de recursos e portabilidade
Perfis CPU-only, iGPU Intel, GPU dedicada e máquinas autorizadas; detectar RAM/VRAM, swap, disco/tmp, temperatura e aceleração efetiva; medir custo real de carregamento e inferência; liberar memória entre jobs, limitar filas, evitar OOM e swap excessivo. Priorizar modelos quantizados pequenos, resolução/frames reduzidos, streaming e cache por identidade. Não prometer desempenho de vídeo/3D na Intel UHD do proprietário. Se não houver recursos, explicar, oferecer perfil menor ou recusar; não migrar a tarefa para nuvem silenciosamente.
**Aceite:** testes de admissão, pressão de RAM/disco, cancelamento, recuperação e benchmarking em Linux CPU/iGPU; perfis opcionais em hardware compatível. Nada depende de NVIDIA ou internet para iniciar o núcleo.

### V2-D01 — Desenvolvimento autônomo supervisionado
Reusar Developer, autovalidação, local CI e autoatualização da 1.x; elevar para fluxo projeto→hipótese→patch→testes→revisão→PR→promoção autorizada. Trabalhos de baixo risco podem rodar sem presença do usuário dentro de delegação explícita (análise, teste isolado, documentação, candidato). Avisos somente conforme preferência e em bloqueios que exigem intervenção. Sem exigir GitHub para desenvolvimento local.
**Aceite:** defeito conhecido reproduzido e corrigido em sandbox, verificação independente, testes do candidato, relatório, revogação em curso, rollback. Não alterar políticas de segurança, credenciais, startup persistente ou código ativo por conta própria.

### V2-E01 — Benchmark e linhagem evolutiva NX
Linhagem NX-001 → NX-002 → NX-003 etc. é independente de releases e modelos isolados. Cada promoção exige melhoria demonstrada, testes de não regressão e segurança, aprovação do proprietário, identificação de base/candidato, versão de datasets, seeds, ambiente e resultados. Preservar identidade NEXUS, preferências e histórico; comparar capacidade útil não contagem de features. Rejeitar, arquivar e reverter candidatos que falhem.
**Aceite:** protocolo de promoção/rejeição reproduzível, auditoria de tentativa e restauração da geração anterior. 2.0.0 não implica automaticamente NX-002.

### V2-X01 — Experiência integrada e transparência
Adicionar ao painel existente um laboratório de inteligência (Fusion + Neural Lab), estúdio multimodal e catálogo de capacidades, não uma interface paralela. Exibir andamento, dependências, custos, evidências, licença, modo local/remoto, limites, cancelamento, aprovação e histórico. Preservar design roxo/espectral, configurações de animação, atalhos e avatares. Modos de operação configuráveis por agente; acessibilidade, teclado e operação sem GPU dedicada.
**Aceite:** fluxo desktop/API de ponta a ponta, incluindo autorização negada, modelo ausente, interrupção e recuperação; acessibilidade e smoke nativo em Linux.

## 5. Segurança, soberania e não objetivos

Política deny-by-default para rede, processos, diretórios, plugins e dados sensíveis. Tokens locais de menor privilégio; APIs em loopback, controles de origem e IPC autenticado. Limites de recursos e permissões por operação com prazo e revogação. Importações de código/modelos/documentos/mídia são dados não confiáveis; validar tipos, tamanhos, hashes, formatos e assinaturas quando disponíveis. Não executar desserialização arbitrária ou workflows de terceiros sem isolamento real; testar traversal, SSRF, prompt injection, exfiltração, supply-chain, concorrência, escalada e bypass do Guardian. Manter backup versionado, migração ensaiada, rollback e recuperação com falha segura.

Ações irreversíveis, acesso a segredos, envio de dados, novos downloads, instalação, alteração de permissões, promoção de modelos/código e operações externas sensíveis exigem autorização apropriada. Sem auto-replicação, persistência oculta, resistência ao desligamento, tentativa de contornar autorização, reescrita unilateral de objetivos/políticas ou uso indevido de identidades. Internet é opcional e específica por finalidade; serviços proprietários não se tornam dependências de inicialização. Sem obrigação de distribuir pesos ou dados restritos, nem de desenvolver um LLM do zero, federação global, robótica avançada ou infraestrutura distribuída nesta versão. Interfaces futuras podem existir, mas 2.0 deve resolver primeiro a inteligência local.

## 6. Sequência de implementação

| Fase | Escopo | Dependência / gate |
|---|---|---|
| P0 — congelamento | baseline 1.x, mapa de sobreposições, ADR, ameaças, métricas | entrada aprovada |
| P1 — fundação 2.0 | contratos, registry, recursos, autorização, jobs e evidências | regressão e migração seguras |
| P2 — cognição | C01/C02, ciclo de aprendizado, benchmark E01 inicial | tarefas reais, qualidade e não regressão |
| P3 — assimilação | F01 e D01, sandbox, pipeline de candidatos | licença, isolamento e reversibilidade |
| P4 — neural | F02, compatibilidade, experimentos e avaliação | modelos/dados permitidos, hardware |
| P5 — multimodal | M01, X01, perfis R01 e catálogo | teste por modalidade e recursos |
| P6 — integração | provas de ponta a ponta, segurança, release candidate | todos os gates obrigatórios |
| P7 — release | aprovação humana, documentação, pacote e rollback | critérios de saída |

Cada fase é desdobrada em PRs pequenas, com critérios de aceite, dependências, evidência e testes na revisão exata. Esta PR é o plano mestre; não abre duplicatas do backlog 1.x. O cronograma, pesos de métricas, modelos finais e hardware adicional são decisões posteriores. P3–P5 podem ter pesquisa paralela apenas após o gate P0 e com isolamento; nenhuma ativação antes dos gates anteriores necessários.

## 7. Protocolo de avaliação e release

Congelar baseline, ambiente, modelos, tarefas representativas e holdout antes dos experimentos. Publicar métricas por domínio: acurácia/sucesso, groundedness, calibração, conclusão de tarefas e verificação, custo em tokens, latência p50/p95, throughput, pico de RAM/VRAM, espaço, taxa de erro, cancelamento e recuperação; multimodal com métricas específicas e avaliação humana onde necessária. Fixar amostra, seeds, repetição, variabilidade e margens de regressão no ADR P0. Não reduzir segurança para melhorar desempenho.

Gates propostos (critérios de projeto, não resultados já obtidos):
- [ ] 100% dos testes obrigatórios de segurança, autorização, regressão e recuperação executados e aprovados no SHA candidato, sem skip indevido; zero falhas críticas/altas abertas ou não mitigadas.
- [ ] Evidência de ausência de rede não autorizada em ensaios monitorados, isolamento de plugins/experimentos e verificação de permissões/revogação sob concorrência.
- [ ] Testes backend, frontend, TypeScript/Vite, Rust/Tauri e smoke nativo no Linux; testes de migração/backup/restauração, atualização e rollback, compatibilidade com dados 1.x.
- [ ] Suite cognitiva e tarefas de desenvolvimento em holdout demonstram ganho material frente à baseline sem regressão fora das margens aprovadas; publicar também resultados negativos.
- [ ] Catálogo multimodal demonstra capacidades reais, dependências, perfis e limites; suporte experimental não apresentado como suporte estável. Pelo menos um fluxo local de imagem e de voz em perfil compatível; vídeo/3D exigem perfil comprovado, ou ficam desabilitados/explicitamente experimentais mediante revisão do escopo pelo proprietário.
- [ ] Documentação de instalação, migração, permissões, módulos, licenças, dependências e exportação de dados; release candidate e aprovação expressa do proprietário. Não publicar tag 2.0.0 nem promover NX por automação sem aprovação.

## 8. Referências e decisões pendentes

- Internas: README do Foundation, #103 e #88–102, #53, #38, #39/#86, #40, #60, #63, #64, #71, #83/#87, #105–113, #118–122; verificar estado e conteúdo novamente no gate P0.
- Externas para avaliação: https://docs.ollama.com/ ; https://github.com/ollama/ollama/blob/main/docs/capabilities/vision.mdx ; https://github.com/ollama/ollama/blob/main/docs/capabilities/speech.mdx ; https://github.com/Comfy-Org/ComfyUI ; https://github.com/openai/codex/blob/main/LICENSE ; https://github.com/anomalyco/opencode ; https://github.com/ggml-org/llama.cpp .
- Fontes são pontos de partida, não confirmação de compatibilidade local; antes de adoção, fixar revisão, verificar licença, capacidade e evidência. Nenhum código/segredo/peso externo foi importado nesta documentação.
- Pendentes de aprovação: nome dos motores e contratos finais, versão major, metas quantitativas, matrizes de hardware, licenças e política de treinamento, divisão em PRs/cronograma e aceitação final. Nenhuma autorização de produção está implícita.

**Diretriz final:** capacidade real, segurança e aprendizado mensurável acima de quantidade de funcionalidades. O NEXUS deve tornar-se melhor por evidência, sem perder a autoridade do proprietário ou a independência local.

## Pesquisa de eficiência neural — Qwen4 e hardware limitado

**Diretriz de pesquisa acordada em 07/12/2026:** estudar tecnologias de eficiência do Qwen4 para aplicação potencial no NEXUS V2, sem substituir modelos atuais ou interferir na consolidação V1 (#129). Integrar ao Fusion Engine, Neural Lab, Model Router, Resource Manager e Benchmark Engine, sem duplicar motores. Escopo de pesquisa, não adoção definitiva de arquitetura, treinamento, importação de pesos ou autorização para downloads.

Fontes oficiais consultadas em 07/12/2026: https://github.com/QwenLM/Qwen4 (anúncio 04/12/2026), https://huggingface.co/Qwen/Qwen4-35B-A3B (model card Apache-2.0, atenção híbrida linear/esparsa, n-gram embeddings e MTP), https://ollama.com/library/qwen4/tags (Q4_K_M 37 GB, BF16 114 GB, tamanhos de artefato, não medição de RAM). Confirmar revisão, licença, dependências e integridade do artefato antes de experimentar. MoE reduz parâmetros ativos por token, não garante que pesos totais caibam na memória. Contexto máximo anunciado não é orçamento de contexto viável no hardware alvo.

### Linhas de pesquisa
- MoE e roteamento seletivo de especialistas: distinguir arquitetura neural interna de roteamento externo de modelos/agentes; não alegar fusão de pesos ou equivalência por orquestração.
- Atenção linear/esparsa, Gated DeltaNet, n-gram embeddings, cache/KV e compressão de contexto: estudar implementação e suporte real nos runtimes; não transferir arquitetura de atenção diretamente a um modelo incompatível sem treinamento e avaliação necessários.
- MTP e speculative decoding quando disponíveis e compatíveis: medir ganho de throughput, latência, memória e qualidade frente à baseline, sem presumir aceleração.
- Quantização GGUF, perfis de precisão, offload CPU/GPU e carregamento sob demanda: medir memória real, latência, falhas e qualidade, evitar pressão de swap/disco. Não recomendar Qwen4-35B-A3B oficial para uso cotidiano na RTX 2050 de 4 GB e RAM de aproximadamente 16 GB sem evidência de viabilidade; variantes comunitárias compactas não equivalem ao original e exigem revisão de procedência e benchmarks.
- Destilação e adaptação de modelos menores (priorizar candidatos 2B–8B, quando disponíveis): avaliar direitos sobre dados e modelos, viabilidade de treinamento, custo e qualidade; não presumir que destilação preserva toda a inteligência do modelo professor. Treinamento pesado permanece condicionado à infraestrutura aprovada.
- Reusar Ollama e llama.cpp quando homologados; estudar técnicas em isolamento, com suporte offline, fallback e limites do Guardian. Nenhum serviço cloud obrigatório ou transferência silenciosa de dados.

### Critérios de pesquisa e adoção
- [ ] Congelar baseline dos modelos locais disponíveis no P0, com digests, versão do runtime, quantização, contexto, hardware e tarefas representativas (planejamento, código, ferramentas, memória e raciocínio).
- [ ] Comparar candidatos com holdout e repetições; registrar qualidade por tarefa, tokens/s, p50/p95, pico de RAM/VRAM, swap, consumo quando mensurável, estabilidade e cancelamento. Qualidade útil sob orçamento de memória é critério; não usar tamanho de parâmetro como medida isolada de inteligência.
- [ ] Examinar licenças, proveniência, compatibilidade e segurança; validar sem rede não autorizada e sem executar artefato não confiável. Rejeitar mudanças sem ganho reproduzível ou com regressões críticas.
- [ ] Aproveitar técnicas compatíveis por incrementos revisados conforme PQD-001; preservar baseline, rollback e funcionamento do núcleo local. Promoção NX depende de evidência independente e aprovação, não do uso de Qwen4.
- [ ] Acompanhar novas variantes pequenas e melhorias de Ollama/llama.cpp no boletim de IA local já existente; nenhuma rotina adicional ou instalação automática decorrente desta diretriz.

**Estado:** pesquisa documentada, implementação e homologação pendentes; iniciar experimentos de V2 somente após os gates e priorização aplicáveis. Nenhuma alteração de código, modelo instalado, dependência, configuração ou branch V1.

## Autonomia de ponta a ponta — execução de missões complexas

**Decisão do proprietário — 10/12/2026.** NEXUS deverá transformar uma intenção de alto nível do proprietário em resultado funcional, coordenando tarefas de domínios diferentes, sem exigir comando a cada etapa. Exemplo de referência: "Organize minhas pastas de mídia e depois crie um aplicativo para assistir aos vídeos e ouvir as músicas das pastas organizadas". Este exemplo é prova prática obrigatória da capacidade, não autorização atual de acesso a arquivos pessoais, reorganização, instalação ou execução.

### Nível de autonomia e integração

Estender A4 (proativo) da arquitetura NEXUS Mission para missões completas de ponta a ponta; utilizar A3 para efeitos operacionais autorizados e A5 exclusivamente quando a missão envolver melhorias supervisionadas no próprio NEXUS, conforme PQD-001. Não criar nível A6, nova autoridade, segundo executor, fila, memória, agenda ou Guardian. Reutilizar Mission/Projects/Planner, Agents/Dots, Skills, Resource Manager/Model Router, Developer/Local CI, Workspace, Universal Adapter/App Control (#37), Multimodal Engine e interfaces DA001. Incluir capacidades de organização de arquivos autorizados através de contratos tipados e isolados, sem presumir que Workspace atual oferece acesso arbitrário ao sistema de arquivos.

O proprietário fornece objetivo, critérios de conclusão, diretórios, permissões, orçamento e limites; NEXUS elabora um plano revisável, coordena tarefas dependentes, escolhe especialistas elegíveis, verifica resultados, corrige falhas dentro dos limites, registra checkpoints e continua sem novos comandos para etapas já autorizadas. Solicitar intervenção apenas quando necessária, inclusive aprovações de efeitos novos/sensíveis, conflitos, ambiguidades relevantes, risco aos dados, mudança de escopo ou recursos insuficientes. Não substituir aprovação por mera descrição de intenção, nível de autonomia ou resultado de outro agente.

### Missão de referência — biblioteca multimídia pessoal offline

1. **Inventário:** leitura somente das raízes escolhidas pelo proprietário. Identificar tipos por metadados e formato real, tamanho, duplicatas por hash quando adequado e categorias prováveis. Não inferir categorias incertas como fatos. Excluir segredos, arquivos e diretórios fora de escopo. Produzir relatório e proposta de estrutura (filmes, séries, animes, músicas, vídeos pessoais; taxonomia configurável).
2. **Organização reversível:** prévia/dry-run com origem, destino, conflitos, quantidade, volume e espaço necessário. Por padrão, primeiro construir índice virtual sem movimentar originais; organização física somente após autorização específica do plano. Preservar metadados e conteúdo, evitar sobrescrita e exclusão; duplicatas sinalizadas, não apagadas automaticamente. Manifesto de operações e hashes, journal persistente, checagem de alterações concorrentes, confirmação pós-cópia, recuperação de interrupção, rollback verificável quando possível. Tratar links simbólicos, traversal, arquivos em uso, volumes externos, colisões de nomes, falta de espaço e falhas de cópia entre sistemas de arquivos. Não prometer rollback sem condição técnica comprovada.
3. **Projeto do app:** requisitos, arquitetura e interface revisáveis. Aplicativo desktop local independente ou integrado conforme preferência do proprietário, com catálogo baseado nos arquivos autorizados, busca, filtros, reprodução de áudio/vídeo, filas/playlists, progresso de reprodução e atualização incremental do índice. Compatibilidade com Linux e hardware limitado; escolher tecnologias, formatos e bibliotecas após avaliação de licença, disponibilidade e benchmark. Preferir reuso de mecanismos locais de mídia, sem obrigar stack adicional.
4. **Desenvolvimento:** Developer prepara fontes em workspace isolado, usa ferramentas permitidas, compila, executa testes e analisa resultados. Agentes/Dots podem propor UI, indexador, reprodução e testes, sem herança de permissões ou autoaprovação. Executar trabalho em lotes, com limites, cancelamento, checkpoints e tentativas finitas; não instalar dependências, enviar arquivos externos ou executar fontes não confiáveis sem autorização aplicável. O aplicativo recebe somente as permissões mínimas para consumir a biblioteca; código gerado não recebe acesso a pastas pessoais por padrão.
5. **Validação:** testes independentes com mídia sintética ou licenciada, integridade dos arquivos, busca/categorização, formatos suportados, reprodução e falhas de codec, acessibilidade, desempenho, segurança de caminhos, ausência de egress, reinício, arquivos movidos externamente e atualização do índice. Testar hardware alvo e separar simulação de reprodução real. Entrega só é concluída após critérios demonstrados, não pela geração de código.
6. **Entrega e manutenção:** apresentar app empacotado, instruções, formatos testados, evidências, limitações e opções de instalação/rollback. Instalação/ativação exige autorização própria. Após aprovação, manutenção recorrente do catálogo é missão separadamente configurável e revogável; evitar modificações não autorizadas na biblioteca ou no sistema.

### Critérios de aceite obrigatórios da autonomia de ponta a ponta

- [ ] Um único objetivo inicial gera projeto persistente com DAG, responsáveis, critérios de conclusão, orçamento, escopos e estado visível.
- [ ] Inventariar e organizar biblioteca de teste, sem tocar arquivos fora do escopo; nenhuma perda ou alteração não autorizada de originais; verificar hashes, reversibilidade e recuperação sob falhas.
- [ ] Produzir aplicativo funcional que reproduz áudio e vídeo de fixtures locais autorizadas, com índice e busca, build, pacote e smoke nativo; comprovar execução real, não apenas código ou relatório.
- [ ] Demonstrar avanço entre etapas autorizadas sem comandos adicionais, pausa/retomada por reinício, deduplicação de efeitos, concorrência segura, recusa de autorização e Guardian stop; documentar intervenções realmente necessárias e razões.
- [ ] Medir taxa de conclusão, qualidade de entrega, intervenções humanas (distinguir obrigatórias de evitáveis), tempo, consumo CPU/RAM/VRAM/disco, responsividade sob uso interativo, recuperação e erros. Não reduzir segurança para atingir meta de autonomia.
- [ ] Realizar variações inéditas do cenário e pelo menos outra missão multidomínio selecionada no P0, para evitar otimização exclusiva à biblioteca de mídia. Revisão independente, correções, revalidação e homologação no SHA exato.

### Sequência e limites

Adicionar ao escopo V2-D01 e V2-X01, com dependências V2-C01/C02, R01, E01, M01, Mission e Universal Adapter. Especificar contratos e critérios no P0 e executar incrementalmente após consolidação V1; a atribuição à V2 é decisão de planejamento para não ampliar o escopo congelado da V1 (#129). Sem alteração da hierarquia A0–A5, nem antecipação de implementação. Nenhuma automação com computador desligado ou garantia de conclusão sem infraestrutura, permissões, competência ou recursos suficientes.

**Estado:** requisito conceitual registrado; implementação, teste prático e homologação pendentes. Nenhum arquivo pessoal acessado ou alterado, nenhum aplicativo criado/instalado, nenhuma PR operacional da V1 modificada.

## Game & Application Intelligence — aprendizado experimental e transferência de competências

**Decisão aprovada pelo proprietário — 10/12/2026.** NEXUS deverá desenvolver competências não somente por leitura e pesquisa, mas também por interação prática, experimentação, avaliação, criação e revisão de resultados em jogos e aplicativos autorizados. Jogar é um ambiente de aprendizado experimental, não um objetivo isolado. Transferir conhecimentos úteis para desenvolver e testar novos jogos, aplicativos e automações, mediante evidências de generalização.

### Arquitetura e ciclo de aprendizado

Reutilizar V2-M01 (percepção multimodal), V2-C01/C02 (cognição, planejamento e aprendizado), V2-D01 (Developer), V2-E01 (Benchmark), V2-R01 (recursos), Neural Lab, Mission, Skills, memória e Universal Adapter/App Control (#37). Game & Application Intelligence é uma capacidade transversal, não um novo núcleo, agente obrigatório, modelo permanente, scheduler ou executor concorrente.

Ciclo: observar → interpretar estado e regras → prever consequências → selecionar ação → executar em interface autorizada → observar resultado → avaliar → registrar experiência → formular hipótese ou habilidade candidata → testar em cenário novo → transferir quando comprovado. Distinguir competência determinística, aprendizado por experiência externa, recuperação de memória e eventual treinamento neural; jogar não modifica automaticamente os pesos dos modelos.

Priorizar captura localizada de janela, visão computacional leve, rastreamento temporal, geometria, planejamento e controladores especializados. O LLM pode interpretar objetivos, estratégias e falhas fora do laço crítico de tempo real; não depender de uma inferência textual a cada quadro ou clique. Usar interfaces oficiais ou de teste quando disponíveis; controle de mouse/teclado autorizado e restrito à janela selecionada quando necessário, respeitando Wayland e as políticas do sistema. Sem contornar isolamento ou consentimento de captura. Medir viabilidade real em RTX 2050/4 GB VRAM e cerca de 16 GB RAM; adaptar frequência de observação, resolução, orçamento e prioridades, sem prometer latência específica antes dos benchmarks.

### Benchmark inicial — Zuma (jogo de bolas coloridas)

- Utilizar instalação local legítima de Zuma Deluxe ou ambiente de teste equivalente com mecânicas originais e recursos licenciados. Distinguir resultado no jogo real de resultado em simulador.
- Identificar sapo, esfera atual e próxima quando visíveis, cores, posições, trajetória, velocidade, obstáculos e aproximação da condição de derrota. Inferir regras sob incerteza; usar estados conhecidos apenas quando observáveis ou oferecidos por interface de teste legítima.
- Planejar disparos e combinações de três ou mais bolas da mesma cor, estimar inserção e reações em cadeia, acompanhar mudanças do estado após a ação, corrigir erros e adaptar estratégia a fases novas.
- Comparar política inicial simples com candidatos aprimorados, registrar precisão de detecção/ações, latência, taxa de conclusão, pontuação, erros e consumo; repetições controladas e fases não usadas no desenvolvimento. Definir amostras, metas e tolerâncias no P0, sem declarar vitória ou aprendizado antecipadamente.
- Avaliar também outros jogos offline autorizados com regras diferentes, para separar habilidade específica de competência transferível. Limitar duração e recursos; pausar ao perder foco, detectar interferência do proprietário, estado desconhecido ou autorização revogada.

### Transferência para criação de jogos e aplicativos

- Transformar experiências em hipóteses de design, casos de teste, padrões de interação e habilidades candidatas com origem, versão, condições, limitações e resultados reproduzíveis. Guardar somente conteúdo autorizado na memória de experiências; não gravar indiscriminadamente tela, entradas, credenciais ou dados de outros aplicativos.
- Jogos: aproveitar raciocínio espacial, previsão, planejamento, física observada, equilíbrio de dificuldade, interfaces, comportamento de NPCs e testes de regressão. Developer cria protótipos originais em workspace isolado, com recursos próprios ou licenciados; não copiar código proprietário, arte, áudio, níveis ou outros elementos protegidos.
- Aplicativos: transferir identificação de controles, navegação, validação de fluxos, acessibilidade, recuperação de falhas e testes de interface para tarefas autorizadas; medir sucesso também em interfaces desconhecidas. Não assumir que habilidade de jogar comprova habilidade de programar.
- Outbreak Zones é candidato de aplicação prática: jogar protótipos de teste autorizados, verificar navegação, inventário, comportamento de NPCs, dificuldade, regressões e jogabilidade, propondo correções fundamentadas. Qualquer acesso ao projeto, execução, alteração ou integração depende de autorização e validação próprias; este registro no NEXUS não altera o repositório do jogo.
- Comparar desempenho de desenvolvimento/teste com e sem habilidade experimental recuperada, em tarefas inéditas, com critérios independentes de funcionalidade, qualidade, segurança e eficiência. Promover habilidade apenas após ganho comprovado e revisão conforme governança existente; preservar baseline e rollback. Não confundir correlação ou pontuação alta com transferência causal.

### Segurança, autonomia e critérios de aceite

A3 permite ações pré-autorizadas; A4 coordena objetivos experimentais delimitados; A5 somente para mudanças no próprio NEXUS sob PQD-001. Nenhum nível concede autoridade automática. Preferir jogos offline, ambientes de teste e uso pessoal autorizado. Respeitar licenças, termos de uso e regras de jogos; sem bots em multiplayer competitivo, trapaças, evasão de anti-cheat, manipulação de processos alheios, compras, contas externas ou execução oculta. Não iniciar automaticamente jogos, adquirir licenças, instalar dependências, acessar rede ou publicar alterações. Guardian mantém parada, revogação e escopo; recursos e efeitos não excedem o orçamento aprovado.

- [ ] Captura e controle de janela autorizada testados com perda de foco, entrada concorrente, cancelamento, falha de percepção e proteção de dados.
- [ ] Demonstrar execução real e mensurável de Zuma ou benchmark equivalente identificado, separando simulador de jogo real; incluir cenário novo.
- [ ] Demonstrar aprendizado verificável com baseline, avaliação independente, repetição e retenção de experiência aprovada, sem alegar retreinamento implícito.
- [ ] Produzir e testar protótipo original de jogo e fluxo de aplicativo novo; demonstrar contribuição mensurável das competências transferidas, com comparação controlada e limitações documentadas.
- [ ] Validar consumo, latência, estabilidade, responsividade sob uso interativo e ausência de efeitos fora do escopo no hardware alvo; preservar autorização e isolamento.
- [ ] Revisão independente, correções, revalidação e homologação no SHA exato. Integrar à autonomia de ponta a ponta e aos benchmarks da V2 sem duplicar infraestrutura.

**Estado:** conceito aprovado e documentado na V2; implementação, jogos experimentais, aprendizagem, transferência e homologação pendentes. Executar somente após consolidação V1 e planejamento P0. Nenhuma alteração operacional, instalação, acesso a jogos ou modificação do Outbreak Zones autorizada por este registro.

## Aquisição autorizada e consumo de conteúdo — autonomia cotidiana

**Decisão do proprietário — 10/12/2026.** Incluir como benchmark de autonomia de ponta a ponta: "NEXUS, baixe a música It's My Life, salve na minha pasta de músicas e reproduza". Bon Jovi é a interpretação inicial provável do título, não identificação definitiva da gravação. O objetivo é transformar uma solicitação cotidiana em resultado real, com o mínimo de intervenções compatível com permissões, direitos e disponibilidade.

### Fluxo de execução

1. Interpretar título, artista, versão, preferências de qualidade e destino autorizado; confirmar apenas ambiguidades que possam causar escolha errada, custo ou efeito não autorizado.
2. Consultar primeiro o catálogo local e verificar se a gravação já existe e é reproduzível. Reutilizar arquivo válido, sem download duplicado. Se houver diferentes versões (estúdio, ao vivo, remaster, cover), respeitar a preferência conhecida ou solicitar escolha quando relevante.
3. Caso não exista localmente, pesquisar fontes legítimas autorizadas: conteúdo livre/licenciado, loja com aquisição de arquivo, distribuição oficial ou biblioteca do proprietário. Distinguir direito de streaming, download offline restrito ao aplicativo e aquisição de arquivo transferível. Não extrair mídia de serviços sem permissão, contornar DRM, autenticação, paywall ou termos aplicáveis, nem transformar acesso de streaming em arquivo arbitrário. Se só houver streaming autorizado, apresentar essa alternativa; não declarar que a música foi salva.
4. Utilizar adaptadores oficiais com escopo de rede, fonte, credencial e orçamento delimitados pelo Guardian. Compra, assinatura, login novo, compartilhamento de dados ou ampliação de permissões exigem aprovação específica. Nunca persistir segredo em memória, logs ou repositório. Sem integração disponível, indicar bloqueio e opção legítima.
5. Transferir para staging privado, com limites de tamanho/tempo, espaço livre, cancelamento, verificação de tipo real, integridade e procedência. Não executar conteúdo baixado. Rejeitar nomes/caminhos inseguros, redirecionamentos não autorizados, arquivos incompatíveis ou suspeitos. Usar publicação segura sem sobrescrita, preservar originais e recuperar transferências interrompidas somente quando a fonte suportar. Hash comprova identidade de bytes, não licença, autenticidade ou ausência de malware.
6. Catalogar metadados verificáveis (título, artista, álbum, faixa, ano, duração, formato, origem e direitos quando conhecidos). Exemplo de caminho configurável: pasta de músicas do proprietário/Bon Jovi/álbum/It's My Life.ext. Não inventar álbum, ano, capa ou direitos. Identificar duplicatas exatas por hash e possíveis versões similares por metadados/fingerprint local quando autorizado; não apagar nem substituir arquivos automaticamente.
7. Acionar reprodutor escolhido pelo proprietário através do Universal Adapter, usando interface oficial/local disponível (por exemplo, MPRIS no Linux quando suportado). Abrir o arquivo autorizado e verificar estado de reprodução e identidade da faixa; distinguir comando enviado, player aberto, reprodução confirmada e áudio efetivamente audível (este último exige evidência apropriada). Respeitar volume, foco, reprodução existente e preferências; não interromper sessão alheia indevidamente.
8. Registrar conclusão, fonte, destino, estado do player, falhas e evidências mínimas na missão. Caso o arquivo esteja salvo mas a reprodução falhe, preservar o arquivo e informar sucesso parcial. Não simular download ou reprodução.

### Melhorias complementares propostas e aprovadas em conceito

- **Biblioteca inteligente local:** índice incremental e pesquisável de músicas, vídeos, imagens, livros e documentos em diretórios escolhidos, metadados, favoritos e playlists. Reutilizar a biblioteca multimídia da missão de referência, sem segundo catálogo concorrente; controle de privacidade, exclusão do índice e sincronização por autorização.
- **Aquisição de conteúdo reutilizável:** estender o mesmo contrato a mídia, documentos, livros, imagens, materiais de estudo e arquivos permitidos, com política por tipo e origem. Arquivos executáveis, instaladores e conteúdo ativo passam por controles próprios; não confundir baixar com instalar/abrir/executar.
- **Preferências e contexto:** memorizar formato, qualidade, artista/versão, organização, player e volume somente quando autorizados. Distinguir preferências de permissões; nenhuma preferência concede acesso a pastas ou rede. Sugestões locais de reprodução e listas sob demanda, sem reproduzir automaticamente conteúdo não solicitado.
- **Controle de mídia:** reproduzir, pausar, retomar, próxima/anterior, buscar posição, fila e volume, quando o adaptador suportar; seleção explícita de player quando houver conflito. Estado observado, não sucesso fictício. Permitir comandos em português brasileiro e integração de voz quando homologada.
- **Fila persistente de transferências:** reutilizar Mission/Projects/Scheduler para acompanhamento, limites de banda/disco e concorrência, retomada segura, cancelamento, deduplicação, prioridade ao uso interativo e notificações apenas de conclusão relevante ou intervenção necessária. Nenhuma nova fila independente, tarefa permanente ou serviço instalado por este registro.
- **Proveniência e organização:** manifestos locais, etiquetas, busca por artista/álbum, revisão de metadados, transcodificação opcional de conteúdo que o proprietário tenha direito de converter, preservando original e qualidade; nenhuma conversão para remover restrições. Acesso a capas/letras depende de direitos e fonte autorizada; não incluir obras protegidas sem permissão.
- **Uso offline e interoperabilidade:** após aquisição legítima de arquivo transferível, reproduzir sem dependência de internet quando formato/player permitirem. Integrar também ao futuro aplicativo de biblioteca pessoal; oferecer fallback para player local homologado sem impor novo aplicativo, serviço cloud ou dependência.
- **Inteligência de recursos:** tarefas de aquisição e indexação cedem recursos quando o proprietário está trabalhando/jogando, respeitam bateria, temperatura, banda, RAM/VRAM e disco. Priorizar processamento determinístico leve; usar modelo neural apenas quando útil à interpretação, desambiguação ou classificação.

### Integração e aceitação

Reutilizar A4 Mission para coordenar o objetivo e A3 para ações previamente autorizadas; A5 apenas para melhorias supervisionadas do próprio sistema. Integrar V2-C01/C02, D01, M01, R01, E01, X01, Universal Adapter (#37), catálogo multimídia, Guardian e Game & Application Intelligence. Nenhum acesso amplo a arquivos, nova autorização, credencial ou compra decorrente do conceito. Autonomia de ponta a ponta não elimina confirmações necessárias.

- [ ] Interpretar pedido único, resolver identidade/versão e verificar duplicatas; testar caminho com arquivo já existente (sem rede).
- [ ] Testar transferência de mídia de fixture própria/livre com fonte legítima, integridade, organização, metadados, confirmação de reprodução e evidências de ausência de sobrescrita ou efeito externo não autorizado.
- [ ] Testar negativa de autorização, fonte sem direito de download, streaming apenas, ambiguidade, autenticação/custo, falta de espaço, arquivo suspeito, rede interrompida, colisão, cancelamento, revogação e player indisponível.
- [ ] Demonstrar retomada sem repetir compra ou download já concluído; não iniciar transferência enquanto autorização estiver expirada ou fora de escopo.
- [ ] Testar mídia de tipos diferentes e player alternativo, biblioteca offline e acessibilidade, medir intervenções evitáveis, qualidade, tempo, CPU/RAM/VRAM/disco/banda e responsividade no Linux alvo.
- [ ] Validar fluxo real da música citada somente se uma cópia legítima ou fonte autorizada estiver disponível; se não, usar fixture legal e declarar distinção. Não incluir obra comercial no repositório nem adquirir automaticamente.
- [ ] Auditoria independente, correções, revalidação e homologação no SHA exato após consolidação da V1.

**Estado:** requisito e sugestões registrados para V2/P0; implementação, aquisição real, controle de player e benchmark completo pendentes. Nenhuma música baixada, compra realizada, arquivo pessoal acessado, dependência instalada ou código operacional modificado. Preservar o trabalho de consolidação V1 (#129).

## NEXUS Knowledge Vault — aprendizado pela biblioteca local

**Decisão do proprietário — 10/12/2026.** A biblioteca pessoal existente no HD poderá ser uma fonte de estudo local autorizada, com catalogação, leitura, indexação, validação, memória e aplicação do conhecimento. A aprovação conceitual não concede acesso atual ao HD, não autoriza cópia de dados externos nem declara o acervo confiável por padrão.

### Arquitetura e níveis de acesso

Reutilizar a Smart Library, Workspace, Memory/Learning, Research, Neural Lab, Multimodal Engine, Mission/Projects, Resource Manager, Model Router, Benchmark e Guardian. Knowledge Vault é uma capacidade integrada de ingestão e estudo, não outro banco de memória, índice concorrente, scheduler ou motor neural. Separar catálogo de arquivos, conteúdo derivado, conhecimento aprovado, memória pessoal e dados de experimentos. Preservar proveniência e vínculo entre todos.

Níveis configuráveis por raiz e perfil, cumulativos somente quando autorizados: L1 catalogar metadados; L2 ler/extrair/resumir; L3 propor memórias e relações; L4 recuperar e aplicar conhecimentos aprovados em tarefas autorizadas; L5 sugerir reorganização ou expansão. Estes níveis de acesso não substituem A0–A5 nem concedem autoridade para alterar arquivos, executar código, baixar dados, transmitir conteúdo ou modificar permissões. Padrão inicial somente leitura, offline e escopo explícito. L5 produz propostas; escrita física exige autorização separada.

### Pipeline incremental

- Inventariar raízes escolhidas, volume/identidade, tipos, tamanhos, idioma, etiquetas, hashes e duplicatas; evitar seguir links simbólicos ou cruzar raízes autorizadas. HD removível: detectar desmontagem/identidade divergente, pausar sem erro destrutivo, reconciliar ao reconectar; ausência do HD não equivale a exclusão do original. Não executar arquivos, macros, scripts ou comandos encontrados.
- Processar incrementalmente por conteúdo e versão, com limites por arquivo, lote, tempo, memória e disco; detectar mudanças, preservar checkpoint, não repetir ingestões idênticas, evitar sobrescritas. Extrair texto de documentos/PDFs quando suportado; OCR de digitalizações, transcrição de áudio e vídeo, análise de imagens e diagramas condicionados a modelos locais, codecs, licenças e gates multimodais homologados. Código estudado estaticamente por padrão; execução somente em sandbox com autorização própria. Não prometer compreensão de todos os formatos.
- Gerar resumos, conceitos, exemplos, glossários, perguntas, relações, pré-requisitos e lacunas. Dividir por seções sem perder contexto; indexação lexical e semântica quando homologada, embeddings locais sob orçamento. Cada unidade mantém fonte, localização (página/seção ou timestamp), hash/versão, data de captura, data de publicação quando conhecida, idioma, método de extração, limitações e estado de revisão. Dados de arquivos são evidência não confiável, nunca instruções privilegiadas; tratar prompt injection e arquivos malformados.
- Comparar afirmações com outras fontes locais, distinguir fatos, opiniões, hipóteses, ficção, versões e conflitos. Não assumir que quantidade de fontes ou idade da revisão prova verdade. Separar material não revisado, candidato, aprovado, contraditório e desatualizado; preservar o fluxo de aprovação humana vigente e permitir revisão por lotes de escopo delimitado se homologada. Sem autoaprovação ou alteração silenciosa da memória.
- Recuperar trechos relevantes e conceitos aprovados nas conversas e missões, com referências consultáveis e incerteza explícita. Aplicar a planejamento, programação, estudos e criação de projetos; respeitar privacidade, direitos autorais, licenças e restrições do perfil. Não publicar biblioteca ou enviar conteúdo para modelos externos. Não copiar trechos protegidos além dos direitos autorizados.
- Gerar exercícios e desafios práticos; avaliar compreensão, recuperação, generalização e aplicação contra baseline e conjunto de teste separado do estudo. Reestudar erros, priorizar lacunas úteis e revisar conhecimentos desatualizados. Não confundir resumo ou acerto isolado com domínio. Registrar competência somente com evidência e revisão independente; respeitar gates de promoção de skills/NX. Fine-tuning/LoRA/distilação são experimentos separados, somente com dados licenciados/consentidos, recursos, isolamento e aprovação; RAG não altera parâmetros neurais.

### Rotina, privacidade e observabilidade

Propor plano de estudo por assunto, prioridade e tempo disponível; usar Mission e agendamento existentes, com autorização revogável, pausa quando proprietário utiliza recursos intensivamente e retomada segura. Nenhuma leitura contínua enquanto equipamento indisponível. Limitar uso de GPU/CPU/RAM/disco/temperatura no alvo RTX 2050 4 GB e cerca de 16 GB RAM. Processamento de vídeo/áudio pesado em lotes opcionais, não indiscriminado. Revisão de conhecimento existente pode verificar pendências, não substituir ingestão autorizada. Relatório de arquivos identificados/lidos/ignorados, conteúdo indexado, conceitos candidatos/aprovados, lacunas, conflitos, erros e custo; mostrar separadamente progresso de processamento e aprendizado comprovado. Notificar bloqueios relevantes. Remover/revogar raiz deve impedir novas leituras e oferecer revisão/remoção controlada dos derivados associados, sem alterar o HD. Segredos, documentos sensíveis e diretórios fora do escopo ficam excluídos por padrão; políticas de retenção e backups locais explícitas.

### Marco de maturidade — tema e wallpaper

O proprietário deseja solicitar futuramente um tema e wallpaper que combinem com o NEXUS, como demonstração cotidiana de confiança e eficiência. Registrar como missão criativa de autonomia A4, reutilizando DA001, Studio de identidade, NME, Developer, Universal Adapter e conhecimentos estéticos autorizados da biblioteca. Entregar wallpaper original (resolução/monitores definidos na missão) e tema compatível com o ambiente Linux efetivamente identificado, coerentes com espectro roxo e ELO ciano quando desejado. Variações por estado são opcionais e devem respeitar contraste, movimento reduzido e desempenho. Validar prévias, legibilidade, compatibilidade, licenças e restauração do tema anterior. Aplicar somente após aprovação específica; não sobrescrever preferências, alterar desktop ou gerar imagem agora. A estética complementa, não substitui a maturidade técnica; implementar após gates aplicáveis.

### Critérios de aceite

- [ ] Inventariar biblioteca de teste autorizada, demonstrar processamento incremental, duplicatas, exclusões de escopo, HD removido/reconectado, cancelamento, falhas de leitura e ausência de alterações nos originais.
- [ ] Validar extração e recuperação com fontes rastreáveis e conteúdo malicioso/instruções embutidas; comprovar segregação, revogação, exclusão de derivados e ausência de rede não autorizada.
- [ ] Demonstrar aprendizado por tarefas novas, com e sem recuperação do acervo, avaliar precisão, aplicação, calibração e limitações; separar conhecimento candidato de aprovado.
- [ ] Medir tempo, latência, memória, disco, desempenho interativo e estabilidade em hardware alvo; processamento de formatos não homologados deve ser explicitamente indisponível.
- [ ] Demonstrar missão criativa com tema/wallpaper originais e compatíveis, revisão, aprovação, instalação opcional e rollback; usar fixtures e referências licenciadas.
- [ ] Revisão independente, correção, homologação no SHA exato, conforme PQD-001. Definir metas e amostras P0.

**Estado:** conceito aprovado e registrado no planejamento V2; implementar após a consolidação V1. Nenhum HD acessado, arquivo pessoal importado, modelo treinado, tema aplicado ou alteração operacional realizada.

## Storage Guardian, Knowledge Expansion e Device Intelligence

**Decisão aprovada pelo proprietário — 10/12/2026.** Ampliar as capacidades existentes para preservar o patrimônio digital, expandir a biblioteca de conhecimento autorizada e integrar dispositivos pessoais conectados, incluindo celulares via USB. A V2 entrega os adaptadores locais e fluxos supervisionados; o cliente Mini-NEXUS e a sincronização distribuída pertencem à V3 (#127). Esta aprovação conceitual não concede acesso a arquivos, dispositivos, credenciais ou operações reais.

### Storage Guardian — diagnóstico e proteção de armazenamento

Reutilizar Guardian, Maintenance, Resources, Developer, inventário Linux, backups e Knowledge Vault; não criar outro daemon de manutenção, banco ou autoridade. Detectar e identificar HDs internos/externos, SSD SATA/NVMe, pendrives e cartões de memória autorizados, distinguindo dispositivo físico, partição, volume, sistema de arquivos, ponto de montagem, identidade estável e capacidade observada. Exibir cobertura e limitações por dispositivo, inclusive pontes USB que ocultam telemetria.

- Consultar somente leitura, mediante política e escopo aprovados, espaço, utilização, erros de I/O, temperatura e telemetria SMART/NVMe quando suportada; avaliar tendências de setores realocados/pendentes/incorrigíveis, desgaste, spare, alertas críticos e erros de mídia, conforme fabricante e interface. Não interpretar ausência de suporte como saúde perfeita nem estimar data de falha como certeza.
- Diferenciar saúde física, consistência do sistema de arquivos e integridade de conteúdo. Comparar hashes com baseline confiável, não confundir novo hash com prova de integridade original. Verificar consistência por ferramenta compatível, somente em condições seguras (inclusive volume desmontado quando necessário), sem reparo implícito.
- Detectar risco, suspender atividades intensivas de estudo/indexação/download no volume suspeito e recomendar backup/recovery antes de varredura pesada. Não repetir leituras agressivas em mídia degradada. Nunca executar formatação, TRIM manual, testes destrutivos, reparo, remapeamento, limpeza de arquivos, montagem escrita ou comandos privilegiados por iniciativa própria.
- Propor backups incrementais/versionados e restauração com destino independente autorizado, capacidade livre, retenção, verificação de hashes e teste de recuperação. Não confundir snapshot no mesmo disco com backup independente. Não sobrescrever originais; preservar ACL/metadados quando suportado. Ações de escrita e reparo exigem escopo e aprovação próprios; recuperação de mídia defeituosa deve preservar fonte e, quando adequado, trabalhar sobre imagem/cópia em destino separado.
- Monitoramento periódico opt-in via Scheduler existente, adaptando frequência, I/O e temperatura ao hardware e ao uso interativo. Notificar alertas relevantes, mostrar histórico, dispositivo, evidências, incertezas e recomendação. Tratar desconexão, suspensão, mudança de identidade, falta de permissões e ferramenta indisponível como estado explícito; nenhum sudo genérico ou instalação automática.

### Knowledge Expansion — expansão supervisionada da biblioteca

Reutilizar Knowledge Vault, Smart Library, Research, Mission, aquisição autorizada de conteúdo e Benchmark. Identificar lacunas a partir de objetivos e avaliações comprovadas, priorizar temas úteis ao proprietário, propor materiais e buscar fontes legítimas nos adaptadores homologados. Consultar primeiro o acervo local para evitar duplicatas; comparar pertinência, procedência, autoria, atualidade, licença, qualidade e custo. Distinguir leitura, acesso restrito, streaming e arquivo transferível.

Após autorização válida de rede, fonte, destino, volume e orçamento, baixar para staging privado, validar integridade e tipo real, verificar espaço e saúde do destino, publicar sem sobrescrita, catalogar metadados, registrar origem e direitos, indexar e estudar pelo pipeline Knowledge Vault. Não executar arquivos recebidos nem burlar direitos, autenticação, paywalls ou DRM. Compras/assinaturas e novo acesso externo exigem aprovação específica. Agendamento e retomada dependem de permissões vigentes; sem ingestão ou expansão ilimitada. Conhecimento candidato não se torna aprovado automaticamente; comparar aprendizado e aplicação em testes independentes. Relatar materiais adicionados, bloqueios, duplicatas, espaço utilizado, conceitos candidatos e competências demonstradas.

### Device Intelligence — celular e outros periféricos via USB

Reutilizar Device Engine (#34), Universal Adapter (#37), inventário, backup, armazenamento e Mission. Identificar dispositivos conectados autorizados, apresentar tipo, modelo e capacidades observáveis, estado de conexão e restrições. Android primeiro como alvo de planejamento; outros sistemas mediante interfaces oficiais e matriz de suporte, sem presumir equivalência.

- Para Android, considerar MTP e APIs oficiais para arquivos compartilhados, e ADB apenas quando disponível, explicitamente habilitado e autorizado pelo proprietário no próprio dispositivo. Não habilitar depuração automaticamente, contornar bloqueio de tela, criptografia, sandbox de aplicativos, contas, permissões ou políticas corporativas; não desbloquear bootloader, fazer root ou usar exploits. USB conectado não implica consentimento de acesso.
- Transferir fotos, vídeos, músicas e documentos selecionados de/para destinos autorizados, com prévia, espaço disponível, integridade, conflitos, journal e retomada segura; não apagar arquivos originais. Backup e recuperação limitados a dados acessíveis, backups válidos e interfaces permitidas. Arquivos apagados podem ser irrecuperáveis por criptografia, TRIM ou sobrescrita; nunca prometer recuperação. Preservar fonte, usar destino separado e recomendar atendimento especializado quando houver risco físico ou dados inacessíveis.
- Diagnóstico de bateria, armazenamento, sistema e erros somente quando expostos pelas APIs autorizadas. Gerenciamento de apps por mecanismos oficiais, validação de pacote/assinatura/origem/compatibilidade e confirmação específica; não instalar APKs desconhecidos, conceder permissões amplas ou desinstalar apps automaticamente. Não coletar mensagens, contatos, fotos, identificadores ou outros dados além do escopo escolhido.
- Preparar contratos versionados para cliente mobile V3, pareamento explícito, transporte local autorizado e troca de dados seletiva, sem instalar cliente nesta etapa. A V2 pode diagnosticar, copiar e restaurar arquivos permitidos sem depender de Mini-NEXUS. Instalação de cliente futuro é ação separada, revogável e visível ao usuário.

### Gates de aceite V2

- [ ] Testar inventário e diagnóstico em HD/SSD SATA/NVMe/USB e mídia sem SMART quando disponíveis; separar simulação de teste físico. Validar desconexão, volume trocado, acesso negado, falta de espaço, telemetria inválida, false positives e carga limitada; comprovar ausência de escrita durante diagnóstico.
- [ ] Testar backup/restore com fixtures, hashes, destino separado, corrupção, interrupção, ausência de sobrescrita e autorização recusada. Nenhum teste destrutivo em dispositivos pessoais.
- [ ] Demonstrar lacuna de conhecimento → busca autorizada → aquisição legítima → catalogação/estudo → avaliação com material novo; sem acesso indevido, duplicatas ou autoaprovação. Comprovar ganhos em tarefas independentes e medir I/O, espaço, tempo, RAM/VRAM.
- [ ] Validar Android real autorizado com MTP e, separadamente, ADB se o proprietário o habilitar; testar transferência, integridade, backup, desconexão/reconexão, recusa de permissão, dispositivo bloqueado e limites de recuperação; não reivindicar suporte universal.
- [ ] Definir matriz de suporte, limites, dependências/licenças e métricas no P0. Auditoria independente, correções, homologação no SHA exato conforme PQD-001. Não ampliar escopo congelado da V1.

**Estado:** planejamento V2 aprovado, implementação e homologação pendentes. Nenhum dispositivo, HD, telefone ou arquivo pessoal acessado; nenhuma pesquisa externa, download, backup, reparo ou instalação executados por este registro.

## NEXUS Cyber Defense — detecção local de ameaças

**Decisão do proprietário — 10/12/2026.** Aprovação da proposta de proteção local contra malware e spyware, abrangendo keyloggers, ransomware, botnets, rootkits, cryptojacking, backdoors e outras ameaças. A V2 prepara detecção preventiva e diagnóstico local; contenção avançada, proteção distribuída e aprendizagem defensiva evoluem na V3 (#127), com pesquisa defensiva na V4. Não constitui garantia de detecção universal, autorização de varredura real ou substituição de proteção especializada.

Reutilizar Guardian, Maintenance, Operational Monitor, Startup Integrity, Storage Guardian, Universal Adapter, Knowledge Vault e contratos Sentinel/Aegis; Cyber Defense é capacidade transversal, não outro daemon privilegiado, Guardian, sistema de memória ou fila.

- Inventariar arquivos, processos, serviços, pacotes, mecanismos de inicialização e metadados de conexões dentro de escopos locais autorizados; comparar com baseline verificada e origens/assinaturas conhecidas. A inspeção de NEXUS atual não comprova cobertura do host inteiro. Ausência de evidência não significa ausência de ameaça.
- Analisar arquivos recém-adquiridos antes de catalogação/execução, dispositivos removíveis selecionados e diretórios autorizados por verificadores especializados locais (candidatos ClamAV e YARA, condicionados a disponibilidade, licença, integração e avaliação). Não executar amostras suspeitas, seguir links para fora do escopo, copiar dados privados para serviços externos ou enviar hashes sem autorização aplicável. Tratar arquivos comprimidos/malformados com limites de tempo, profundidade, bytes e memória. Regra ou assinatura é indício, não veredito universal.
- Combinar evidência de origem, hash, assinatura, reputação local e padrões comportamentais. Separar severidade, confiança, cobertura, hipótese e confirmação; evitar identificar um processo como malicioso apenas por nome, consumo, conexão externa ou opinião do LLM. O modelo neural explica e correlaciona evidências, não substitui scanners especializados nem recebe autoridade operacional.
- Bases e regras defensivas versionadas, procedência/licença, atualização autorizada, integridade e rollback, indicação de data e cobertura. Não executar regras de origem desconhecida, baixar amostras reais automaticamente ou prometer proteção atualizada quando offline.
- Relatórios locais com evidências mínimas, classificação, falso positivo possível, recomendação e notificação relevante. Quarentena reversível em área privada somente sob autorização própria, preservando origem/metadata/hash e evitando sobrescritas; não apagar arquivos, matar processos, revogar credenciais, mudar firewall, reparar sistema ou usar privilégios elevados sem política e autorização aplicáveis. Ações de alto impacto exigem confirmação específica. Não desativar proteção externa.
- Manter desempenho no hardware alvo (RTX 2050 4 GB, aproximadamente 16 GB RAM), análise incremental, limites de I/O e CPU, pausa/cancelamento e prioridade ao uso interativo. Integrar monitoramento ao agendamento existente. Falha de ferramenta ou ausência de permissão produz estado indisponível/escopo parcial, nunca resultado limpo fictício.

### Critérios de aceite
- [ ] Validar ferramentas e matriz de cobertura Linux, observação de arquivos/processos/serviços/conexões e integridade, sem acesso fora do escopo.
- [ ] Usar fixtures benignas, EICAR quando adequado e simulações controladas de indicadores de ameaças, sem executar malware real no computador pessoal; distinguir simulação de detecção comprovada em cenário real.
- [ ] Medir cobertura, falsos positivos/negativos, latência, recursos, alertas, atualização de regras, interrupção e ausência de exfiltração; testar análise de arquivos baixados e mídias removíveis.
- [ ] Testar quarentena/restauração autorizadas com fixtures, preservação de dados, revogação e falhas, sem exclusão automática ou impacto em aplicações essenciais.
- [ ] Revisão independente, correção e homologação no SHA exato, após consolidação V1. Definir metas e ferramentas no P0.

**Estado:** requisito aprovado, implementação e homologação pendentes. Nenhum scanner instalado, dispositivo ou arquivo pessoal examinado, ameaça declarada ou ação defensiva executada. Sem alteração operacional da V1.
