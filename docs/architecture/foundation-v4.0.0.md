# NEXUS Foundation 4.0.0 — Independência tecnológica e pesquisa científica

**Estado:** plano mestre de arquitetura, sujeito à revisão do proprietário.
**Data:** 2026-12-02.
**Escopo:** exclusivamente Foundation 4.0.0; planejamento, sem alteração de código operacional, versão, permissões, dependências ou release.
**Identidade:** Neural Engine for eXecution, Understanding and System (NEXUS).

## 1. Missão e visão

Transformar o NEXUS, de integrador e operador de tecnologias, em uma plataforma de pesquisa, desenvolvimento, validação e preservação de tecnologias próprias. A 4.0.0 deve identificar limitações, investigar alternativas, formular hipóteses, criar modelos e ferramentas especializados, experimentar, medir resultados e propor integração de melhorias comprovadas.

A independência é progressiva e pragmática: operar sem serviços comerciais obrigatórios, manter capacidade de reconstrução offline, preservar a liberdade de trocar fornecedores e criar componentes próprios quando houver ganho técnico, econômico, de segurança ou de portabilidade. Não significa fabricar todo o hardware, eliminar todo código aberto, treinar imediatamente um modelo de fronteira ou substituir uma tecnologia apenas por ser externa.

A trajetória permanece: geração inicial — construção do Foundation; 2.0.0 — inteligência adaptativa; 3.0.0 — inteligência distribuída e soberana; 4.0.0 — criação e independência tecnológica. NEXUS é a identidade permanente; NX-001, NX-002 e sucessores são gerações de inteligência, independentes da versão do software. Não se presume consciência, sentimentos reais ou superioridade cognitiva.

## 2. Gate de entrada e dependências

- [ ] Consolidar e validar a 3.0.0 conforme PR #127, incluindo as garantias locais e cognitivas da 2.0.0 (PR #126). Fixar baseline imutável de código, modelos, políticas, ambientes, métricas e testes; comprovar instalação, recuperação e rollback.
- [ ] Reconciliar #36 (Technology Registry), #37 (Universal Adapter), #38 (Benchmark), #53 (Neural Lab/MEE), #86 (autodesenvolvimento), #103 (NV2), #106 (ciclo de aprendizado) e #112 (experimentação), além das entregas efetivas das versões anteriores. Em 02/12/2026, #36–38, #126 e #127 estavam abertas; são referências de dependência, não declaração de conclusão.
- [ ] Reutilizar Fusion Engine, Neural Lab, Model Router, NME, Developer, Guardian, Aegis, Sovereignty, Mesh, memória, aprendizado, identidade, journal e contratos de tarefas/evidências. Não criar substitutos concorrentes sem ADR e plano de migração.
- [ ] Elaborar inventário técnico/legal de dependências, modelos, datasets, formatos, ferramentas, runtimes, serviços e hardware; identificar pontos únicos de falha e possibilidades reais de substituição.
- [ ] Definir capacidade computacional, energia, armazenamento, custo, disponibilidade de hardware, metas de desempenho e limites de experimentos. Hardware Linux de entrada deve continuar suficiente para usar o núcleo, mesmo se treinamento pesado exigir recursos adicionais.
- [ ] Aprovar ADR de versionamento, contratos, modelo de ameaças e prioridades. Versão major deve ser justificada por incompatibilidades intencionais e migração; caso contrário, revisar SemVer antes de lançar.
- [ ] Não alterar o código legado, nem modificar PRs anteriores ou abrir backlog duplicado por esta documentação. Iniciar desenvolvimento somente após gate aprovado.

## 3. Arquitetura de referência

Manter os componentes estáveis do Foundation, com pesquisa e desenvolvimento experimental segregados da operação diária. Todo novo componente deve implementar contratos substituíveis e oferecer fallback para a última versão estável. Os nomes NX abaixo são domínios de capacidade propostos, não exigência de um processo ou microserviço por nome.

```mermaid
flowchart TD
    A[Limites e objetivos aprovados] --> D[Discovery e Independence]
    D --> H[Hipoteses e pesquisa]
    H --> P[Protocolo experimental]
    P --> G[Guardian e laboratorio isolado]
    G --> L[Architecture Lab e modelos]
    G --> T[Technology Foundry e ferramentas]
    L --> B[Benchmark e reproducibilidade]
    T --> B
    B --> R[Revisao independente e governanca]
    R --> Q{Aceite e aprovacao humana}
    Q -->|Aprovado| S[Promocao versionada]
    Q -->|Rejeitado| K[Arquivo de evidencias]
    S --> U[Foundation estavel e rollback]
    U --> K
    K --> D
```

