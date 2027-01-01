# NEXUS Library — arquitetura e continuidade documental

**Referência editorial:** revisão `891c3ccb5ba87985ef3736e2f2b1f43e87ffbdc3`. A biblioteca organiza acervos autorizados, preserva originais e proveniência, e busca aprendizado offline com conhecimento consolidado em PT-BR. O [Master Spec V1.2](../NEXUS_LIBRARY_MASTER_SPEC.md) define 25 requisitos LIB-01 a LIB-25; é especificação de preparação registrada, não prova de que todos estejam entregues.

## Fluxo e fronteiras

| Domínio | Objetivo e referência | Bem definido, mas não equivalente a |
| --- | --- | --- |
| Volumes e catálogo | Identificar UUID, montagem, caminho relativo e conteúdo estável por SHA-256/tamanho; [contrato R1](../library-catalog-r1-contract.md), [V1.2.2](../library-catalog-v1.2.2.md) | Hash não prova segurança/licença; disco desconectado não significa arquivo ausente. Não excluir, escrever no original ou seguir links. |
| Quarentena | [V1.2.3](../library-quarantine-v1.2.3.md): estado isolado, resultado de scanner, revisão autorizada | Resultado CLEAN não garante ausência de ameaça. Nada de execução automática, envio externo ou exclusão de fonte. |
| Aquisição | [V1.2.4](../roadmaps/library-acquisition-v1.2.4.md): fila, orçamento, integridade, autorização de rede específica e entrega exata à quarentena | Obter arquivo não autoriza redistribuição, semeadura ou liberação automática. |
| Semeadura e reseeding | [V1.2.5](../roadmaps/library-seeding-v1.2.5.md): autorização independente de upload e redistribuição, correspondência binária, limites e retomada | Título, similaridade ou infohash isolado não provam identidade ou direito de distribuição. Não semear quarentena nem expor diretórios privados. |
| Idiomas e mídia | [V1.2.6](../roadmaps/library-media-v1.2.6.md): derivados SRT, proveniência, qualificação de ferramentas, tradução/transcrição local e revisão | Contrato puro SRT não é motor de tradução ou transcrição; MKV/ASS e dublagem exigem qualificação própria. |
| Ingestão | [V1.2.7](../roadmaps/library-knowledge-v1.2.7.md): reutilização de parsers e corpus canônico; separar classe, origem e aprovação | Não criar segundo corpus/memória, promover ficção a fato ou considerar metadados prova de verdade. |
| Busca semântica | [V1.2.8](../roadmaps/library-semantic-v1.2.8.md): seleção delimitada e intenção semântica dormente, reutilizando contratos | Plano/digest não autoriza leitura ou execução de modelo, nem estabelece verdade; não implica preservação integral. |

## Redes e dependências externas

A aquisição e a semeadura têm autorizações diferentes. A política de biblioteca mantém offline por padrão, exige autorização explícita por fonte/volume/destino e redistribuição, limites de rede, revisão de direitos e verificação de integridade. Exposição de IP a pares deve ser comunicada. O [registro de qualificação de relay torrent](../roadmaps/library-torrent-relay-qualification.md) mantém produção desabilitada e condiciona modos nativos à mediação e controles negativos de upload; não é prova de descarga sem envio, nem autorização para conexão pública. O [Unarr](../library-unarr-reference.md) é referência externa não auditada no registro; não é dependência selecionada.

## Armazenamento e aceitação

O contrato R1 de catálogo prevê SQLite dedicado e reconstruível em estado autorizado; o backup Foundation não o cobre automaticamente. Preservar arquivos originais, versões derivadas independentes, licenças e fontes. No relatório de aceitação, distinguir fixture isolada de volume físico autorizado; usar o [protocolo de aceitação R7](../library-catalog-r7-acceptance.md). Não incluir nomes privados em relatórios públicos.

## Reconciliação do roadmap

O Master Spec atribui V1.2.8 à preservação, enquanto o roadmap posterior usa V1.2.8 para busca semântica delimitada. É divergência de numeração/foco documental, não autorização para renumerar versões ou descartar preservação. O Master Spec também condiciona o início à estabilização V1.1; roadmaps posteriores registram avanços experimentais autorizados em revisões próprias. Conferir decisões e SHAs específicos antes de redefinir entregas.

Nenhuma etapa fica automaticamente homologada, liberada para produção ou autorizada para upload por este índice. A prioridade é independência operacional e as decisões vigentes do proprietário.
