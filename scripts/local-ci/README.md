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


## Descoberta remota manual — candidato v48

O monitor periódico continua estritamente offline. A opção histórica
`monitor.py --allow-network` permanece negada. O controlador separado
`remote-discovery.py` permite uma consulta manual, mediante confirmação
explícita, marcador de preferência, modo permitido e aprovação de uso
único do Guardian independente. O controlador deve ser executado de um
checkout confiável, não de uma árvore candidata.

A consulta HTTPS é restrita à API oficial do repositório jej3zin/NEXUS:
ref master e comparação do SHA base com o SHA observado, ambos fixados.
Não segue redirecionamentos, não usa proxy/credenciais, não baixa código,
não atualiza refs, não executa candidatos. A ancestralidade informada pela
API não substitui verificação Git local antes da validação de um candidato.
A inspeção prévia exige checkout e ref remota local coerentes. O processo de
rede tem orçamento de 25 segundos, respostas de até 1 MiB, CPU/memória/FDs
limitados e cancelamento com término do filho quando a autorização é
revogada. A publicação usa lease curto do Guardian, relatório separado
e journal já existente. Uma revogação não desfaz requisições já enviadas.
A preferência é reavaliada antes da consulta, durante a espera e antes
da publicação; o arquivo de preferência não é um grant permanente.

**Limites:** transporte sem autenticação; repositório privado, rate limit,
TLS/serviço indisponível, resposta excessiva ou divergência bloqueiam
a operação. Não registrar token, dados brutos do servidor ou detalhes
privados em relatório. Ainda não há timer remoto habilitado, prova de
egress real, autenticação remota privada ou integração Developer.
Os testes de v48 devem usar transporte simulado e repositórios/Guardian
descartáveis; não executar a consulta real nem criar marcador de rede
para contornar um gate. A habilitação e a validação online no ambiente
alvo requerem autorização específica do proprietário.
