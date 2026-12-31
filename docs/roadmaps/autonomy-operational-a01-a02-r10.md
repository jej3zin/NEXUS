# R10 — propriedade e recuperação da fila de especialistas

31/12/2026, Brasília. NEXUS, A01/A02, PR #167, feature/operational-autonomy-a01-a02-r1. Base R9 d010c4b494357d74d53ce423247207c236a8de93. PR #166 preservada em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0. SHA e resultados do CI registrados na PR.

## Decisão e operação

A inicialização da R9 interrompia inclusive tarefas de um executor vivo. A R10 usa uma trava de sistema por tarefa na fila de especialistas. A reserva de um Dot começa na transação que o enfileira. Uma tarefa comum ganha responsável ao passar de queued a running. A instância responsável mantém o descritor até a transição final, pausa, cancelamento ou encerramento. A tarefa continua sujeita a todas as verificações do Guardian, perfil, vínculo e admissão de inferência. A trava não concede autorização.

A abertura de AgentTasks, a admissão de novo trabalho e a chamada interna recover_abandoned verificam sob BEGIN IMMEDIATE as tarefas em execução, em parada ou em pausa solicitada e os Dots em fila ou pausados. Uma trava ocupada preserva a tarefa. Se a aquisição exclusiva for possível, a tarefa sem dono é registrada como interrompida e sem resultado, usando a auditoria SQLite existente. Tarefas comuns em fila ou pausadas ficam intactas. O backend libera suas travas ao encerrar. Um executor que termina sem conseguir registrar a falha também deve liberar sua reserva.

Não há repetição, aceitação, publicação nem reativação automática. Se todos os executores restantes estiverem ociosos, a reconciliação aguarda a próxima verificação. Não há varredura periódica nova. Uma tarefa bloqueada com processo vivo mantém a reserva. Pausa, cancelamento e parada por controle independente continuam disponíveis.

## Ensaios isolados

- Antes da correção, três cenários em processos separados reproduziram a interrupção de trabalho vivo. Depois, a segunda instância preservou a tarefa e o Dot em fila, não conseguiu publicar em nome do dono e executou uma tarefa independente. O dono pôde concluir, ou teve a publicação recusada após cancelamento.
- Encerramento forçado apenas do processo filho descartável. O processo sobrevivente recuperou duas tarefas sem resultado, com uma interrupção por identidade. Verificação repetida recuperou zero.
- Cobertura adicional de Dot em execução, controle de pausa e desativação, fechamento explícito e retomada por nova admissão, falhas de escrita na reserva e na finalização, alias de caminho e substituição do arquivo de trava. Os testes de reinício agora encerram explicitamente a instância anterior para distinguir fechamento de leitura concorrente.
- Linux, Python 3.12. Compilação de oito arquivos Python e suíte local com código de saída 0. 155 testes aprovados, um aviso de compatibilidade AnyIO/pytest. Na cópia parcial foram recuperados módulos ausentes do SHA R9 antes da rodada final. Inferência e RAM simuladas nos testes correspondentes. Em apps/backend com as dependências de teste disponíveis:

```sh
python -m pytest -q tests/test_agent_ownership.py tests/test_agent_planning.py tests/test_dot_dispatch.py tests/test_project_dot.py tests/test_project_coordination.py tests/test_projects.py tests/test_project_persistence_readiness.py tests/test_inference_admission.py
```

## Limites e continuidade

Requer versões compatíveis de todos os executores e banco local com diretório privado e travas de arquivo funcionais. Um processo R9 não reconhece a propriedade da R10. O nome da trava usa o caminho canônico do banco e o resumo do identificador da tarefa. Não compartilhar o banco por hard links, entre máquinas ou por cópias independentes. Não apagar travas durante execução. Em POSIX o responsável remove o arquivo temporário vazio ao liberar a trava. No Windows arquivos vazios podem permanecer. Sem homologação Windows.

Sem migração, alteração do Guardian, PQD-001, Launcher ou instalação ativa. Para reverter, encerrar os executores da candidata antes de retirar o commit. O retorno à R9 reabre a limitação de concorrência. Continuar com execução supervisionada. Teste físico no EndeavourOS com modelo real, orçamento agregado por missão e reconciliação de efeitos externos continuam pendentes. A R10 não ativa Mission nem autoriza merge ou deploy.

## Revalidação do reinício

O primeiro CI da R10 em 52702084745bb914d4f879e33bfeff7f6f70be81 encontrou mais uma simulação de reinício com o proprietário ainda ativo em test_agents_persistence.py. O teste agora verifica que o observador preserva a execução e não publica resultado. Em seguida, fecha o responsável e verifica a interrupção no reinício, mantendo a recusa de execução implícita. Suíte local ampliada para 158 aprovações, com o mesmo aviso. Ensaio adicional local com oito instâncias e 50 rodadas resultou em um único responsável em cada rodada e nenhum arquivo temporário de trava restante.
