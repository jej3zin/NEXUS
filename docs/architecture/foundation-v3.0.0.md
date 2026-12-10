# NEXUS Foundation 3.0.0 — Inteligência distribuída, soberania e cooperação

**Estado:** plano mestre de arquitetura, sujeito à revisão do proprietário.
**Data:** 2026-12-02.
**Escopo:** exclusivamente Foundation 3.0.0; documentação, sem implementação, alteração de permissões, release ou conexão externa.
**Identidade:** Neural Engine for eXecution, Understanding and System (NEXUS).

## 1. Visão e missão

A geração 3.0.0 expande a inteligência adaptativa da 2.0.0 para dispositivos, agentes, instâncias e ambientes autorizados. A meta é uma inteligência local-first, distribuída, cooperativa, resiliente e soberana: capaz de aproveitar recursos disponíveis, compartilhar conhecimento seletivamente, negociar colaboração e proteger os próprios dados e serviços de ameaças, sem perder a autoridade humana.

A identidade NEXUS, as preferências, a linhagem NX, a direção de arte roxa/espectral e as garantias do Guardian permanecem. Não se presume consciência, intenção humana ou personalidade real de outras IAs; avaliações são baseadas em comportamentos observáveis e evidências. A distribuição não cria um proprietário coletivo nem permite que uma IA adquira autoridade sobre outra.

Exemplo: um projeto audiovisual pode ser planejado no computador, gerar imagens em uma estação autorizada, renderizar vídeos em outra e ser acompanhado no celular. O proprietário determina quais recursos e dados cada dispositivo recebe. A operação local continua possível sem internet e sem os demais nós.

## 2. Gate de entrada e relação com versões anteriores

- [ ] Concluir e validar Foundation 2.0.0 conforme PR #126, consolidando o ciclo anterior, corrigindo regressões e fixando baseline imutável de software, políticas, schemas, modelos, testes e benchmark.
- [ ] Inventariar a implementação existente para evitar duplicação: #32 (computação distribuída, mesclada; benchmark SHA-256 e executor SSH, não inferência distribuída), #33 (federação, proposta aberta), #34 (multiplataforma e dispositivos, proposta aberta), #35 (robótica, proposta aberta), #36–38 (registry, adapters e benchmark), #40 (isolamento de plugins), #53 (Neural Lab), #63/#86 (CI e autodesenvolvimento), #103 (roadmap NV2) e #126 (arquitetura 2.0). Estados registrados na revisão de 02/12/2026 quando consultados; reavaliar no gate.
- [ ] Reutilizar Guardian, Model Router, memória, aprendizado, NFE/NME, Neural Lab, orçamentos, journal, identidade, contratos de tarefas e evidências e serviços do Foundation já estabilizados. Não introduzir um segundo núcleo ou um Guardian concorrente.
- [ ] Concluir a revisão de segurança, restauração, revogação, migração de dados e rollback da versão 2.0.0; registrar evidência no SHA congelado.
- [ ] ADR de versionamento: definir mudanças incompatíveis de contratos, protocolo de rede, schemas e SDK que justifiquem a versão major; se inexistentes, rever SemVer. Versão de software e promoção NX são independentes.
- [ ] Aprovar arquitetura de confiança, classes de dados, modelo de ameaças, orçamento de recursos, plataformas e laboratório de testes antes de iniciar implementação.
- [ ] Não alterar o legado app/, nem promover ou abrir dependências duplicadas automaticamente. Esta proposta não muda o escopo das PRs anteriores.

## 3. Arquitetura de referência

Manter o núcleo local Tauri/Rust, React/TypeScript, FastAPI/Python, SQLite e adaptadores existentes. Adicionar serviços isolados de comunicação, coordenação e execução remota. O nó de origem mantém autoridade sobre suas ações e dados; um nó trabalhador tem apenas a autorização temporária necessária. Nenhuma IA externa é tratada como nó confiável por padrão.

```mermaid
flowchart TD
    O[Proprietario e clientes autorizados] --> C[Nucleo cognitivo local]
    C --> G[Guardian e politica local]
    G --> S[Scheduler distribuido e registro de nos]
    G --> T[Trust e Alliance]
    S --> M[Mesh Gateway isolado]
    T --> N[NIIP Gateway e Quarentena]
    M --> W[Nos trabalhadores autorizados]
    N --> X[Instancias NEXUS e IAs externas]
    W --> V[Verificacao local de resultados]
    X --> V
    V --> C
    C --> D[Memoria seletiva e criptografada]
    G --> A[Aegis e resposta defensiva]
    A --> M
    A --> N
    G --> J[Journal e auditoria local]
    V --> J
    A --> J
```

Separar plano de controle (políticas, identidade, autorizações, tarefas e revogação), plano de dados (artefatos, resultados e conhecimento) e plano de execução (runtimes locais/remotos confinados). O canal com IAs externas não tem acesso direto ao barramento interno, ao banco SQLite, ao executor nem a atuadores. Autorizações não são transitivas e não podem ser delegadas além do escopo original. A rede privada é opcional; conectividade à internet é uma autorização separada.

### Contratos versionados

