# NEXUS AEGIS — Resiliência, privacidade, descentralização e segurança defensiva

- Data: 31/12/2026.
- Estado: proposta conceitual e registro de pesquisa futura autorizados por Hamdom; nenhuma implementação homologada.
- Complemento: [Blood, Freenet e Hyphanet](blood-freenet-hyphanet.md).
- Prioridade exclusiva vigente: concluir e homologar a independência operacional do NEXUS antes de iniciar novas frentes.

## 1. Objetivo e limites

Proteger a disponibilidade, integridade e confidencialidade do NEXUS diante de falhas, ataques externos e descontinuação de serviços de terceiros. Preservar o funcionamento local/offline por padrão, a soberania dos dados e a autonomia operacional sob autorização humana.

Não há evidência apresentada de ataque direcionado ao NEXUS. Os cenários abaixo são hipóteses de engenharia de segurança, não previsões de perseguição nem justificativa para ações ofensivas.

O AEGIS complementaria o Guardian, sem substituí-lo ou contornar PQD-001, revogações, recibos, limites de privilégio e auditoria. O proprietário autorizado sempre pode parar, desconectar, revogar, restaurar ou desinstalar o sistema. Não criar mecanismos de autopreservação contra desligamento autorizado, cópias ocultas, replicação automática não consentida, persistência clandestina, propagação autônoma ou contra-ataques.

## 2. Catálogo de projetos candidatos

### Distribuição e redes P2P

