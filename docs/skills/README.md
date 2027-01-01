# Habilidades do NEXUS — catálogo editorial

Uma habilidade é uma capacidade delimitada, com entradas, resultados, escopo, pré-requisitos e evidências. Este catálogo organiza a apresentação das habilidades sem cadastrar operações, conceder permissões ou antecipar a evolução do produto.

## Base documentada

A [especificação Skills v1.2](../architecture/skills-evolution-v1.2.md) descreve uma implementação declarativa inicial em PR #14, com validação pendente naquela revisão.

| Operação ou mecanismo | Limite documentado |
| --- | --- |
| `text.normalize` | Normalização de espaços. |
| `memory.count` | Até cinco correspondências literais locais; sem divulgar conteúdo bruto da memória. |
| Composição estendida | Cinco operações internas ao todo; até três dependências folha distintas, aprovadas, ativas e fixadas por versão. Não recursiva. |
| Sugestão de skill | Prévia baseada em registro de aprendizado aprovado; sem aprovação, persistência ou ativação automática. |
| Ciclo de vida | Avaliação, revisão e ativação separadas; versões imutáveis e rollback de definição, não de efeitos externos. |

A especificação afirma explicitamente que não há execução arbitrária de código, instalação automática, permissão por definição ou evolução de pesos. A listagem acima não constitui enumeração completa dos identificadores executáveis; os demais nomes devem ser conferidos no código e catálogo ativo autorizados. As capacidades gerais do NEXUS (chat, memória, agentes, planejamento, recursos e integrações) não são automaticamente operações do SkillStore.

## Taxonomia de expansão

Os identificadores abaixo são **categorias editoriais** (`CAT-xx`), não slugs de ferramentas, skills registradas, promessas de entrega ou autorização de implementação. Todas são propostas de organização do catálogo, condicionadas à prioridade, viabilidade, direitos de uso, Guardian, PQD-001 e homologação.

| Categoria | Objetivo |
| --- | --- |
| CAT-01 Escrita | Redação, textos e artigos. |
| CAT-02 Literatura | Livros, contos, narrativa e roteiros originais. |
| CAT-03 Revisão editorial | Revisão gramatical, consistência e estilo. |
| CAT-04 Tradução e idiomas | Tradução, adaptação e revisão multilíngue. |
| CAT-05 Pesquisa | Buscar, verificar e citar fontes autorizadas. |
| CAT-06 Biblioteca | Catalogar, indexar e preservar acervos autorizados. |
| CAT-07 Educação | Explicações, exercícios e materiais didáticos. |
| CAT-08 Programação | Especificar, implementar e revisar código autorizado. |
| CAT-09 Desenvolvimento de jogos | Jogos originais, sistemas, arte própria e testes. |
| CAT-10 Web | Sites e aplicações web originais. |
| CAT-11 Aplicativos | Projetos locais, desktop e mobile. |
| CAT-12 Dados e planilhas | Organizar, calcular, visualizar e validar dados. |
| CAT-13 Design | Identidade visual, layouts e ilustração. |
| CAT-14 Imagens | Criar e editar imagens conforme direitos de uso. |
| CAT-15 Vídeo | Produzir, editar e legendar vídeos. |
| CAT-16 Áudio e voz | Transcrever, sintetizar ou editar áudio autorizado. |
| CAT-17 Música | Composição original e edição autorizada. |
| CAT-18 3D | Modelagem, visualização e prototipagem. |
| CAT-19 Marketing | Campanhas, publicidade e materiais comerciais transparentes. |
| CAT-20 Apresentações | Síntese, slides e materiais explicativos. |
| CAT-21 Gestão de projetos | Planejamento, dependências e verificação de marcos. |
| CAT-22 Agenda | Eventos, lembretes e recorrências autorizadas. |
| CAT-23 Comunicação | Redigir mensagens e apoiar comunicação autorizada. |
| CAT-24 Automação local | Rotinas autorizadas e verificáveis em ambiente isolado. |
| CAT-25 Manutenção | Diagnóstico, atualização e recuperação supervisionada. |
| CAT-26 Recursos | Monitoramento, orçamento e otimização comprovada. |
| CAT-27 Backup | Cópias, integridade, restauração e recuperação autorizadas. |
| CAT-28 Privacidade | Minimização de dados, análise de permissões e proteção local. |
| CAT-29 VPN | Configuração e uso autorizado de conectividade privada; não promete anonimato. |
| CAT-30 P2P | Compartilhamento entre pares com autorização e controle de recursos. |
| CAT-31 Torrents | Transferência e semeadura de material cuja distribuição é autorizada; verificação de integridade e riscos. |
| CAT-32 Descentralização | Pesquisa de alternativas interoperáveis, resilientes e lícitas. |
| CAT-33 Segurança defensiva | Auditoria e testes restritos a sistemas próprios ou expressamente autorizados. |
| CAT-34 Acessibilidade | Apoio de leitura, legenda, interfaces e comunicação, com avaliação. |
| CAT-35 Integração de ferramentas | Contratos locais e integrações externas explicitamente autorizadas. |
| CAT-36 Metacognição e avaliação | Identificar incerteza, avaliar resultados e propor melhorias supervisionadas. |

A prioridade permanece a independência operacional da V1. A taxonomia não adiciona entregas a versões congeladas. Conferir [NCP-001](../roadmaps/NCP-001.md) e [Mission](../architecture/nexus-mission.md) antes de definir requisitos.

## Cadastro e evolução

Utilize a [ficha editorial de habilidade](../editorial/templates/skill.md) para propor uma capacidade, sem substituir o schema efetivo do backend. Evidência de teste, aprovação, ativação e homologação são estados diferentes. A execução exige autorização válida e os controles existentes. Em caso de revogação ou dependência indisponível, não execute. Não use texto de descrição como autorização.