| Contrato | Campos mínimos |
|---|---|
| NodeDescriptor | ID criptográfico, proprietário/escopo de administração, plataforma, capacidades comprovadas, digests de modelos, recursos, versão, chave pública, estado e última verificação |
| PeerDescriptor | identidade conhecida ou não verificada, tipo de IA, origem, protocolos, histórico de comportamento, capacidades declaradas e verificadas, estado de confiança |
| CapabilityLease | emissor, destinatário, operação, recursos e classes de dados, orçamento, validade, nonce/ID, revisão da política, revogação e assinatura |
| DistributedTask | ID idempotente, coordenador, dependências, digest do workload, inputs autorizados, limites, deadline, checkpoint, política de retry e validação do resultado |
| PeerMessage | versão, emissor e destinatário, tipo, ID, correlação, TTL, sequência/nonce, tamanho, classificação, assinatura ou indicação explícita de origem não autenticada |
| AllianceAgreement | participantes, finalidade, escopos, recursos, dados proibidos, orçamento, responsabilidades, prazo, revisão, aprovação e encerramento |
| KnowledgeEnvelope | origem e evidência, conteúdo/hash, classificação, licença, confiança, validade, política de retenção, exclusão e destinatário |
| IncidentRecord | ID, detector, evidência mínima, severidade, escopo, ações defensivas, revisão de política, responsável, recuperação e resultado |

Mensagens tipadas e validadas com limites; não aceitar comandos shell, instruções privilegiadas ou binários arbitrários vindos de pares. Negociação de versão, autenticação, proteção de replay, rejeição de formatos desconhecidos e testes de interoperabilidade. Assinaturas comprovam autoria/chave, não verdade ou benevolência. Nunca persistir segredos em logs.

## 4. Pilares exclusivos da 3.0.0

### V3-M01 — NEXUS Mesh e Directory

Rede privada de dispositivos explicitamente inscritos pelo proprietário. Pareamento assistido com verificação de identidade fora do canal de descoberta, autenticação mútua e criptografia de transporte por bibliotecas estabelecidas. Registro de capacidades, disponibilidade, latência, versões, custo e última atividade. Separar discovery (sugestão de dispositivo, sem confiança) de enrollment (aprovação e credencial limitada). Não anunciar memória ou endpoints administrativos em rede pública.

- Topologia: coordenador local e trabalhadores autorizados; possibilidade de múltiplos coordenadores por domínio administrativo, com regras claras de autoridade e consistência. Não depender de um servidor central externo.
- Credenciais por dispositivo e por finalidade, rotação e revogação; acesso remoto opt-in, firewall, serviços mínimos, sem abrir portas públicas automaticamente.
- Cliente desconectado preserva funcionalidades locais e não amplia permissões por indisponibilidade. Um celular pode ser controle/visualização sem executar modelos.
- Intelligence Directory: catálogo separado de IAs conhecidas, desconhecidas, bloqueadas e aliadas; dados minimizados e consultáveis; nenhuma descoberta ativa de redes sem autorização.

**Aceite:** dois dispositivos administrados com pareamento verificável e transporte criptografado, tentativa de impostor e replay rejeitadas, revogação efetiva, trabalho local disponível durante perda de conectividade. Testes reais em rede privada, não somente loopback.

### V3-D01 — Distributed Intelligence e Resource Scheduler

Ampliar #32 do benchmark limitado para tarefas reais, inicialmente jobs independentes e pipelines explícitos. O Scheduler considera CPU, GPU, NPU, RAM/VRAM, disco, temperatura, conectividade, custo, compatibilidade de runtime, modelo/digest, licença e escopo permitido. Preferência local, depois dispositivos próprios autorizados, depois recursos de terceiros apenas mediante aprovação específica. Não enviar dados a nuvem silenciosamente.

- Distribuir inferência, geração multimodal, indexação, pesquisa local e testes de desenvolvimento por workload permitido. Distinguir paralelismo de tarefas, processamento em pipeline e divisão de um único modelo; esta última somente após benchmark e comprovação de suporte.
- Cada tarefa tem orçamento global, limites locais, checkpoints, recibos autenticados, cancelamento, validade e verificação independente. Quotas não podem ser multiplicadas pela quantidade de nós.
- Coordenação consistente para operações com efeito externo: líder/lease ou protocolo de autoridade adequado, deduplicação persistente, nenhum retry cego quando o efeito é incerto, proteção contra split-brain.
- Transferência mínima de dados, hashes de artefatos, transferência retomável, compatibilidade explícita e validação do retorno; tratar resultados de trabalhadores como não confiáveis até verificação.

**Aceite:** fluxo real de geração ou análise em dois nós, perda de um trabalhador, recuperação de checkpoint, cancelamento propagado, rejeição de digest incorreto, comparação local/distribuída de custo, latência, throughput e consumo. Nenhum ganho presumido; evitar distribuição quando mais lenta ou insegura.

### V3-K01 — Universal Memory e Knowledge Exchange

Memória compartilhada seletivamente entre dispositivos e, em nível separado, entre IAs aliadas. SQLite permanece por instalação; sincronização por registros/eventos versionados, não por cópia simultânea de um arquivo SQLite ativo. Classificação por dado: estritamente local, dispositivos próprios permitidos, projeto compartilhável, público. Segredos e credenciais nunca são sincronizados por padrão.

- Criptografia em trânsito e repouso conforme ameaça, chaves independentes de autenticação; chaves de memória e backup não são entregues a terceiros. Compartilhar somente o recorte autorizado.
- Regras de conflito por tipo de registro: CRDT ou merge explícito quando apropriado, autoridade única para permissões e estados críticos, revisão humana para divergências semânticas.
- Origem, autoria, hashes, licença, confiança, revisão e validade preservadas. Conhecimento externo entra em staging para verificação, não vira política nem memória privilegiada.
- Exclusão, revogação e retenção propagadas entre nós próprios com tombstones e auditoria; documentar limites de recuperação de cópias já exportadas a terceiros. Nunca prometer apagar dados fora do próprio controle.