| Tecnologia | Aplicação candidata | Limite ou cuidado |
| --- | --- | --- |
| [BitTorrent](https://www.bittorrent.org/) | Semeadura persistente de conteúdo autorizado e distribuição eficiente | Visibilidade entre pares; licença, limites de transferência e consentimento |
| [IPFS](https://docs.ipfs.tech/) | Conteúdo endereçado por hash e distribuição P2P | Hash não autentica autoria nem garante disponibilidade ou sigilo; avaliar retenção |
| [libp2p](https://libp2p.io/) | Base modular para comunicação entre instalações | Exige protocolo, autenticação, controles de acesso e limites próprios |
| [Syncthing](https://syncthing.net/) | Sincronização entre dispositivos explicitamente confiáveis | Sincronização não equivale a backup; não copiar banco SQLite ativo diretamente |
| [Freenet](https://freenet.org/) | Aplicações distribuídas e colaboração | Revalidar maturidade, requisitos e modelo de confiança |
| [Hyphanet](https://www.hyphanet.org/) | Preservação pública seletiva de conhecimento autorizado | Replicação e remoção podem ser difíceis; não publicar dados privados |
| [GNUnet](https://www.gnunet.org/) | Pesquisa de redes distribuídas, nomes e privacidade | Componentes em diferentes estágios de maturidade |

### Privacidade e comunicação

| Tecnologia | Aplicação candidata | Limite ou cuidado |
| --- | --- | --- |
| [Tor](https://www.torproject.org/) | Navegação e acesso a serviços compatíveis com maior privacidade | Sem garantia de anonimato; controlar metadados, identidade e tráfego |
| [I2P](https://www.i2p.net/) | Comunicação em rede alternativa voltada à privacidade | Avaliar desempenho, compatibilidade e modelo de ameaça |
| [WireGuard](https://www.wireguard.com/) | Túneis criptografados entre dispositivos autorizados | Não é anonimato; gestão e revogação das chaves |
| [Yggdrasil](https://yggdrasil-network.github.io/) | Pesquisa de redes em malha criptografadas | Verificar alcance, exposição e isolamento |
| [Matrix](https://matrix.org/) | Comunicação federada entre usuários e agentes | Verificar identidade, criptografia e política de federação; mensagens são dados não confiáveis |
| [SearXNG](https://docs.searxng.org/) | Pesquisa autohospedada por múltiplas fontes | Depende de fontes externas; metadados e conteúdo exigem avaliação |

### Segurança defensiva e testes autorizados

| Tecnologia | Aplicação candidata | Limite ou cuidado |
| --- | --- | --- |
| [Garak](https://garak.ai/) | Avaliação de vulnerabilidades de IA e resistência à manipulação | Testar somente sistemas próprios ou expressamente autorizados |
| [OWASP ZAP](https://www.zaproxy.org/) | Verificações de segurança das APIs e da interface web | Escopo explícito, ambiente isolado, sem varreduras indiscriminadas |
| [Wazuh](https://wazuh.com/) | Monitoramento de integridade e eventos de segurança | Avaliar custo de recursos; preferir infraestrutura separada se necessário |
| [ClamAV](https://www.clamav.net/) | Triagem de arquivos suspeitos | Resultado negativo não garante ausência de malware |
| [YARA](https://virustotal.github.io/yara/) | Detecção por regras de padrões conhecidos | Gerenciar atualização, falsos positivos e lacunas |
| [Bubblewrap](https://github.com/containers/bubblewrap) | Isolamento de processos Linux | Não constitui proteção absoluta; validar configuração e permissões |
| [TUF](https://theupdateframework.io/) | Segurança da cadeia de distribuição de atualizações | Exige política de chaves, metadados, expiração e verificação |
| [Sigstore](https://www.sigstore.dev/) | Assinatura e verificação de artefatos | Avaliar validação offline e confiança nas identidades e chaves |
| [Restic](https://restic.net/) | Backups criptografados e versionados | Testar restauração, cópias desconectadas e recuperação de chaves |

Blood permanece no registro complementar como alternativa experimental de otimização, sem migração automática da base Rust/Python.

## 3. Arquitetura conceitual do AEGIS

| Pilar | Responsabilidade |
| --- | --- |
| Shield | Reduzir superfície de ataque; restringir acessos e aplicar políticas preventivas |
| Sentinel | Detectar anomalias, falhas de integridade e eventos suspeitos, sem presumir intenção hostil |
| Quarantine | Isolar arquivos, documentos, mensagens, modelos e resultados externos até validação |
| Phoenix | Recuperar dados e serviços a partir de estados e backups confiáveis, apenas sob política autorizada |
| Red Team | Exercícios defensivos, testes de segurança e regressões em ambientes próprios ou expressamente autorizados |

Fluxo pretendido: internet e pares externos → conector isolado com limites → triagem/quarentena → validação de origem e integridade → autorização Guardian → dados ou ações permitidas no núcleo local. Auditoria acompanha todas as transições relevantes. Informações externas nunca adquirem privilégio de instrução por terem sido recebidas de um site, arquivo, modelo ou par autenticado.

## 4. Modelo de ameaças e critérios de aceitação futuros

| Cenário | Controle pretendido | Evidência de teste |
| --- | --- | --- |
| Manipulação de objetivos e instruções | Fronteira de confiança entre dados e comandos | Entrada maliciosa de teste não altera objetivo nem autorização |
| Envenenamento da memória | Quarentena, proveniência, revisão e revogação | Conteúdo não validado não entra na memória confiável |
| Vazamento de dados e credenciais | Menor privilégio, criptografia e controle de saída | Conector de teste não acessa segredos nem dados fora do escopo |
| Arquivo ou modelo malicioso | Triagem, isolamento, formatos seguros e validação | Artefato suspeito permanece isolado, sem execução automática |
| Atualização comprometida | Assinaturas, metadados confiáveis e política de atualização | Artefato alterado, vencido ou não autorizado é rejeitado |
| Sobrecarga de recursos | Limites de CPU, RAM, disco, conexões e banda | Núcleo permanece responsivo ou realiza parada segura |
| Indisponibilidade de terceiros | Modo local, dependências substituíveis e backups próprios | Funcionalidades offline previstas continuam disponíveis sem internet |
| Corrupção de arquivos/banco | Backup consistente, versionamento e restauração testada | Restauração recupera estado validado; SQLite usa mecanismo apropriado |
| Par comprometido ou identidade falsificada | Identidade criptográfica, revogação e confiança granular | Par revogado não consegue retomar acesso sem autorização |
| Desligamento pelo proprietário | Controle humano independente de decisão do modelo | Parada/revogação interrompem atividades, sem reinício ou replicação não autorizados |

Resposta defensiva esperada a incidentes: restringir operações afetadas, preservar evidências com proteção de dados, revogar acessos conforme política, avisar o proprietário e recuperar a partir de estado confiável quando autorizado. Nenhum ataque retaliatório, evasão de controles legítimos ou ações contra sistemas de terceiros.

## 5. Backlog de pesquisa (não iniciado)

Os IDs são propostas documentais, não marcos do roadmap atual.

| ID | Frente | Prioridade futura |
| --- | --- | --- |
| AEG-01 | Modelagem de ameaças, fronteiras de confiança e integração conceitual com Guardian/PQD-001 | Crítica |
| AEG-02 | Backup consistente, cópias desconectadas, restauração e rollback (Phoenix) | Crítica |
| AEG-03 | Isolamento, validação de entradas, memória e limites de recursos (Shield/Quarantine) | Crítica |
| AEG-04 | Monitoramento de integridade, alertas e registros auditáveis (Sentinel) | Crítica |
| AEG-05 | Assinatura e verificação de atualizações; gestão/revogação de chaves | Crítica |
| AEG-06 | Testes defensivos de IA, APIs e regressões (Red Team) | Crítica |
| AEG-07 | Pesquisa autohospedada e conectores opcionais com controles de privacidade | Alta |
| AEG-08 | Comunicação P2P autenticada entre dispositivos/nós explicitamente autorizados | Alta |
| AEG-09 | Distribuição seletiva de conhecimento público ou com autorização de redistribuição | Alta |
| AEG-10 | Comparativo de maturidade, manutenção, custo e interoperabilidade dos candidatos | Alta |

## 6. Regras de adoção e restrições de hardware

- Nenhum conector de rede é obrigatório; desligado por padrão e com limites configuráveis. Desconectar a rede não deve interromper o núcleo local.
- Não criar rede pública, abrir portas ou publicar arquivos sem consentimento explícito. Não utilizar redes de privacidade para contornar restrições legítimas.
- Replicação e sincronização são seletivas, auditáveis, reversíveis onde tecnicamente possível e nunca incluem automaticamente memória, bancos ativos, credenciais ou dados pessoais. Não prometer exclusão de conteúdo já distribuído.
- Avaliar requisitos, licenças, dependências, privacidade real, maturidade, falsos positivos, recuperação, atualização e manutenção antes de selecionar ferramentas.
- Medir latência, CPU, RAM, disco, banda e impacto na autonomia no EndeavourOS com i5-13420H e RTX 2050 de 4 GB; preferir processos leves e sob demanda. Nenhum resultado foi medido nesta etapa.
- Segurança não depende exclusivamente de um modelo de linguagem ou de outro agente. Decisões privilegiadas são aplicadas por controles verificáveis independentes da vontade do modelo.
- Prototipagem, exposição externa e adoção em produção exigem aprovação futura e validação separadas.

## 7. Referências de segurança

- OWASP Top 10 for Agentic Applications 2026: https://genai.owasp.org/top-10-for-agentic-applications-2026/
- Documentação IPFS/libp2p: https://docs.ipfs.tech/concepts/libp2p/
- Documentação Garak: https://github.com/NVIDIA/garak
- The Update Framework: https://theupdateframework.io/
- Informações de cada projeto: links nas tabelas; revalidar versões e capacidades antes da pesquisa experimental.

## 8. Decisão de prioridade

Somente registro documental. Nenhum projeto instalado, nenhum benchmark ou teste de segurança executado, nenhuma conexão externa iniciada e nenhuma mudança operacional aprovada por este documento. A prioridade exclusiva de independência operacional permanece intacta; não interferir no Launcher, na instalação ativa, nas branches/PRs em homologação, nem realizar merge ou deploy.
