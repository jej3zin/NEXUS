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


## Autodiagnóstico operacional — núcleo inicial da consolidação

O backend mantém um observador local vinculado ao seu ciclo de vida (não um segundo serviço systemd). Em perfis não privados, a primeira amostra ocorre após 60 segundos e as seguintes em intervalos de 60 segundos após cada coleta. Reutiliza snapshot de recursos, cache GPU e verificação SQLite somente leitura existentes. Mede RSS e descritores do próprio backend com identidade PID/starttime. Nenhum conteúdo de conversa, credencial ou caminho é coletado; sem inferência, rede, ação corretiva, limpeza ou reinício automático. Estado em memória, até 120 amostras, não persistido entre reinícios; perfil privado desativado. O Guardian autoriza os coletores pela política de leitura e descarta resultados se revogados durante a coleta. A consulta autenticada GET /api/v1/resources/operational-monitor exige resources.read e linux.diagnostics.read.

Sinais iniciais para revisão (critérios provisórios, não diagnósticos confirmados): RAM efetiva abaixo de 512 MiB, disco abaixo de 1 GiB, /tmp abaixo de 256 MiB, indisponibilidade de métricas ou SQLite em três amostras consecutivas; incompatibilidade/corrupção detectada pelo check SQLite gera sinal imediato. Tendência do backend compara mediana das cinco últimas amostras a uma baseline fixa de cinco amostras após cinco de aquecimento, com pelo menos 3600 s de observação depois da baseline. RSS +64 MiB e +50% ou FD +32, persistentes por três amostras, são hipóteses de investigação; cache e atividade legítima podem explicar crescimento. Lacuna >150 s, identidade diferente ou revogação reiniciam baseline. Swap e GPU são métricas do host, não atribuídas ao backend. Loga somente transições de sinais; não envia notificação externa.

Limites desta etapa: não mede frontend, descendentes, temperatura, latências, filas ou tendência entre sessões; ausência de GPU fica desconhecida, não zero. Não há configuração de retenção persistente, integração do local CI, painel/alerta do proprietário, diagnóstico causal ou autocorreção. Reconciliar esses pontos com serviço canônico e #129 antes de considerar autodiagnóstico completo. Não equivale a homologação de resistência.


### Histórico longitudinal compacto

O observador grava uma amostra inicial e depois no máximo uma por cinco minutos em condições estáveis, além de transições de sinais. Agrupa extremos amostrados por hora UTC, versão declarada e identificador aleatório de sessão; não combina baseline entre processos ou epochs. Até 168 horas e 256 buckets (o limite de capacidade pode reduzir a cobertura), arquivo privado de até 512 KiB no perfil Foundation. Retenção aplicada nas leituras e novas gravações, não remoção física garantida enquanto desligado. Métricas desconhecidas não viram zero; sem conteúdo de conversa. Publicação atômica com lease privado e revalidação linearizada com stop do Guardian; erro de formato, relógio retrocedido ou permissão não sobrescreve histórico anterior. GET /api/v1/resources/operational-history autenticado com as mesmas permissões de leitura. Estado de indisponibilidade separado do diagnóstico corrente; não restaura baseline de outra sessão, não cria segundo timer/systemd. Arquivo separado do SQLite ativo para preservar evidências mesmo quando o check do banco falha; não é cópia do journal de atualizações. Não é trilha inviolável contra processos do mesmo UID, nem registra todos os picos entre amostras. Versão declarada não equivale a SHA atestado. Perfil privado continua sem coleta ou histórico. Integração local CI e interface ainda pendentes.


### Observação dos processos próprios

O launcher start-profile identifica seu PID/starttime e o executável desktop esperado no ambiente do backend. O observador verifica o parentesco real, starttime, proprietário e executável antes de observar o desktop e seus descendentes. Backend e desktop têm totais separados de RSS, descritores e quantidade de processos. Descoberta limitada às árvores próprias, sem varredura global, sem leitura de argumentos ou conteúdo de outros processos. Limites por árvore: 64 processos, 256 threads por processo, 4096 descritores por processo e orçamento de 0,5s de travessia (não garantia de deadline para syscall bloqueante). Revalida identidades e filhos; mudanças durante coleta ou orçamento esgotado tornam a árvore indisponível, não zero. Desktop iniciado por outro mecanismo permanece não gerenciado. RSS agregado pode contar páginas compartilhadas mais de uma vez e não mede consumo exclusivo. Ollama e processos que escapem da árvore não são atribuídos ao NEXUS. Sem encerramento de processos, nem diagnóstico de vazamento baseado no total da árvore. Histórico anterior é preservado com novas métricas desconhecidas. Cobertura de launchers gerenciados Local CI e validação real do desktop ainda pendentes.


