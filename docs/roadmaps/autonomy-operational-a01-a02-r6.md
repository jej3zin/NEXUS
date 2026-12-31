# Autonomia operacional A01/A02 R6 — desempenho por especialista

31/12/2026, Brasília. PR #167, feature/operational-autonomy-a01-a02-r1, base R5 bd2006977aa3e2d9f2dcbc299995c77871cbd3d4. PR #166 preservada.

## Consulta e interpretação

Em Projetos, use Consultar delegações. O painel consolida por especialista os registros visíveis no relatório R4. Em Sinergia e Tarefas do especialista, respeita o recorte da R5. Atualizar auditoria substitui o retrato e recalcula os tempos. Sem leitura periódica, persistência adicional, fila ou novo comando.

- Tarefas formais contam uma vez pelo estado atual, mesmo após nova tentativa. Tentativas contam as reservas registradas na tarefa. Propostas de Dot são separadas por UUID de execução.
- A etapa aberta mais antiga indica onde investigar espera. Inclui fila de Dot, execução em curso e espera por aceite humano. Tarefas pendentes podem ter dependências e ficam fora da fila medida. A indicação não prova a causa de lentidão.
- Medianas em resolução de milissegundos, com número de observações. Fila vai da entrada ao início do Dot. Execução consultiva vai do início à conclusão. Execução formal usa o último início até o resultado, quando disponível para revisão ou aceito. A espera por revisão vai do resultado ao aceite humano. Nenhuma média mistura esses períodos.
- Falhas e interrupções formais incluem eventos retidos e o estado terminal atual quando falta o último evento. Um aceite posterior preserva a falha observada. Cancelamentos contam separadamente. O diagnóstico consultivo distingue falha antes do início, durante execução ou parada, quando há sequência completa. O histórico não fornece causa técnica detalhada.
- Horários regressivos ou futuros, divergência das tentativas, repasse inválido e rastros consultivos incompletos excluem tempos afetados. As contagens de estado permanecem visíveis. Retenção parcial pode omitir incidentes antigos. Tempo em aberto considera a hora local da consulta, incluindo pausas de calendário. Sem comparação de qualidade ou promoção de especialistas.

## Continuidade

Validação em cópia isolada com TypeScript estrito no painel de projetos e módulos relacionados, Vite, Vitest (14 testes, oito novos), React em jsdom com dados de teste SQLite da R4 e ponte simulada, python -m py_compile smoke_native.py. Todos retornaram 0. O smoke nativo verifica resumo de tarefa pendente, ausência de amostras e descarte após mudança de checkpoint.

Conferir CI integral no SHA publicado. Homologação física posterior requer autorização. Sem alterações de backend, permissões, Guardian, PQD-001, Launcher ou instalação ativa. Reversão via Git do commit R6. Sem merge ou deploy.
