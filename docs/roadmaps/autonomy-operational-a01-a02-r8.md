# A01/A02 R8 — consolidação e homologação integrada

31/12/2026, Brasília. NEXUS V1.4 Autonomia Operacional, nome de trabalho. PR #167 em feature/operational-autonomy-a01-a02-r1. Base R7 d40b7a02c27fd43cb66e8f1a9dac34d74d5cecfd, sete commits à frente da #166 congelada em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0, nenhum atrás. O SHA da candidata e os links dos dois workflows ficam na PR. Qualquer alteração requer revisar as diferenças e repetir os testes afetados.

## Escopo verificado

| Fluxo | Comportamento esperado | Evidência de regressão |
| --- | --- | --- |
| A01 coordenação | Decisões no checkpoint lido, até três candidatas independentes. Seleção sem efeito. Divergência rejeitada antes de consumir tentativa. | test_project_coordination.py, test_projects_api.py, smoke_native.py |
| A02 especialistas | Transferência de fontes aceitas, conferência direta e transitiva, revisão explícita. | test_project_coordination.py |
| Dot de projeto | Revisão descartável, consentimento unitário e revalidação. A proposta fica separada do aceite formal. | test_project_dot.py e smoke_native.py |
| Auditoria | Consultas limitadas, recibo estável no aceite, tempos por etapa e indicação de histórico incompleto. | delegations.test.ts, delegationMetrics.test.ts e smoke_native.py |
| Recuperação | Conferir a revisão antes de repetir, descartar recomendações antigas e manter a execução separada da autorização. | recoveryAdvice.test.ts, test_project_coordination.py e smoke_native.py |

## Regressões reproduzidas e corrigidas

1. Após falha e alteração de uma fonte transitiva, a R7 ainda emitia recibo de nova tentativa. A R8 confere a cadeia ao gerar o recibo e ao reconstruir a visão na transação de recuperação. A coordenação indica repasse inválido também na pausa. A execução já possuía sua própria conferência.
2. Um segundo membro com origem inválida permitia consumir uma tentativa do primeiro antes da rejeição. O novo teste observou o contador passar de 2 a 3 na R7. A R8 valida antecipadamente as fontes de todos os especialistas selecionados e preserva as verificações em cada execução. O contador permanece em 2. Um lote é sequencial. Falhas que surgem durante a execução ainda podem deixar entregas anteriores pendentes de revisão.

Testes adicionais cobrem parada e retomada do Guardian, recusa de recibo antigo ou repetido, nova tentativa, aceite, reabertura SQLite e separação entre consulta Dot e execução formal via HTTP. O smoke nativo estende o perfil descartável até a conferência do recibo após o aceite.

## Validação em ambiente isolado

Antes das correções, dois dos três novos testes de coordenação falharam. Após correção, em apps/backend, PYTHONPATH=tests python -m unittest test_project_coordination test_project_dot passou em 28 testes, SQLite e Guardian reais com dados sintéticos, disponibilidade de RAM e transporte Ollama simulados. Compilação Python dos arquivos alterados aprovada. Cópia parcial do desktop com TypeScript estrito, npm test (22 testes) e jsdom com ponte simulada aprovados. Códigos de saída finais 0. Resultados de CI e smoke nativo vinculados na PR após execução.

## Roteiro físico posterior no EndeavourOS

Aguardar a conclusão e a decisão sobre a base em resistência e autorização para ensaio físico. Não usar o Launcher em serviço. Em perfil descartável, registrar SHA, versão do sistema, memória e modelo local. Conferir ausência de serviço concorrente na porta de teste. Interromper se o perfil, a porta ou a revisão forem ambíguos.

1. Criar projeto sintético com planejamento, revisão dependente e arquivamento dependente da revisão. Aprovar o plano e preparar o lote. Conferir zero tentativas até a confirmação.
2. Executar planejamento. Verificar se a revisão continua bloqueada até o aceite. Aceitar e conferir a referência no revisor. Pausar e retomar. Conferir preservação dos resultados e recusa do checkpoint anterior.
3. Preparar Dot textual Ollama de revisão. Fechar sem consentir e verificar ausência de despacho. Com consentimento da tarefa específica, medir RAM, VRAM, fila e execução. Confirmar que o orçamento formal permaneceu igual. Testar revogação antes da publicação em uma segunda consulta autorizada. Não publicar resultado revogado.
4. Executar a revisão formal. Conferir tarefa aguardando aceite, recibo e fontes. Aceitar, reabrir o relatório e comparar o recibo. Repetir com o arquivista para conferir a cadeia. Validar contagens e histórico após reinício do perfil isolado.
5. Registrar por caso resultado, horário, contadores, duração e divergências sem objetivos, notas, tokens ou respostas pessoais. Se houver publicação após revogação, aceite implícito ou gasto inesperado, interromper e preservar somente evidências sanitizadas.

## Limites e decisão

O especialista formal usa orientação local predefinida. Inferência real de Dot, desempenho físico com 4 GB de VRAM e revogação no equipamento aguardam ensaio. O cliente legado pode omitir o checkpoint de lote. Recibos calculados na leitura têm as limitações da R4. As recomendações usam a última leitura. Mission persistente, scheduler autônomo e recuperação sem consentimento permanecem fora do escopo. Nenhum destes testes substitui a resistência da #166.

Sem migração de esquema, alteração de Guardian, PQD-001, Launcher ou instalação ativa. Reversão por Git do commit R8 na candidata, preservando a base. Sem merge ou deploy. A decisão de homologação cabe ao proprietário.
