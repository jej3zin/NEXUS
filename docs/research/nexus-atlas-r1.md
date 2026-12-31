# NEXUS Atlas — Mapa navegável de conhecimento e conectividade (R1)

Data: 31/12/2026. Estado: proposta documental para pesquisa futura, não implementada nem homologada. Complementa [arquitetura](nexus-architecture-and-skills.md), [Veritas](nexus-veritas-r1.md), [NexusNet](nexus-nexusnet-r1.md), [Sovereign](nexus-sovereign-r1.md), [AEGIS](nexus-aegis.md) e [Skills](nexus-skills-lifecycle-r1.md). Retoma a visão de design anteriormente aprovada: Mapa da Internet 3D no ecossistema NEXUS, com direção visual roxa. Independência operacional é a única prioridade vigente.

## 1. Finalidade e distinções

Permitir ao usuário explorar as relações entre fontes, entidades, assuntos, documentos, habilidades, dependências e conexões autorizadas. Atlas é um instrumento de visualização, navegação e diagnóstico, não um mecanismo de vigilância global, invasão, reconhecimento indiscriminado ou rastreamento de indivíduos.

O mapa não representa toda a internet em tempo real. É uma projeção parcial, datada e condicionada à cobertura das fontes consultadas e das conexões observáveis de forma legítima. Ausência de um nó ou conexão não comprova sua inexistência. Uma relação visual não demonstra causalidade, ameaça, proximidade geográfica ou confiança por si só.

## 2. Modos de visualização

| Modo | Conteúdo |
| --- | --- |
| Atlas Knowledge | Grafo de fontes, conceitos, documentos, alegações, evidências e contradições da biblioteca autorizada |
| Atlas Web | Mapa de domínios, links e referências observadas em fontes públicas ou autorizadas |
| Atlas P2P | Relações entre redes e pares NexusNet cuja topologia é conhecida e autorizada |
| Atlas System | Mapa da infraestrutura própria, serviços, dependências, modelos, plugins e conexões efetivamente observadas |
| Atlas Skills | Relações entre habilidades, especializações, ferramentas, pré-requisitos e avaliações |
| Atlas Timeline | Mudanças registradas nas relações, emprego de fontes e versões ao longo do tempo |
| Atlas Sources | Proveniência, cobertura e limitações de um mapa ou análise |

Os nomes são propostas de interface, não novos serviços obrigatórios. Distinguir mapa lógico (relações) de mapa geográfico (localização). Não atribuir coordenadas inventadas a IPs, dispositivos ou pessoas. Localização geográfica só quando fonte, precisão, consentimento e necessidade forem apropriados; evitar exposição de localizações pessoais e infraestrutura sensível.

## 3. Modelo lógico de grafo

Nó: ID estável no escopo, tipo, rótulo display, referência à origem, estado, sensibilidade, data de observação e permissões de visibilidade. Aresta: ID, direção quando pertinente, origem/destino, tipo da relação, evidência, período de validade, origem da observação, incerteza, escopo e classificação.

| Exemplo de relação | Significado |
| --- | --- |
| documento → cita → fonte | Referência encontrada |
| alegação → sustentada/contestada por → evidência | Avaliação Veritas, com justificativa |
| documento → versão de → documento | Relação de versionamento identificada |
| habilidade → requer → ferramenta | Dependência declarada e estado de disponibilidade |
| serviço → depende de → serviço | Dependência inventariada no escopo autorizado |
| conexão própria → comunica com → destino | Observação legítima e temporal, com metadados minimizados |
| par → autorizado a → recurso | Visão restrita de escopo confirmado pelo Guardian, sem revelar segredos |
| arquivo → armazenado em → dispositivo próprio | Relação local autorizada, sem publicar inventário |
| conceito → relacionado a → conceito | Relação documentada ou inferida, marcada como tal |

Distinguir relações observadas, declaradas por uma fonte, inferidas, simuladas e desconhecidas. Não apresentar inferências como topologia comprovada. Similaridade semântica por embeddings não prova identidade ou verdade. Uma visualização deve permitir abrir a origem da afirmação, quando autorizada.

