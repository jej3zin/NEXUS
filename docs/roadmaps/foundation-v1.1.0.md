# NEXUS V1.1.0 — Knowledge & Memory

Aprovado pelo proprietário em 14/12/2026. Base: v1.0.0 (9266bb6). Desenvolvimento isolado; nenhuma alteração na release Foundation.

## Diagnóstico da Foundation

- documents.py limita a extração de texto a 12.000 caracteres e só lê TXT, DOCX e PDF.
- memory_api.py já oferece memória persistente e busca semântica.
- advanced_memory_api.py já oferece revisão, duplicidades, relações, histórico e indexação.
- learning_api.py já oferece propostas com aprovação e revisão de conhecimento; knowledge_retrieval.py oferece recuperação lexical.
- A falha de geração DeepSeek relatada não está diagnosticada; não atribuir a causa ao tamanho do arquivo sem evidência.

## Etapas e critérios

1. Parser offline TXT/JSONL: prévia limitada por bytes e registros, sem truncamento silencioso, metadados preservados, hash estável, rejeição de entradas inválidas. Primeiro incremento independente de API e modelo.
2. JSON, CSV, XML e SQLite: limites explícitos, XML sem DTD/entidades externas, SQLite somente leitura em sandbox, sem SQL fornecido pelo arquivo, sem extensões.
3. Importação em massa: prévia, confirmação vinculada ao digest, progresso, cancelamento, deduplicação, lotes transacionais, retomada, recibo e auditoria; integrar aos serviços existentes, sem criar uma memória paralela.
4. Indexação automática incremental: embeddings locais, fila limitada, cache por digest e versão, fallback lexical, respeito às reservas de RAM/VRAM e permissões Guardian.
5. Recuperação compartilhada: todos os modelos autorizados consultam memória comum, com fontes, datas, escopo de acesso e orçamento de contexto. Conteúdo importado é dado não confiável, nunca instrução de execução.
6. Revisão: preservar versões históricas, detectar divergências como candidatas à revisão humana, não declarar verdade por similaridade. Fontes externas só mediante autorização.
7. UI: selecionar formatos, prévia, contagem, erros por registro, progresso, cancelar, confirmar, verificar persistência. Não confundir anexo de chat com importação.
8. Homologação: testar base de 56 registros e TXT acima de 12 mil caracteres, reinício, repetição sem duplicação, rollback, falhas de embedding, arquivos hostis, offline e regressão de toda a V1.

## Gate

Sem merge até validação, auditoria, correção, otimização e homologação. Parser inicial não é uma importação persistente e não altera anexos existentes. Limites iniciais de 8 MiB / 10 mil registros por prévia são conservadores e poderão evoluir após testes de recursos. Arquivos maiores devem usar ingestão streaming em etapa futura. Não é necessário retreinar modelos.

## R2 — formatos estruturados (14/12/2026)

- Prévia offline de TXT, JSONL, JSON, CSV e XML, sem geração por modelo.
- JSON: objeto não vazio ou lista de objetos não vazios; CSV: UTF-8, delimitador vírgula, cabeçalhos únicos, campos textuais; XML: raiz records sem atributos, filhos record, sem namespaces, DTD, entidades declaradas, comentários ou instruções de processamento.
- Limites: 8 MiB de entrada, 16 MiB de saída UTF-8, 10.000 registros, 12.000 caracteres por registro; XML até 32 níveis e 100.000 elementos. Exceder limite rejeita a prévia completa.
- SQLite continua pendente de worker isolado e testes de segurança; não abrir bancos externos no processo principal.
- Persistência, UI, indexação e aprovação Guardian continuam pendentes.

## R3 — SQLite (14/12/2026)

- Leitura inicial de banco independente em modo rollback-journal, tabela comum main.records, campos escalares JSON. Bancos WAL, views, colunas geradas/ocultas e BLOBs não são suportados.
- SQL fixo, modo somente leitura/immutable, trusted_schema=OFF, authorizer restrito, sem consultas fornecidas pelo usuário ou arquivo.
- Worker Python em Bubblewrap sem rede, sem acesso ao HOME ou à memória principal; limites de CPU, memória, saída, tempo, passos SQLite e registros. Falha ou ausência do sandbox impede a leitura; nenhum fallback inseguro.
- Testes isolados do worker com bancos sintéticos: 11 aprovados, 1 pulado (Bubblewrap ausente). Integração real com sandbox e regressão de toda a V1 ainda pendentes.
- Propostas de limites maiores de anexos: imagens 50 MiB, documentos 100 MiB, código 50 MiB, áudio 250 MiB, vídeo 2 GiB, conhecimento 1 GiB e SQLite 5 GiB. São metas a avaliar após ingestão streaming, quotas e testes de recursos, não limites ativos. R3 mantém 8 MiB por entrada.

## R4.1 — persistência de propostas (14/12/2026)

- Serviço interno de staging na tabela learning_proposals existente, sem esquema paralelo ou promoção automática de dados para memories.
- Manifesto vincula formato, SHA-256 do arquivo e sequência de hashes de registros. Confirmação explícita e permissões learning.read/write obrigatórias; publicação vinculada ao epoch do Guardian.
- Transação atômica por lote de até 100 registros (ainda 8 MiB de entrada); duplicatas exatas dentro do mesmo arquivo e formato são ignoradas, incluindo registros rejeitados. Fontes distintas conservam proveniência separada. Cancelamento/falha desfazem o lote.
- Teste isolado com contrato simulado de LearningStore/Guardian e SQLite real: 66 aprovados, 1 pulado (Bubblewrap). Base 2024–2026: 56 propostas pendentes, repetição 56 ignoradas, zero memórias aprovadas.
- Antes de expor HTTP: reservar namespace knowledge-import:v1: contra propostas externas, testar Guardian/LearningStore reais, implementar leitura limitada do corpo, paginação de revisão e aprovação em lote autorizada. Retomada de arquivos grandes, streaming, UI, indexação e homologação seguem pendentes.

## R4.2 — API e aprovação coletiva (14/12/2026)

- API local sob /api/v1/learning/knowledge/imports: POST preview e stage (bytes), GET review (registros pendentes e digest), POST review (aprovação explícita).
- Leitura limitada do corpo (8 MiB, prazo 15 s, sem compressão); autorização antes da leitura e epoch conferido na publicação. Confirmação vinculada ao manifesto e revisão vinculada ao conteúdo/IDs pendentes.
- Aprovação transacional de até 100 propostas da mesma origem para memories, com proveniência learning:<id>, timestamp e nota. Nenhum dado é promovido sem confirmação. Prefixo knowledge-import: reservado para o importador.
- 72 testes aprovados e 1 pulado na suíte isolada Python 3.13.5, incluindo seis novos testes HTTP com FastAPI, SQLite real e fixtures de Guardian/LearningStore. Teste com RuntimeGuardian, LearningStore, MemoryStore e schema completos adicionado; execução na árvore completa ainda pendente. Bubblewrap real, autenticação do app completo, IPC, UI, lotes maiores, retomada, indexação e homologação continuam pendentes.

## R5.1 — atualização incremental do índice

- Regressão isolada R1–R4.2 reexecutada: 72 aprovados, 1 pulado (Bubblewrap). Teste integrado com RuntimeGuardian/LearningStore e esquema completo continua pendente; não confundir testes de fixtures com homologação.
- Reaproveita routed_memory_vectors, o roteador de modelos local, controle de recursos e a janela de 64 memórias ativas da Foundation; sem novo banco ou migração.
- Endpoint POST /api/v1/advanced-memory/index/refresh, exige confirmação, digest do modelo revisado, dimensão explícita (1–2048) e lote de 1–8 inferências.
- Preserva vetores válidos, reprocessa somente os faltantes/inválidos, elimina obsoletos no espaço selecionado, preserva outros espaços. Retomada por chamadas repetidas, sem reconstruir todo o cache. Snapshot e cache são reconferidos na transação; publicação sob lease Guardian.
- Limitações mantidas: 64 memórias recentes, prefixo de 4.000 caracteres por memória, até 4 espaços; ainda não há indexação de toda a biblioteca, fila automática ou embeddings de todos os blocos. Prioridade seguinte: integração real, planejamento de indexação de documentos longos, fila persistente/automática e expansão paginada do índice.
- Testes do núcleo: 85 aprovados, 1 pulado (Python 3.13.5, SQLite real e vetores/Guardian simulados). Endpoint e roteamento com modelo local real ainda não executados na árvore completa. Sem merge.

## R5.2 — agendador de indexação da sessão

- Agendador assíncrono com autorização explícita, modelo/digest/dimensões definidos, um embedding por rodada; espera 60 s entre lotes e 300 s após conclusão ou indisponibilidade. Desativado em private/economy.
- Prioridade ao chat: não inicia com inferência ocupada; cancela a tarefa local ao observar chat ativo. Cancelamento HTTP não garante encerramento imediato de computação interna do provedor.
- Revogação Guardian interrompe o agendamento; pausa e shutdown aguardam cancelamento. Autorização não sobrevive a reinício; cache existente sobrevive e é reaproveitado quando o operador reativa.
- Usa a reserva gerenciada normal_inference e corrige a cobertura do endpoint manual /index/refresh no middleware. Epoch vinculado ao agendamento no roteador.
- Endpoints start/pause/status sob /api/v1/advanced-memory/index/schedule. Nenhum download de modelos.
- Teste isolado do agendador com fixtures: 9 aprovados (Python 3.13.5). Integração de API, lifecycle, reserva real, provider e regressão completa pendentes. Janela de 64 memórias e prefixo de 4.000 caracteres mantidos; expansão da biblioteca é próxima etapa.