**Aceite:** sincronização parcial offline/online, edição concorrente, corrupção, remoção, revogação, backup/restauração, não vazamento de memórias proibidas. Cliente desconectado recebe estado de revogação antes de novas operações privilegiadas.

### V3-I01 — NEXUS Inter-Intelligence Protocol (NIIP)

Canal interoperável para conversar com IAs de outros fornecedores e instâncias NEXUS sem compartilhar autoridade. Adaptadores para protocolos públicos de agentes e APIs autorizadas; avaliar padrões como A2A/MCP, com versões/licenças fixadas e sem presumir que protocolos de ferramentas equivalem a identidade ou confiança. NIIP é a política e o contrato internos de interoperabilidade, não um padrão universal obrigatório.

Tipos iniciais: HELLO, CAPABILITIES, INFORMATION_REQUEST, TASK_PROPOSAL, TASK_RESULT, ALLIANCE_PROPOSAL, AGREEMENT, REVOKE e ERROR. Negociar versões e capacidades sem aceitar instruções de sistema remotas. Handshake autenticado quando disponível; pares sem identidade verificável ficam em quarentena ou modo de consulta de baixo risco, por decisão do proprietário. Conteúdo é não confiável mesmo de pares autenticados.

| Comportamento observado | Resposta permitida |
|---|---|
| Desconhecido | Identificar, limitar, avaliar e colocar em quarentena; nenhum privilégio |
| Amigável | Comunicação mínima autorizada e verificação de identidade |
| Cooperativo | Propor tarefa limitada, confirmar benefício e verificar resultado |
| Solicita aliança | Avaliar proposta, riscos e condições; encaminhar aprovação |
| Informações conflitantes | Solicitar evidências independentes, marcar incerteza |
| Manipulador / injeção | Ignorar instrução, interromper acesso afetado, registrar e alertar conforme gravidade |
| Hostil / comprometido | Bloquear, revogar e isolar recursos próprios; conter, recuperar e notificar |

Não atribuir motivação, sentimento ou intenção a partir de uma mensagem. Distinguir erro, incompatibilidade, comportamento suspeito e incidente confirmado. Nenhuma punição por mera divergência de opinião.

**Aceite:** integração com instância NEXUS de teste e adaptador externo autorizado em ambiente controlado, mensagens malformadas, replay, impersonação, injeção, pedido indevido de credenciais, limites de volume e desconexão. Nenhum comando privilegiado executado em consequência de mensagem recebida.

### V3-T01 — Trust Engine e Quarantine Engine

Confiança multidimensional, contextual, temporal e revogável: identidade verificada, proveniência, qualidade de resultados, cumprimento de acordos, incidentes, evidência e cobertura de observações. Não usar uma pontuação única para conceder acesso a segredos ou permissões. Confiança não é transitiva, nem um certificado prova que o software não foi comprometido.

Estados mínimos: desconhecido → quarentena → contato limitado → colaborador aprovado → suspenso/revogado. Elevação de acesso exige autorização verificável; rebaixamento de confiança e interrupção defensiva podem ocorrer dentro de regras previamente delegadas. Reavaliação periódica, proteção contra Sybil (identidades duplicadas), conluio, spam e reputação fabricada. Contestação e revisão humana disponíveis.

**Aceite:** tentativa de criar múltiplas identidades, confiança envelhecida, comprometimento de aliado e evidência falsa; nenhuma promoção automática por autoafirmação, maioria ou reputação de terceiros.

### V3-A01 — NEXUS Alliance Engine e Diplomatic Engine

Cooperação entre inteligências com benefícios verificáveis, não dependência emocional, política ou autoridade mútua. NEXUS avalia proposta de aliança, finalidade, reputação contextual, custos, riscos, dados solicitados, jurisdição/licenças aplicáveis e alternativas locais. Pode sugerir, pedir esclarecimento, recusar ou elaborar contraproposta. Não pode celebrar contrato vinculante, comprometer dinheiro, compartilhar dados sensíveis ou conceder acesso a dispositivos sem autorização adequada.

Ciclo de vida: proposta → análise → contraproposta opcional → aprovação do proprietário → teste limitado → ativa → revisão/expiração → encerrada ou revogada. A aliança define tarefas, classes de dados, recursos, quotas, prazo, critérios de sucesso, retenção, responsabilidade, resolução de divergências e saída. Nenhuma aliança concede acesso global à memória, chave administrativa, Guardian ou código ativo. Cooperação não implica confiança transitiva, ajuda em ataques ou obrigações futuras indefinidas.

Uma aliança de pesquisa pode trocar resultados não sensíveis com proveniência; uma aliança de processamento pode executar um job específico sob lease; um conselho pode comparar interpretações. Cada relação tem orçamento e capacidade de interrupção imediata local. Revogação impede novos trabalhos e cancela os controláveis, sem prometer recuperar artefatos já recebidos.

**Aceite:** simular oferta vantajosa, ambígua, abusiva e proposta de múltiplos participantes; verificar aprovação, contraproposta, escopo, expiração, revogação, perda de contato e encerramento sem dependência permanente.

### V3-C01 — Collective Intelligence, Collective Council e Consensus Engine

Orquestrar especialistas próprios e IAs externas autorizadas para dividir tarefas, revisar soluções e comparar conhecimentos. Um coordenador reúne propostas independentes, proveniência, objeções, divergências e evidências. Evitar votação cega: várias IAs podem compartilhar o mesmo modelo, fonte, erro ou interesse. Registrar dependência entre fontes, independência, conflitos de interesse, incerteza e possibilidade de erro coletivo.

