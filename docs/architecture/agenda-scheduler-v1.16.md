# Agenda e agendador local do NEXUS Foundation v1.16.0

## Agenda local implementada

O painel registra até 100 eventos de dia inteiro na coleção SQLite da Foundation. Eventos de versões anteriores podem ser importados do WebView. Exibe datas ordenadas e o fuso IANA registrado para cada evento. O formulário sugere o fuso do sistema e permite escolher outro.
A Agenda fica na **Órbita Operacional**. A data civil não muda ao viajar.
Eventos podem ocorrer uma vez ou formar séries diárias e semanais de
até 52 ocorrências. Abra a série para consultar as datas. A remoção
da série retira todas as suas ocorrências. **Editar** permite corrigir
o título, a data, o fuso, a repetição e a preferência de lembrete.
Em uma série, a edição se aplica a todas as ocorrências. O estado
de lembrete visto é mantido nas datas que continuam na programação
quando o fuso permanece o mesmo.

Os lembretes da Agenda são opt-in e aparecem no painel no dia da
ocorrência, conforme o fuso do evento. Pausar, reativar ou marcar
como visto é persistido localmente. Em séries, o reconhecimento vale
só para aquela ocorrência. Eventos anteriores ao recurso podem receber
lembretes pelo botão **Ativar lembretes**. O painel não emite avisos do
sistema diretamente. Os avisos da central e a recuperação são configurados separadamente.

**Exportar calendário (.ics)** prepara um arquivo iCalendar com os
eventos de dia inteiro e suas séries. As datas permanecem civis, sem
conversão de fuso. Preferências e histórico de lembretes ficam na Agenda.
O download pelo WebView Linux ainda precisa de validação nativa.

## Pausa e retomada no aplicativo web

O aplicativo web pausa e retoma lembretes pelo endpoint
`PUT /scheduler/jobs/{job_id}/pause`, com o campo booleano `paused`.
A pausa fica no SQLite e permanece após reiniciar o serviço. Um lembrete
vencido durante a pausa fica elegível no próximo ciclo após a retomada.
Agendamentos cancelados ou concluídos não podem ser retomados.

O aplicativo web grava cada lembrete no histórico. O aviso no desktop é
opcional na criação e fica desmarcado por padrão no formulário. A API
preserva o comportamento anterior quando o cliente omite a preferência.

## Intercâmbio e vínculos da Agenda Foundation

**Importar calendário (.ics)** abre uma prévia antes de gravar. A Agenda
aceita arquivos UTF-8 de até 128 KiB com eventos de dia inteiro e séries
diárias ou semanais com total de ocorrências definido. Identificadores
já cadastrados são ignorados e os novos eventos entram juntos após
confirmação. A importação usa o fuso do sistema e começa com lembretes
desativados. O término exclusivo `DTEND;VALUE=DATE` é aceito quando indica o dia
seguinte; eventos de vários dias são recusados. As regras de recorrência
aceitam `FREQ` e `COUNT` em qualquer ordem, com 2 a 52 ocorrências.
Datas inválidas e séries que ultrapassam 2099 são recusadas na leitura.
Horários, alarmes e outros padrões de recorrência ficam
fora deste formato de intercâmbio.

Ao criar ou editar um evento, **Projeto do evento** permite associá-lo
a um projeto existente do Foundation. A lista de eventos pode ser
filtrada por projeto. O vínculo é local à Agenda, permanece salvo quando
o backend está indisponível e fica fora dos arquivos iCalendar.

A Agenda também permite selecionar uma tarefa do projeto. O evento
guarda a chave da tarefa e mantém a referência se o projeto estiver
temporariamente indisponível. Trocar de projeto limpa a seleção da
tarefa anterior. O vínculo não altera a tarefa nem agenda sua execução.

## Agenda no Foundation atual

A Agenda da **Órbita Operacional** usa a coleção revisada `agenda` no
SQLite. A migração 9 → 10 acrescenta as tabelas da Agenda. Quando a
coleção está vazia na revisão inicial, o painel oferece importar os
eventos da WebView. A cópia anterior fica preservada. Concorrência
entre janelas gera conflito de revisão. A prioridade ordena os
eventos de um mesmo dia.

Para receber avisos fora da página da Agenda, marque **Avisar também
na central** no evento e use **Iniciar avisos desta sessão**. O Foundation
consulta eventos pendentes a cada minuto enquanto a sessão estiver ativa.
O Guardian registra `agenda.notify`. A parada do Guardian ou o reinício do backend exigem reativação. A central respeita as preferências
de silêncio e canais, e recebe somente a contagem de eventos.

Cada ocorrência é reservada em transação no SQLite antes de publicar o
aviso. Duas janelas compartilham o registro. Se o aplicativo encerrar
entre a reserva e a exibição, o aviso pode não aparecer na central. O
lembrete continua acessível na Agenda até ser marcado como visto.

## Lembretes com a janela fechada

Ao iniciar os avisos, marque a opção de registro em segundo plano para que
o backend confira a Agenda a cada minuto mesmo após fechar o desktop. Ao
reabrir o desktop, a central recebe a contagem acumulada. O histórico mostra
os 50 disparos mais recentes dos últimos 60 dias. Cada registro indica a
reserva da ocorrência. A exibição pelo sistema depende da sessão gráfica.

No Linux, o backend pode ficar em uma unidade transitória do usuário. Com a
porta 8765 livre e as dependências instaladas, execute na raiz do checkout:

```sh
systemd-run --user --collect --unit=nexus-foundation-backend \
  --working-directory="$PWD/apps/backend" \
  "$PWD/apps/backend/.venv/bin/python" -m uvicorn nexus.main:app --host 127.0.0.1 --port 8765
```

Para encerrar, use `systemctl --user stop nexus-foundation-backend`.
O serviço e o desktop usam o mesmo perfil local. Depois de reiniciar o
backend, o usuário precisa iniciar os avisos novamente. A política padrão
considera o dia civil atual. A opção de recuperação inclui também os sete
dias anteriores no fuso de cada evento. Lembretes já registrados ou marcados
como vistos são ignorados. A pausa invalida o identificador da sessão.

Ao vincular uma tarefa, a Agenda mostra as dependências e o agente responsável
quando houver. O agendador consulta o projeto antes de registrar a ocorrência.
A tarefa precisa pertencer a um projeto ativo e ter as dependências concluídas.
A integração é informativa e preserva o controle de execução do projeto.