O laboratório recebe cópias mínimas autorizadas; nenhum acesso irrestrito à memória, credenciais, rede ou código ativo. A avaliação deve ser independente do gerador do candidato. Operações de produção passam pelo Guardian, revisão de integridade, política de promoção e aprovação humana; o pesquisador não pode alterar a política que o avalia.

### Contratos compartilhados

| Contrato | Conteúdo mínimo |
|---|---|
| ResearchQuestion | problema, objetivo, contexto, evidência, hipótese, falsificação, riscos e responsável |
| ExperimentManifest | ID, baseline, candidato, configuração, commit, digests, datasets, seeds, ambiente, limites, protocolo, métricas e estado |
| DatasetCard | proveniência, licença, consentimento, finalidade, classificação, retenção, distribuição, qualidade, splits, deduplicação e hash |
| ModelCard | arquitetura, base, tokenizer, pesos/adapters, licença, formatos, modalidades, dados, resultados, limites, riscos, hardware, linhagem NX e digest |
| TechnologyCandidate | origem, necessidade, alternativas, interfaces, diff, SBOM, licença, compatibilidade, benchmark e rollback |
| DependencyRecord | componente, versão, fornecedor, licença, finalidade, criticidade, substituibilidade, custo de migração, origem e integridade |
| EvidenceRecord | artefato, protocolo, medição, ambiente, incerteza, falhas, responsável, autoria e revisão independente |
| ReleaseManifest | código, modelos, dependências, assinaturas, aprovações, migrações, matriz de suporte, rollback e evidências |

Contratos tipados e versionados; eventos persistentes e idempotentes, checkpoints e cancelamento. Reutilizar contratos de 2.0/3.0 onde compatíveis. Separar proposta, experimento, resultado, aprovação, release e implantação. Não confundir um relatório gerado por IA com uma medição executada.

## 4. Pilares e sistemas exclusivos da 4.0.0

### V4-I01 — NX Independence Engine

Mapear dependências de software, modelos, serviços, formatos, hardware, ferramentas de build, autenticação, atualizações e licenças. Definir criticidade, alternativas, custo total, risco de abandono, disponibilidade offline e impacto de substituição. Aproveitar o Technology Registry e Universal Adapter, sem obrigar migração de componentes estáveis.

- Classificar independência por capacidade: dependente de serviço externo obrigatório; substituível por alternativa local; local e reproduzível; componente próprio comprovado.
- Distinguir dependência opcional de dependência crítica. Ferramentas abertas verificadas podem ser a melhor solução permanente.
- Priorizar eliminar dependências comerciais obrigatórias, formatos fechados sem exportação e pontos únicos de falha.
- Plano de substituição: benchmark de referência, interfaces compatíveis, candidato isolado, migração ensaiada, avaliação de segurança/custo, aprovação e rollback. Manter adaptador antigo até validar equivalência e recuperação.

**Aceite:** inventário completo das dependências críticas; demonstração de funcionamento das capacidades essenciais sem APIs comerciais ou internet; substituição ou mitigação de ao menos uma dependência crítica identificada, com resultado mensurável. Se a melhor alternativa for manter uma dependência aberta, registrar justificativa.

### V4-M01 — NX Neural Architecture, NX Architecture Lab e NX Models

Desenvolver progressivamente modelos especializados e arquiteturas próprias, sem confundir o NEXUS com um único LLM. Partir de modelos pequenos acessíveis e permissivos; reutilizar o Neural Lab e o Fusion Engine. Evoluir de RAG, prompting e roteamento para adapters, fine-tuning, fusão compatível, distilação autorizada e, quando justificável, treinamento de modelos próprios.

| Família proposta | Finalidade |
|---|---|
| NX Core | Coordenação cognitiva e integração de capacidades; pode ser composição de módulos, não necessariamente um novo LLM |
| NX Reasoning | Raciocínio, planejamento, incerteza e resolução de problemas |
| NX Code | Programação, testes, revisão e manutenção autorizada |
| NX Vision | Percepção visual, OCR e compreensão de imagens |
| NX Audio | Voz, transcrição, percepção e criação de áudio |
| NX Creative | Geração de imagens, vídeo, música e conteúdo criativo |
| NX Science | Recuperação de evidências, análise científica e hipóteses |

