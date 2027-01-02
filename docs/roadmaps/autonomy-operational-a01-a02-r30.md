# R30 — memória e contenção nas auditorias de delegações

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02, PR #167 em rascunho, branch feature/operational-autonomy-a01-a02-r1 sobre master f22ff27e81def5618ca5b9a7497e82228ead199c. Último checkpoint R29 em 1ba4281cd507c4e330cfdd6d21a38052332392fe. Cópia parcial isolada, sem checkout Git. Arquivos editados conferidos contra a base. SHA candidato e CI registrados na PR.

## Resultado e escopo

Na R29, a consulta conservava o estado bruto do projeto e a captura dos dados até o fim da autorização, mesmo com o relatório já montado. Em apps/backend/nexus/projects.py, a R30 descarta essas duas referências locais assim que termina a validação. A autorização do Guardian ainda ocorre antes de qualquer entrega. Os campos validados do relatório continuam disponíveis. A mudança reduz a memória mantida durante a espera pela autorização. O pico ocorre antes, durante a montagem.

Em apps/backend/tests/test_project_dot.py, uma referência fraca verifica que o estado privado pode ser coletado antes da autorização. Outro teste combina 30 conclusões medidas e 30 cancelamentos antes do envio. Após perder todos os eventos dos Dots e as medições detalhadas, o projeto preservou as 60 admissões, as 30 liberações e o débito de 660 tokens e 60.000 µs. Nenhum recibo de conclusão foi apresentado sem histórico completo.

## Memória por consulta

Em apps/backend/tests/benchmark_delegation_memory.py, cada cenário usa um banco temporário novo, 60 admissões, 50 detalhes visíveis e uma janela preenchida até 2.000 eventos de projeto. Cenário completo com 60 resultados sintéticos de 4.000 caracteres cada. No incompleto, 1.970 inserções de outras tarefas acionam a retenção real e deixam dez históricos completos. As medições detalhadas são removidas. Permanecem dez recibos e o consumo consolidado das 60 conclusões. No terceiro cenário, as 60 tarefas são canceladas antes do envio, com saldo de consumo zero e nenhuma admissão disponível.

Mediana de três séries de cinco leituras por cenário e modo. O tracemalloc é iniciado em cada leitura após coleta de lixo. A amostra de memória viva é tomada na entrada da autorização final. DELETE e WAL coincidiram na precisão indicada.

| Cenário | Pico R29 e R30 (KiB) | Antes da autorização R29 (KiB) | Antes da autorização R30 (KiB) | Redução nessa etapa |
|---|---:|---:|---:|---:|
| Completo | 581,6 | 540,7 | 166,8 | 69,1% |
| Histórico incompleto | 434,8 | 425,0 | 90,2 | 78,8% |
| Reservas liberadas | 274,4 | 264,4 | 143,0 | 45,9% |

São alocações Python rastreadas desde o início da chamada. Memória residente total, alocações nativas do SQLite e memória da interface ficam fora dessa medida. A coleta de referências não garante apagamento físico dos dados nem devolução imediata de RAM ao sistema operacional.

## Contenção restante

Medições separadas do rastreamento de memória. Para cada revisão, três séries em cada combinação. Cada série inclui 20 consultas sem escritor e outras 20 com sobreposição forçada. A transação vai de BEGIN ao fechamento da conexão, um limite superior para o tempo da trava. Durante a prova de escrita, o leitor é suspenso após obter o estado do projeto e antes de capturar as demais evidências. Uma segunda conexão altera o horário de outro projeto sintético. A primeira tentativa de confirmar a escrita usa timeout zero. Se ocorrer SQLITE_BUSY, a prova libera o leitor e repete a confirmação da mesma transação com espera máxima de dois segundos. Esse ajuste existe somente no escritor de teste. A duração inclui a primeira tentativa e eventual repetição. A tabela resume as medianas das três séries R30 e o p95 de cada série calculado pela 19ª amostra ordenada.

| Diário e cenário | Transação sem escritor (ms) | Chamada sem escritor (ms) | Primeira confirmação ocupada | Confirmação mediana (ms) | Confirmação p95 (ms) |
|---|---:|---:|---:|---:|---:|
| DELETE completo | 1,746 | 5,204 | 60/60 | 3,353 | 3,707 |
| DELETE incompleto | 1,581 | 3,818 | 60/60 | 3,217 | 3,779 |
| DELETE liberadas | 1,798 | 3,871 | 60/60 | 3,241 | 4,027 |
| WAL completo | 1,876 | 5,636 | 0/60 | 0,009 | 0,017 |
| WAL incompleto | 1,618 | 3,908 | 0/60 | 0,009 | 0,010 |
| WAL liberadas | 1,835 | 3,902 | 0/60 | 0,009 | 0,010 |

A R29 apresentou a mesma contagem de primeiras tentativas ocupadas. Todas as escritas terminaram nas duas revisões. As comparações de relatórios e as verificações de integridade e chaves estrangeiras passaram. A sobreposição é deliberada. Não é uma estimativa de frequência de erros em uso normal. As durações dependem de cache, escalonamento e armazenamento local. A captura prolongada em DELETE continua podendo causar 503. Nenhuma alteração de diário foi aplicada à instalação.

## Reprodução e continuidade

Linux, Python 3.12.16 e SQLite 3.55.0, sem inferência externa. Em apps/backend, saídas finais 0.

```bash
python -m compileall -q nexus tests
PYTHONPATH=.:tests python -m unittest test_project_dot test_project_coordination test_dot_dispatch test_dot_persistent_permissions test_dot_preflight test_projects_api
PYTHONPATH=. python tests/benchmark_delegation_memory.py
```

O par de testes novos na R29 retornou 1 com uma falha de retenção do estado na autorização. Na R30 os dois passaram e a seleção ampliada teve 86 aprovações. Para a comparação, o mesmo roteiro foi executado três vezes com os módulos de cada revisão, alternando a ordem por série. Uma verificação prévia da origem dos módulos retornou 1 porque o diretório atual tinha prioridade. A execução da base em /tmp/r30base conferiu o caminho antes de medir. Os comandos temporários PYTHONPATH=.:tests python /tmp/r30compare.py e python /tmp/r30stats.py retornaram 0. O primeiro verificou mais 120 consultas por cenário e modo, com relatórios iguais aos da R29 no mesmo banco antes e depois da série. Entre a 20ª e a 120ª leituras, a variação de memória rastreada após coleta ficou entre 32 e 6.364 bytes. Esse intervalo curto não exclui crescimento em uso prolongado.

Sem mudança de política do Guardian, PQD-001, esquema, Launcher, instalação ativa ou PRs #166 e #168. Sem merge ou deploy. A homologação física permanece pendente. Próximo passo sugerido após CI e revisão independente é isolar o custo da conferência de reservas liberadas dentro da transação, mantendo a consistência dos saldos e as regras de admissão. Para desfazer a etapa, reverter apenas o commit R30 na branch de trabalho e repetir os testes. Não há migração de dados.
