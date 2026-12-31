# NEXUS NexusNet — Rede opcional de colaboração descentralizada (R1)

Data: 31/12/2026. Estado: proposta documental para pesquisa futura, não implementada nem homologada. Complementa [arquitetura](nexus-architecture-and-skills.md), [Sovereign](nexus-sovereign-r1.md), [AEGIS](nexus-aegis.md), [Veritas](nexus-veritas-r1.md), [Skills](nexus-skills-lifecycle-r1.md) e [Blood, Freenet e Hyphanet](blood-freenet-hyphanet.md). A independência operacional continua sendo a prioridade exclusiva.

## 1. Visão

Permitir que instalações independentes do NEXUS cooperem mediante autorização de seus respectivos proprietários, sem exigir um servidor central permanente para as funções P2P concebidas. Cada instalação preserva identidade, núcleo, memória privada, políticas, chaves e capacidade de operar localmente. Não há uma mente coletiva obrigatória, controle global dos nós, expansão autônoma, replicação clandestina ou dependência de consenso mundial para funcionar.

O NexusNet é uma camada opcional. Não é promessa de anonimato, disponibilidade permanente, acesso ininterrupto ou resistência a desligamento autorizado. O proprietário pode desconectar, revogar, encerrar e remover sua instalação. Nós externos não podem reativá-la nem contornar seus controles.

## 2. Modos de participação (proposta)

| Modo | Finalidade | Condições |
| --- | --- | --- |
| Offline | Núcleo e funções locais | Padrão; nenhum tráfego do NexusNet |
| Rede local privada | Colaboração entre dispositivos autorizados na LAN | Autenticação e escopos; rede local não implica confiança |
| Rede privada de pares | Sincronização e colaboração entre instalações escolhidas | Participação explícita, identidades revogáveis, limites por dispositivo |
| Comunidade federada | Colaboração em grupos administrados com políticas transparentes | Adesão voluntária de cada proprietário; moderação e isolamento de setores |
| Distribuição pública | Publicação de artefatos expressamente autorizados para redistribuição | Escopo/licença claros, avaliação de privacidade e capacidade de remoção limitada |

Não migrar automaticamente de um modo privado para público. Nenhuma abertura de porta, roteamento externo, uso de relay, publicação de endereço, participação em DHT ou descoberta pública sem consentimento e avaliação pertinentes. A disponibilidade de conectividade depende de condições reais de rede, NAT, provedores, firewalls e infraestrutura.

## 3. Divisão lógica de responsabilidades

Antes de criar serviços, auditar e reutilizar conexões, autorização, armazenamento e auditoria existentes.

| Componente | Responsabilidade |
| --- | --- |
| Peer Registry | Identidades, dispositivos, escopos, estado de confiança, revogações e histórico |
| Transport Adapter | Interface substituível para comunicação direta, federada ou via relay autorizado |
| Discovery | Descoberta limitada ao modo e escopo configurados |
| Secure Session | Autenticação mútua e proteção de sessão com protocolos consolidados |
| Exchange | Mensagens, catálogos, propostas e transferências seletivas |
| Sync Coordinator | Versionamento, retomada, detecção de conflitos e sincronização de itens permitidos |
| Knowledge Intake | Quarentena e encaminhamento para Veritas antes da consolidação |
| Collaboration Broker | Propostas de tarefas, ofertas de capacidade e recibos sob controle Guardian local |
| Resource Controller | Limites de conexões, CPU, RAM, disco, banda, tempo e filas; interrupção |
| Network Audit | Histórico local de eventos e decisões com minimização de dados e proteção de segredos |

Sovereign fornece identidade, chaves e controle de saída. Guardian/PQD-001 autorizam operações locais e delegações. AEGIS fornece defesa e isolamento. Veritas avalia conteúdo. Evolution governa promoções de gerações; nenhuma mensagem de rede é autoridade para alterar esses componentes.