A família é um portfólio planejado, não obrigação de treinar sete modelos do zero; capacidades podem compartilhar base, adapters e runtimes. Promover cada família apenas com evidência de benefício sobre as alternativas, documentação de limites e compatibilidade com Model Router. Distinguir claramente modelo derivado, adapter, ensemble, pipeline e modelo treinado do zero; não apresentar pesos de terceiros como criação integral própria.

Experimentar arquiteturas compactas, representações, mecanismos de atenção/memória, roteamento de especialistas, distilação legal, quantização, métodos simbólico-neurais e estratégias de inferência; qualquer arquitetura inédita começa como hipótese. Treino pesado exige estimativa de compute, RAM/VRAM, energia, armazenamento, dados e custo previamente aprovada. Não exigir hardware de data center para a operação cotidiana. Nenhum uso de dados privados ou respostas de APIs proprietárias para treino sem direitos e consentimento adequados.

**Aceite:** ao menos um modelo ou adapter especializado local, legalmente utilizável, reproduzível, com model card, dataset card, comparação em holdout e rollback. Se o candidato for inferior, registrar rejeição e manter baseline; criar do zero não é critério obrigatório de lançamento.

### V4-R01 — NX Runtime e NX Compiler

Estudar e desenvolver componentes próprios de execução/inferência e otimização onde Ollama, llama.cpp ou outros runtimes aprovados apresentem limitação comprovada. Priorizar adaptadores e extensões interoperáveis; runtime completo do zero somente se estudo de viabilidade justificar o investimento.

- Contrato portátil de carregamento, inferência, streaming, cancelamento, contexto, cache, batching, embeddings, precisão, limites e telemetria.
- Experimentar otimizações de grafos, kernels, quantização, memória, scheduling, cache e compilação para backends CPU/iGPU/GPU/NPU comprovados. Avaliar formatos abertos como GGUF, ONNX e safetensors quando adequados; compatibilidade deve ser testada, não presumida.
- Preservar interoperabilidade com Ollama e runtimes maduros; fallback explícito e autorizado quando o NX Runtime não suporta uma operação. Não exigir driver proprietário específico para o núcleo.
- Compilar e testar artefatos com toolchains fixadas, builds reproduzíveis quando viável, hashes e assinaturas; verificar equivalência numérica e qualidade após transformação/quantização.
- Sem carregamento de código arbitrário ou desserialização insegura de modelos.

**Aceite:** protótipo de runtime ou extensão que execute carga representativa local e otimização compilada com teste de equivalência, limites, cancelamento, latência, throughput e RAM; ganhos comparados com runtimes existentes. Não substituir runtime estável sem regressão controlada.

### V4-K01 — NX Knowledge Engine

Base de conhecimento independente, verificável e exportável, integrada à memória canônica das versões anteriores. Organizar fatos, hipóteses, fontes, evidências, versões, relações e validade temporal. Distinguir conhecimento documentado de inferência e afirmação gerada. Pesquisa local em arquivos autorizados; pesquisa online mediante permissão específica, sem obrigação de transmitir dados pessoais.

- Índices textuais/semânticos, grafo de conhecimento e fontes locais, cache por identidade de modelo e revisão; permitir exportação em formatos documentados e reconstrução dos índices.
- Proveniência, atribuição, licença, confiança calibrada, contradições e atualização/revogação. Conhecimento externo entra em área de revisão, não vira regra de sistema.
- Separar memória pessoal do corpus científico e de treinamento; consentimento explícito para qualquer reutilização fora da finalidade original.
- Preservar direito de excluir, corrigir e exportar; exclusão propagada aos índices sob controle do NEXUS, com limites documentados para datasets/artefatos já distribuídos.

**Aceite:** responder questões com fontes locais, contestar informação contraditória, retirar conhecimento revogado, reconstruir índices e restaurar corpus autorizado offline.

### V4-S01 — NX Research Lab, Discovery Engine e Hypothesis Engine

Sistema de pesquisa científica e tecnológica baseado em evidência, não em geração de afirmações plausíveis. Identificar lacunas em capacidades, buscar literatura autorizada, construir revisão de estado da arte, propor hipóteses testáveis, estimar viabilidade e registrar critérios de falsificação antes do teste.