### Ponte de triagem com Local CI

A PR #63 (branch feature/local-ci-self-update, inspecionada em 6a804656efa68792d9cfea0aba29dfcb702d65e2) continua aberta e é a responsável pelo serviço canônico de descoberta e validação. Não copiar seu diretório nem instalar outro timer. A rota autenticada GET /api/v1/resources/operational-review combina o estado do observador com categorias fixas de investigação e a leitura existente de update_plan (refs locais, origem e ancestralidade). Respeita resources.read, linux.diagnostics.read, guardian.read e revalida epoch/política antes da resposta. Não consulta Local CI em perfil privado ou observador pausado. Se o estado estiver ausente, inválido ou obsoleto, preserva essa distinção; não procura estado de outros perfis. Um candidato encontrado não é uma correção comprovada, nem autorização de execução. A rota não faz fetch, chama systemctl, executa validação, modifica o checkout, concede aprovação ou instala atualizações. Sinais de integridade e pressão pedem revisão humana; tendências e indisponibilidade são hipóteses de investigação. A ponte é consultiva, não uma fila de tarefas ou notificação efetiva. Integração de execução com o serviço canônico depende de reconciliação da #63, contratos de perfil e permissões, sandbox e validação Linux; sem merge automático.

### Alertas operacionais na central existente

A rota autenticada GET /api/v1/resources/operational-alerts entrega somente sinais classificados como owner_review e libera encerramento de aviso quando há métrica atual conhecida e normal, com pelo menos três observações. Não consulta Git, não executa correções e respeita a revogação pelo Guardian. O comando Tauri usa endpoint fixo, timeout de 5s e limite de resposta 16 KiB. A central existente consulta a cada 60s enquanto o desktop estiver ativo, sem sobreposição de chamadas; reaproveita preferências de som, voz e notificações nativas. Um incidente aberto por tipo é deduplicado mesmo após dispensar o popup. Indisponibilidade, perfil privado, amostra desconhecida ou observação obsoleta não encerram incidente. O texto de encerramento não atesta correção causal. Mantém até 32 avisos operacionais encerrados, sem apagar outras categorias. Sinais de investigação permanecem no relatório operacional, não geram alertas de intervenção. Não garante entrega com desktop encerrado ou WebView suspensa; o backend continua coletando quando autorizado. Validação automatizada e smoke Linux real ainda necessários.


### Investigação determinística de anomalias

O monitor calcula automaticamente, a cada amostra autorizada, um relatório de investigação delimitado aos sinais atuais e à janela contínua do backend. Reutiliza a baseline fixa e as medianas recentes; registra diferença de RSS/FD, limiares de pressão, métricas faltantes e estado SQLite, com escopo explícito. Hipóteses e verificações são categorias estáticas, não comandos nem diagnóstico causal confirmado. A troca de sessão, revogação, falta de amostra ou janela obsoleta invalida o relatório atual. Falha de coleta também inicia novo identificador de histórico na retomada. GET /api/v1/resources/operational-investigation exige autenticação e as permissões resources.read, linux.diagnostics.read e guardian.read. Não faz I/O adicional, não consulta Git, não consome modelos, não executa verificações propostas e não produz patches. A reprodução isolada, fila de correções, evidência de validação e aprendizagem revisada ainda dependem das etapas seguintes e da #63.


### Reprodução sintética controlada

O observador aciona automaticamente uma reprodução determinística por sinal ativo novo. Oito cenários fixos simulam métricas em memória (RSS, FD, pressão de RAM/disco/tmp, SQLite e telemetria), usando o mesmo detector Trends e um controle negativo saudável. Cada cenário utiliza 96 amostras sintéticas por caso; orçamento global de um segundo, sem alocar memória em quantidade correspondente às métricas, ocupar disco, corromper SQLite, executar comandos, consultar rede ou iniciar modelos. Não repete continuamente o mesmo incidente; recuperação ou descontinuidade invalida o resultado. Revogação interrompe o replay e impede publicação. GET /api/v1/resources/operational-reproduction exige as três permissões de diagnóstico. Os resultados distinguem explicitamente detector reproduzido de falha real, causa e correção, que não são confirmadas. A simulação não é sandbox de execução de candidato; esta depende da #63 e de seus gates. Não há patch ou instalação automática.


### Preparação supervisionada de correções