## 4. Tecnologias candidatas e papéis distintos

Não declarar uma tecnologia vencedora sem avaliação prática. Os projetos são candidatos, não dependências obrigatórias.

| Projeto ou protocolo | Papel candidato | Limite a avaliar |
| --- | --- | --- |
| [libp2p](https://libp2p.io/) | Comunicação P2P modular, descoberta e transporte | Autenticação/aplicação, NAT, relay e limites próprios |
| [Freenet](https://freenet.org/) (novo) | Aplicações distribuídas e estado compartilhado | Maturidade, compatibilidade e modelo de dados |
| [Hyphanet](https://www.hyphanet.org/) | Preservação e disponibilidade de conteúdo autorizado | Privacidade, retenção, remoção e disponibilidade |
| [IPFS](https://docs.ipfs.tech/) | Endereçamento por conteúdo e recuperação de artefatos | Metadados públicos, disponibilidade e controle de publicação |
| [BitTorrent](https://www.bittorrent.org/) | Distribuição eficiente de arquivos licenciados | Visibilidade de pares, autorização de redistribuição e banda |
| [Syncthing](https://syncthing.net/) | Sincronização seletiva entre dispositivos conhecidos | Conflitos, exclusões e diferença entre sincronização e backup |
| [Matrix](https://matrix.org/) | Comunicação federada, colaboração de pessoas e agentes | Identidades, metadados, federação e política de grupos |
| [WireGuard](https://www.wireguard.com/) | Rede privada criptografada entre dispositivos autorizados | Gestão de chaves, configuração de rotas e alcance |
| [Tor](https://www.torproject.org/), [I2P](https://www.i2p.net/) | Experimentos opcionais de privacidade de transporte | Latência, exposição de metadados e limitações de anonimato |
| [GNUnet](https://www.gnunet.org/) | Pesquisa de serviços e nomes distribuídos | Maturidade, interoperabilidade e recursos |

Os novos Freenet e Hyphanet são projetos distintos. IPFS e BitTorrent não substituem autenticação, autorização ou verificação factual. Uma VPN não garante anonimato. Não usar essas tecnologias para ocultar operações do proprietário, evitar controles legítimos ou distribuir arquivos sem direitos.

## 5. Identidade, confiança e adesão

- Cada instalação mantém identidade local, credenciais específicas e políticas próprias; identidade remota autenticada não concede acesso automaticamente.
- Adesão, pareamento, renovação e revogação devem ser ações explícitas e auditáveis, com autenticação adequada e verificação de identidade proporcional ao risco.
- Escopo por par, grupo, função, tipo de dado, finalidade e duração. Não propagar permissões transitivamente: confiar em A não implica confiar em todos os pares de A.
- Estados de par propostos: desconhecido, solicitado, verificado sem acesso, autorizado em escopo, suspenso e revogado. Não utilizar reputação automática como substituto de autorização.
- Revogação deve encerrar sessões/atividades afetadas e impedir novos acessos sob credenciais revogadas. Contemplar mensagens simultâneas, duplicadas, fora de ordem e partições de rede. Em dúvida sobre autorização vigente, operações sensíveis falham de modo seguro.
- Não publicizar endereço, identidade, localização ou telemetria privada sem necessidade e autorização. Não usar mensagens remotas para alterar políticas, chaves ou identidade locais.

## 6. Modelo lógico de troca

Categorias: mensagem, catálogo de capacidades, consulta, proposta de tarefa, resultado, recibo, oferta de artefato, evento de sincronização, revogação e aviso de segurança. Conteúdo recebido não é instrução privilegiada.

Cada envelope deverá possuir identificação/versionamento, origem autenticável quando necessário, destinatário/escopo, ID único, referência ao fluxo autorizado, finalidade, tipo e tamanho, validade temporal aplicável, referência a integridade do conteúdo e metadados mínimos pertinentes. Utilizar mecanismos consolidados de autenticação, proteção de sessão e validação. Definir tratamento de duplicatas, repetição indevida, erros, ordenação e expiração antes de confiar nos resultados. Nunca incluir credenciais ou segredos desnecessários.

Recibo remoto informa o que um par declara ter executado; não comprova por si só correção ou permissões locais. Verificar artefatos e evidências independentemente antes de aceitar o resultado.

## 7. Tipos de compartilhamento

| Tipo | Regra |
| --- | --- |
| Mensagens | Destinatário autorizado; minimizar metadados e tratar conteúdo como dados |
| Documentos públicos autorizados | Proveniência, licença, integridade e seleção explícita |
| Conhecimento consolidado | Alegações e fontes autorizadas, versão/validade; Veritas reavalia localmente |
| Habilidades e procedimentos | Manifesto, versão, dependências e evidência; sem ativação automática |
| Código e atualizações | Verificação de origem, assinatura, política de atualização e aprovação; sem execução automática |
| Tarefas/colaboração | Escopo específico, capacidade declarada, limites, consentimento e recibos |
| Dados pessoais e memória privada | Não compartilhar por padrão; avaliar finalidade, direitos, destinatário e consentimento |
| Credenciais e estado integral | Proibidos em distribuição pública; não trocar segredos como parte de mensagens comuns |

A publicação de material em redes públicas pode limitar remoção posterior. A revogação impede novos acessos controláveis, mas não garante destruir cópias já obtidas por terceiros. Antes de publicar, informar essas limitações. Backup privado, sincronização e distribuição pública são funções distintas; nunca replicar automaticamente a identidade, memória ou executável ativo do NEXUS.

## 8. Colaboração entre instalações

Exemplo conceitual: NEXUS A precisa revisar um documento; NEXUS B possui uma competência pertinente.

1. A procura capacidades que B autorizou anunciar, sem divulgar automaticamente o documento.
2. A propõe uma tarefa com entradas minimizadas, finalidade, critérios, prazo e limites.
3. Cada instalação consulta suas políticas locais e, quando necessário, solicita autorização ao proprietário.
4. B aceita ou recusa; nenhum nó pode obrigar o outro a trabalhar ou conceder permissões.
5. A envia somente o material autorizado. B executa localmente em escopo isolado, sem delegação adicional não autorizada.
6. B retorna resultado e recibo próprio. A valida integridade, qualidade e proveniência antes de incorporar.
7. Ambos preservam recibos necessários com políticas locais e respeitam cancelamento e revogação. Se uma partição de rede impedir confirmação, não declarar cancelamento remoto confirmado.

Colaboração computacional futura exige ainda protocolo específico de agendamento, cota de recursos, dados permitidos, isolamento, controle do proprietário, contabilidade e validação de resultados. Não permitir código arbitrário recebido por pares, execução distribuída irrestrita, recompensas por propagação, compra de poder computacional sem autorização ou autoexpansão da rede. Capacidade anunciada não garante cumprimento nem proficiência.

## 9. Sincronização e conflitos

Sincronizar somente itens/pastas explicitamente permitidos, com versões, escopos e integridade. Preferir transferência de diferenças quando viável, com cotas e retomada verificadas. Não copiar diretamente bancos SQLite ativos; usar exportação ou mecanismo consistente apropriado. Em conflito de atualizações, preservar as versões necessárias sob política de retenção e solicitar resolução quando não houver regra segura e sem perda.

Investigar CRDTs ou mecanismos equivalentes apenas para dados adequados e operações que possuam semântica bem definida. Não aplicar fusão automática a credenciais, permissões, memória privada ou decisões de segurança. Exclusão, retenção e correção exigem propagar somente eventos autorizados, sem ressuscitar itens revogados em ressincronização ou restauração. Revogações prevalecem sobre concessões obsoletas; esclarecer limites quando pares permanecem offline.

## 10. Segurança e falhas esperadas

| Cenário | Comportamento pretendido |
| --- | --- |
| Par comprometido ou falsificado | Restringir/isolar, revogar conforme política, avisar; não retaliar |
| Mensagem de manipulação/instruções maliciosas | Tratar como dado; bloquear efeitos privilegiados e encaminhar para quarentena |
| Envenenamento de conhecimento | Proveniência, avaliação Veritas e revisão antes de consolidar |
| Exposição acidental de dados | Bloquear saída fora do escopo, registrar evento minimizado e informar o proprietário |
| Transferência corrompida ou incompleta | Rejeitar, retomar de forma controlada ou marcar falha |
| Sobrecarga, abuso de conexões e disco | Cotas, filas limitadas, rejeição, interrupção e degradação segura |
| Partição de rede e pares indisponíveis | Núcleo local continua; operações pendentes ficam explícitas, sem falsa confirmação |
| Atualização maliciosa | Rejeitar artefato inválido ou não autorizado; nunca executar só por recebê-lo |
| Desligamento solicitado pelo proprietário | Encerrar rede/atividades sob controle local; sem reinício, cópia ou reativação oculta |

Testes futuros devem usar redes próprias/laboratórios e dados sintéticos ou autorizados, com escopos definidos. Não fazer varreduras, testes de ataque ou ações contra terceiros sem autorização. Não presumir ameaça direcionada real.

## 11. Interface futura

Painel NexusNet: modo offline/local/privado/público, pares e grupos autorizados, estados de conexão e revogação, escopos e expiração, transferências e filas, consumo medido com limites, mensagens, tarefas delegadas, recibos, fontes e alertas. Controles de pausa, desconexão, cancelamento e retirada de autorização acessíveis fora da decisão do modelo. Exibir apenas informações de topologia realmente observadas e autorizadas, sem inferir endereços físicos ou identidades privadas.

## 12. Backlog documental

| ID proposto | Etapa | Critério futuro de aceitação |
| --- | --- | --- |
| NET-01 | Auditoria de capacidades e comparação de tecnologias | Matriz de requisitos, riscos, maturidade e dependências verificadas |
| NET-02 | Identidade e pareamento autorizado | Dois nós em laboratório autenticados e revogáveis, sem confiança implícita |
| NET-03 | Transporte e mensagens | Entrega/erros explícitos, integridade, duplicatas e limites testados |
| NET-04 | Controle de rede e saída de dados | Offline real no conector, escopo de egress e interrupção demonstrados |
| NET-05 | Sincronização seletiva | Conflitos, exclusões, integridade e retomada sem ressuscitar acesso revogado |
| NET-06 | Intercâmbio de conhecimento | Proveniência, licença e quarentena, avaliação Veritas antes de incorporar |
| NET-07 | Distribuição de artefatos | Arquivos expressamente autorizados; assinatura e atualização verificadas |
| NET-08 | Colaboração e tarefas delegadas | Consentimento bilateral, limites, validação, recibos e cancelamento rastreáveis |
| NET-09 | Resiliência e privacidade | Testes de indisponibilidade, isolamento, ameaças simuladas e exposição de metadados |
| NET-10 | Participação federada/pública opcional | Políticas locais e de grupo, adesão/saída voluntárias, controle de publicação e moderação |

## 13. Recursos e prioridade

Hardware alvo de pesquisa: EndeavourOS, i5-13420H, RTX 2050 4 GB. Medir RAM, CPU, disco, banda, conexões e impacto no núcleo; preferir conectores opcionais, processos leves e cotas configuráveis. Nenhum benchmark executado.

Esta proposta não autoriza iniciar implementação, instalar conectores, conectar pares externos, abrir portas, publicar conteúdo, realizar testes em redes reais, alterar Launcher, instalação ativa ou PRs em homologação, merge ou deploy. Guardian e PQD-001 permanecem intactos. IDs NET são candidatos a etapas futuras; a única prioridade operacional atual é a independência do NEXUS.
