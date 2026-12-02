# Guardian do Foundation v1.18.0

## Permissões e aprovações

O Guardian nega ações desconhecidas. Uma aprovação vale para uma ação,
um recurso e o componente que solicitou acesso. A consulta de metadados
de pesquisa, a leitura do documento e o adaptador GitHub usam identidades
distintas definidas pelo backend. Apenas o controlador pode emitir
aprovações. A primeira tentativa de consumo invalida o comprovante, inclusive
quando o recurso ou o componente diverge.

A validade máxima é de 60 segundos, ou 15 segundos para execução de
sistema e escrita de arquivos. O bloqueio global invalida as aprovações
pendentes mesmo após retomar. Reiniciar o backend também as descarta.
Cada perfil admite um processo de API, para que duas instâncias não
tomem decisões independentes sobre a mesma parada.

## Limites da proteção local

O token autentica clientes da API local. Permissões do sistema operacional
protegem o arquivo do token no Linux. Um processo com acesso à conta do
usuário pode ler dados privados dessa conta. O SQLite e suas cópias
continuam dependendo da proteção do volume para criptografia em repouso.
O histórico do Guardian registra o horário, a ação e a decisão. A auditoria
local pode ser modificada por quem tiver acesso de escrita ao banco.

## Auditoria com filtros

O painel Guardian filtra eventos por decisão e ação exata. A API de auditoria
local continua exigindo autenticação e `guardian.read`. Os filtros são
aplicados antes do limite, para localizar decisões antigas mesmo entre
eventos recentes de outros tipos.

**Carregar eventos anteriores** percorre a auditoria com os filtros
aplicados, em lotes de até 100 registros. A API usa o identificador
mais antigo já exibido como limite exclusivo, mantendo a ordem mesmo
quando novos eventos chegam. Uma falha na consulta da auditoria é
exibida separadamente do estado de bloqueio.

Se a parada bloquear o processo mas o Guardian não conseguir confirmar
a gravação no SQLite nem no marcador de parada, a API retorna HTTP 503
com um código específico. O desktop distingue esse estado de uma falha
de comunicação e mantém o aviso até uma nova parada confirmada ou uma
retomada confirmada.

**Política de permissões** mostra a regra configurada e o efeito do
estado de bloqueio no momento da consulta. A visão exige autenticação
local e `guardian.read`. Ela omite credenciais, escopos e aprovações
individuais. Consultar a política não concede acesso nem altera regras.

### Rotação offline do token da API

Encerre o NEXUS (incluindo processos de versões antigas). Em
`apps/backend`, execute `uv run --locked python -m nexus.local_credentials status`
para consultar a impressão digital e `uv run --locked python -m
nexus.local_credentials rotate` para gerar uma nova credencial local.
Ao reiniciar, o backend e o desktop usam o novo arquivo privado. Clientes
nativos externos que guardaram o valor anterior precisam relê-lo.
O comando mostra somente a impressão digital abreviada.

O backend mantém um bloqueio compartilhado no diretório durante sua
execução. A rotação exige bloqueio exclusivo, recusa links e arquivos
não privados e publica o novo token por substituição atômica. O CLI
opera sobre o mesmo `XDG_DATA_HOME` usado pelo backend. Esta operação
abrange o bearer da API; tokens de integrações são administrados por
seus respectivos provedores.
