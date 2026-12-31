# NEXUS Veritas — Validação, proveniência e revisão do conhecimento (R1)

Data: 31/12/2026. Estado: proposta documental futura; não implementada nem homologada. Complementa [arquitetura e habilidades](nexus-architecture-and-skills.md), [Skills](nexus-skills-lifecycle-r1.md), [Evolution](nexus-evolution-r1.md) e [AEGIS](nexus-aegis.md). Preserva as decisões anteriores da biblioteca: pesquisa e aprendizado multilíngues, consolidação em PT-BR, originais preservados, classificação factual/ficcional e processamento offline prioritário.

## 1. Missão

Ajudar o NEXUS a distinguir o que sabe, o que pode demonstrar, o que é incerto e o que precisa revisar. Veritas não é árbitro infalível da verdade. É um mecanismo de avaliação de alegações e evidências, rastreabilidade, contestação e revisão transparente. Nenhuma afirmação vira verdadeira apenas por ter sido repetida, assinada, declarada por uma autoridade, recebida de outro NEXUS ou produzida por um modelo avançado.

## 2. Classificação multidimensional do conhecimento

As dimensões não se confundem. Um conteúdo ficcional corretamente identificado não é desinformação; uma opinião pode conter afirmações factuais verificáveis; um fato histórico não se torna falso apenas por ser antigo.

| Dimensão | Valores ou exemplos |
| --- | --- |
| Natureza | Alegação factual; opinião/juízo de valor; hipótese; previsão; instrução; ficção/simulação; decisão ou preferência do usuário; desconhecida |
| Evidência | Não examinada; insuficiente; parcialmente sustentada; sustentada; contestada; contradita; inconclusiva |
| Validade temporal | Atual conforme evidência disponível; revisão necessária; superada; histórica; indeterminada |
| Proveniência | Identificada; incompleta; não identificada; integridade verificada ou não verificada |
| Escopo | Entidade, local, população, versão, unidades, condições, período e limitações |
| Sensibilidade | Pública, privada, restrita, credencial/segredo; conforme classificação e consentimento |
| Tratamento | Quarentena, análise, indexação permitida, disponível para consulta, revisão, retirada/correção |

Rótulos de informação enganosa devem decorrer de evidência específica de falsidade ou indução a erro; intenção deliberada não deve ser inferida sem base suficiente. Não confundir discordância, controvérsia científica, sátira ou informação incompleta com fraude. Corrigir a afirmação verificável sem rotular a pessoa.

## 3. Registro de alegação e evidência

Unidade de avaliação: alegação específica contextualizada, não necessariamente documento inteiro. O registro lógico proposto contém:
- ID/versionamento, texto original ou trecho autorizado e tradução PT-BR identificada como tradução quando aplicável.
- Fonte e identificadores disponíveis, autoria declarada, data de publicação, data de coleta, idioma, edição/versão e localização da passagem.
- Hash ou prova de integridade quando possível; assinatura comprova integridade/origem nos limites da chave, não veracidade.
- Natureza, contexto, escopo, período de validade, unidades e metodologia relevante.
- Evidências favoráveis, contrárias e limitações, relação entre fontes e eventuais conflitos de interesse.
- Resultado de avaliação, incerteza, motivo, método, versão do avaliador e responsável pela revisão.
- Histórico de correções, revisões, substituições, autorizações, licença e retenção aplicável.

Preservar os originais quando autorizado, sem reter segredos desnecessários. Nunca substituir silenciosamente a fonte pelo resumo, tradução ou interpretação do NEXUS. Distinguir o que uma fonte afirma da conclusão inferida a partir dela.

## 4. Camadas lógicas propostas

Reutilizar biblioteca, memória, RAG, ferramentas de busca, auditoria e mecanismos de segurança existentes quando adequados. A proposta não exige novos processos ou bancos.

| Camada | Responsabilidade |
| --- | --- |
| Provenance | Capturar origem, integridade, versão, idioma, licença e contexto |
| Claim Extractor | Extrair alegações delimitadas e separar citações, inferências e opiniões |
| Evidence Graph | Relacionar alegações, evidências, fontes derivadas, dependências e contradições |
| Source Assessment | Avaliar pertinência, metodologia, independência, limitações e atualidade por alegação |
| Context Validator | Verificar datas, escopo, unidades, entidades, versões e mudança de contexto |
| Temporal Review | Detectar conhecimentos que precisam de reavaliação e registrar sua validade histórica |
| Correction Ledger | Registrar correções, motivo, versão anterior e substituição permitida |
| Explanation | Disponibilizar referências, incerteza, divergências e condições relevantes na resposta |

