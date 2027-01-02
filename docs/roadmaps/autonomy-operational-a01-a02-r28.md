# R28 — reduzir o tempo de leitura do SQLite durante a auditoria

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1, master f22ff27e81def5618ca5b9a7497e82228ead199c. Último checkpoint R27 em 0be50c25b5fa7841a14ac7f572c404f96d3b1000. Workspace parcial isolado, sem checkout Git. Fontes editadas conferidas contra a revisão base. SHA da candidata e CI na PR.

## Mudança

A R27 mantinha aberta a transação do projeto enquanto esperava pela autorização final do Guardian. No SQLite em DELETE, esse intervalo podia impedir a confirmação de uma escrita em outra conexão, inclusive o registro obrigatório de acesso do perfil local.

- Em apps/backend/nexus/projects.py, a consulta continua exigindo projects.read e agents.read. Ela monta o relatório, saldos e requisitos dos perfis na mesma transação. Fecha a conexão antes de solicitar a autorização final. Mantém o bloqueio do Guardian, a época inicial e as verificações de política e parada. A única saída com relatório continua dentro de authorized_publication.
- Em nexus/project_evidence.py, o SQLite filtra as sete ações formais antes de transferir os eventos para Python. A seleção das tarefas do projeto e a ordem por ID são preservadas.
- O relatório representa o instante da leitura. Uma alteração de dados confirmada depois da leitura aparece na consulta seguinte. Uma revogação do Guardian antes da autorização final impede a entrega, inclusive quando ocorre uma retomada antes dessa autorização.

## Teste com dois leitores

Em tests/test_delegation_contention.py, dois processos independentes com Guardian compartilhado aguardam antes da autorização final. A API local usa o registro de acesso incorporado no mesmo banco dos projetos. A prova exige acesso exclusivo imediato de uma terceira conexão, recusa sem credencial, resposta autenticada, dois registros de permissão por consulta de delegação e igualdade integral dos relatórios. Uma parada e retomada externas invalidam as duas publicações pendentes. A consulta seguinte recupera os recibos. Em DELETE e WAL, outro teste confirma uma mudança simultânea de revisão e retenção de eventos sem misturar as duas versões. A janela de 2.000 eventos cobre as sete ações formais e o isolamento de outro projeto.

Ensaio adicional com Uvicorn, loopback e porta efêmera, mantendo os dois processos suspensos antes da autorização final. Tempos individuais em segundos, sem pretensão de representar o hardware do proprietário.

| Consulta autenticada | R27 | R28 |
|---|---|---|
| Saúde | 503 em 5,094 s | 200 em 0,054 s |
| Delegações | 503 em 5,188 s | 200 em 0,200 s |

## Medição com históricos sintéticos

Em tests/benchmark_delegation_lock.py, cada série usa dois aquecimentos e 20 amostras por cenário. A tabela mostra a mediana das três medianas e dos três p95, em ms. A transação é medida imediatamente antes de BEGIN até o retorno de close. Esse intervalo inclui trabalho sem trava e fornece um limite superior para a duração da trava de leitura. A chamada inclui o Guardian, sem HTTP nem interface.

| Perfil em DELETE | Revisão | Transação mediana | Transação p95 | Chamada mediana | Chamada p95 |
|---|---|---:|---:|---:|---:|
| Compartilhado, 100 mil acessos anteriores | R27 | 27,666 | 44,574 | 151,168 | 246,503 |
| Compartilhado, 100 mil acessos anteriores | R28 | 1,909 | 4,723 | 135,919 | 219,363 |
| Local, 60 Dots e 2.000 eventos | R27 | 14,414 | 20,653 | 19,305 | 26,920 |
| Local, 60 Dots e 2.000 eventos | R28 | 11,021 | 19,404 | 14,088 | 24,324 |

Os cenários são independentes. O primeiro reutiliza os projetos sintéticos da R24 e uma amostra fixa de RAM na preparação. O segundo usa 60 resultados sintéticos de 4.000 caracteres, 50 recibos visíveis e atividade de projeto sem tarefa para preencher a janela. Cada leitura deve reproduzir o relatório de referência da sua série. A ordem das revisões foi fixa e a carga do ambiente variou. O resultado principal é a liberação da conexão antes da autorização. O tempo total ainda depende do histórico de controle.

## Reprodução

Linux, Python 3.12.16, pytest temporário. Em apps/backend, com as dependências do backend e dos testes disponíveis, use o mesmo script de medição em ambas as revisões.

```bash
python -m compileall -q nexus tests
PYTHONPATH=/tmp/r26test python -m pytest -q tests/test_delegation_contention.py -k 'pending_publication or full_project_event_window' --tb=short
PYTHONPATH=.:tests:/tmp/r26test python tests/benchmark_delegation_lock.py
```

Compilação e seleção final com saída 0, quatro aprovações. Na R27, os três casos iniciais deram duas falhas por banco ocupado em DELETE e uma aprovação em WAL, saída 1. Na candidata, a primeira execução do caso de janela comparou sqlite3.Row com uma tupla e falhou. Corrigida a comparação do valor escalar.

O primeiro protótipo de medição comparou um projeto ativo com o estado após a pausa de recuperação, saída 1. O script final fixa a referência após a reabertura. O auxiliar local de comparação inicialmente tentou alterar diretamente o caminho de um pacote de namespace, saída 1. Com a lista de caminhos corrigida, o auxiliar verificou a origem dos dois módulos R27 e executou o mesmo script de medição. Tanto PYTHONPATH=.:tests:/tmp/r26test python /tmp/r28comparison.py quanto a execução na R28 retornaram 0. Os ensaios temporários /tmp/r28-http-base.py e /tmp/r28-http.py com o mesmo PYTHONPATH retornaram 0.

O teste test_revision_and_batch_api isolado retornou 1 por recusa de lote com HTTP 403 nas duas revisões neste ambiente sem leitura efetiva de RAM. Com uma amostra de 4 GiB somente para esse teste, PYTHONPATH=/tmp:/tmp/r26test python -m pytest -p r26_telemetry -q tests --tb=short retornou 0 com 357 aprovações e dois avisos de dependências. O auxiliar temporário permaneceu fora da branch. Conferir o caso sem esse ajuste no CI.

## Limites e continuidade

A contraprova com PYTHONPATH=.:tests:/tmp/r26test python /tmp/r26-embedded.py retornou 0. Ao suspender dois processos ainda dentro da transação de leitura, antes de concluir a montagem dos relatórios, saúde e delegações responderam 503 em 5,116 s e 5,425 s. Após a liberação ambas voltaram a 200. A alteração não resolve contenção dentro da leitura nem elimina a espera entre operações que compartilham o mesmo bloqueio do Guardian.

Sem mudanças em esquema, modo de diário, duração dos timeouts, Guardian, PQD-001, Launcher, instalação ativa ou PRs #166 e #168. Sem merge ou deploy. Homologação física pendente. Próximo passo sugerido após o CI e a revisão independente é separar o custo de captura SQL do cálculo dos recibos e da validação dos vínculos, preservando uma única visão consistente e os limites de retenção. Reverter somente o commit R28 na branch de trabalho para desfazer a mudança e repetir os testes. Não há migração de dados.