GET /api/v1/resources/operational-corrections prepara, sob as permissões de diagnóstico e epoch corrente, planos limitados por tipo de sinal. Reutiliza AutonomyPreview/review_proposal e seu orçamento de 45 minutos (15 revisão, 10 documentação, 20 verificação; estimativa, não execução). A evidência quantitativa atual e o estado do replay são vinculados a sessão/versão declarada por SHA-256; isso é impressão digital, não assinatura nem atestado de build. O plano não é armazenado como aprovação, não produz patch, não inicia tarefas e não escreve memória. Sinal desconhecido, sessão revogada ou obsoleta não gera plano. Replay sintético aprovado apenas permite recomendar reprodução real; replay ausente, falho ou incompleto mantém verificação de detector pendente. Não utilizar autonomia_preview como autorização de execução. Para correção efetiva: reproduzir causa real em isolamento, revisar patch e SHA, validar por executor da #63, obter autorização Guardian e aceite humano. Nenhuma etapa de execução está habilitada por esta ponte. 


### Validação nativa do autodiagnóstico e dependência do executor

O executor canônico de #63, inspecionado no SHA 6a804656efa68792d9cfea0aba29dfcb702d65e2, possui validate-candidate.py (unit gerenciada, plano fixo, Bubblewrap, preflight, archive Git delimitado, caches offline e resultados por check), acceptance-test.py com Guardian descartável e exportação opcional. O executor, supervisor, staging, exportação e instalador gerenciado foram reconciliados seletivamente em #129; os ensaios locais têm evidências por SHA. A aprovação de candidato base/head não equivale a autorização de correção de incidente. Não importar executor nem chamar systemd a partir de rotas de leitura; reconciliar Guardian independente, origem/ancestralidade do candidato, identidade dos controladores confiáveis, plano, quotas, revogação e relatório verificado antes de ligar a execução. A aceitação v25 usou dependências e artefatos reais, e v39 concluiu os checks mas teve bloqueio no controlador por relatórios concorrentes, corrigido e testado em v40. A aceitação final no SHA consolidado permanece pendente. Não considerar a ponte consultiva integração executável.

Antes disso, scripts/consolidation/operational_smoke.py valida o monitor real em perfil descartável com HOME/XDG próprios, namespace somente loopback e Xvfb. Exige SHA exato e build desktop prévio; registra hash do binário (não atesta sua origem). Espera duas amostras periódicas completas com backend e desktop observados, histórico persistente, autenticação e revogação de sete rotas de diagnóstico, retomada sem reutilização de amostras revogadas, histórico preservado após reinício, shutdown de grupos e integrity_check final SQLite. Não usa inferência ou dados de produção nem inicia Local CI instalado. Não é prova de isolamento completo de sistema de arquivos/IPC, entrega nativa de alertas ou execução de correções. O diretório de teste fica preservado; não enviar credenciais/arquivos do perfil. Executar com confirmação explícita após build offline do candidato e com o ambiente local de validação preparado. Sete casos unitários do harness cobrem critérios de aceite. O smoke real v26 reportou OPERATIONAL_SMOKE_PASS no SHA 2c6a12ed1738c81a3462b046153128b1edae1ffa; revalidar no candidato final.


### Reconciliação do Local CI — checkpoint de 06/12/2026

A comparação de #129 `c3f87a4c8f6dad3209939a4d310704bc2fe14af9`
com #63 `6a804656efa68792d9cfea0aba29dfcb702d65e2` mostra branches
divergentes. O inventário das listas de arquivos modificados contém 59
caminhos em comum (175 em #129, 77 em #63); isto não mede equivalência
semântica nem autoriza merge em bloco.

- Executor, sandbox, exportação, aprovação local, estado independente,
  backup, journal, instalador e controlador de serviços existem em #129.
  A API de status/timeline permanece de leitura, e não oferece instalação
  automática. A [documentação do fluxo gerenciado](../guides/mvp-installation-recovery.md)
  descreve as evidências v33–v46 e o contrato atual.
- O monitor `scripts/local-ci/monitor.py` e as quatro definições
  service/timer de descoberta local/remota continuam em #63 e estão
  ausentes do candidato inspecionado. Não instalar um segundo monitor:
  reconciliar com o serviço existente do proprietário, política de rede,
  estado/journal e geração do Guardian antes da adoção.
- A existência de `local_update_controller.py` em #63 não prova
  integração do Developer com o executor. Revisar autoridade, identidade
  do candidato, evidência e revogação; não expor sua função diretamente
  pelas rotas de diagnóstico nem duplicar controladores.
- As unidades persistentes do backend/desktop, provisionamento,
  autovalidação acionada pelo Developer, execução concorrente com uso
  normal, notificação e homologação final ainda precisam de evidência
  específica. Não confundir ensaio transitório isolado com essas entregas.

Não fechar #63 nem remover componentes ou dados legados somente pela
sobreposição de arquivos. Preservar o Guardian compartilhado e os
contratos mais restritivos do candidato. A sequência de implementação,
validação, auditoria, correção, homologação e merge continua obrigatória.