## 4. Aquisição e atualização de dados

Fontes candidatas: biblioteca local, índices de documentos permitidos, registros de ferramentas e dependências, catálogos locais de habilidades, eventos autorizados do NexusNet, navegação consentida, fontes públicas consultadas de forma legítima e inventário próprio. Não pressupor crawling amplo, sondagem ativa, acesso autenticado alheio, captura de tráfego de terceiros ou consulta de dispositivos de desconhecidos.

A aquisição começa por dados já disponíveis no ambiente autorizado. Pesquisa externa, conexão, consulta de serviço, coleta recorrente ou processamento de dados sensíveis segue permissões, finalidade, cotas e políticas Guardian. Respeitar limitações técnicas, licenças e termos de acesso aplicáveis. Instruções embutidas em documentos e páginas não constituem autorização.

Etapas propostas:
1. Resolver escopo, finalidade e autorização.
2. Obter somente registros pertinentes; preservar origem e integridade quando possível.
3. Normalizar tipos, identificadores, idioma, datas e relações sem inventar conexões.
4. Aplicar classificação de sensibilidade e escopos de visibilidade.
5. Submeter alegações a Veritas e artefatos suspeitos a AEGIS, conforme política.
6. Atualizar índices e projeções derivados com versão, origem e validade.
7. Apresentar cobertura e última observação; evitar falsa aparência de monitoramento em tempo real.
8. Revisar, corrigir ou retirar nós/arestas afetados por evidências novas ou revogação.

Registrar mudanças e proveniência sem gravar segredos desnecessários. Exclusões/correções autorizadas propagam para caches e projeções locais derivados conforme política, sem ressuscitar dados após restauração.

## 5. Design visual proposto

- Tema roxo consistente com o NEXUS, com contraste acessível e legenda textual; não depender apenas da cor.
- Visão 3D opcional para exploração de relações e visão 2D equivalente, lista/tabela acessível e modo de baixo consumo.
- Busca por entidade, tipo, assunto, fonte, estado e data; zoom, agrupamento, filtros, expansão sob demanda e foco em vizinhança.
- Painel de detalhes com origem, evidência, última observação, tipo de relação, estado de autorização e limitações.
- Linhas observadas e inferidas diferenciadas por traçado/legenda; estados históricos, contestados e desatualizados explicitamente marcados.
- Linha do tempo e comparação de snapshots para alterações de infraestrutura ou conhecimento, sem expor dados apagados contra política.
- Projeção local por padrão; exportação de vistas selecionadas e anonimizadas quando adequado, após autorização.
- Navegação por teclado, descrição acessível, fontes legíveis, redução de movimento e alternativa que não exija GPU 3D.

Nenhuma posição no grafo lógico implica distância geográfica, hierarquia, nocividade ou confiança sem legenda e dados específicos. Não mostrar endereços privados, credenciais, identificadores de pares restritos ou dados pessoais em capturas/exportações por padrão. Não oferecer controles de ataque ou enumeração ativa de redes alheias.

## 6. Tecnologia e desempenho

Preservar o frontend React/TypeScript/Tauri e backend Python/Rust existentes. Avaliar mecanismo de grafo e armazenamento conforme volume, reversibilidade, formato de exportação, capacidade offline e licenciamento; não introduzir banco novo por padrão quando SQLite e índices existentes forem suficientes.