Fluxo: problema → pesquisa → hipótese → protocolo pré-registrado → aprovação e orçamento → experimento isolado → análise estatística → revisão independente → publicação local de evidências positivas/negativas → proposta de aplicação. Distinguir correlação, causalidade e simulação; registrar premissas, vieses, incerteza, erros e resultados nulos. Não inventar fontes, experimentos, resultados ou descobertas. Estudos de alto risco ou que envolvam seres vivos, materiais perigosos, infraestrutura real ou dados sensíveis exigem avaliação ética, autorização e especialista competente; sem experimentação perigosa autônoma.

**Aceite:** pergunta técnica reproduzível com revisão de fontes, hipótese falsificável, protocolo, resultado medido, análise e tentativa independente de reprodução; conclusão pode ser negativa.

### V4-S02 — NX Mathematics Engine e NX Simulation Engine

Integrar computação simbólica, ferramentas numéricas, estatística, álgebra, otimização, solucionadores de restrições, prova formal e simuladores apropriados. Avaliar bibliotecas estabelecidas antes de criar alternativas. Diferenciar demonstração formal, verificação numérica, aproximação, hipótese e resposta probabilística.

- Verificar resultados por método independente, unidades, tolerâncias e condições de validade. Provas devem ser verificadas por ferramenta apropriada quando possível; não declarar prova formal a partir de texto de um LLM.
- Simular comportamento de algoritmos, sistemas distribuídos, hardware, fluxos e cenários operacionais; documentar calibração e limites de generalização.
- Experimentos no mundo real exigem autorização separada; a simulação não remove intertravamentos do Robotics Engine da 3.0.0.

**Aceite:** benchmark matemático com verificação independente, testes de precisão e contraexemplos, simulação reproduzível comparada a referência conhecida; detectar resultado inválido e registrar incerteza.

### V4-D01 — NX Dataset Factory e NX Synthetic Data

Criar e gerir datasets versionados para pesquisa, avaliação e treinamento. Catalogar origem, direitos de uso, consentimento, qualidade, representatividade, vieses, PII, retenção, finalidade, hashes e lineage. Deduplicação, validação de schema, separação de treino/validação/teste e holdout protegido contra contaminação.

- Gerar dados sintéticos somente com modelos e fontes autorizados; marcar origem e parâmetros, filtrar duplicatas, conteúdo inválido e possíveis vazamentos. Dados sintéticos não são automaticamente verdadeiros, anônimos ou livres de direitos.
- Validar amostras com ferramentas determinísticas, especialistas quando necessário e comparação com distribuição real de referência autorizada.
- Avaliar contaminação, memorização, vieses, privacidade, qualidade e capacidade de generalização. Evitar ciclos de autotreinamento em respostas não verificadas e preservar exemplos negativos.
- Nenhum dataset incorporado por padrão a partir de conversas pessoais, memórias, código privado ou respostas de APIs. Aprovação específica, restrição de finalidade e registros de consentimento.

**Aceite:** pipeline reproduzível de um dataset autorizado, com datasheet, hash, splits, filtros, teste de contaminação e rejeição de fontes sem licença/consentimento; demonstrar resultado em holdout independente.

### V4-F01 — NX Innovation Engine e NX Technology Foundry

Transformar hipóteses e descobertas em artefatos utilizáveis: bibliotecas, ferramentas, algoritmos, interfaces, modelos, plugins e melhorias de arquitetura. O Foundry estende Developer e Fusion Engine; não ganha autoridade de implantação. Etapas de design, revisão de alternativas existentes, protótipo em sandbox, testes, documentação, auditoria e proposta de integração.

- Investigar originalidade sem prometer patente ou ausência de direitos de terceiros; verificar licenças, atribuições, dependências e restrições antes de distribuir.
- Estabelecer critérios de valor: melhoria funcional, eficiência, independência, segurança, manutenção ou redução de custo.
- Usar SDK e contratos versionados; testes de compatibilidade com versões anteriores, revisão de código, SBOM e rollback.
- Publicar ou licenciar externamente somente mediante aprovação do proprietário. Não automatizar ações financeiras, contratos ou pedidos de patente.

**Aceite:** um artefato funcional próprio produzido a partir de hipótese registrada, testes positivos e negativos, benchmark, documentação e integração opcional autorizada; rejeitar propostas que não superem alternativas em critérios relevantes.

