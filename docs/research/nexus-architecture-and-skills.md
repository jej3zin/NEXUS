# NEXUS — Arquitetura evolutiva e catálogo aberto de habilidades

- Data: 31/12/2026.
- Estado: visão arquitetural autorizada para registro por Hamdom; catálogo de habilidades proposto e documentado, não homologado.
- Complementos: [NEXUS AEGIS](nexus-aegis.md) e [Blood, Freenet e Hyphanet](blood-freenet-hyphanet.md).
- Prioridade exclusiva vigente: concluir e homologar a independência operacional. Este documento não autoriza iniciar outras frentes, instalar ferramentas, modificar a instalação ativa ou o Launcher, interferir nas PRs em homologação, realizar merge ou deploy.

## 1. Visão

O NEXUS deve evoluir como inteligência de propósito geral, capaz de adquirir, combinar, executar, ensinar e avaliar habilidades, em vez de depender de um único modelo de linguagem. O conjunto é aberto e expansível: não se promete domínio de todas as atividades existentes nem capacidade sem os modelos, ferramentas, dados, recursos ou autorizações necessários.

## 2. Arquitetura conceitual de longo prazo

Os nomes são propostas de agrupamento de responsabilidades, não novos serviços obrigatórios. Antes de implementar, inventariar funcionalidades já existentes para reaproveitar componentes e evitar duplicações.

| Componente | Responsabilidade |
| --- | --- |
| NEXUS Kernel | Núcleo mínimo, contratos, orquestração local e independência de modelos e fornecedores |
| NEXUS Sovereign | Identidade, propriedade, segredos, chaves, controle e soberania dos dados |
| Guardian / PQD-001 | Autorização granular, revogação, auditoria e validação de operações; preservados |
| NEXUS AEGIS | Segurança defensiva, quarentena, recuperação e testes autorizados |
| NEXUS Veritas | Proveniência, verificação de informações, contradições, atualidade e incerteza |
| NEXUS NexusNet | Comunicação descentralizada opcional e autorizada; interfaces substituíveis |
| NEXUS Evolution | Evolução supervisionada das gerações NX, avaliação e rollback |
| NEXUS Atlas | Mapeamento navegável de fontes, redes, serviços e conhecimento |
| NEXUS Skills (nome proposto) | Registro, descoberta, composição, execução e avaliação de habilidades |

Princípios: offline por padrão; Zero Trust; menor privilégio; separação entre dados recebidos e instruções confiáveis; identidade independente do LLM; eficiência adaptativa; revisão verificável; evolução reversível e autorização humana. Nenhuma habilidade pode alterar suas próprias permissões, contornar o Guardian, resistir ao desligamento autorizado, executar ações ocultas ou publicar dados sem autorização.

## 3. Tecnologias adicionais candidatas