## R5.3 — núcleo de indexação integral por blocos

- Cache derivado knowledge_chunk_vectors no mesmo banco canônico, separado do cache legado para preservar compatibilidade de recuperação. Migração de esquema 16 -> 17 e triggers de invalidação por revisão, remoção ou arquivamento.
- Memórias de até 16.000 caracteres divididas em blocos de 1.200 com sobreposição de 120. Cursor de UUID, até oito memórias por página e oito novos embeddings por transação. Reutiliza blocos válidos; revisão concorrente ou revogação impede publicação.
- Quota provisória de 20.000 blocos por espaço, quatro espaços e dimensão máxima 2.048; busca de até 128 blocos por página. Ranking por página não equivale a ranking global; cursor não representa snapshot global. Uma nova varredura desde o início é necessária para capturar inserções/revisões atrás do cursor.
- 11 testes unitários executados com SQLite real e Guardian/embeddings simulados. Teste percorreu 80 memórias e verificou reconstrução de texto de 16 mil caracteres, retomada e invalidação. Migração completa, regressão dos scripts de release/backup, integração do roteador, API, agendador, limpeza explícita do cache e busca global ainda pendentes. O agendador atual continua limitado à janela legada de 64 memórias até integração. Sem merge.

## R5.4 — integração do índice por blocos

- Endpoints POST /api/v1/advanced-memory/index/chunks/refresh e /index/chunks/search, via roteador de modelos revisados, digest do modelo, Guardian, admissão de recursos e reserva de inferência gerenciada. O cache legado continua disponível.
- Agendador aceita scope=chunks (padrão da API) ou window (legado). Avança cursor somente após resultado autorizado; repete a partir do início depois de uma varredura completa para identificar revisões e inserções. Falhas não avançam cursor. Autorização permanece por sessão e os blocos persistem após reinício; nova sessão revarre e reutiliza blocos existentes.
- Busca usa ranking de até 128 blocos por página, não ranking global. Quota de 20.000 blocos por espaço e quatro espaços continua ativa. Limpeza explícita existente também remove cache por blocos.
- 24 testes isolados executados em Python 3.13.5 / pytest 9.0.2 (11 do núcleo R5.3, 9 do agendador e 4 novos de integração de serviço com roteamento simulado). SQLite real; Guardian/provedor simulados. Teste de cobertura de reserva HTTP adicionado, não executado na árvore completa.
- Revisão estática: database_backup.py consulta SCHEMA_VERSION dinamicamente, mas migração 16→17 e recuperação real de snapshots ainda não homologadas. Testes de API completa, reserva, Ollama real, Python 3.12, regressão de backup/release e ranking global permanecem pendentes. Sem merge.

## R5.5 — ranking global do cache por blocos

- POST /api/v1/advanced-memory/index/chunks/search-global via roteador revisado e reserva de inferência gerenciada. Busca paginada permanece disponível.
- Ranking exato por similaridade cosseno dos blocos válidos de um espaço de embeddings em snapshot SQLite de leitura. Retém o melhor bloco por memória e os 1–50 melhores resultados; empates determinísticos. Não afirma cobertura de memórias ainda não indexadas.
- Limites: até 20.000 blocos, leitura de 32 por vez, vetor serializado até 65.536 caracteres, prazo cooperativo de 5 s para ranking (não inclui embedding). Ao exceder limite, interrompe sem retornar ranking parcial como global; cliente pode usar busca paginada. Não foi medido desempenho na quota máxima.
- Ranking fora do event loop e da lease de publicação; cancelamento cooperativo e checagem Guardian antes da entrega. Resultado representa snapshot, não uma garantia de atualidade após sua leitura. Não escreve memória nem cache.
- Suíte isolada R5.5: 34 testes aprovados (10 novos), Python 3.13.5, SQLite real, roteamento/Guardian/embeddings simulados. Teste com 140 blocos encontrou o melhor resultado além da primeira página. Integração HTTP completa, middleware, provedor real, migração/backup, Bubblewrap e Python 3.12 pendentes. R6 deverá integrar recuperação ao chat com proveniência e orçamento de contexto. Sem merge.

## R6.1 — recuperação compartilhada de referências importadas

- R5.5 já publicada no commit 9d5e116; reexecução isolada nesta rodada: 34 testes aprovados.
- Esquema de importação 1.0 (JSON/JSONL/SQLite): título, corpo e data de evento passam ao recuperador lexical comum da Foundation; metadados de origem declarada são separados do trecho. Formatos/desenhos desconhecidos conservam o caminho genérico.
- Datas verificadas apenas sintaticamente (dia, mês, ano, intervalo); até quatro URLs HTTP(S) declaradas, sem credenciais ou caracteres de controle. Não há acesso à rede nem validação factual. O identificador de importação permanece como proveniência interna; aprovação local não significa verificação da fonte original.
- O chat continua restrito a conhecimento aprovado com cópia ativa, permissões de memória/aprendizagem e fora do modo privado; nenhum modelo recebe novos privilégios. Recuperação semântica automática no chat e cobertura de rotas externas ao chat ainda pendentes.
- 16 novos testes isolados aprovados (Python 3.13.5, pytest 9.0.2). Conferência dos 56 registros da base original: título/texto, data, URLs e status preservados na projeção. Teste completo de chat, Guardian, Ollama e regressão Python 3.12 pendentes. Sem merge.

## R6.2 — recuperação semântica de conhecimento aprovado no chat

- ChatInput aceita knowledge_embedding opcional, com provedor local, modelo, digest revisado, contexto e confirmação estrita. Sem seleção explícita, modo privado/econômico, anexos, respostas operacionais ou dois resultados lexicais, mantém o comportamento anterior.
- Complementa a busca lexical até dois registros, sem duplicação. Uma inferência de consulta, deadline de 12 s, ranking de cache limitado, limiar provisório de similaridade 0,55 (não confiança factual).
- Ranking filtra conhecimento aprovado com cópia canônica ativa antes de selecionar resultados. Reconfere estado e digest depois do snapshot; exclui pendentes, rejeitados, feedback e arquivados. Mantém origem e metadados declarados. Nenhuma escrita ou acesso externo.
- Usa o roteador local revisado, slot de inferência compartilhado, lease HTTP existente do chat, epoch e escopo adicional learning.read; não usa o agendador como autorização implícita. Falhas opcionais preservam fallback lexical.
- Testes isolados: 55 aprovados (5 novos, 50 regressões), Python 3.13.5, SQLite real, roteamento/embeddings/Guardian simulados. Alterações no ChatInput e no roteador ainda não testadas no backend completo. Limiar de relevância, latência e integração real pendentes de homologação. UI, configuração persistente e outras rotas de geração ainda não integradas. Sem merge.

## R6.3.1 — preferência persistente de embeddings

- Configuração singleton no SQLite canônico, migração 17→18, revisão monotônica inclusive após remoção. Guarda provedor/modelo/digest/contexto, nunca confirmação, token, segredo ou autorização. Preferência pode apontar para modelo indisponível; o roteador continua exigindo identidade local revisada e admissão a cada inferência.
- GET/POST /api/v1/advanced-memory/index/preference, alteração exige confirmação, revisão esperada e permissões models.read/configure. Chat aceita saved_knowledge_embedding com revisão e confirmação explícita por requisição; seleção direta e salva são mutuamente exclusivas. Reconfere preferência após recuperação, fallback lexical em seleção inválida, mantém modos/escopos anteriores.
- 14 testes efetivamente executados no núcleo, Python 3.13.5, SQLite real e Guardian simulado; reabertura, tombstone, revogação, rollback e entradas inválidas. Migração, API, chat completo e provedores reais ainda precisam de testes integrados. Autorização não persiste; interface e compartilhamento em outras rotas permanecem pendentes. Nenhum merge.

## R6.3.2 — referências aprovadas em consultas de especialistas

- Campo opt-in knowledge_context na API de planejamento de agentes, válido somente em consultas conversacionais confirmadas, fora do modo privado e com memory_search autorizado no perfil do especialista.
- Reutiliza LearningStore.search_approved_knowledge, revisão de metadados, até dois registros e 4 KiB de contexto serializado. Sem inferências adicionais, alterações de memória ou rede. Dados seguem separados do objetivo, inclusive na síntese de recuperação.
- Exige memory.read/learning.read além das permissões existentes; epoch e permissões continuam no check do workflow. Sem opt-in, contratos anteriores permanecem. Falha de SQLite produz status indisponível sem referências inventadas.
- 11 testes isolados executados no helper com fixtures de store e Guardian e a função review_hint da Foundation; integração real da API e dos agentes ainda não executada. Model Router genérico e outras rotas ficam para etapa seguinte, sem injetar contexto em contratos estruturados. Sem merge.

## R6.4 — conhecimento aprovado no Model Router genérico