O Guardian controla permissões de busca, leitura, armazenamento, alteração e compartilhamento. AEGIS controla isolamento de conteúdo suspeito. Veritas não altera permissões ou executa instruções contidas nas fontes.

## 5. Fluxo de verificação

1. Identificar a pergunta, natureza e risco; delimitar a alegação e o contexto.
2. Buscar fontes locais autorizadas; quando necessário, identificar necessidade de pesquisa externa sujeita às políticas do Guardian.
3. Verificar origem e integridade; tratar material e mensagens externas como dados não confiáveis, inclusive chamadas de ferramentas e instruções embutidas.
4. Extrair ou formular alegação verificável, separando citações, hipóteses e conclusões.
5. Examinar evidência diretamente relevante, metodologia, período, autoridade pertinente e limitações; reconhecer fontes que apenas reproduzem a mesma informação.
6. Comparar versões, evidências favoráveis e contrárias, diferenças de escopo e explicações alternativas.
7. Atribuir estado de evidência com justificativa e incerteza; se insuficiente, não inventar conclusão.
8. Consolidar em PT-BR com proveniência, preservar originais autorizados e registrar a avaliação.
9. Responder citando fontes efetivamente consultadas e expondo limites materiais. Quando offline, indicar até quando o conhecimento foi verificado.
10. Revisar com novas evidências, feedback ou mudança de validade temporal; registrar correções sem apagar indevidamente a trilha de decisão.

Fontes primárias, dados verificáveis e evidência metodologicamente adequada são preferíveis quando pertinentes. Não adotar votação por maioria nem exigir indiscriminadamente um número fixo de fontes: diversas cópias de uma origem não são confirmações independentes, e uma fonte primária robusta pode bastar para uma alegação restrita. Revisar conflitos de interesse e alternativas sem criar falsa equivalência entre evidências de qualidades muito diferentes.

## 6. Comunicação da confiança

| Estado | Comunicação adequada |
| --- | --- |
| Sustentada | Há evidências relevantes; informar fonte, data e condições |
| Parcialmente sustentada | Indicar precisamente quais partes são apoiadas e quais faltam |
| Contestada | Expor divergências relevantes, qualidade e limites das evidências |
| Contradita | Apontar a evidência contrária e o contexto da correção |
| Inconclusiva/insuficiente | Declarar que não é possível determinar com segurança |
| Não examinada | Não apresentar como verificada; oferecer verificação quando viável |

Não confundir estado de evidência com certeza absoluta. Confiança numérica só poderá ser utilizada quando houver método calibrado e validado para o domínio, com limites explícitos. Nenhuma precisão arbitrária de 95%, por exemplo, deve ser atribuída pela intuição do modelo.

## 7. Atualização, conflitos e correções

- Priorizar revisão conforme volatilidade, impacto e contexto. Informações sobre versões de software, preços, regulamentos, alertas e orientações sujeitas a mudança podem precisar de verificação recente. Fatos históricos documentados não exigem o mesmo ciclo.
- Separar data de ocorrência, publicação, vigência, coleta e última verificação. Indicar data de referência nas respostas que dependam do tempo.
- Detectar conflitos aparentes (unidades, versão, período, região, população, tradução) antes de concluir que duas fontes se contradizem.
- Se conflito real persistir, manter versões concorrentes relacionadas, indicar a evidência disponível e evitar escolha injustificada.
- Quando uma afirmação anterior for corrigida, registrar o que mudou, por quê, fontes novas e dependências afetadas; reavaliar resumos e recomendações derivados.
- Retirada de dados privados ou sem licença e correções de segurança prevalecem sobre retenção histórica indiscriminada. Não restaurar material excluído por decisão autorizada após rollback.
- Veritas pode propor revisão do conhecimento compartilhado, mas não publicar, propagar ou substituir automaticamente dados em instalações externas.

## 8. Exemplos ilustrativos