| Projeto | Objetivo de pesquisa |
| --- | --- |
| [OpenBao](https://openbao.org/) | Gestão de segredos e credenciais |
| [Open Policy Agent](https://www.openpolicyagent.org/) | Políticas de autorização verificáveis, sem substituir automaticamente Guardian |
| [Wasmtime](https://wasmtime.dev/) | Execução WebAssembly com isolamento e capacidades restritas |
| [Firecracker](https://firecracker-microvm.github.io/) | Isolamento de workloads em microVMs, quando o ambiente suportar |
| [OpenTelemetry](https://opentelemetry.io/) | Observabilidade local, filtrando dados sensíveis |
| [OpenZFS](https://openzfs.org/) | Avaliação de armazenamento, integridade e snapshots |
| [LUKS](https://gitlab.com/cryptsetup/cryptsetup) | Criptografia do armazenamento |
| [Reproducible Builds](https://reproducible-builds.org/) | Reprodutibilidade e verificação de builds |
| [Nix](https://nixos.org/) | Ambientes reproduzíveis e dependências isoladas |
| [OpenTimestamps](https://opentimestamps.org/) | Provas de anterioridade temporal de registros; não comprova a veracidade de seu conteúdo |

Revalidar licenças, requisitos, compatibilidade e benefícios antes de qualquer adoção. Não alterar os discos, o sistema de arquivos ou a instalação do proprietário como consequência deste registro.

## 4. Catálogo aberto de famílias de habilidades

Todas as entradas abaixo são objetivos de capacidade; nenhuma é declarada disponível por este documento. Auditoria posterior deve classificar implementações existentes e identificar lacunas. Os IDs identificam famílias, não profissões regulamentadas nem compromissos de calendário.

| ID | Família | Exemplos de capacidades futuras |
| --- | --- | --- |
| SK-01 | Raciocínio e estratégia | Resolver problemas, decompor objetivos, comparar alternativas, planejar, estimar riscos e prioridades |
| SK-02 | Pesquisa e investigação | Pesquisar fontes públicas, verificar referências e fatos, sintetizar evidências, acompanhar mudanças |
| SK-03 | Aprendizado e memória | Estudar, extrair conhecimento, detectar contradições, revisar conceitos, preservar originais e fontes |
| SK-04 | Ensino e treinamento | Tutoria, aulas, exercícios, avaliações, material didático, ensino adaptado |
| SK-05 | Escrita e literatura | Livros, contos, romances, roteiros, personagens, poesia, enciclopédias, documentação |
| SK-06 | Revisão e edição | Gramática, estilo, continuidade narrativa, coerência, verificação factual, revisão técnica e editorial |
| SK-07 | Tradução e idiomas | Tradução, localização, glossários, transcrição, legendas, interpretação assistida |
| SK-08 | Design gráfico | Identidade visual, logotipos originais, capas, cartazes, infográficos, ilustrações e materiais impressos |
| SK-09 | Imagem e fotografia | Geração original, edição autorizada, composição, correção de cor, organização e descrição |
| SK-10 | Vídeo e cinema | Roteiro, storyboard, geração de clipes, montagem, efeitos, edição, legendagem e exportação |
| SK-11 | Áudio e música | Composição original ou autorizada, efeitos, narração, edição, mixagem, dublagem consentida e transcrição |
| SK-12 | Marketing e publicidade | Campanhas, anúncios, textos comerciais, material promocional, análise de público e mensuração baseada em dados autorizados |
| SK-13 | Jogos digitais | Game design, narrativa, níveis originais, sprites, sistemas, NPCs, programação, testes, builds e distribuição autorizada |
| SK-14 | Modelagem 3D e animação | Modelos, rigging, texturas, animações, avatares, cenários e exportação |
| SK-15 | Engenharia de software | Arquitetura, código, refatoração, testes, depuração, revisão e migração controlada |
| SK-16 | Web e serviços | Sites, portais, aplicações web, APIs, CMS, acessibilidade, testes e hospedagem autorizada |
| SK-17 | Desktop e mobile | Aplicativos Linux e outras plataformas quando suportadas, interfaces, empacotamento e integração controlada |
| SK-18 | Dados e estatística | ETL, tabelas, SQL, planilhas, análise estatística, dashboards e visualização |
| SK-19 | Engenharia de IA | Seleção de modelos, RAG, avaliação, treinamento e ajuste quando viável, comparação e otimização |
| SK-20 | Gestão de projetos | Roadmaps, tarefas, decisões, orçamento estimado, controle de versões e relatórios |
| SK-21 | Produtividade pessoal | Agenda, notas, arquivos, correspondência, lembretes e rotinas autorizadas |
| SK-22 | Administração Linux | Diagnóstico, manutenção, dependências, observabilidade, serviços e automação com permissões limitadas |
| SK-23 | Redes e VPN | Configuração e diagnóstico de VPN própria, túneis criptografados, conectividade e gestão de chaves autorizadas |
| SK-24 | Privacidade e dados pessoais | Minimização de dados, permissões, criptografia, revisão de exposição e portabilidade |
| SK-25 | Segurança e hacking ético | Auditoria defensiva, testes em ambientes próprios/autorizados, análise de malware em isolamento, correção e resposta a incidentes |
| SK-26 | Armazenamento e preservação | Backup consistente, recuperação, integridade, deduplicação, indexação, arquivos e bibliotecas |
| SK-27 | P2P e comunicação | Sincronização autorizada, distribuição licenciada via torrents e outras redes, colaboração federada |
| SK-28 | Ciência e matemática | Cálculos, simulação, análise de hipóteses, revisão de literatura e reprodutibilidade |
| SK-29 | Engenharia e CAD | Desenho técnico conceitual, protótipos, simulações e preparação de modelos para fabricação sob revisão especializada |
| SK-30 | Automação e robótica | Fluxos digitais, integração de equipamentos e dispositivos autorizados, simulações e controle limitado com parada segura |
| SK-31 | Acessibilidade | Leitura assistida, legendas, descrição de imagens, adaptação de interfaces e documentos |
| SK-32 | Negócios e operações | Pesquisa de mercado, análise de processos, inventários, propostas, projeções e organização |
| SK-33 | Apoio jurídico, financeiro e de saúde | Informação, organização de documentos, cálculos e preparação de perguntas; não substituir profissionais qualificados nem executar decisões críticas automaticamente |
| SK-34 | Comunicação e colaboração | Facilitação de reuniões, síntese, troca consensual de informações, colaboração entre pessoas e agentes |
| SK-35 | Documentação e publicação | Markdown, PDFs, apresentações, relatórios, e-books, páginas web, arquivos acessíveis, validação e exportação |
| SK-36 | Metahabilidades | Descoberta de ferramentas, criação e combinação de novas habilidades, autoavaliação, aprendizagem por feedback e melhoria supervisionada |

O catálogo deve permitir especializações múltiplas, como escritor de ficção, revisor técnico, desenvolvedor de jogos Godot, programador Python/Rust, designer, editor audiovisual, administrador de redes e pesquisador. Uma especialização agrega competências e ferramentas; não equivale a uma credencial profissional real.

## 5. Modelo de habilidade proposto

Cada habilidade deverá possuir um manifesto declarativo, versionado e auditável, contendo:
- Identificador, versão, descrição e capacidades específicas.
- Entradas, saídas, formatos e dependências (modelos, ferramentas, plugins, MCP, APIs ou recursos locais).
- Requisitos de recursos e classificação offline, híbrida ou online.
- Permissões mínimas, escopo autorizado, política de rede e tratamento de dados.
- Origem, integridade, licença e condições de uso das ferramentas e conteúdos.
- Pré-condições, critérios de sucesso, limites, mecanismos de cancelamento, recuperação e rastreabilidade.
- Testes de qualidade e segurança, casos limítrofes, evidências de validação, métricas e data da última revisão.

Estados previstos: catalogada → experimental → validada em ambiente isolado → homologada → disponível conforme configuração. Estados adicionais: indisponível, suspensa e descontinuada. O estado deve refletir evidência, não autodeclarações do modelo.

A proficiência é uma dimensão independente (proposta): introdutória, básica, intermediária, avançada e especializada; atribuir níveis por avaliações específicas, não por rótulo do modelo. Não prometer habilidade especializada sem desempenho demonstrado.

## 6. Ciclo de aquisição e execução

1. Identificar intenção, limites e resultado esperado.
2. Consultar habilidades existentes e dependências realmente disponíveis.
3. Selecionar método local quando suficiente; solicitar autorização para uso externo, custo, rede, alterações sensíveis ou instalação quando exigido.
4. Planejar com critérios de qualidade e riscos, usando ferramentas com escopo mínimo.
5. Executar em área de trabalho autorizada; isolar entradas externas e manter recibos de operações.
6. Validar resultado com testes e revisão objetiva; informar limitações e falhas.
7. Entregar artefatos verificáveis; para publicar, enviar, compartilhar, implantar ou alterar sistemas, obter autorização cabível.
8. Incorporar feedback autorizado e conhecimento validado, sem gravar segredos desnecessários.
9. Se houver lacuna, propor pesquisa ou criação de habilidade; novas ferramentas/código devem passar por validação fora do ambiente ativo, sem auto-homologação.

## 7. Exemplos de composição de habilidades

- Jogo original: briefing → game design → narrativa → arte própria/licenciada → programação → testes → builds → homologação e distribuição autorizada. Exemplo de referência futura: fluxo de produção de Outbreak Zones; não iniciar trabalho nesse projeto por este documento.
- Livro: pesquisa → planejamento → redação → revisão factual/estilística → diagramação → capa original/autorizada → PDF/ePub → aprovação para publicação.
- Propaganda/vídeo: objetivo e público → roteiro → elementos visuais e sonoros originais/licenciados → edição → revisão de alegações → exportação → autorização de veiculação.
- Site: requisitos → design original → implementação → testes de acessibilidade e segurança → entrega → implantação autorizada.
- VPN privada: requisitos → escolha de tecnologia → configuração de laboratório → verificação de chaves, conectividade, revogação e isolamento → configuração real somente com autorização; sem promessa de anonimato ou contorno de controles legítimos.
- Revisão multidisciplinar: conteúdo recebido → verificação da origem → identificação de erros → proposta de correções → avaliação de impactos → revisão final.

## 8. Regras de segurança, autoria e recursos

- Priorizar criação original, material público adequado ou com a licença/autorização necessária. Manter proveniência; não reproduzir obras protegidas ou publicar dados privados sem autorização.
- Não falsificar identidades, credenciais, fontes, testes, aprovações ou resultados. Voz e imagem de pessoas exigem uso legítimo e consentimento quando pertinente. Publicidade deve evitar alegações enganosas e manipulação indevida.
- Hacking ético somente dentro de escopo próprio/expressamente autorizado, com proteção dos dados, sem retaliação.
- Habilidades com efeitos físicos, financeiros, médicos, legais ou de segurança exigem limites e revisão humana proporcional ao risco. Ações perigosas e irreversíveis não devem ser automatizadas por padrão.
- Separar criação de publicação; rascunhos e artefatos não implicam permissão para enviar, publicar, comprar, executar ou implantar.
- Não presumir ferramentas externas gratuitas, privadas ou offline. Proteger credenciais e minimizar informações enviadas.
- Hardware de referência: EndeavourOS, i5-13420H, RTX 2050 4 GB. Priorizar modelos pequenos, quantizados quando apropriado, tarefas sequenciais, descarregamento controlado e recursos opcionais; vídeo/3D, treinamento e outros trabalhos intensivos podem exigir hardware diferente. Medir em vez de prometer desempenho.

## 9. Validação de independência e próximos passos futuros

Avaliar, quando houver autorização para iniciar esta frente, indisponibilidade de internet, GitHub e provedores, substituição de modelo, revogação de plugin, falhas de memória, restauração consistente e entradas maliciosas simuladas. A interrupção autorizada pelo proprietário deve funcionar durante todos os cenários.

Referência de segurança arquitetural: [NIST SP 800-207 — Zero Trust Architecture](https://www.nist.gov/publications/zero-trust-architecture).

Após concluir a prioridade atual, proposta de sequência: auditar catálogo existente; definir contrato/registro mínimo de habilidades; avaliar habilidades fundamentais (raciocínio, pesquisa, aprendizado, validação, planejamento e execução autorizada); selecionar pilotos criativos e técnicos; expandir por evidências e necessidades reais. Não há prazo nem promessa de cobertura total.

Nenhum código funcional, serviço de rede, habilidade, teste, modelo ou infraestrutura foi instalado ou modificado nesta etapa documental.