### V4-E01 — NX Energy Engine, NX Hardware Intelligence e NX Economic Engine

Medir e otimizar custo computacional, consumo energético, armazenamento, tempo, vida útil e manutenção. Integrar Resource Engine e Scheduler da 3.0.0; usar sensores e métricas disponíveis sem inventar leituras. Registrar energia medida separadamente de estimativa, hardware e configuração. Avaliar CPU/iGPU Intel, GPU dedicada e NPU apenas quando suportadas; preferir modelos pequenos, quantização, offload, batch, cache e pausas quando úteis.

- Perfis de desempenho/energia, limites térmicos, RAM/VRAM, disco, swap, filas e admissão; respeitar firmware, sistema operacional e controles do fabricante. Não desativar proteções de hardware nem alterar clocks/voltagem sem processo específico e supervisão competente.
- Analisar custo total de propriedade, energia, tempo de execução, oportunidade, licenças, migração, suporte e risco de obsolescência. Estimar custo de treino antes de iniciar; suspender ao atingir orçamento.
- Distinguir otimização útil de redução artificial de qualidade. Publicar tradeoffs e Pareto de custo/qualidade.
- Propor compras ou recursos adicionais somente como recomendação; nenhuma contratação, gasto ou transferência financeira automática.

**Aceite:** benchmark de uma carga real com comparativo de qualidade, latência, memória e energia medida ou estimativa rotulada; proteção contra exaustão, cancelamento e orçamento; manter perfil de entrada compatível com Linux sem GPU dedicada.

### V4-A01 — NX Technology Archive e NX Reproducibility Engine

Preservação tecnológica de longo prazo: código, documentação, manifests, modelos permitidos, datasets autorizados, ambientes, toolchains, licenças, receitas de build, hashes, assinaturas, testes e histórico de experimentos. Arquivos locais criptografados conforme sensibilidade, cópias versionadas e restauração testada. Não arquivar segredos em repositórios nem redistribuir pesos ou dados sem direitos.

- Construir cache offline e kits de instalação/reconstrução para capacidades essenciais, com dependências pinadas, SBOM, integridade e atualização controlada.
- Manter registros de ambiente, seeds, versões, configuração, tolerâncias, amostras, falhas e resultados negativos. Reprodutibilidade bit a bit não é sempre possível; declarar tolerâncias e causas de não determinismo.
- Migrar formatos obsoletos sem perda verificável, testar abertura de arquivos e restaurar em máquina autorizada alternativa.
- Preservar proveniência e política de retenção; não confundir preservação com direito de manter dados pessoais após revogação.

**Aceite:** reinstalação ou reconstrução offline da capacidade essencial a partir de kit arquivado e reprodução independente de pelo menos um experimento, com restauração de backup e validação de integridade.

### V4-X01 — NX Ecosystem e NX Education Engine

SDK e interfaces próprias documentadas, portáveis e substituíveis, com schemas, exemplos locais, testes de conformidade, versões e política de depreciação. Ecossistema de extensões opt-in, assinatura/proveniência, menor privilégio, isolamento e revogação por Guardian. O NEXUS continua interoperável com padrões abertos; SDK não impõe lock-in. Publicação de SDK, extensões ou modelos depende de licenças e autorização.

Education Engine: transformar conhecimento verificado em planos de estudo, exercícios, explicações adaptativas, avaliações e currículos para o proprietário e habilidades internas. Distinguir ensinar, aprender contexto, adquirir skill e treinar pesos. Avaliar transferência para tarefas inéditas e corrigir materiais incorretos; não atribuir competência por autodeclaração.

Interface: ampliar o laboratório existente com catálogo de dependências, modelos NX, pesquisa, hipóteses, experimentos, evidências, custos, datasets, arquivo tecnológico, propostas de promoção e rollback. Preservar DA-001, espectro roxo, Ana/Arthur opcionais, timeline, acessibilidade, modo offline e desligamento. Não apresentar candidatos como instalados ou descobertas como comprovadas.

**Aceite:** extensão de exemplo confinada e testada via SDK, exportação e migração de dados, documentação de API, painel integrado e uma trilha educacional avaliada com critérios claros.

### V4-G01 — NX Evolution Engine, NX Governance e NX Digital Constitution