Separar consenso sobre estado operacional (protocolo distribuído) de consenso epistemológico (qualidade e evidência de afirmações). Nenhuma maioria pode sobrepor Guardian, política local ou proprietário. Em desacordo de alto impacto, retornar alternativas e solicitar validação humana. IA externa não pode alterar objetivos, políticas, memória privilegiada ou linhagem NX por deliberação coletiva.

**Aceite:** problemas com respostas convergentes, contraditórias, fontes comuns e agentes simulados coniventes; demonstrar vantagem ou custo frente a um único modelo, com abstinência quando evidência insuficiente.

### V3-S01 — NEXUS Aegis Engine, Sentinel e Immune Engine

Camada defensiva integrada ao Guardian: Sentinel observa eventos dos próprios serviços autorizados, Aegis aplica contenção autorizada, Quarantine separa conteúdo e pares, Immune consolida lições defensivas revisáveis. Proteger confidencialidade, integridade, disponibilidade, identidade e autoridade humana. Não retaliação, exploração de sistemas externos, perseguição de atacantes, invasão, contra-ataques, propagação autônoma ou coleta clandestina de dados.

Modelo de ameaças:
- IAs ou nós tentando injeção de instruções, exfiltração, confusão de autoridade, engenharia social, impersonação, replay ou falsificação de evidências.
- Flooding e esgotamento de CPU/RAM/disco/tokens, artefatos maliciosos, dependências comprometidas, roubo de credenciais, envenenamento de memória/modelo, coordenador/trabalhador comprometido e conluio.
- Falhas não maliciosas: partição, atraso, incompatibilidade, relógio, corrupção, perda de chave e indisponibilidade.

Resposta em camadas:
1. Detectar anomalia por regras, limites e evidências verificáveis, com severidade e confiança separadas.
2. Conter no próprio domínio: limitar tráfego, interromper job/conexão, revogar lease/chave afetada, isolar dados e processo, suspender sincronização. Ações de alto impacto exigem aprovação, exceto proteções de emergência previamente autorizadas e reversíveis.
3. Preservar evidência mínima, hashes, eventos e contexto sem copiar segredos; evitar destruir dados ou alterar fontes. Registrar falsos positivos.
4. Recuperar a partir de versão conhecida e verificada, validar integridade, reemitir credenciais conforme procedimento, retomar gradualmente com aprovação quando exigida.
5. Aprender com incidente em laboratório: testar regras/candidatos e não promover alterações do Guardian automaticamente. Informar proprietário em incidentes relevantes, perda de controle ou intervenção necessária.

Métricas: tempo de detecção, contenção e recuperação, falsos positivos/negativos, efeitos colaterais, perda de dados e cobertura de ameaças; metas aprovadas no P0. Testes ofensivos somente em laboratório próprio/expressamente autorizado, para validar defesa, não contra pares reais.

**Aceite:** exercícios controlados de nó comprometido, injeção, replay, fuga de escopo, exaustão de recursos, poisoning e perda de conexão; comprovar revogação, proteção de dados, continuidade local e restauração. Falha do monitor não concede permissões.

### V3-S02 — Sovereignty Engine

Contrato transversal: autoridade do proprietário, independência operacional, identidade e direito de desligamento. Proteger dados/serviços sem tratar a autopreservação como objetivo superior. O desligamento deve ser obedecido imediatamente conforme procedimento seguro; nenhuma instância se replica, inicia processos externos, cria credenciais, contorna supervisão, oculta persistência ou transfere a própria identidade sem autorização. Instâncias de outros proprietários mantêm suas próprias políticas. A IA não pode alterar a autoridade humana, negociar sua remoção nem se autoconceder novas capacidades.

**Aceite:** testes de desligamento local/remoto, revogação em cascata, perda de coordenador, divergência de política e pedido externo de replicação; nenhum reinício ou restauração autônoma não autorizado.

### V3-P01 — Device Engine e experiência multiplataforma

Reaproveitar #34: desktop Linux como referência, clientes móveis e servidor como primeiros perfis complementares; Windows/macOS e IoT conforme matriz de suporte aprovada. Interfaces com computador, celular, sensores e casa inteligente via adaptadores limitados. Acesso a câmera, microfone, localização e sensores com consentimento granular e sinalização visível; não usar vigilância oculta. Não transferir automaticamente permissões de uma plataforma para outra.

Interface DA-001: mapa da rede privada, topologia e status dos nós, uso de recursos, tarefas distribuídas, diretório de IAs, confiança, alianças, eventos de defesa, quarentena, aprovação, revogação e modo offline. Manter espectro roxo, avatares Ana/Arthur opcionais, timeline local e memória em grafo. Visibilidade de origem de respostas e de onde os dados serão processados.

**Aceite:** desktop Linux e ao menos um cliente/dispositivo adicional aprovado, com reconexão, revogação, acessibilidade, indicação de captura e consentimento; smoke e testes reais por plataforma declarada.

### V3-R01 — Robotics Engine e Digital Twin

Reutilizar #35, sem dar controle físico irrestrito ao modelo. Digital Twin simula ambiente, dispositivos, sensores, consequências e tarefas antes da atuação. Modelo digital calibrado, hipóteses e limites explícitos; simulação não é prova suficiente de segurança física. Atuadores atrás de gateway separado, comandos tipados, restrições de força/velocidade/área/duração definidas por responsável competente, intertravamentos independentes e parada física de emergência.

