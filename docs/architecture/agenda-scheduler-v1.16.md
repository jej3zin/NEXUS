# NEXUS NEXUS Agenda & Scheduler — proposta v1.16.0

## Objetivo
Gerenciar calendário, recorrência, tarefas e notificações contextuais de forma local e controlada.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.
- [x] Eventos locais de dia inteiro com fuso IANA explícito por evento.

### Implementação prevista
- [ ] Calendário e agenda com timezone explícito e eventos persistentes
- [ ] Recorrência, prioridades, lembretes e dependências de tarefas
- [ ] Scheduler local com limites, pausa, retomada e prevenção de duplicação
- [ ] Notificações contextuais configuráveis e histórico
- [ ] Integração com projetos, agentes e importação/exportação de calendário
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #27 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/agenda-scheduler-v1.16.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Sem envio de mensagens, reserva ou alteração externa sem autorização; automações opt-in, revogáveis e sem reativação após parada.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Timezones e horário de verão, recorrência, reinício, cancelamento, duplicação e permissões.
- [ ] Testes unitários, integração, segurança e regressão.
- [ ] Smoke test controlado no Linux alvo, quando aplicável.
- [ ] CI verde no HEAD final, com SHA e links dos resultados.

As validações locais do Foundation cobrem o backend, o frontend e o build web. O smoke nativo e os resultados do GitHub Actions são acompanhados na PR #28.

## Critérios de aceitação e merge
- [ ] Escopo aprovado e funcionalidades comprovadas ponta a ponta.
- [ ] Casos negativos e limites de segurança validados.
- [ ] Dependências mescladas, revisão concluída, CI verde e ausência de conflitos ou bloqueios críticos.
- [ ] Aprovação para merge.

## Estado
Rascunho com implementação parcial. As etapas pendentes estão no checklist.

## Feedback sonoro de tarefas e notificações
Prever eventos estruturados de conclusão de tarefas e notificações que possam acionar feedback visual e, quando habilitado, som convencional ou voz do avatar (#25). Evitar reprodução duplicada para o mesmo evento, limitar interrupções, respeitar silêncio e preferências do usuário (#31). O áudio não é condição para concluir tarefas ou receber notificações; evitar expor conteúdo sensível em voz alta por padrão. Requisito registrado; implementação pendente.

## Agenda local implementada

O painel registra até 100 eventos de dia inteiro no armazenamento local
do WebView. Exibe datas ordenadas e o fuso IANA registrado para cada evento. O formulário sugere o fuso do sistema e permite escolher outro.
A Agenda fica na área **Tarefas**. A data civil não muda ao viajar.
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
sistema nem recupera lembretes de dias anteriores.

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
O Guardian registra `agenda.notify`. Parada, perda de comunicação ou
reinício do backend exigem reativação. A central respeita as preferências
de silêncio e canais, e recebe somente a contagem de eventos.

Cada ocorrência é reservada em transação no SQLite antes de publicar o
aviso. Duas janelas compartilham o registro. Se o aplicativo encerrar
entre a reserva e a exibição, o aviso pode não aparecer na central. O
lembrete continua acessível na Agenda até ser marcado como visto.