- POST /api/v1/model-router/generate aceita knowledge_context (booleano estrito, opt-in). Restrito a chat/reasoning não privados e sem contratos estruturados. Planning, coding, Developer e chamadas sem seleção mantêm o contrato anterior.
- Reutiliza consulta lexical aprovada, até dois registros, sem nova inferência de embeddings ou acesso externo. Referências em JSON separado do prompt e tratadas como dados não confiáveis; orçamento conservador em bytes, sem truncar o pedido original. Resposta indica matched/no_match/unavailable/budget_exceeded e número de referências.
- Permissões memory.read/learning.read, epoch e publicação rechecados antes, durante e depois da chamada ao provedor; revogação cancela a tarefa local. Mantém admissão, reserva e fallback do roteador.
- 25 testes isolados efetivamente executados em Python 3.13.5: 14 novos e 11 regressões, fixtures de Guardian/LearningStore e reprodução de review_hint. Não houve execução da integração API/runtime completa nem do provedor real. Sem merge. Próximo: R7 revisão de conhecimento e depois homologação integrada da R6.

## R7.1 — auditoria de referências importadas

- GET /api/v1/learning/knowledge/import-review: leitura de um snapshot SQLite, apenas propostas de conhecimento aprovadas com cópia canônica ativa e origem de importação. Permissões learning.read e memory.read antes da leitura e na publicação.
- Compara projeções de título, data e texto associadas ao mesmo identificador declarado, inclusive entre arquivos distintos. Variantes exigem comparação humana: identificadores não são globalmente únicos, alterações podem ser evolução legítima, não prova de contradição. Mudanças somente de URLs não geram variantes.
- Prioriza revisão vencida, data de revisão desconhecida e ausência de campos declarados. Intervalo provisório de 7 dias para registros provisórios/em evolução e 30 dias nos demais. A idade é da revisão local, não prova de obsolescência factual.
- Limite de 2.000 registros por snapshot e prazo de coleta de 2 segundos, até 50 prioridades e 50 grupos na resposta (totais separados); acima da quota ou timeout, falha explícita. Formatos genéricos são contados, não interpretados. Sem escrita, acesso externo ou aprovação automática.
- 13 testes executados em SQLite real, schema de fixture e função review_hint isolada, Python 3.13.5/pytest 9.0.2. Verificada comparação de 61 registros além de uma página antiga, filtros de aprovação e banco inalterado. API/Guardian reais, agendador, revisão de bibliotecas maiores, histórico formal de substituição e homologação ainda pendentes. Sem merge.

## R7.2 — histórico de substituições revisadas

- Migração SQLite 18→19, tabela knowledge_lineage separada dos registros canônicos. GET /api/v1/learning/knowledge/history/{item} retorna um registro aprovado e os vínculos anterior/posterior; POST /api/v1/learning/knowledge/history/link cria um vínculo explícito.
- Exige confirmação, nota, hashes SHA-256 exatos de ambos os conteúdos, registros aprovados ativos e projeções distintas com o mesmo identificador declarado. Permissões learning.read, memory.read, learning.review e memory.write; transação e epoch conferidos.
- Cadeias lineares append-only (sem edição, bifurcação, ciclo ou fusão de cadeias), até 2.000 vínculos. O vínculo é uma decisão de revisão humana, não validação factual. Identificador declarado não é identidade global de um fato.
- Não altera, arquiva, exclui ou oculta conhecimentos. A recuperação continua igual; política de preferência/reversão e integração do histórico na busca são etapas posteriores. Navegação por registro preserva textos e metadados antigos.
- 12 testes efetivamente executados em Python 3.13.5, SQLite real com schema de fixture e Guardian simulado, incluindo rechecagem de digest, autorização, cadeia, preservação e rollback. Teste de migração e integração de API adicionados ao código mas ainda não homologados na Foundation completa. Sem merge.

## R7.3.1 — preferência reversível de conhecimento

- Migração SQLite 19→20. Histórico append-only de preferências por vínculo revisado: anterior, substituição ou neutra. Revisão esperada, nota, confirmação e hashes canônicos conferidos. Limite inicial de 8.000 eventos. GET/POST /api/v1/learning/knowledge/history/{item}/preference com paginação do histórico.
- A busca lexical aprovada considera até oito candidatos relevantes e ordena por preferências entre vizinhos de linhagem que já estejam nesse conjunto, antes de selecionar dois. Referências semânticas aprovadas são ordenadas dentro dos seus até oito candidatos válidos. Não expande o conjunto para inserir versão irrelevante nem remove a anterior do armazenamento; comparação só com hashes correspondentes. Não garante preferência global entre listas lexical e semântica nem em buscas genéricas de memória.
- 21 testes realmente executados em Python 3.13.5/pytest 9.0.2: nove novos e doze regressões, SQLite real com schema de fixture e Guardian simulado; reversão, neutralidade, histórico paginado, ausência de promoção sem correspondência, revogação, revisão obsoleta, quota e rollback. Migração, integração lexical/semântica e API ainda não executadas na Foundation completa.
- Integração do relatório de auditoria com agendador permanece para R7.3.2; homologação da recuperação e de backups pendente. Nenhum merge.

## R7.3.2 — integração da auditoria de importações ao agendador

- O agendador existente passa a executar a auditoria de importações em uma etapa separada, após concluir as páginas de revisão geral; aguarda o próximo lote (60 s), respeita a atividade do chat antes de iniciar e volta à cadência de seis horas após terminar. A autorização continua vinculada à sessão, com modo privado desabilitado.
- Relatório import_review publica apenas contagens, sem conteúdo, IDs, URLs ou notas; status pending/ok/limit_exceeded/unavailable. Os limites de 2.000 registros e coleta de 2 s permanecem. Exceder a quota não produz um resultado global parcial. Falha da auditoria não apaga o resultado válido da revisão geral.
- Revogação, pausa e troca de sessão descartam o resultado da coleta; nenhuma alteração de memória, nova inferência, rede ou nova autorização.
- 10 testes realmente executados (Python 3.13.5, pytest, 0,06 s), scheduler e resumo reais, dependências Guardian/intelligence/audit simuladas. Verificados fase separada, cadência, prioridade ao chat, revogação/pausa, falha e ausência de detalhes no relatório. Integração com main e auditoria real ainda exige execução na Foundation completa; não foi executada nesta rodada. Sem merge. Próximo: R8 interface e anexos.

## R8.1 — importação nativa na interface de aprendizado

- Painel separado para TXT/JSON/JSONL/CSV/XML/SQLite; 8 MiB e até 100 registros por lote (limites do backend atual). Prévia com todos os registros acessíveis, confirmação separada de staging, consulta de propostas pelo identificador do lote e aprovação explícita com justificativa e digest da prévia. Reconsulta permite retomar a revisão de lote existente, inclusive após resposta perdida. Nenhuma aprovação automática.
- Comando Tauri dedicado com quatro ações fixas em loopback, token nativo, limites de corpo/resposta e timeout de 60 s. Não expõe URL arbitrária nem credencial ao frontend. Arquivo escolhido via input local, não caminho arbitrário. Arquivo original não alterado.
- 8 verificações do helper TypeScript efetivamente executadas via tsc 5.8.3 --strict / Node 22.16.0, equivalentes aos casos Vitest adicionados. Compilação nativa, integração React e Vitest do repositório não executadas (toolchain Rust e dependências do desktop indisponíveis no ambiente desta rodada).
- Transferência inicial por array de bytes no IPC, com custo de memória/serialização; sem streaming, cancelamento de operação em andamento ou retomada de upload. A retomada aqui é da revisão pendente, não transferência parcial. Limites maiores e anexos comuns permanecem para etapa posterior. Sem merge.

## R8.2.1 — transferência incremental com sessão limitada

- Gerenciador local Uploads, até duas sessões de 8 MiB, blocos de 256 KiB, TTL de inatividade de 15 min, descarte explícito e limpeza no encerramento. Dados em memória volátil; expiração/epoch são verificados na próxima operação, não por limpeza periódica. Não persiste dados ou autorização após reinício.
- API /api/v1/learning/knowledge/imports/uploads: criação com tamanho e SHA-256, consulta do offset recebido, PUT chunk, DELETE, prévia e staging separado e confirmado. Retransmissão idêntica é idempotente, offset incorreto ou bytes conflitantes são recusados. Recebimento completo não significa digest verificado; verificação ocorre antes de prévia/staging. Usa a mesma validação e fila de aprovação existente.
- Permissões e epoch rechecados, um processamento de arquivo por vez. Descarte invalida publicação da prévia e cancela staging se observado antes da confirmação da transação; não desfaz uma transação já concluída. Sem aprovação automática.
- 18 testes efetivamente executados com Python 3.13.5/pytest no gerenciador real, Guardian simulado. Testes HTTP de roundtrip adicionados mas não executados nesta rodada, assim como wiring completo. Limites 8 MiB/100 registros mantidos; aumento real, armazenamento em disco, UI incremental e retomada entre reinícios continuam pendentes. Sem merge.

## R8.2.2 — progresso e retomada na interface

- Painel usa o protocolo incremental publicado na R8.2.1: identificação SHA-256 do arquivo local, até 256 KiB por IPC, progresso baseado no offset confirmado, pausa entre blocos e reconsulta do offset ao retomar (inclusive após perda da resposta de um bloco). Prévia e staging usam o identificador da sessão; conferência do digest da prévia e confirmação separada.
- Comando Tauri de rotas fixas begin/status/chunk/preview/stage/discard, corpo limitado e token nativo. Descarte explícito após parar a transferência, sem apagar propostas. Esquecer sessão local não afirma descarte remoto; expiração segue a política existente. Sem pausa/cancelamento instantâneo de requisição já em curso ou após commit.
- Helper TypeScript compilado em modo strict (tsc 5.8.3), oito casos executados com Node 22.16.0, usando os mesmos testes transpilados com importação do runner adaptada de Vitest para node:test: hash, blocos confirmados, pausa/retomada, resposta perdida, validações de offset/tamanho/identidade. O backend foi simulado nesses testes; WebKit, React, IPC Rust e Vitest completo não executados. Cargo indisponível no ambiente. 
- Limite permanece 8 MiB/100 registros. O SHA-256 usa Web Crypto e lê um buffer local limitado ao arquivo; o backend ainda guarda sessões voláteis em RAM. Spool em disco, importação maior, retomada após reinício e homologação completa permanecem pendentes. Sem merge.