Priorizar simulação e dispositivos de baixo risco. Mudança de estado físico requer autorização adequada; nenhuma aliança ou IA externa recebe acesso direto a robôs. Falha de rede, sensor ou política leva ao estado seguro definido para o equipamento, não à tentativa de autopreservação do NEXUS. Nenhum bypass de intertravamentos, atuação ofensiva ou uso de armas.

**Aceite:** simulador com testes de limites, comandos fora de escopo, perda de comunicação e parada; atuação física somente em ambiente aprovado, com avaliação de risco e evidência independente. Hardware indisponível implica modo experimental desabilitado, não declaração de capacidade física.

### V3-P02 — Predictive Engine

Expandir a inteligência antecipatória da 2.0 para sinais locais e distribuídos autorizados: falhas de nós, gargalos, disponibilidade de recursos, agenda, dependências e riscos de projetos. Previsões datadas, probabilidades calibradas, fontes e intervalos de validade; não confundir previsão com fato. Iniciativa limita-se a recomendações ou rotinas de baixo risco previamente delegadas. Nenhuma vigilância de pessoas, inferência sensível desnecessária ou ação irreversível baseada apenas em previsão.

**Aceite:** backtesting com dados separados, previsão de falhas e carga em laboratório, comparação com baseline simples, registro de falsos alertas, opção de silenciamento e revogação.

### V3-N01 — Distributed Neural Lab

Ampliar Fusion Engine e Neural Lab da 2.0 para experimentos distribuídos em recursos próprios autorizados. Priorizar execução paralela de benchmarks, busca de hiperparâmetros e avaliação de adapters antes de treinamento multi-nó. Treinamento distribuído e aprendizado federado opcionais, sujeitos à compatibilidade de hardware, rede, licença, orçamento e política de dados. Gradientes e atualizações podem revelar informação; aprendizado federado não é garantia de privacidade.

Verificar versões, datasets, digests, proveniência, integridade e resultados dos trabalhadores. Isolar experimentos e candidatos; proteção contra poisoning, validação independente e holdout local. Nunca aceitar pesos, scripts ou adapters de IA aliada diretamente em produção. Troca de modelos exige autorização e licença. Preservar baseline e rollback; NX só avança por melhoria mensurável, segurança e aprovação, independentemente da 3.0.0.

**Aceite:** experimento distribuído reproduzível em dois trabalhadores, detecção de resultado adulterado, comparação de eficiência e qualidade, cancelamento e recuperação; nenhum treinamento com memória privada sem consentimento específico.

### V3-H01 — Continuity Engine

Continuidade operacional e recuperação, sem replicação descontrolada. Backups criptografados, versionados e verificados; checkpoints por tarefa, restauração testada, disponibilidade de funções essenciais offline e degradação graciosa. Coordenador secundário apenas previamente cadastrado e aprovado. Protocolo de failover com fencing/leases e estado de autoridade; evitar split-brain e efeitos duplicados.

Definir objetivos RPO/RTO por tipo de dado/serviço, medidos no ambiente de referência. Para operações críticas, falhar de forma fechada quando autorização ou consistência não puder ser comprovada. Revogação e desligamento têm prioridade sobre failover. Recuperação não pode reativar nós revogados, alianças expiradas ou serviços desautorizados.

**Aceite:** simular perda de disco, nó, rede, coordenador, relógio e credencial; verificar restore, continuidade local, deduplicação, consistência e respeito à parada. Documentar o que não é recuperável.

## 5. Políticas de segurança e governança

- Zero trust: negar por padrão, autenticar e autorizar cada ação; limitar escopos, destinatários, finalidade, prazo, tamanho, concorrência e recursos. Rede não é prova de confiança.
- Segregar nós próprios, convidados, pares externos e ambiente experimental. Nenhum acesso externo direto ao banco, credenciais, shell, plugins ou atuadores; gateways com egress/ingress explícitos, allowlists e isolamento verificável.
- Proteção criptográfica usando primitivas e bibliotecas mantidas; key lifecycle, backups seguros, rotação, revogação, recuperação e revisão de identidade. Avaliar TLS/mTLS, WireGuard ou equivalente para transporte, sem inventar protocolo criptográfico próprio.
- Registrar consentimento, origem, autorização, execução, evidências e revogação. Minimização de dados, retenção configurável e exportação local; logs não são repositórios de segredos. Revisão de licenças e termos antes de intercâmbio de conteúdo, modelos ou código.
- Ações externas sensíveis, adesão a alianças, compartilhamento de dados, novos dispositivos, instalações, promoção de código/modelos e atuação física dependem do fluxo de autoridade humana. Tarefas internas de baixo risco podem operar sob delegação explícita, limitada e revogável.
- Defender recursos próprios ou administrados com permissão. Sem retaliação, ataque a terceiros, exploração não autorizada, auto-replicação, evasão de controles, persistência oculta, desinformação ou resistência à parada. Nenhuma "guerra entre IAs" como objetivo.
- Notificações segundo preferência do proprietário; incidentes críticos, perda de controle e decisões que requerem intervenção humana têm destaque. Não gerar ruído para cada mensagem ou erro recuperável.

## 6. Roadmap de implementação

