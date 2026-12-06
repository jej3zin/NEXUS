# Local CI — consolidação #129

Candidato em revisão; não constitui autorização para instalar ou habilitar unidades.
Consultar [guia de instalação](../../docs/guides/mvp-installation-recovery.md)
e [manutenção](../../docs/architecture/maintenance-v1.17.md).

## Descoberta offline

Reconciliada seletivamente da PR #63. O monitor consulta HEAD e a ref local
`refs/remotes/origin/master` de um checkout confiável; exige ancestralidade
e registra o estado do worktree para revisão. Não atualiza refs, não baixa,
não executa candidatos, não valida builds, não aprova e não instala.
Configurações Git de filtros e submódulos são recusadas; configurações
globais/sistema, overrides de ambiente, lazy fetch, protocolos, hooks e
fsmonitor são desabilitados na invocação Git. O monitor pressupõe checkout
confiável e não substitui o sandbox de execução de candidatos.

As unidades mantêm os nomes `nexus-local-ci.service` e
`nexus-local-ci.timer` existentes; não criar uma segunda instância.
O timer preserva a cadência de cinco minutos e a execução usa AF_UNIX,
limites de CPU, memória, tarefas e tempo. O serviço usa o checkout
`~/NEXUS` e publica em `~/.local/state/nexus-local-ci/status.json`,
com journal `events.db` compartilhado com o controlador de atualização.
A descoberta de um par base/head é deduplicada em transação SQLite.
Status do checkout não é identidade do release gerenciado nem evidência
de que o candidato é instalável.

## Autoridade

Os modos disabled/manual/supervised/autonomous preservam as preferências
existentes; autonomous **não** habilita instalação. A opção histórica
`--allow-network` publica `network_denied`, mesmo com marcador legado
`allow-network`, até reconciliação e validação do transporte remoto e
da política de revogação. O modo remoto usa o nome `remote-status.json`;
nenhuma unidade remota é adicionada neste lote. Não substituir um monitor
instalado ou alterar os timers do proprietário durante os testes.

Para validação, usar testes com repositórios descartáveis, não o checkout
ativo. O próximo gate deve verificar a unidade persistente em ambiente
isolado, a leitura de status/timeline pelo backend e a reconciliação da
descoberta remota autorizada. O journal preserva o esquema existente;
a deduplicação deste monitor não é uma garantia de retenção física.
A visibilidade de eventos no backend continua limitada a sete dias.

Nenhum monitor inicia o executor nem modifica a autorização do Guardian.
A integração com Developer, startup, correções e publicação continua
separada e precisa de validação própria.