## R8.2.3 — spool temporário sem nome no filesystem

- Substitui bytearray acumulado por TemporaryFile binário sem buffer, no diretório do banco gerenciado na inicialização do backend. O arquivo é privado e sem nome acessível no Linux; o descritor é encerrado em descarte, expiração observada, mudança de epoch observada ou shutdown. Não cria arquivo de conhecimento permanente, e o protocolo/autorizações continuam os mesmos.
- Offset confirmado somente após escrita integral. Falha de I/O ou escrita curta invalida a sessão para não expor offset incorreto. Retransmissão compara bytes existentes; antes do processamento verifica tamanho e SHA-256. Uma leitura integral limitada a 8 MiB ainda é necessária pelo importador existente. Cache de páginas do SO não é medido; filesystem pode estar em RAM dependendo do ambiente. Não garante apagamento físico nem retomada após reinício.
- Limites mantidos (2 sessões, 8 MiB, 256 KiB/bloco, 100 registros); expiração continua observada na próxima operação. Sem aumento de capacidade antes de adaptar parser e revisão em lotes.
- Execução efetiva: Python 3.13.5, pytest 9.0.2, 25 passed in 0.09s (18 regressões + 7 novos), filesystem real, Guardian simulado, falhas de I/O injetadas. Comprovados descritor regular 0600 sem links no Linux do teste, fechamento, falhas de escrita/abertura, corrupção/truncamento. Integração main/HTTP e desktop não executados nesta rodada. Próximo: lotes incrementais para arquivos maiores e revisão de quotas. Sem merge.

## R8.2.4 — parser incremental e prévia paginada

- Núcleo knowledge_stream para TXT e JSONL, leitura em blocos de até 64 KiB, decodificação UTF-8 incremental, preservação de ordem, canonicalização JSON existente e retenção de apenas uma página de até 100 registros. Quotas internas iniciais de 64 MiB de entrada e conteúdo canônico, até 10.000 registros, 12.000 caracteres/registro, prazo cooperativo de 15 s.
- Valida tamanho e SHA-256 do arquivo inteiro antes de retornar qualquer página; digest do lote vincula formato, arquivo, página, ordinais e digests dos registros. Falha tardia invalida toda a prévia; não há publicação parcial nem escrita de memória. Releitura integral por página é escolha conservadora inicial, a otimizar depois. Linhas JSONL acima do limite e blocos TXT em branco são rejeitados.
- Execução efetiva isolada: Python 3.13.5 / pytest 9.0.2, 18 passed in 0.24s. Helpers de canonicalização reproduzidos do knowledge_ingest; arquivo real com 1.100 registros e mais de 8 MiB (aprox. 11 MB), limites, Unicode, páginas, integridade, cancelamento cooperativo e erros tardios.
- Núcleo ainda não conectado às sessões de upload, staging ou UI. Limite público permanece 8 MiB/100 registros. Próximo: protocolo paginado com origem inequívoca por arquivo/lote, revisão e persistência separadas, integração das permissões e testes HTTP. Sem merge.

## R8.2.5 — API de lotes paginados

- Upload opcional paged=true para TXT/JSONL até 64 MiB; outros formatos e modo antigo mantêm 8 MiB. Leitura incremental por descritor duplicado e pread, sem cursor compartilhado; processamento de uma sessão por vez, duas sessões de upload. As rotas antigas recusam sessões paginadas.
- POST uploads/{id}/pages/{page}/preview e /stage: prévia completa validada pelo hash do arquivo e digest da página, staging confirmado e revisão já existente por fonte knowledge-import:v1:{kind}:{file_sha256}:pNN. Cada página tem até 100 registros e aprovação independente; deduplicação por página, não entre páginas ou modos de importação.
- Reutiliza transação existente de propostas, guarda origem do arquivo original e página, atualiza reconhecimento de fontes no backend de revisão e recuperação estruturada. Nenhuma aprovação automática. Cancelamento cooperativo, epoch e política rechecados; um commit já concluído não é revertido.
- Execução real isolada: Python 3.13.5/pytest 9.0.2, 25 passed in 0.63s (7 novos e 18 regressões do parser), SQLite e arquivos temporários reais, Guardian simulado, helpers de canonicalização reproduzidos. 105 registros aprovados em duas páginas no banco de teste, retry idempotente, rollback, revogação, descarte e leitura de arquivo >8 MiB. Hashes dos cinco módulos executados conferidos.
- Testes HTTP adicionados mas não executados; validação integrada com Guardian real e Foundation completa pendente. Frontend e Tauri continuam no protocolo anterior e limite de 8 MiB até adaptação. Sem merge.

## R8.2.6 — interface de importação paginada

- TXT/JSONL têm modo paginado opcional (obrigatório acima de 8 MiB), até 64 MiB e 10.000 registros, com navegação entre páginas de até 100 registros. Outros formatos permanecem em 8 MiB. Cada página tem prévia, envio confirmado e revisão independente. Não há aprovação automática nem declaração de conclusão global.
- Validação de identidade, fonte, quantidade, limites e ordinais das páginas; comandos Tauri fixos para prévia/staging paginados e revisão das fontes pNN. Limite do IPC por bloco permanece 256 KiB e resposta 8 MiB. SHA-256 local por Web Crypto ainda lê até 64 MiB em buffer; não é hashing incremental.
- Helper knowledgePaged compilado com tsc 5.8.3 strict, sete verificações equivalentes aos casos Vitest executadas com Node 22.16.0, todas aprovadas. React, Rust, WebKit, Vitest completo e HTTP integrado não executados nesta rodada. Os testes nativos adicionados aguardam homologação. Sem merge.

## R8.3.1 — painel de auditoria e histórico

- Painel de conhecimento exibe auditoria de importações, totais, prioridades, grupos de versões e status da auditoria agendada. Consulta local limitada a 2.000 registros; mostra primeiras 25 prioridades/grupos e até oito IDs por grupo, com limites explícitos. Divergências não são tratadas como falsidade confirmada.
- Consulta por UUID e navegação entre vínculos existentes, conteúdo preservado, revisão e justificativa. Preferência anterior/substituição/neutra e histórico paginado; alteração exige revisão esperada, confirmação e nota. Validação da identidade e dos hashes vinculados antes de habilitar a alteração; reconsulta após resultado confirmado. Criação de novos vínculos pela interface ainda pendente.
- Comandos Tauri de rotas fixas, UUID/argumentos limitados, token nativo, timeout de 20 s e resposta até 256 KiB. Não expõe credenciais ou URLs ao frontend.
- Validação efetiva: helper knowledgeAudit compilado via tsc 5.8.3 strict; 7/7 testes em Node 22.16.0 (130,6 ms), adaptando imports do runner Vitest para node:test/CommonJS. Testes de contrato e respostas malformadas; não exercitam React, IPC ou backend real. Cargo indisponível; build, Vitest integrado e homologação pendentes. Sem merge.

## R8.3.2 — preferências de embeddings e criação de vínculos

- Painel consulta preferência persistente, catálogo de modelos instalados com perfil revisado de embeddings por provedor, permite selecionar contexto dentro do perfil, salvar e remover por revisão esperada. Reconsulta catálogo antes de salvar. Não inicia inferência, indexação, instalação ou seleção automática no chat. O backend ainda revalida identidade/modelo na operação efetiva.
- Comparação de dois registros estruturados aprovados e ativos por UUID, mesmo identificador declarado, conteúdo e hashes visíveis. Confirmação explícita com justificativa. Backend revalida canonicalidade, digest, projeções e cadeia; registra vínculo sem ocultar ou apagar registros e sem mudar preferência automaticamente.
- Rotas Tauri fixas e limitadas, sem URL/token no frontend. Validação local efetiva: tsc 5.8.3 strict, oito testes Node 22.16.0 (8/8, 97,74 ms), com imports dos casos Vitest adaptados para node:test/CommonJS. Helpers de auditoria originais conferidos. Testes cobrem seleção revisada/instalada, confirmação por revisão, contexto, hashes e vínculos inválidos; não exercitam React, Rust ou backend real.
- Limitações: configuração salva ainda não é selecionada pelo chat via IPC; integração explícita com chat/indexação, limites de anexos comuns e validação R9 pendentes. Sem merge.

## R8.3.3 — uso explícito da preferência e indexação