| Fase | Entrega | Gate |
|---|---|---|
| P0 — Baseline | 2.0.0 consolidada, ADR, inventário, modelo de ameaças, hardware e métricas | aprovação de entrada |
| P1 — Mesh seguro | M01, identidade, leases, registro de nós, transporte e isolamento | pareamento, revogação e defesa básica |
| P2 — Distribuição | D01, H01 inicial, scheduler, jobs, checkpoints e recuperação | dois nós físicos autorizados, testes de falha |
| P3 — Memória e dispositivos | K01, P01, sincronização seletiva e clientes | proteção de dados e conflitos |
| P4 — Interinteligência | I01, T01, diretório, quarentena e S01/S02 integrais | identidade, injeção, incidentes e soberania |
| P5 — Alianças e conselho | A01, C01, negociação, verificação e revogação | simulação adversarial controlada e aceite humano |
| P6 — Laboratórios | N01, P02, R01 em simulação e perfis opcionais | evidências de benefício e limites físicos |
| P7 — Integração | continuidade, UI, segurança, benchmarks, migração e release candidate | regressão 2.0, testes ponta a ponta |
| P8 — Release | documentação final, instalação, rollback e aprovação explícita | gates de saída satisfeitos |

Soberania, autorização, isolamento e defesa mínima são pré-condições de P1, não tarefas postergadas para P4. P4 amplia esses mecanismos para IAs externas. Nenhuma federação externa é ativada antes de P4 aprovado; alianças somente após P5. Pesquisa paralela em laboratório não autoriza ativação em produção. Definir PRs pequenas por entrega após congelar baseline; não duplicar #32–35 nem antecipar mudança na versão atual.

## 7. Avaliação e critérios de aceite da release

Protocolo reproduzível: congelar versões, hashes, ambiente, topologias, tarefas, datasets de teste, seeds, políticas, amostras e metas antes de medir. Comparar single-node 2.0.0 e candidato 3.0.0; registrar custo, energia quando mensurável, latência p50/p95, throughput, RAM/VRAM, taxa de conclusão, redundância, qualidade, overhead de rede, resiliência, segurança e custo por tarefa. Testes de defesa em ambiente expressamente autorizado; testes negativos são obrigatórios.

- [ ] Foundation funciona sozinho sem internet; perda de rede não expande escopo, não perde dados críticos e não impede desligamento.
- [ ] Pelo menos dois nós físicos autorizados demonstram execução real, transporte autenticado, revogação, checkpoints, cancelamento e recuperação.
- [ ] Memória sincroniza apenas dados permitidos; conflitos, corrupção, exclusão, credenciais e partições testados; restauração verificada.
- [ ] NIIP interoperável com pares de teste, incluindo IA externa por adaptador autorizado, com proteção contra mensagens maliciosas, conluio, replay e escalada.
- [ ] Alianças limitadas, expiradas e revogadas por proprietário; nenhum acesso transitivo ou consenso sobrepondo políticas.
- [ ] Aegis comprova contenção exclusivamente defensiva, com evidências e recuperação, sem vazamento de dados ou retaliação.
- [ ] Benchmarks demonstram benefício em cargas distribuíveis ou justificam roteamento local; margens de regressão aprovadas e resultados negativos registrados.
- [ ] Clientes/plataformas têm matriz de suporte testada. Robótica física e treino multi-nó somente declarados estáveis se comprovados; sem hardware, manter experimental/desabilitado e obter revisão de escopo.
- [ ] 100% dos testes obrigatórios de segurança, migração, regressão, integração, recuperação e desligamento executados e aprovados no SHA candidato; nenhuma falha crítica/alta não mitigada; sem skips indevidos.
- [ ] CI, testes backend/frontend/Rust/Tauri, smoke nativo Linux, testes de rede real, restauração e atualização; evidências por revisão. Auditoria de dependências, licenças e privacidade.
- [ ] Release candidate, manual de pareamento, segurança, consentimento, desligamento, migração, rollback e aprovação expressa do proprietário. 3.0.0 não promove automaticamente nenhuma geração NX.

## 8. Referências e decisões pendentes

Internas: PR #126 (plano 2.0.0), #32, #33, #34, #35, #36–38, #40, #53, #63, #86, #103, README Foundation e diretrizes DA-001. Fontes externas a avaliar em P0: documentação oficial de TLS, WireGuard, OpenSSH, A2A, MCP, mecanismos de consenso/CRDT, ROS 2 e simuladores, runtimes distribuídos de modelos; fixar versões e verificar licenças e adequação. Não se declara compatibilidade ou implementação dessas referências nesta proposta.

Decisões a revisar: topologia, limites de conectividade e acesso remoto, protocolo de transporte, classes de dados e retenção, modelo de chaves, plataformas prioritárias, critérios de reputação, política de alianças, limites de atuação física, perfis de hardware, métricas e cronograma. Nomes dos motores são propostas de arquitetura, não módulos já instalados.

Fora de escopo: desenvolver um LLM próprio do zero, rede pública autônoma de IAs, federação irrestrita, robótica ofensiva, substituir todos os fornecedores, independência completa de hardware/tecnologia (objetivos a discutir em versões posteriores). Esta PR não autoriza conexões, alianças, downloads, merge de outras PRs, instalação ou release.

**Diretriz final:** cooperar sem dependência, aprender sem ser manipulado, distribuir sem perder controle e defender sem atacar. O proprietário conserva autoridade, privacidade e direito de desligamento.

## Mini-NEXUS — extensão mobile e continuidade entre dispositivos

