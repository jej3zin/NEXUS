# NEXUS Skills — Especificação conceitual do ciclo de habilidades (R1)

Data: 31/12/2026. Complementa o [catálogo aberto de habilidades](nexus-architecture-and-skills.md), sem alterá-lo. Estado: proposta documental para avaliação e aprovação futura; não é especificação implementada. A independência operacional continua sendo a prioridade exclusiva.

## 1. Distinções fundamentais

- Conhecimento: informação aprendida, com fontes e incerteza.
- Habilidade: capacidade reproduzível de transformar uma entrada em resultado validável.
- Ferramenta: recurso que a habilidade usa (software local, modelo, plugin, API, MCP).
- Especialização: conjunto de habilidades aplicadas a um domínio, como escritor ou desenvolvedor de jogos.
- Agente/Dot: executor delegado com identidade, escopo e capacidades revogáveis; não é a própria habilidade.
- Proficiência: resultado de avaliação de habilidade em condições especificadas, não um atributo presumido da IA.
- Autorização: permissão concedida pelo Guardian para uma operação e seu contexto; não decorre de proficiência, conhecimento ou especialização.

## 2. Componentes lógicos

Reutilizar o que já existir no Foundation e nas etapas de independência; nenhum desses nomes obriga a criar novo processo ou banco.

| Componente | Função |
| --- | --- |
| Registry | Catálogo versionado, dependências, formatos e estados das habilidades |
| Capability Resolver | Verificar disponibilidade real e adequação de métodos locais ou externos |
| Specialist Profiles | Compor habilidades para papéis, sem ampliar permissões |
| Planner | Decompor intenção e explicitar critérios, orçamento e etapas |
| Executor | Coordenar tarefas autorizadas e observar cancelamento, limites e revogação |
| Evaluator | Verificar resultados por testes, revisão e evidências independentes |
| Learning Lab | Pesquisa e experimentação isolada de capacidades novas |
| Evidence Ledger | Identificar versão, recursos, recibos, evidência, qualidade e limitações; aproveitar auditoria existente |
| Promotion Gate | Separar proposta, validação e homologação; nenhuma autoatribuição de privilégios |

## 3. Contrato lógico de habilidade

Cada entrada do registro precisa especificar identidade estável (ID, versão), família SK, especializações relacionadas, descrição, entradas e saídas tipadas, métodos alternativos, pré-condições, dependências locais/externas, licenças, proveniência, limites de CPU/RAM/disco/GPU/banda, permissões mínimas, efeitos previstos, formas de interrupção, estratégia de recuperação, critérios de aceitação, evidências, mantenedor e estado.

Cada método registra o ambiente testado, modelo e versão, ferramenta e versão, formatos, requisitos de rede, custo potencial, restrições de dados e compatibilidade. Um método não verificado permanece experimental. Compatibilidade entre versões deve ser demonstrada, não presumida.

## 4. Avaliação e disponibilidade independentes

Dimensões distintas:
- Maturidade: catalogada, experimental, validada em ambiente isolado, homologada.
- Disponibilidade operacional: disponível, dependência ausente, recursos insuficientes, suspensa, descontinuada.
- Proficiência: nível 1–5 avaliado por competência, em condições conhecidas; sem evidência, não avaliada.
- Permissão: concedida ou negada por operação; nunca derivada de qualquer outra dimensão.

Níveis propostos:

| Nível | Evidência mínima qualitativa |
| --- | --- |
| 1 — Introdutório | Executa exercícios simples com orientação e revisão |
| 2 — Básico | Resolve tarefas delimitadas, com entradas conhecidas |
| 3 — Intermediário | Resolve casos variados e trata erros comuns; valida saídas |
| 4 — Avançado | Combina ferramentas, mantém consistência, trata casos complexos e explicita limitações |
| 5 — Especializado | Evidência robusta de desempenho no domínio, em avaliações independentes, reproduzíveis e representativas |

Rubricas por habilidade: correção, qualidade, completude, segurança, reprodutibilidade, eficiência e capacidade de detectar falhas. Critérios críticos de segurança/autorização são eliminatórios; não podem ser compensados pela pontuação total. Limiares quantitativos serão definidos por domínio antes de testar, com conjuntos de referência separados dos usados no aprendizado. Nenhuma certificação profissional é inferida.

Mudança de modelo, dependência, configuração ou versão que afete resultados exige reavaliação proporcional. Se testes falharem, suspender ou reduzir a classificação correspondente; preservar histórico e evidências.

## 5. Fluxo operacional

1. Entender a intenção e identificar o resultado.
2. Encontrar habilidades e métodos compatíveis realmente disponíveis.
3. Selecionar opções locais suficientes, considerando qualidade e recursos.
4. Elaborar plano com dependências, efeitos, estimativas e critérios de aceitação. Decomposição não amplia autorização.
5. Obter decisões do Guardian conforme política e escopo, inclusive nas tarefas delegadas.
6. Executar com limites, cancelamento e recibos. Revogação interrompe operações correspondentes e impede novos passos.
7. Avaliar artefatos/saídas por testes pertinentes. Repetir apenas dentro do escopo, orçamento e política.
8. Entregar resultados, pendências, limitações e evidências. Publicar, enviar ou modificar ambiente real exige autorização apropriada.
9. Registrar feedback permitido e propor melhorias, sem auto-homologação.