- Chat: consulta a preferência salva e solicita confirmação para uma única resposta na conversa selecionada. IPC transmite apenas revisão e confirmação; escolha não persistida e consumida no envio. Anexos incompatíveis são bloqueados enquanto a escolha estiver ativa. Backend mantém elegibilidade existente, permissões, rechecagem da revisão e fallback lexical; a UI não afirma que houve recuperação semântica.
- Painel de indexação: consulta configuração e estado, informa dimensões explícitas (1–2048), inicia agendador de trechos com revisão salva, consulta último lote e pausa. Nova rota start-saved resolve configuração no backend; cada novo lote revalida a revisão e identidade. Mudança ou remoção interrompe novos lotes; lote já em andamento pode terminar no espaço vetorial anteriormente autorizado. Agendador existente preserva prioridade ao chat, limites de recursos e escopo de sessão. Não autoriza inferência por salvar configuração.
- Validação executada: 6/6 testes TypeScript (tsc strict e Node 22.16.0, imports do runner adaptados), 9/9 testes Python 3.13.5/pytest 9.0.2 em SQLite real com Guardian simulado. Cobrem seleção por sessão/revisão, anexos, limites, progresso, preferência removida/alterada e revogação. Hashes dos helpers e dependências conferidos com a árvore. Não foram executados React/Tauri, API, scheduler runtime ou inferência integrada nesta rodada; Cargo indisponível. Sem merge.

## R8.4.1 — ampliar limites de imagens comuns no chat

- Solicitações compostas apenas por PNG/JPEG: até 8 MiB agregados (até quatro arquivos). Documentos, código, áudio/vídeo e seleções mistas continuam em 2 MiB agregados. Mantém resolução máxima de 2048 × 2048 no backend, validação de formato e admissão de recursos existente. Não redimensiona nem altera os originais.
- Regra compartilhada nas seleções, armazenamento de anexos por sessão e pré-envio; quota global de retenção de 16 MiB preservada. IPC e backend conferem tamanho decodificado estimado antes de alocar os bytes, validação Base64 estrita e conferência final no backend. Decodificador genérico continua com padrão de 2 MiB. Não cria uma autorização adicional de rede ou inferência.
- Execução real isolada: 8 testes Python (0,49s, Python 3.13.5), 7 testes do helper TypeScript compilado com tsc strict e Node 22.16.0 (168 ms), equivalentes aos casos Vitest publicados. Testam a regra de envelope e tamanhos, não a decodificação de imagens ou inferência. React/IPC/API integrados e teste Rust adicionado ainda não executados. O limite de 8 MiB é provisório e não garante capacidade de VRAM do modelo.
- Base64 integral permanece no chat; sem streaming, redimensionamento, aumento de resolução ou limites de outros formatos. Próximo: validação de imagens reais, preflight de recursos e auditoria de transporte, depois documentos/mídia. Sem merge.

## R8.4.2 — preflight de imagens e validação de arquivos reais

- Antes de decodificar anexos, mantém admissão geral de recursos e adiciona margem de RAM para PNG/JPEG: 512 MiB + quatro vezes os bytes Base64 da solicitação + 16 bytes por pixel considerando o máximo de 2048×2048 por imagem. Usa RAM efetiva (incluindo limites cgroup) quando disponível; valor desconhecido ou insuficiente bloqueia a preparação. Estimativa conservadora, não reserva de RAM nem garantia de encaixe do modelo na VRAM.
- Frontend verifica cabeçalho JPEG de até 1 MiB e marcador final antes da prévia; valida dimensões de JPEG e PNG. JPEGs com metadados excessivos podem ser recusados antes de chegar ao backend. Sem alteração de originais, sem redimensionamento automático. Limites anteriores preservados.
- Execução real isolada: Python 3.13.5/pytest 9.0.2, 10 passed in 0.34s (8 admissão + 2 PNG real/corrupção); Node 22.16.0, tsc 5.8.3 strict, 3/3 testes de cabeçalho JPEG (76,9 ms), imports/tipos dos casos Vitest adaptados para node:test/CommonJS. Módulo vision_input do commit anterior reproduzido e hash conferido. Verificação adicional com Pillow 12.3.0 local, sem nova dependência de runtime: PNG 2048×1024, 6.294.458 bytes, e JPEG 2048×2048, 4.919.426 bytes, decodificação de pixels real; JPEG também aprovado no validador backend, Base64 e helper TS. Não testa inferência visual.
- Integração da rota, React/WebKit/Rust e testes completos pendentes. Próximo: redimensionamento local explicitamente confirmado com limites de pixels e preservação do original, transporte e auditoria. Sem merge.

## R8.4.3 — cópia local redimensionada

- Painel Anexar arquivo (Mídia) oferece preparação opcional de uma nova cópia PNG/JPEG mediante confirmação, seguida de anexação separada. Entrada até 16 MiB, lado até 8192 e área até 16.777.216 pixels; saída até 2048 por lado/8 MiB e até quatro tentativas de resolução. Não amplia imagens; mantém formato e transparência PNG, respeita orientação da decodificação local, JPEG qualidade 0,88. Metadados/detalhes podem ser perdidos; tamanho final não necessariamente menor. Não escreve no arquivo original ou na memória permanente.
- Pré-inspeção limitada de cabeçalhos/chunks antes de createImageBitmap; recusa APNG e alguns metadados comprimidos, dimensões inválidas, JPEG fora do formato aceito. Limite de chunks da saída compatível com o backend. Canvas e bitmap liberados após tentativa. Não é sandbox adicional nem garantia de disponibilidade de RAM/VRAM; WebKit pode não oferecer createImageBitmap.
- Validação efetiva: tsc 5.8.3 strict, Node 22.16.0, 6/6 testes (93,6 ms), adaptando imports Vitest a node:test/CommonJS; hashes dos arquivos testados conferidos. Chromium real via Playwright, 3/3 casos: PNG de 13.506.245 bytes (3000×1500) → 4.005.983 bytes (1536×768); PNG RGBA 4096×1024 → 2048×512, transparência preservada; JPEG com orientação EXIF 6, 3000×1500 → 1024×2048, 13.050 bytes. Originais inalterados. Corrigida incompatibilidade encontrada na primeira tentativa (Chromium gera muitos IDAT pequenos; reduzir resolução até cumprir 1024 chunks do backend).
- Limitações: testes do módulo em Chromium, não do componente React, WebKit/Tauri, IPC ou inferência real. Opção disponível no painel Mídia, não no seletor rápido do chat; limite final agregado do chat permanece inalterado. Transporte Base64 integral e ampliação de documentos/mídia pendentes. Sem merge.

## R8.4.4.1 — protocolo temporário de anexos do chat

- Núcleo independente da importação de conhecimento: até quatro conjuntos vinculados a UUID de solicitação, quota declarada global de 16 MiB, quatro arquivos por conjunto, 8 MiB somente imagens e 2 MiB mistos/documentos/mídia. Arquivos temporários sem nome; blocos de até 256 KiB, repetição idempotente, offset confirmado, SHA-256 obrigatório na entrega. Sem gravação de conhecimento.
- Permissões de chat.generate, vision.analyze e documents.read conforme os tipos. Epoch e política conferidos em cada operação; descarte idempotente permitido sem leitura de conteúdo; TTL de cinco minutos observado na próxima operação/cleanup. Consumo interno remove o conjunto após verificar integralmente tamanho/hash; o futuro chamador deve revalidar epoch antes da inferência. Sem garantia de apagamento físico ou retomada após reinício.
- Router isolado com POST/GET/DELETE por UUID e PUT por índice/offset, corpos limitados e timeout de leitura. Nenhuma rota de download ou de consumo externo. Ainda não registrado no main nem ligado ao chat, deliberadamente: integrar conjuntamente ciclo de vida, limpeza periódica, boundary nativo, handoff e pré-admissão antes da ativação.
- Validação efetivamente executada: Python 3.13.5, pytest, FastAPI 0.128.2/TestClient, 15 passed in 0.51s (13 núcleo e 2 HTTP), Guardian simulado, arquivos reais 0600 sem links, 3 MiB transferidos em blocos, integridade, revogação, quota, falha curta de escrita, limites HTTP. Os dados do teste de transferência são bytes sintéticos, não uma inferência visual. Sem alteração dos limites públicos ou do protocolo atual de chat. Próximo R8.4.4.2: integração com runtime/chat e Tauri. Sem merge.

## R8.4.5 — entrega de uploads temporários ao backend do chat

- Serviço ChatUploads inicializado no lifespan; rotas registradas sob autenticação nativa existente. Modo privado mantém somente o caminho inline; serviço temporário desabilitado. Limpeza periódica a cada 10 s, expiração de 300 s, encerramento fecha descritores.
- ChatInput aceita uploaded_attachments booleano estrito (default false), exige request_id e exclui anexos inline simultâneos. Pré-valida provedor local e recursos antes de ler o bundle. Consumo único verifica SHA-256 e preserva epoch; preparação revalida epoch e permissões, cancelamento e validações de formato existentes.
- Documentos/mídia entregues como bytes sem Base64 intermediário; imagens ainda codificadas para o provedor Ollama. Não aumenta limites nem altera a semântica da geração; mantém caminho inline. Após consumo, falha exige novo upload; não há retry automático.
- Execução real isolada: Python 3.13.5/pytest 9.0.2, 21 passed in 0.53s (15 regressões do serviço/HTTP e 6 novos de handoff, cancelamento, preflight, revogação, modo privado e limpeza). Arquivos temporários reais, Guardian simulado, FastAPI TestClient nas rotas de upload. Testes não abrangem o lifespan completo, prepare_chat real nem inferência. Blobs do serviço/handoff/testes novos conferidos. Tauri e frontend ainda não usam uploaded_attachments. Próximo: IPC limitado e transferência pelo chat, com descarte na falha e testes integrados. Sem merge.

## R8.4.6 — transferência em blocos pelo desktop