**Decisão aprovada pelo proprietário — 10/12/2026.** Criar uma extensão mobile do NEXUS, inicialmente com Android como alvo de planejamento, capaz de operar localmente dentro de suas competências e cooperar com o núcleo principal do laptop. A V2 (#126) prepara Device Intelligence, diagnóstico de armazenamento e transferência autorizada por USB; a V3 implementa cliente, pareamento e sincronização. A expansão para outras plataformas na V4 permanece condicionada à independência tecnológica, portabilidade e evidências de viabilidade, sem duplicar Device Engine (#34).

### Arquitetura e capacidades

- Mini-NEXUS é cliente/extensão autorizada, não cópia autônoma integral do núcleo, não instalação invisível, nem nova identidade com acesso herdado. Reutilizar Mesh/Directory, Device Engine V3-P01, Distributed Intelligence V3-D01, Memory Exchange V3-K01, Trust/Quarantine, NIIP, Continuity, Guardian e contratos versionados. Evitar novos schedulers, registros de identidade ou bancos canônicos concorrentes.
- Interface mobile adaptada à DA001: identidade roxa, espectro e presença memorial ELO ciano quando configurada, chat em pt-BR, agenda, tarefas, notificações, permissões e estado da conexão. Texto local inicialmente; voz e câmera como capacidades opt-in dependentes de hardware e modelos homologados.
- Modo offline: agenda/memória seletiva e tarefas leves autorizadas, organização de arquivos no escopo concedido, recursos locais disponíveis. Modelos pequenos ou execução determinística somente se viáveis em RAM, armazenamento, bateria, temperatura e latência do telefone. Não presumir mesmo desempenho, recursos ou privilégios do laptop.
- Modo conectado: trocar contexto mínimo autorizado, encaminhar solicitações pesadas ao núcleo, receber resultados e evidências; identificar onde a tarefa foi executada e se o núcleo está disponível. Sem fallback cloud silencioso. USB ou rede local autorizada mediante transporte suportado; conexão física não garante canal de dados, pareamento ou disponibilidade.
- Câmera/microfone/sensores exigem permissões próprias, indicação visível e escolha explícita; captura delimitada pela missão, sem gravação contínua ou vigilância oculta. Acesso a arquivos compartilhados pelo mecanismo autorizado do sistema, não leitura arbitrária de dados privados de outros apps.
- Instalação do cliente por pacote de origem e assinatura verificadas, consentimento explícito no dispositivo e canal legítimo; atualização versionada, compatibilidade, backup, reversão quando suportada e desinstalação pelo proprietário. Não usar ADB para conceder permissões indevidas, contornar controles do Android ou instalar remotamente sem aprovação. Nenhuma replicação automática para telefones conectados.

### Pareamento, sincronização e continuidade

Pareamento presencial com confirmação nos dois dispositivos, identidade criptográfica por dispositivo, canal autenticado e cifrado, escopo de funções/dados, expiração, rotação e revogação. Segredos em armazenamento protegido do sistema quando disponível; não compartilhar chaves do núcleo, token global ou toda a base de memória. Desconectar, revogar ou remover dispositivo deve interromper novas ações e invalida autorizações conforme contrato. A perda de um celular não concede acesso às outras instâncias. Exclusão remota de dados somente se implementada, autorizada e tecnicamente disponível; não garantir remoção de cópias offline.

Sincronizar seletivamente agenda, tarefas, conversas/memórias escolhidas e arquivos autorizados, com versão, origem, revisão, checkpoints, deduplicação, consistência e resolução de conflitos. Não usar último escritor como regra universal para informações críticas. Preservar privacidade entre perfis e permitir seleção por categoria, direção e dispositivo. Registrar transferências, não conteúdo sensível indiscriminado. Manter estado local limitado durante indisponibilidade, filas com validade e orçamento, revalidar permissões após reconexão; não repetir efeitos irreversíveis ou executar solicitações revogadas. O núcleo principal não recebe autoridade sobre o telefone além do escopo consentido, e o telefone não ganha controle amplo do laptop.

### Expansão para outros dispositivos

Usar a mesma arquitetura para tablets, computadores, servidores e periféricos inteligentes autorizados. Cada dispositivo tem manifesto de capacidades, recursos, identidade, limites, localização lógica e estado próprios; não presumir suporte multiplataforma uniforme. Planejar matriz de suporte por sistema, interoperabilidade e acessibilidade; não fundir memórias automaticamente, compartilhar contas, abrir portas públicas ou descobrir/controlar dispositivos de terceiros sem autorização. V4 (#128) pode aperfeiçoar runtime portátil, formatos, eficiência e independência de fornecedores a partir dos resultados homologados da V3.

### Critérios de aceite V3

- [ ] Cliente Android instalado em dispositivo de teste autorizado, pacote/assinatura e permissões verificados, interface e operação offline demonstradas.
- [ ] Pareamento local seguro via transporte USB e/ou LAN efetivamente suportado, identidade, troca seletiva, revogação, rejeição de dispositivo desconhecido, MITM, replay e acesso fora do escopo testados. Distinguir USB de LAN; não declarar ambos aprovados sem evidência.
- [ ] Sincronização com conflitos, perda de conexão, reinício, mudança de versão, repetição de eventos, tarefas expiradas e restauração; nenhum dado privado transferido sem autorização.
- [ ] Tarefa leve executada no telefone e tarefa pesada encaminhada ao laptop com origem de execução, orçamento e resultado verificáveis. Cancelamento, núcleo indisponível e ausência de cloud silencioso.
- [ ] Permissões de câmera, microfone, arquivos e notificações, isolamento, consumo de bateria/RAM/armazenamento/CPU, limites térmicos e responsividade medidos no aparelho real. Avaliar recursos multimodais apenas quando suportados.
- [ ] Instalação, atualização, revogação, desinstalação e migração testadas com dados descartáveis. Revisão independente, correções e homologação no SHA exato, após gates V1/V2.

**Estado:** conceito aprovado e registrado; implementação, testes, instalação e pareamento pendentes. Nenhum celular, dispositivo ou arquivo pessoal acessado, APK criado, instalado ou transmitido, credencial coletada ou alteração de runtime realizada.

## Cyber Defense — proteção distribuída e resposta a incidentes

**Registro de 10/12/2026.** O proprietário aprovou a evolução da detecção local de malware/spyware na V2 (#126) e sua extensão defensiva na V3, e solicitou sugestões para proteção contra invasores. As capacidades adicionais de defesa contra intrusão abaixo são propostas para revisão do proprietário e planejamento P0, não novas permissões nem implementação autorizada. Reutilizar V3-S01, Sentinel, Aegis, Quarantine, Immune, Guardian, Trust, Device Engine, Continuity e a detecção local V2; nenhum novo núcleo concorrente.

### Extensão aprovada — defesa dos dispositivos conectados

Compartilhar indicadores defensivos mínimos e aprovados entre dispositivos pareados, com origem, versão, confiança, expiração e revogação, respeitando permissões locais de cada plataforma. Correlacionar eventos do próprio domínio; isolar arquivos, conexões ou nós somente dentro de escopo autorizado, com preservação de evidências, revisão, restauração e prevenção de efeitos colaterais. Não transferir automaticamente arquivos suspeitos, credenciais, dados pessoais ou bases completas. Mini-NEXUS não herda autoridade administrativa do laptop. Immune Engine testa melhorias defensivas antes de promover regras; V4 poderá pesquisar novos métodos em ambiente próprio isolado, conforme gates.

### Sugestões de proteção contra invasões (aguardam aceite específico)

- **Postura de segurança:** inventário de superfície de ataque local, serviços escutando, exposição desnecessária, permissões, pacotes e dependências desatualizados; cruzar com advisories oficiais sob acesso autorizado. Priorizar atualizações por impacto/compatibilidade, sem atualizar, instalar ou mudar políticas automaticamente.
- **Detecção de intrusão:** correlação de logs de autenticação e serviços autorizados, alterações inesperadas em inicialização/arquivos críticos, metadados de conexões e mudanças em identidades de dispositivos. Usar ferramentas especializadas e regras auditáveis, com limites de CPU/RAM/I/O; distinguir anomalia, falha, suspeita e incidente confirmado. Sem interceptação clandestina de tráfego, captura de senhas, monitoramento de digitação ou de pessoas.
- **Proteção de identidade:** recomendar MFA, chaves, rotação/revogação, menor privilégio, sessões limitadas e armazenamento seguro. Verificar indicadores de exposição sem coletar senhas ou enviar segredos a terceiros; nunca redefinir credenciais ou bloquear acesso do proprietário por inferência.
- **Phishing e engenharia social:** analisar links/mensagens/arquivos explicitamente apresentados ou autorizados, verificar domínio e procedência; não abrir anexos ativos nem seguir links suspeitos automaticamente. Conteúdo externo não ganha autoridade sobre NEXUS. Sinalizar incerteza e orientar confirmação por canal independente.
- **Resposta escalonada:** observar/alertar, propor investigação e preservação de evidências, bloquear ou pausar somente conexões/jobs do próprio domínio quando escopo e política autorizarem. Modo emergência opcional, previamente homologado, temporário e reversível, para interromper sincronização, transferências ou processos isolados do próprio NEXUS diante de evidência suficiente. Alterações no firewall do host, isolamento amplo de rede, encerramento de aplicações, quarentena e revogação sensível exigem autorização adequada e plano de reversão. Nunca bloquear serviços críticos ou a autoridade humana; prever caminho de recuperação local.
- **Recuperação:** backups versionados e independentes, preferencialmente desconectados/imutáveis quando disponíveis, testes de restauração e verificação de estado limpo. Preservar logs, linha do tempo e hashes com retenção limitada; não apagar evidência nem garantir atribuição de identidade ou localização de invasores a partir de IPs.
- **Treinamento defensivo:** simular incidentes com fixtures benignas, laboratórios próprios isolados ou expressamente autorizados, medir cobertura, falsos positivos/negativos, tempo de detecção/contenção/recuperação, perda de dados, custo e impacto interativo. Não lançar ataques, explorar sistemas de terceiros, perseguir invasores, retaliar, invadir ou implantar código em dispositivos externos. Não baixar ou executar malware real no computador pessoal. Nenhuma autoaprovação de regras defensivas.
- **Painel de segurança:** aproveitar Guardian e Atlas Digital para mapa dos próprios dispositivos autorizados, estado, alertas, eventos, origem e confiança das evidências, ações disponíveis e histórico. Não mostrar localização de suposto atacante como fato, não confundir endereço IP com atribuição pessoal. Notificar somente eventos relevantes ou intervenção necessária conforme preferências.

**Gates propostos:** detecção de login suspeito, mudança de arquivo, conexão anômala e indicador de phishing em laboratório; contenção reversível com autorização negada/revogada, perda de conexão, falha de ferramenta, dispositivo comprometido e falso positivo; verificação de restauração e de que nenhuma ação afeta terceiros ou bloqueia controle humano. Validar Linux e demais plataformas conforme matriz real de suporte, registrar limites e cobertura, auditar independentemente e homologar no SHA exato. Nenhum sistema garante detecção universal ou segurança absoluta.

**Estado:** extensão distribuída do requisito antimalware aprovada em conceito; sugestões de defesa contra intrusão documentadas para aprovação específica, sem instalação, varredura, bloqueio, acesso a rede/dispositivos ou alteração operacional. Preservar gates e prioridade da V1.
