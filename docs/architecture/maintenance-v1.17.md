# Manutenção do NEXUS Foundation v1.17.0

## Verificação rápida do SQLite

O painel de integridade consulta o banco Foundation em modo somente
leitura. A API local autenticada exige `resources.read`, impõe um limite à
consulta e descarta resultados revogados pelo Guardian. Em **Monitor → Integridade do banco local**, o relatório separa a
verificação rápida do SQLite da compatibilidade da versão, dos objetos
e do registro de estado do Guardian esperados pelo Foundation. As
checagens usam a mesma leitura do banco e dividem o limite de tempo.
A verificação pode ser solicitada pelo usuário ou pelo monitor periódico do painel.

A **Prévia de backup** estima o tamanho de uma cópia SQLite a partir
da contagem e do tamanho das páginas. Ela compara esse valor com o
espaço livre no volume do banco. A estimativa cobre o SQLite e depende
do estado do volume no momento da consulta. Vault, configurações e
espaço disponível em outros destinos devem ser avaliados separadamente.

Em **Criar backup SQLite**, confirme a criação de uma cópia no diretório
privado do Foundation. O backend verifica a integridade antes de publicar
um arquivo novo com permissões privadas. O Guardian pode revogar a
publicação durante a cópia. O painel permite uma operação por vez e até
20 cópias gerenciadas. A restauração continua manual pelo guia de
instalação e recuperação.

**Listar backups** mostra as cópias gerenciadas no diretório privado, com
tamanho e data de modificação. **Verificar backup** reavalia a integridade
SQLite e a compatibilidade do esquema de uma cópia selecionada. A
verificação é somente leitura e a restauração continua manual.

**Preparar recuperação** faz uma nova cópia verificada do backup selecionado
no diretório privado, com o Guardian parado na cópia. O banco ativo é
preservado e o arquivo de recuperação existente não é sobrescrito.
A preparação exige confirmação e aceita backups com o esquema atual.
A ativação continua manual, com os processos encerrados, seguindo o
[guia de instalação e recuperação](../guides/mvp-installation-recovery.md).

**Retenção de backups** permite calcular uma prévia para conservar entre
1 e 20 cópias mais recentes. Cada exclusão exige confirmação do nome
específico, a permissão `maintenance.backup.prune` e uma prévia atual.
Antes de excluir, o backend verifica integridade e compatibilidade da
cópia protegida mais recente e confere de novo os arquivos e o Guardian.
A política abrange apenas backups gerenciados no diretório privado. Após
cada exclusão, consulte novamente as cópias para decidir sobre as demais.

## Relatório e monitoramento

Em **Pulso Vital → Relatório de manutenção**, **Gerar relatório** reúne o
inventário Linux, a integridade do banco ativo, a estimativa de espaço e a
verificação da cópia gerenciada mais recente. A API exige as permissões
`resources.read`, `linux.diagnostics.read` e `guardian.read` e revalida a
autorização antes de responder.

O monitor é opcional e oferece intervalos de 5, 15 ou 60 minutos. Há uma
consulta por vez. O usuário pode pedir alertas na central quando aparecer
um problema ou mudar o diagnóstico. Sair do painel, ocultar a janela,
reiniciar o backend ou interromper o Guardian encerra a sessão de monitoramento.
Os valores consultados são locais.

## Planejar uma atualização e recuperar

O plano lê o registro do monitor local. Para apresentar um candidato à
revisão, confere sua atualidade, o estado do checkout registrado, a URL
de origem oficial e os commits de HEAD e da referência local de
`origin/master`. Verifica também se o commit é um avanço direto.
Uma referência local pode estar desatualizada em relação ao servidor.
A conferência de origem não autentica a assinatura de um pacote ou commit.

Em sistemas com pacman, o relatório consulta `pacman -Qu` no cache
existente. A tela informa o total e apresenta até 25 pacotes. Erros de
consulta e ausência da ferramenta aparecem como indisponibilidade.

Antes de uma mudança, confira os indicadores, crie um backup e verifique
a cópia escolhida. O Foundation preserva o banco em uso ao preparar uma
recuperação. A ativação da cópia exige parar os processos e seguir o
guia de recuperação. Atualizações do sistema operacional continuam sob
controle do administrador; a implantação de código é tratada na PR #63.