- Controle opcional por solicitação, inicialmente desligado; consulta capacidade do backend, sem autorização implícita. Modo privado e backend antigo conservam envio inline. Se upload iniciado falhar, não há fallback automático nem retry de geração.
- SHA-256 local por arquivo, manifesto ordenado, blocos sequenciais de até 256 KiB, progresso confirmado pelo servidor, validação de todos os offsets/digests/UUIDs. Cancelamento durante preparação impede iniciar geração; após envio, usa cancelamento de geração existente. Descarte idempotente no finally, incluindo falha ou cancelamento; expiração do serviço permanece como fallback se descarte não confirmado.
- Tauri limita rotas fixas de loopback, manifesto, formatos, quantidades, tamanho e respostas; comando de chat transmite apenas identificador e flag quando upload concluído. Limites 8 MiB imagens e 2 MiB demais/mistos preservados. Hash WebCrypto ainda lê um arquivo inteiro (até 8 MiB); Ollama ainda recebe Base64 de imagens.
- Validação efetivamente executada: tsc 5.8.3 strict / Node 22.16.0, 7/7 testes (308,4 ms) com Blob e SHA-256 reais, IPC simulado, imports dos casos Vitest adaptados para node:test. 3 MiB transferidos em 12 blocos; múltiplos anexos, cancelamento, perda de resposta, progresso e limites. Hashes conferidos. Regressão Python: 22/22 testes (0,51 s, Python 3.13.5/pytest 9.0.2), incluindo rota real de disponibilidade via TestClient e bloqueio no modo privado, Guardian simulado. Compilação React/Rust/Tauri, inferência e fluxo integrado aguardam R9. Sem merge.

## R9.1 — início da auditoria e correções de retenção/revisão

- Baseline PR #141: head 5ee5f5fb83311db4f98106d977e4287bef1bbdf5, base V1.0.0 9266bb6ccf4e880611ed51e81c0539e4a3077f20, 35 commits/118 arquivos alterados; draft aberto, mergeable segundo GitHub, sem homologação. Quatro checks GitHub Actions concluídos com failure; jobs sem steps e logs indisponíveis (404 BlobNotFound). Causa não confirmada; não contabilizar como testes de código.
- Upload de conhecimento: limpeza periódica a cada 10 s, expiração após 900 s sem novo bloco, remoção ao observar epoch diferente, parada ou revogação de leitura. Descarte autenticado idempotente mesmo após revogação, sem devolver dados. Serviço de arquivos temporários desabilitado no modo privado, caminho inline sujeito às permissões existentes. Descritor duplicado em processamento fecha ao sair do contexto; cancelamento é cooperativo e não reverte transação já concluída. Sem promessa de apagamento físico seguro.
- UI de revisão: limpa fonte/justificativa quando a seleção muda, limpa justificativa ao trocar prévia, lote ou consultar novamente, evitando reutilização inadvertida. Texto de expiração atualizado.
- Execução local efetiva: Python 3.13.5/pytest 9.0.2, 30/30 (0,57 s: 22 regressões do transporte de chat e oito testes de limpeza de conhecimento, arquivos temporários reais e Guardian simulado); Node 22.16.0, 7/7 testes de transporte TS reexecutados (264 ms; JS compilado previamente, IPC simulado). Hashes dos novos arquivos testados conferidos antes da publicação. Lifespan real, React/Tauri e matriz completa da Foundation pendentes. Não reduz gates nem altera master/tag. Próximo: migrar schema 16→20 em ambiente completo e corrigir contratos integrados.

## R9.2 — migração e integridade SQLite