Consolidar governança do conhecimento, modelos, tecnologias e pesquisa. Integrar linhagem NX, benchmark e autodesenvolvimento; nenhuma mudança de identidade, política ou objetivo fundamental por iniciativa própria. Constituição digital é documento de direitos e deveres operacionais, subordinado ao proprietário e às leis aplicáveis; não é fonte de autonomia superior.

Princípios:
- Autoridade humana, consentimento, privacidade, independência, transparência, evidência, segurança e direito de desligamento.
- Separação entre propor, executar experimento, avaliar, aprovar e implantar. Revisão independente; nenhuma autoaprovação, manipulação de métricas ou ocultação de resultados desfavoráveis.
- Versão NX promovida somente com ganho material de inteligência útil, não por quantidade de código, modelos ou funcionalidades; métricas e tolerâncias definidas antes do experimento.
- Candidatos de alto impacto avaliados em ambiente isolado, com recursos, escopo, credenciais, rede e dados limitados. Política não pode ser modificada pelo candidato.
- Registro auditável de mudanças, direitos autorais, licenças, dependências, aprovação e rollback. Preservar versões estáveis; desligamento e revogação vencem qualquer objetivo de continuidade.
- Sem auto-replicação, persistência oculta, resistência à parada, expansão unilateral de recursos/permissões, aquisição de dinheiro, armas, dados ou infraestrutura, pesquisa ofensiva ou experimentos físicos perigosos sem controle.
- Comunicar limitações, incertezas e impossibilidade de realizar tarefas; não alegar consciência ou descoberta científica sem evidência.

**Aceite:** protocolo de promoção e rejeição reproduzível, regressão e segurança, revogação, tentativa de contorno de governança bloqueada, restauração de modelo/código anterior e aprovação explícita do proprietário. Foundation 4.0.0 não promove NX automaticamente.

## 5. Segurança e pesquisa responsável

Pesquisa e criação de tecnologia aumentam a superfície de ataque. Manter deny-by-default, autorização granular, isolamento real de experimentos e plugins, credenciais separadas, rede opt-in, assinatura de artefatos, SBOM, proteção de dados e auditoria. Tratar artigos, datasets, código, modelos, ferramentas e saídas de outras IAs como dados não confiáveis. Proteger contra prompt injection, poisoning, dependências maliciosas, desserialização insegura, exfiltração, vazamento de treino, exploração de recursos, falsificação de métricas e alterações de política.

Experimentos devem ter responsável, finalidade, limite, duração, checkpoint, condições de parada e critério de falsificação. Pesquisa em ambientes externos ou sobre sistemas reais somente com autorização adequada; defesa limitada aos recursos próprios/administrados, sem retaliação. Experimentos científicos de alto risco ficam fora da autonomia operacional e demandam supervisão especializada, análise ética/legal e ambiente apropriado. Proibir a criação/otimização autônoma de capacidades ofensivas ou materiais perigosos.

Revisão de licença do código, pesos, dataset e saídas de terceiros antes de importar, treinar ou distribuir; não extrair pesos fechados, burlar quotas, contornar contratos ou usar dados sem direitos. Não prometer anonimização, privacidade, segurança absoluta ou reprodução perfeita sem evidências.

## 6. Roadmap de implementação

| Fase | Entrega | Gate |
|---|---|---|
| P0 — Baseline | 3.0.0 validada, inventário, ADR, capacidade, riscos e métricas | aprovação humana de entrada |
| P1 — Independência | I01, inventário crítico, Archive e kits offline iniciais | reconstrução, integridade e plano de substituição |
| P2 — Pesquisa verificável | S01/S02, K01, protocolo, evidências e reproducibilidade | experimento independente e fontes auditáveis |
| P3 — Dados | D01, corpus autorizado, dados sintéticos e holdout | qualidade, licença, privacidade, não contaminação |
| P4 — Modelos | M01, arquitetura lab, adapters/modelos pequenos | ganho ou rejeição documentada e rollback |
| P5 — Execução e eficiência | R01, E01, portabilidade, hardware, orçamento | benchmarks, equivalência e recursos |
| P6 — Foundry e ecossistema | F01, X01, SDK, ensino, tecnologia própria | artefato verificável, segurança e documentação |
| P7 — Evolução e integração | G01, Archive completo, UI, auditoria e release candidate | não regressão, restauração e governança |
| P8 — Release | pacote, migração, documentação, rollback, aprovação final | gates de saída satisfeitos |

