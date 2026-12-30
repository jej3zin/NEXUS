# Independência — correções após ensaio no Launcher

Origem f21a24dfb2acddfe72000551e1474035a95aa47b, PR #164 preservada. Revisão cumulativa em rascunho, sem merge. O proprietário relatou três bloqueios. Os 35 artefatos e o commit local 430af43e não estavam disponíveis para revisão independente.

## Desktop e Developer

O seletor do teste nativo deve resolver os campos apenas no formulário com o título Criar rascunho. A busca anterior podia preencher o identificador do ensaio. As verificações de revogação foram conservadas. Repetir o smoke com o SHA novo, em perfil descartável. Após as revogações, verificar uma resposta sobre voz com a opção Sem modelo selecionada.

Sem modelo, o chat de texto encaminha somente a pergunta operacional (até 400 caracteres) pelo comando Tauri autenticado para /api/v1/operational/facts. A resposta deve indicar origem local, sem inferência ou autoridade de execução. Não há fallback automático. Anexos, memória, embeddings e rotas selecionadas não são descartados para forçar a consulta. Cancelar descarta a resposta em trânsito. O histórico continua sujeito ao comportamento local da conversa. O chat generativo e os comandos explícitos mantêm seus fluxos.

## Resistência

No mesmo sandbox e com os mesmos parâmetros aprovados do piloto, acrescentar --preflight-only para checar recursos e manifestos antes de iniciar os serviços. O modo requer a identidade da candidata, confirmação, cópia privada de modelos e isolamento de rede usuais. A leitura considera o layout padrão manifests/registry.ollama.ai/library do Ollama. Verifica o SHA-256 dos manifestos, sem certificar os blobs. Durante a execução normal o diagnóstico é complementar e o catálogo exato em execução continua obrigatório. Não substituir digests por valores observados nem reduzir limites.

A amostra informada de 8639 MiB ficou 1601 MiB abaixo de 10240 MiB. Reservar folga para gravações e conferir novamente antes de iniciar qualquer rodada. Sem limpeza automática, download ou alteração no Launcher. Os testes longos continuam pendentes.

## Evidência local e rollback

Python 3.12, nove testes de relatórios e pré-verificação em diretórios temporários, XPath em DOM sintético com dois formulários, Node 24 com cenários de limites, cancelamento, contexto e resposta inválida. Sem build Tauri local, teste WebKit real ou acesso ao Launcher. Revalidar CI e pacote nativo antes de homologar. Para rollback, descartar a revisão isolada. A PR cumulativa não deve ser integrada junto com as demais.