Quando um método não estiver disponível: procurar alternativa compatível e autorizada, informar redução de qualidade se houver, ou declarar bloqueio. Nunca fingir uso de ferramenta, execução, resultado ou homologação.

## 6. Aquisição de habilidade nova

Lacuna observada → objetivo de aprendizado → fontes e licenças → estudo → hipótese de solução → protótipo isolado autorizado → testes de qualidade/segurança → revisão independente → homologação conforme governança → disponibilidade condicionada → monitoramento → revisão periódica.

Aprendizado pode envolver conhecimento documentado, procedimentos, reutilização de ferramentas e avaliação de modelos; não requer necessariamente treinamento de pesos. Instalação de software, alteração de permissões e conexão externa são operações separadas, sujeitas ao Guardian. Versões candidatas nunca entram automaticamente na instalação ativa. Rollback não deve revogar controles humanos.

## 7. Especialistas e composição

Perfis representam conjuntos de habilidades, não personalidades com acesso irrestrito.

| Perfil inicial de pesquisa | Famílias do catálogo | Entrega típica |
| --- | --- | --- |
| Escritor/Revisor | SK-02, SK-05, SK-06, SK-07, SK-35 | Livro original, revisão, edição, PDF/ePub |
| Desenvolvedor de jogos | SK-13, SK-05, SK-08, SK-11, SK-14, SK-15, SK-20 | Projeto Godot original, protótipo, testes, build |
| Estúdio criativo | SK-08, SK-09, SK-10, SK-11, SK-12 | Arte, material publicitário, vídeo, áudio |
| Desenvolvedor web | SK-15, SK-16, SK-25, SK-31 | Site, API, testes, documentação |
| Administrador de rede | SK-22, SK-23, SK-24, SK-25, SK-26, SK-27 | VPN própria, diagnóstico, backup e auditoria autorizados |
| Pesquisador/educador | SK-02, SK-03, SK-04, SK-18, SK-28 | Pesquisa rastreável, explicações e exercícios |

Exemplo de composição de um jogo: planejamento → narrativa → arte → implementação → testes → revisão de segurança e qualidade → entrega. Cada tarefa tem dependências, entradas, saídas, responsável e recibo. Executor independente revisa tarefas críticas quando viável. Nenhuma publicação automática da obra; usar conteúdo original ou com direitos adequados.

## 8. Interface futura proposta

Uma tela de habilidades pode mostrar busca, categorias, especializações, nível por competência, disponibilidade, dependências, consumo estimado, evidência da última avaliação, permissão necessária, opção de estudar/avaliar uma habilidade e histórico. Distinguir explicitamente estimativas de medições. O painel não concede privilégios por si só. Iniciar novo estudo não implica instalação ou acesso externo automático.

## 9. Sequência futura de pesquisa e critérios mínimos

| ID proposto | Marco documental de pesquisa | Critério futuro de aceitação |
| --- | --- | --- |
| SKF-01 | Inventário de habilidades e lacunas já existentes | Matriz rastreável de evidências e responsabilidades, sem duplicações |
| SKF-02 | Registro e resolução de capacidades | Catálogo real distingue método disponível, ausente e não verificado |
| SKF-03 | Contrato com Guardian e delegações | Autorização e revogação respeitadas em toda composição; recibos verificáveis |
| SKF-04 | Avaliador e trilha de evidências | Falha crítica não promove; resultados reproduzíveis e versionados |
| SKF-05 | Laboratório de aprendizado | Proposta isolada, aprovação separada para ativar, rollback e nenhuma auto-homologação |
| SKF-06 | Pilotos de habilidades essenciais | Pesquisa, escrita/revisão, planejamento e programação avaliados com artefatos de teste |
| SKF-07 | Pilotos multimodais e redes | Imagem, vídeo, áudio, jogos, sites e VPN própria conforme hardware, ferramentas e escopo autorizado |
| SKF-08 | Especializações compostas | Entregas verificáveis e delegações limitadas, com degradação segura |
| SKF-09 | Expansão contínua supervisionada | Versionamento, reavaliação de regressões e catálogo aberto |

Referência de hardware permanece i5-13420H, RTX 2050 4 GB e EndeavourOS. Evitar exigir diversos modelos simultaneamente. Nenhum nível, tempo ou ganho de desempenho foi medido nesta etapa.

## 10. Limites deste registro

Preservar Guardian, PQD-001, rastreabilidade das delegações/recibos e autorização do proprietário. Não interferir nas etapas atuais de independência, nas PRs em homologação, no Launcher ou na instalação ativa. Nenhuma habilidade, ferramenta, interface ou código funcional implementado. Nenhum merge/deploy. Os identificadores SKF são propostas futuras, não itens ativos da prioridade atual.