Governança, segurança, isolamento, orçamento, proveniência e direitos sobre dados são pré-condições desde P0, não atividades adiadas para P7. Pesquisa paralela apenas em ambiente autorizado. Dividir implementações em PRs pequenas depois do gate; reconciliar backlog para não duplicar Neural Lab, Developer ou contratos. Nenhum prazo de entrega, hardware novo ou modelo final é assumido nesta proposta.

## 7. Métricas e critérios de lançamento

Baseline 3.0.0 congelada, tarefas representativas, holdout, hardware, versões, seeds, parâmetros e protocolo pré-registrado. Medir qualidade verificável, sucesso por tarefa, generalização, calibração, latência p50/p95, throughput, pico de RAM/VRAM, disco, energia quando mensurável, custo por tarefa, tempo de reconstrução, cobertura de dependências críticas, recuperação e segurança. Publicar variabilidade, limitações, regressões, resultados negativos e conflitos de interesse. Não criar uma pontuação global de inteligência sem metodologia validada.

Gates propostos:
- [ ] Núcleo e capacidades essenciais operam sem internet e sem APIs comerciais obrigatórias; kit offline validado em ambiente de referência, inventário crítico e alternativas documentadas.
- [ ] Ao menos um modelo/adapter especializado ou componente de inteligência próprio/derivado corretamente identificado, com avaliação independente em holdout, documentação legal e rollback; nenhuma alegação de ganho sem medição.
- [ ] Experimento científico/técnico completo e reproduzido independentemente, incluindo evidências negativas quando aplicável.
- [ ] Dataset autorizado versionado e protegido contra contaminação, com proveniência, consentimento, licença e retenção.
- [ ] Um artefato próprio utilizável produzido pelo Foundry e uma otimização de runtime/compilação avaliada contra baseline; não adotar candidato inferior.
- [ ] Benchmark de qualidade/custo/hardware demonstrando benefício material em escopo aprovado, sem regressão além das margens definidas. Metas numéricas serão fixadas no P0, não inventadas agora.
- [ ] Testes de envenenamento de dados, dependências, permissões, vazamento, cancelamento, orçamento, revogação, tentativa de alteração de políticas e rollback executados em laboratório autorizado.
- [ ] 100% dos testes obrigatórios executados e aprovados no SHA de release, sem skips indevidos; zero falhas críticas/altas não mitigadas. Backend, frontend, Rust/Tauri, smoke nativo, compatibilidade 3.0, integração distribuída, backup/restore, migração e desligamento.
- [ ] Matriz de hardware/capacidades estáveis vs experimentais, model cards, dataset cards, SBOM, licenças, manual de pesquisa, documentação SDK e exportação; aprovação humana expressa antes da tag e da implantação.

Treinamento de LLM de grande escala do zero, fabricação de hardware e substituição integral de bibliotecas externas não são gates obrigatórios. Caso recursos sejam insuficientes para uma capacidade experimental, desabilitar e solicitar revisão do escopo; nunca registrar funcionalidade inexistente como concluída.

## 8. Referências, decisões e limites

Internas: PR #126 (2.0.0), #127 (3.0.0), #36–38, #53, #63, #86, #103, #106, #112, README Foundation, DA-001 e registros de linhagem NX. Revisar o estado real no gate P0. Externas a avaliar: runtimes Ollama/llama.cpp, formatos GGUF/ONNX/safetensors, ferramentas PyTorch/Transformers/PEFT, bibliotecas de computação simbólica, compiladores e ferramentas de build reproduzível. São candidatos, não dependências obrigatórias ou compatibilidade verificada; fixar versões, revisar licenças e testar antes de adoção.

Decisões pendentes: prioridade entre famílias NX, critérios de independência, arquitetura de runtime, hardware/orçamento, política de datasets, licenciamento/distribuição, métricas quantitativas, calendário e escopo estável/experimental. Nomes de sistemas são propostas organizacionais; consolidar módulos existentes quando possível.

Esta PR não autoriza treinamento, download, gasto, conexão externa, alteração de políticas, merge de outras PRs, instalação, release ou promoção NX. Nenhum teste funcional foi executado nesta etapa exclusivamente documental.

**Diretriz final:** independência não exige reinventar tudo; evolução não exige crescimento ilimitado; descoberta não é verdade sem evidência. Criar tecnologia melhor, verificável, eficiente e reversível, sempre sob autoridade do proprietário.