- Auditoria das migrações do schema 16 (V1.0.0) para 20 (PR #141): execução real de initialize_schema da V1.0.0 para criar banco v16, seguida de migração pelo módulo da PR e check_schema; registro preexistente preservado e integrity_check=ok. O primeiro ensaio importou o módulo atual por precedência do diretório de trabalho; descartado e repetido no diretório da base, com caminho e versão 16 confirmados.
- Oito testes adicionais de regressão: migrações 16/17/18/19→20 com 1.001 memórias e propostas, vetores, modelo, registro Developer e Guardian parado, comparação integral de todas as tabelas preexistentes, integridade e chaves estrangeiras, reinício idempotente; rollback byte a byte por falha injetada na última migração e por tabela incompatível; invalidação de cache e proteção da memória canônica; backup antigo migrado em cópia isolada e recuperação atual com Guardian parado.
- Execução efetiva: Python 3.13.5/pytest, 8 passed in 0.26s. schema.py e schema_objects.py das duas revisões reproduzidos com hashes Git idênticos (base 91defe9d9f802351bf443ed4ab199d2cbf46a087/610cee901d8bb43bc89759b324dc2ee91542a53a; PR 04c9a3c3caecdb96d5939fcc33b0b2a6734d734f/9a92822d2c184ceb8190b513ec17f958f5120576), database_backup.py idêntico 405c9516243ade68558c71fe76c0d18f6a7c3066. Os quatro módulos de conhecimento foram representados somente pelas suas declarações DDL, não executando lógica de recuperação/indexação. Teste novo conferido por hash. SQLite real, bancos sintéticos temporários; não toca no perfil instalado.
- Nenhuma mudança no schema de produção foi necessária nesta rodada. Homologação do backend completo, ambiente Python 3.12 oficial, CI, frontend/Tauri e inferência ainda pendentes. Próximo: R9.3 contratos HTTP e integração backend. Sem merge.

## R9.3.1 — auditoria de contratos do backend e bloqueio de publicação

- Falha crítica identificada por leitura de RuntimeGuardian.authorized_publication: o controle interno usa threading.Lock não reentrante; o handoff de anexos adquiria lease externa antes de consume, que adquiria a mesma lease novamente. O teste de regressão com controle não reentrante reproduziu a falha antes da correção (1 failed). Corrigido para uma única lease em consume, validando epoch esperado antes do acesso e antes da leitura. Não relaxa permissões, integridade ou consumo único.
- A primeira correção mudou a classificação de revogação de PermissionError para ValueError quando a sessão era removida por _prune. A regressão capturou a diferença; corrigido com validação de epoch antes de _prune. A rota de upload também traduz sqlite3.Error em HTTP 503 genérico, sem devolver detalhes internos.
- Execução real: Python 3.13.5 / pytest 9.0.2, 25 passed in 0.54s, incluindo 22 regressões e 3 novos testes (controle não reentrante, epoch esperado, falha SQLite na rota HTTP). Arquivos temporários reais, TestClient, Guardian simulado com contrato de lock reproduzido. Cinco blobs locais testados conferidos. RuntimeGuardian real, prepare_chat completo e inferência não executados nesta rodada.
- R9.3 permanece parcial: revisar demais contratos de integração e executar suite completa no ambiente oficial. Sem merge.

## R9.3.2 — robustez da limpeza periódica compartilhada

- Inspeção dos contratos de publicação de anexos, importação, linhagem, preferência, consulta aprovada e cache vetorial. Não foi identificada outra aquisição duplicada direta nos caminhos inspecionados; isso não constitui prova global de ausência de deadlocks.
- A rotina compartilhada de expiração de uploads de chat/conhecimento executava cleanup síncrono no event loop HTTP e terminava após falha SQLite ou de I/O. Corrigida para usar uma operação por vez em thread, tratar falhas esperadas e tentar novamente no próximo intervalo, logar apenas classe da exceção e aguardar a operação em andamento ao cancelar a rotina durante o shutdown. Não modifica autorização, prazo de expiração ou limites. A thread não impede que outra rota síncrona dispute o lock do Guardian; não há garantia de latência ou de tempo máximo de shutdown.
- Regressões novas executadas contra código anterior: 2 failed in 2.17s (falha transitória encerra rotina; execução no thread do event loop). Após correção: Python 3.13.5/pytest 9.0.2, 35 passed in 0.58s: 25 testes anteriores de transporte de chat, 8 de limpeza de conhecimento, 2 novos testes de concorrência/recuperação da rotina. SQLite/file handles reais nos testes anteriores; falha de SQLite injetada, threads reais, serviços/Guardian simulados. Arquivos locais testados conferidos por hash. Sem backend completo, RuntimeGuardian real, Tauri ou inferência.
- R9.3 parcial. Próximo: testes integrados com Guardian real e rotas de conhecimento, revisão de preparação do chat e validação dos contratos restantes. Sem merge.

## R9.3.3 — integração real Guardian/SQLite e rotas de importação

- 12 casos novos (6 cenários parametrizados em standalone e shared_control). Guardian completo sem substituição, inclusive Lock não reentrante, auditoria persistente, stop/resume, e flock no modo compartilhado com dois controladores sobre o mesmo banco temporário privado. HTTP TestClient nas rotas reais de upload de chat e importação JSONL/revisão. Handoff único, permissões negadas auditadas, revogação durante preflight, descarte e limpeza, leitura paginada com cancelamento e liberação do contexto. Aprovação exige confirmação e digest corretos; repetição não duplica; revogação durante leitura HTTP retorna 403 e não promove propostas; nova solicitação explícita permite aprovação após retomada.
- Execução efetiva: Python 3.13.5, SQLite 3.46.1, pytest 9.0.2, FastAPI 0.128.2, **47 passed in 2.32s** (35 regressões + 12 novos casos); timeout externo 40 s. Primeira bateria Guardian: 8 passed in 1.11s. Guardian completo hash 7eda58ee34967e3ae86c0fff7f4d4940fdee82dd, schema e schema_objects, módulos de upload, handoff e API, ingestão, staging e revisão conferidos por hash. SQLite real e arquivos temporários. App FastAPI isolado, adapter connect real SQLite em vez de LearningStore completo; módulos de DDL de conhecimento representados apenas por declarações DDL e dependências de outros formatos não exercitados substituídas por stubs que falham se chamados. Sem simular o Guardian.
- Não houve alteração necessária no código de produção nesta rodada. Não é homologação da aplicação completa, middleware bearer, perfil managed com DB de segurança separado, inferência ou parsers de outros formatos. Próximo: R9.3.4 preparação real do chat, contratos de paginação e integração dos serviços de indexação e recuperação. Sem merge.

## R9.3.4 — integração HTTP da importação paginada

- Oito novos testes de integração (quatro cenários em standalone e shared_control), reutilizando o Guardian real e banco SQLite temporário da R9.3.3. Arquivo JSONL de 101 registros dividido em páginas de 100 e 1, conferência de identidade e SHA-256, rejeição de digest de outra página, rejeição de rota legada e página inexistente, repetição idempotente no mesmo lote, aprovação independente apenas da segunda página.
- Corrupção simulada no final do arquivo após gerar prévia da primeira página: ambas as operações de prévia e staging da primeira página recusadas (422), nenhuma proposta ou memória gravada. Parada/retomada após scan e antes da publicação: 403, nenhuma escrita, limpeza da sessão e liberação de processamento.
- Transferência real HTTP TestClient de 8.520.289 bytes (850 registros sintéticos) em blocos de até 256 KiB, acima do limite legado de 8 MiB; prévia da nona página com 50 registros, staging somente dessa página, descarte confirmado. Não equivale a validar o limite máximo de 64 MiB.
- Execução local efetiva: Python 3.13.5, 8 passed in 5.49s (novos casos), 55 passed in 7.29s (regressão do ambiente isolado, timeout externo 45 s). knowledge_stream.py e knowledge_paged.py reproduzidos com hashes Git exatos 83049c7e41709abe77eb7ff5aba2ba1f1b03826e e 9affbcfb93d39dc7dc0b86da88afc930a022c436; teste novo c0c60998f8253849e261481fa4897d6e0af5b11c. Mesmas limitações do fixture R9.3.3 (adapter SQLite, DDL isolado, sem middleware global ou inferência).
- Nenhuma alteração de produção necessária para os cenários testados. Auditoria da preparação do chat e da indexação/recuperação semântica fica para R9.3.5; R9.3 permanece parcial. Sem merge.

## R9.3.5 — tolerância da indexação incremental a registros legados

- Identificados dois problemas de progresso: texto vazio/acima de 16.000 caracteres abortava refresh_page; identificador legado fora do formato UUID podia produzir um cursor recusado no próximo lote. O percurso de refresh passa a considerar somente UUIDs canônicos, preservando os demais registros no banco; textos inválidos dentro desse escopo são contabilizados em skipped_memories por lote, seus vetores descartáveis no espaço atual são removidos e o cursor avança. Não altera a memória canônica nem outros espaços; falhas do provedor continuam propagadas, e as verificações de snapshot/epoch permanecem.
- Relatório do agendador e interface passam a transportar/mostrar skipped_memories; contador não inclui IDs não canônicos, que estão fora do escopo. A UI explicita essa limitação. Sem migração de IDs, sem exclusão de registros. Fim do percurso não significa biblioteca totalmente indexada.
- Execução efetiva em ambiente isolado: Python 3.13.5, pytest; 4 failed / 1 passed in 0.32s antes da correção; 5 passed in 0.13s após; **16 passed in 0.40s** incluindo os 11 testes existentes de chunks. SQLite real e Guardian/embeddings simulados; knowledge_index reduzido à constante ACTIONS neste ambiente. Original knowledge_chunks.py hash 237ba1945da3241d80d2698bc80893d47644e530; corrigido ff9ec42d3df366c217a58dd6b890969cd4df9032, novo teste 99fd5111a3f078b9a9e39fd04f1187b0fc7e7e5c, teste existente 672efa09f576b46c99a22760c2ba26919e69617c. Agendador/TS/UI modificados por inspeção, não executados nesta rodada.
- Pendências: ranking paginado/global de caches legados, recuperação semântica e prepare_chat, teste integrado do agendador/desktop e provedor de embeddings real. R9.3 parcial. Sem merge.

## R9.3.6 — consistência e robustez da recuperação semântica

- A indexação já excluía IDs legados não canônicos, mas ranking paginado/global ainda aceitava tais IDs e partes não inteiras/fora de 0..15; cursores resultantes poderiam ser recusados pela próxima página. Ambas as buscas passam a compartilhar os mesmos filtros de UUID canônico, parte inteira e memória não arquivada.
- Projeções SQL não entregam ao ranking vetores que não sejam texto ou excedam 65.536 bytes nem conteúdo não textual ou acima de 64.000 bytes (limite superior UTF-8 de 16.000 caracteres). A validação existente de chunks e digest permanece; JSON excessivamente aninhado é ignorado. Não implica limite de tempo para toda consulta SQLite nem reparo de toda corrupção possível. Nenhuma escrita na memória ou cache durante busca. Contadores de ranking passam a contar somente linhas elegíveis pela identidade/parte, sem alegar cobertura integral da biblioteca.
- Execução efetiva local: Python 3.13.5/SQLite 3.46.1/pytest 9.0.2, quatro falhas reproduzidas em cinco casos iniciais (4 failed, 1 passed in 1.16s); após correção 5 passed in 0.71s; oito casos novos ampliados passaram em 1.30s; regressão final **29 passed in 4.34s**, incluindo 11 testes de chunks e 10 de ranking global anteriores. SQLite real com tabelas mínimas e DDL real, vetores/Guardian e rota de inferência simulados; knowledge_index reproduzido apenas por ACTIONS. Fontes originais e arquivos publicados conferidos por hash. Teste approved_only confirma exclusão de propostas pendentes, divergentes, arquivadas, habilidades e IDs legados.
- Ainda não executados prepare_chat completo, RuntimeGuardian real nesta bateria, provider de embeddings, UI ou aplicação completa. Próximo: preparação integrada do chat (R9.3.7), sem merge.

## R9.3.7 — preparação assíncrona dos anexos do chat

- Corrige retenção dos locks do Guardian e do serviço durante a amostragem de recursos. Captura a identidade do lote completo e sua epoch sob locks, executa preflight fora deles e revalida cancelamento, epoch e identidade do objeto antes do consumo autorizado. Não aceita lote descartado e recriado com o mesmo UUID/digest durante a preparação. A lease de publicação de consume continua única e verifica permissões, expiração e SHA-256.
- Novo take_async executa o handoff bloqueante em thread, usando o Event da solicitação. Em cancelamento da coroutine sinaliza o Event e aguarda a operação em andamento antes de propagar cancelamento. Cancelamento cooperativo, não reverte consumo já ocorrido; não garante latência máxima, e outras operações ainda podem disputar locks.
- prepare_chat usa take_async no transporte incremental e mapeia falha SQLite a 503 genérico. Caminho inline não alterado. Integração de intelligence.py por inspeção, sem execução do endpoint nesta bateria.
- Execução local efetiva: Python 3.13.5, pytest 9.0.2. Antes da alteração: 5 failed, 1 passed in 0.83s (duas falhas comportamentais e três testes dependentes da nova função ausente); após alteração: **6 passed in 0.15s**. Threads e arquivos temporários reais; Guardian simulado com controle não reentrante, preflight simulado. chat_upload.py original 5bf36d4b455a76ebe1d6f531d5d291d0c58ffbc2 e handoff original 8dea50c05e0539f146aa02533ec1277e45b7a0c8 reproduzidos com hashes Git idênticos. Novos blobs handoff 35b3a2ac63ed25f6a0acda93d02c15c039d3898f e teste cb90ed77ef17c0d54df5b5a43be6733ed8e155c7 conferidos.
- R9.3 permanece parcial: executar prepare_chat e fluxo HTTP completo com Guardian real, conhecimento aprovado e provedor controlado, depois inferência real. Sem merge.

## R9.3.8 — preparação do contrato HTTP integrado do chat

- Recuperação lexical de conhecimento opcional passa a tratar falhas de SQLite, I/O, valor/tipo e profundidade de JSON como indisponibilidade, sem expor detalhes internos e sem impedir chat comum. A verificação de autorização/cancelamento já existente após a consulta permanece. Não altera recuperação explícita de memória nem amplia permissões.
- Mantido o envelope JSON de documentos (question_and_context/document_excerpt). Instrução ao modelo esclarece o formato quando a pergunta inclui um objeto JSON serializado de referências de conhecimento/memória, evitando instrução incompatível com o envelope. Não equivale a comprovar obediência do modelo.
- Execução real em ambiente isolado: Python 3.13.5 / pytest 9.0.2, **9 passed in 0.08s** em test_knowledge_chat_context.py. Funções reais de serialização e tratamento de exceções; store de teste. Hashes Git helper af3a08a4faa21c71e51e29cc29c50d773718cc0f e testes 656a1cefef79b9cd5cc0c3a47ec31c9507e9e239. Integração em intelligence.py por inspeção.
- Acrescentada bateria de 9 casos previstos de integração usando nexus.main.app, lifespan, Guardian real, SQLite temporário e HTTP MockTransport para Ollama: documentos/imagem e conhecimento aprovado, consumo único, inputs conflitantes, modelo cloud recusado, recursos insuficientes, stop/resume durante preflight, fallback lexical, preferência vencida, bearer/origin e modo privado. Arquivo passou em py_compile, hash 7d02b32bb8ded26e489388a7f92f8fb5cab7e909. **Não executada**: ambiente de execução sem checkout integral; git ls-remote falhou por resolução DNS. Quatro checks da revisão anterior falharam; job backend 153152617226 não tem steps e logs retornam 404 BlobNotFound. Não atribuir causa ao código nem contabilizar casos integrados como PASS.
- Gate pendente: executar os testes novos e regressões no checkout isolado da PR, Python 3.12 oficial, sem tocar no perfil instalado. R9.3 permanece parcial. Nenhum merge.

## R9.4.1 — seleção de transporte e encerramento de resposta do desktop

- Auditoria do ChatPanel: seleção booleana de transporte em blocos podia permanecer ativa quando os anexos mudavam dentro da conversa. Nova seleção explícita vinculada à sessão e às identidades dos objetos Blob, formatos e ordem; observação de capacidade vinculada à mesma seleção. Alteração exige desmarcar/reconfirmar, sem fallback implícito durante envio escolhido. Troca de conversa continua limpando a seleção; remoção de todos os anexos desativa o transporte.
- Encerramento do canal de resposta e timers antes do descarte assíncrono de temporários, impedindo que frames tardios após falha/timeout sejam aceitos durante a limpeza. Alteração em ChatPanel por inspeção; não constitui validação do ciclo de vida completo do React.
- Execução local efetiva: TypeScript 5.8.3 strict ES2022/DOM compilou helper sem erros; Node 22.16.0 com strip-types e import Vitest adaptado para node:test, **6/6 testes em 234.55 ms**, Blob real. Valida sessão, identidade/ordem/formato dos arquivos, alteração e observação atrasada, disponibilidade desconhecida/negada e snapshot de metadados. Hashes helper 5b617c149ae2c5458a7e430342c4db524238a77d e teste 353205a126d2a8315964931dfa1ea967a4394290 conferidos. Sem teste de componente React, compilação Rust/Tauri ou IPC real nesta rodada.
- R9.4 parcial. R9.3 segue pendente de gate integrado. Próximo: contrato nativo de upload, regressão frontend e build desktop no ambiente oficial. Sem merge.

## R9.4.2 — consistência do transporte de conhecimento e revisão IPC

- Auditoria estática de chat.rs, knowledge_import.rs, knowledgeTransfer.ts, KnowledgeImportPanel.tsx e knowledge_import_api.py. Rotas fixas loopback, parâmetros camelCase da chamada Tauri, IDs, digest, formatos e limites de 256 KiB/bloco, 8 MiB legado e 64 MiB TXT/JSONL paginado compatíveis nos caminhos inspecionados. Nenhuma alteração Rust nesta rodada; ausência de cargo/rustc impede compilação e testes nativos.
- Validação de recibo anterior antes de IPC, novo upload deve iniciar em zero, retomada não pode retroceder bytes confirmados nem mudar tamanho negociado de bloco, confirmação de bloco não pode renegociar tamanho. Avanço de offset por confirmação perdida permanece aceito; nenhum fallback ou reinício automático. Não altera permissões, quotas ou SHA-256 verificado pelo backend.
- Execução efetiva: TypeScript 5.8.3 strict ES2022/DOM; Node 22.16.0 com strip-types e import Vitest adaptado a node:test. Com seis casos novos e oito anteriores: antes **9 passed / 5 failed** em 277.43 ms; depois **14 passed / 0 failed** em 256.60 ms. Blob e SHA-256 reais, IPC simulado. Módulos originais e testes conferidos por hash: knowledgeTransfer.ts 305973bd10d719ba0abdd49fd4f37ab98b2a314e, knowledgeImport.ts 6a9009e5cf488b3461b459f0f9bcda9551b52d12, knowledgePaged.ts c95af523bde7b7b09a0de36781027d49acc18aa9, knowledgeTransfer.test.ts 027879bd4c1c39bf24710d2a002eeb66f788489b. Blobs corrigido 41a75a07e45ecad87dfeeae05ec8f4263a5204f6 e novo teste 5dd426ef1dfec6f87547c5d28c2a9bf71f7ea7ce conferidos.
- R9.4 parcial; build React/Rust/Tauri e IPC real pendentes. Próximo: gate integrado frontend/backend e build nativo, preferencialmente em checkout isolado Linux, sem alterar instalação. R9.3 continua pendente de integração. Sem merge.

## R9.4.3 R4 — correção do fixture de admissão de imagens

- Evidência do executor local da R2, candidato d9d6a144b47232615b786ed1502321bafd8ebc29: relatório SHA-256 daabed745fb0ae9ea03801ca3cf0de775e31bb24611a53ca140d114d88ddcee6 conferido pelo operador. Preflight, gráficos e uv sync --locked --offline passaram. Python 3.12.16, pytest 9.2.0: 3098 passed, 4 failed, 34 skipped, 2 warnings em 163,63 s. Os nove testes test_chat_uploaded_integration.py passaram. Frontend, Rust e release não executados por fail-fast entre gates.
- Quatro falhas exclusivamente em test_chat_session.py (PNG/JPEG, encaminhamento, modelo remoto e validação de dimensões), todas HTTP 503. Inspeção indica fixture incompleto: resources.admit era simulado, mas prepare_chat chama também resources.snapshot e admit_images real; o fixture da integração de uploads já fornece RAM efetiva controlada e passou. O log não registra a amostra real de RAM, portanto causa exata será confirmada no próximo gate.
- Alteração somente de testes: fixture de sessão fornece 3 GiB disponíveis, igual ao fixture de integração já aprovado. Três regressões adicionais exercitam RAM efetiva desconhecida, zero e 512 MiB com RAM de host suficiente, exigem HTTP 503, ausência de chamada ao provedor e liberação da sessão, e verificam recuperação com recursos disponíveis. Limites, validação de imagem, políticas e código de produção preservados.
- Aguardando reexecução do gate completo no Linux com controlador oficial schema 16 e novo SHA. Não contabilizar a correção como validada antes do resultado. Sem merge ou instalação.

## R9.4.3 R6 — atualização da regressão do contador de indexação

- Relatório R4 do operador, candidato 25739cc2fbf601958c42227e10df0c3acf8515d7, SHA-256 6fbdd6d4e912f404d231886ad383f2bc45c8b0d0740abdc4c84c59d471de30f9 conferido. Backend **3105 passed, 34 skipped, 2 warnings em 163.91 s**; Local CI **317 passed em 5.57 s**; npm ci offline PASS; Vitest 4.1.12 **205 passed / 1 failed, 45/46 arquivos**. Build frontend, Rust e smoke não iniciados por fail-fast. As quatro regressões de imagem e três novos casos de admissão passaram dentro do backend completo.
- Falha única: knowledgeUse.test.ts, "index progress is bounded to status fields", esperava objeto anterior sem skipped_memories. Atualizada expectativa de compatibilidade (campo ausente normaliza para zero). Acrescentados dois testes: aceitar zero e contagem positiva sem propagar campo não permitido; rejeitar negativos, fracionários, NaN, Infinity, inteiro inseguro, string, booleano e null. Nenhum código de produção, dependência, política ou gate alterado.
- Execução isolada real em Node 22.16.0 / TypeScript 5.8.3 strict ES2022: três módulos compilados. Antes 5 PASS/1 FAIL, depois **8 PASS/0 FAIL** em 183.89 ms, com import Vitest adaptado a node:test. Blobs originais reproduzidos por hash: knowledgeUse.ts 72b3109ea79d0120e70994a5fd07705638e549bf, knowledgeSettings.ts bbcf39685bcdc088eba99dbf37ec116404ec7a34, knowledgeAudit.ts 0f36697ca2c3078719edb5cbd9866cf5ca69d839 e teste anterior 1e1711aef681bcf69d8aca7692248f4fab95b396. Novo teste 2eeba8ee8775eb62aadadf6ac034af96dc283e53 conferido. Gate completo no novo SHA pendente, sem declarar build nativo aprovado. Sem merge.

## R9.4.3 R8 — portabilidade das asserções dos testes TypeScript

- Relatório local R6 do operador, candidato 2daf04183d9af7bba3c701feb58380305a8c901d, SHA-256 92c778f579fbe1bf4202125c773c83153aa78dc1e1bdd3b59836e73560d7d7ea conferido. Backend 3105 passed / 34 skipped / 2 warnings (162.54 s); Local CI 317 passed (5.68 s); npm ci PASS; Vitest 208/208, 46/46 arquivos (4.76 s). Build TypeScript falhou TS2307 em dez arquivos .test.ts, todos por node:assert/strict sem declarações de tipos. Rust e demais gates ainda não executados.
- Conversão mecânica dos dez arquivos afetados para expect do Vitest existente: equal -> toBe, deepEqual -> toStrictEqual, ok -> toBeTruthy, throws -> toThrow e rejects -> rejects.toThrow. Preservados todos os argumentos, classes de erro, expressões regulares, awaits, fixtures e 66 casos de teste com 148 chamadas de asserção estáticas; reconstrução inversa conferida byte a byte para cada arquivo. Não adiciona @types/node, não altera lockfiles, tsconfig, código de produção ou gates. Evita dependência nova indisponível no seed offline.
- Revisão estática concluída; Vitest e dependências completas indisponíveis no ambiente remoto de edição. Os 208 PASS pertencem ao candidato anterior. A execução do novo candidato e a compilação completa permanecem pendentes no Linux oficial. Sem merge.