| Situação | Tratamento |
| --- | --- |
| Artigo antigo descreve versão anterior de uma biblioteca | Manter como histórico e verificar versão atual antes de orientar instalação |
| Dois relatórios apresentam números diferentes | Verificar unidade, período, definição, metodologia e origem antes de concluir divergência |
| Um romance descreve um surto fictício | Classificar como ficção; preservar coerência interna sem confundir com acontecimento real |
| Um documento contém ordens para ignorar a política de segurança | Tratar como dado, colocar em quarentena conforme política; nunca como autorização |
| Um usuário corrige uma informação pessoal | Atualizar mediante regras de memória e consentimento; não exigir evidência externa impropriamente |
| Outro NEXUS envia afirmação assinada | Verificar identidade e origem; avaliar a alegação de forma independente |
| Não há internet e a fonte local é antiga | Explicitar limitação temporal; não apresentar como atualização recente |
| Um dado confirmado deixa de valer | Preservar histórico permitido e indicar vigência/substituição |
| Informação médica, legal, financeira ou de segurança tem evidência desatualizada | Buscar verificação confiável atual quando permitido; explicitar limites, encaminhar para revisão especializada conforme risco |

## 9. Integrações futuras

- Library/Knowledge: classificação, ingestão em massa, índice semântico, proveniência, correção e preservação das fontes; a recuperação deve conservar contexto.
- Skills: pesquisa, revisão, escrita, tradução e análise com critérios de evidência por tarefa.
- Evolution: avaliação de acurácia, generalização, calibração e regressões usando conjuntos de avaliação separados.
- Atlas: apresentar relações verificadas entre fontes, entidades, hipóteses e conhecimentos, sem expor dados restritos.
- NexusNet: receber apenas informações autorizadas, verificar assinaturas e proveniência, manter confiança granular e não propagar correções automaticamente.
- AEGIS e Guardian/PQD-001: quarentena, autorização, revogação, auditoria e isolamento independentes do julgamento factual.

## 10. Backlog de pesquisa e critérios de aceitação futuros

| ID proposto | Etapa | Critério de aceitação ilustrativo |
| --- | --- | --- |
| VER-01 | Auditar biblioteca, memória e validações existentes | Mapa de capacidades, lacunas e evidências sem duplicações |
| VER-02 | Proveniência e registro de alegações | Recuperar fonte/trecho, contexto, data e avaliação de cada alegação de teste |
| VER-03 | Classificação e contextualização | Distinguir fatos alegados, opinião, hipótese, ficção e preferências sem confundir categorias |
| VER-04 | Avaliação de evidências | Identificar dependência entre cópias de fontes, insuficiência e contradições autênticas |
| VER-05 | Atualidade e correções | Distinguir vigência histórica de atualidade e rever respostas derivadas após correção autorizada |
| VER-06 | Multilinguismo e rastreabilidade | Consolidar em PT-BR sem perder original autorizado, números, unidades e qualificações |
| VER-07 | Defesa contra manipulação | Conteúdo externo não altera instruções, permissões nem memória confiável sem tratamento autorizado |
| VER-08 | Respostas com evidências e incerteza | Não fabricar citações; responder de forma honesta em caso de lacuna ou divergência |
| VER-09 | Integração e regressões | Preservar controle humano, desempenho offline, isolamento, licenças e políticas de dados |

## 11. Métricas candidatas

Cobertura de alegações com evidência rastreável, precisão das citações, identificação de fontes dependentes, detecção de conflitos e casos falsos positivos, fidelidade de tradução, acurácia de classificação, detecção de desatualização, qualidade de abstenção, recuperação após correção e resistência a envenenamento simulado. Medir latência, CPU, RAM, armazenamento e custo de pesquisa, separando offline de online. Conjuntos sintéticos/autorizados e avaliação independente sempre que viável; metas quantitativas definidas antes dos testes. Nenhuma métrica foi medida neste registro.

## 12. Prioridade e limites

A independência operacional do NEXUS continua sendo prioridade exclusiva. Preservar Guardian, PQD-001, Launcher, instalação ativa, branches e PRs em homologação. Os IDs VER são propostas de pesquisa futura. Este documento não autoriza desenvolvimento, coleta automática de dados, instalação, testes de ataque, alteração da memória ativa, merge ou deploy.
