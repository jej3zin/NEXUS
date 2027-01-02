# Autonomia operacional A01/A02 R4 — auditoria de delegações

31/12/2026, Brasília. PR #167, feature/operational-autonomy-a01-a02-r1, base R3 19c9eaa1179e3700dc27fa0cc67ce6dc249d940d. PR #166 preservada em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0.

## Consulta local

GET /api/v1/projects/{project}/delegations exige projects.read e agents.read. O Guardian revalida a publicação. Uma transação de leitura reúne tarefas, vínculos e eventos existentes. Não altera a fila, o orçamento, o consentimento, o checkpoint nem o aceite. O Guardian mantém sua auditoria normal de acesso.

- formal mostra especialista, tarefa, tentativas, eventos retidos e fontes verificadas. claims_match_attempts compara a quantidade de eventos claimed com as tentativas. O recibo identifica a execução disponível e permanece estável após aceite. Uma cadeia inválida suprime o recibo. legacy_match indica comparação de excertos e no_handoff indica ausência de transferência.
- advisory separa cada execução Dot por UUID, papel, revisões, checkpoint original e eventos. checkpoint_matches indica se o projeto ainda corresponde à referência. A consulta confere vínculo, objetivo da fila, papel, revisão de consentimento e sequência de estados. Só uma conclusão com resultado e histórico completo recebe recibo. A proposta continua consultiva.
- receipt_sha256 é uma impressão calculada durante a leitura. Permite comparar observações guardadas pelo consumidor. Não autentica o banco nem detecta sozinha uma reescrita do resultado. A consulta omite objetivos, respostas, notas, tokens, identidade do Guardian e nome do modelo.
- Até 50 vínculos do projeto nos últimos 2.000 vínculos globais, mais recentes primeiro. window_limited sinaliza corte. Cada histórico de eventos tem retenção global de 2.000. Um sufixo válido aparece como trace_complete falso. Contradições atribuíveis entram em invalid_bindings. Registros ilegíveis sem projeto identificável ficam de fora. A consulta não reconstrói tentativas antigas já descartadas.

## Validação e continuidade

Em apps/backend, Python 3.12, PYTHONPATH=tests python -m unittest test_project_coordination test_project_dot retornou 0 com 25 testes. SQLite e Guardian reais em diretórios temporários, HTTP ASGI com transporte Ollama simulado. python -m py_compile nos cinco arquivos Python alterados retornou 0. A cópia parcial inicialmente carecia de módulos do backend, recuperados do SHA R3 antes da execução final.

Próximo passo é conferir CI do commit, revisar com o proprietário e homologar fisicamente em etapa autorizada. Sem UI nova, migração, alteração no Launcher, merge ou deploy. Para reverter, retirar o commit R4 da candidata por reversão Git.