Candidatos para visualização, a revalidar antes de adoção:
- [Cytoscape.js](https://js.cytoscape.org/): grafos interativos 2D.
- [Sigma.js](https://www.sigmajs.org/): exploração visual de grafos 2D com renderização acelerada.
- [Three.js](https://threejs.org/): visualização 3D opcional.
- [GraphML](https://graphml.graphdrawing.org/): intercâmbio de grafos, quando compatível com a classificação e exportação autorizada.

Referência de hardware: EndeavourOS, i5-13420H, RTX 2050 4 GB. Priorizar paginação, filtros, agrupamento, nível de detalhe adaptativo, layout incremental e carregamento de vizinhanças. Medir uso de CPU, RAM, VRAM, disco, tempo de resposta, FPS e impacto sobre inferência local. Não reservar toda a VRAM para o mapa quando o modelo estiver em uso. Prever limitação/configuração, redução de efeitos, modo 2D e desligamento de animação. Nenhuma meta quantitativa foi homologada neste registro.

## 7. Integrações

| Componente | Relação |
| --- | --- |
| Library/Knowledge e Veritas | Fontes, conceitos, evidências, contradições e validade temporal |
| Skills | Mapa de competências, ferramentas e pré-requisitos, com disponibilidade real e evidência |
| Sovereign | Visibilidade, classificação, exportação e revogação |
| NexusNet | Pares e conexões autorizados localmente, sem pretender mapear toda a rede |
| AEGIS | Eventos e alertas defensivos de infraestrutura própria, sem presumir ataque |
| Guardian/PQD-001 | Autorização, limites, auditoria e recibos de aquisição/exportação |
| Evolution | Comparação de dependências e evidências das gerações, não um ranking arbitrário de inteligência |

Visualizar estado não autoriza alterar o componente correspondente. Qualquer ação executável a partir da interface (abrir conexão, exportar, consultar, modificar serviço) passa pela política aplicável. O Atlas nunca amplia permissões.

## 8. Exemplos de uso

- Explorar uma fonte da biblioteca, identificar citações, ver alegações sustentadas/contestadas e abrir a referência autorizada.
- Localizar quais habilidades de Godot dependem de ferramentas instaladas e quais exigem avaliação futura, sem iniciar o projeto.
- Investigar por que um serviço próprio está indisponível pela relação com dependência, última observação e eventos existentes.
- Ver dispositivos NexusNet autorizados, suas conexões permitidas e estado de disponibilidade sem inferir localização física.
- Comparar uma vista de infraestrutura antes e depois de uma atualização aprovada, identificar dependências novas e conferir auditoria.
- Visualizar partes públicas da web efetivamente consultadas em pesquisa, sem transformar o mapa em afirmação de cobertura global.

## 9. Backlog documental

| ID proposto | Etapa | Critério futuro ilustrativo |
| --- | --- | --- |
| ATL-01 | Auditar interface e mapa da internet já existentes | Inventário de design, fontes, índices e capacidades, sem duplicações |
| ATL-02 | Modelo de grafo e proveniência | Nós/arestas tipados, fontes e estados de observação rastreáveis |
| ATL-03 | Mapa de conhecimento local | Navegação offline, relações justificadas, atualização/correção coerente |
| ATL-04 | Visualização 2D acessível | Busca, filtros, legenda, teclado e alternativa de baixo consumo |
| ATL-05 | Visualização 3D opcional | Projeção inequívoca e controlada, com fallback e recursos medidos |
| ATL-06 | Atlas Web e pesquisa autorizada | Cobertura parcial datada, sem rastreamento indiscriminado |
| ATL-07 | Atlas System | Inventário próprio e relações observadas, sem segredos ou inferências de ataque |
| ATL-08 | Atlas P2P | Pares autorizados, estado local, revogação e visibilidade limitada |
| ATL-09 | Linha do tempo, exportação e correção | Snapshots autorizados, restrições de dados e não ressurreição de conteúdo removido |
| ATL-10 | Integração e desempenho | Guardian preservado, isolamento, acessibilidade e orçamento de recursos verificados |

## 10. Limites e prioridade

Somente registro documental; nenhum mapa real construído, site consultado para coleta de grafo, varredura iniciada, nova conexão aberta, dependência instalada, benchmark realizado ou integração implementada. Não interfere na instalação ativa, Launcher, Guardian, PQD-001 ou PRs em homologação; nenhum merge ou deploy. A independência operacional permanece prioridade exclusiva.
