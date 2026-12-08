# v106 — auditoria Developer (#60 / #47 / #48)

Base consolidada: 3005ae79460f144c487afbd9b9327b531e6a834e. Origem histórica #60: c2a65333745b00ecdcf0024214d8b547f004a2f0. Comparação de blobs dos 35 caminhos históricos: 25 existentes divergentes, 10 ausentes, nenhum idêntico. A ausência não demonstra ausência funcional; a matriz anterior developer-coverage-v87.md registra a evolução seletiva v87–v94. Não reintegrar diretamente a PR histórica.

| Caminho histórico ausente | Disposição inicial |
|---|---|
| developer_controller.py | Controladores source/task/lifecycle/apps separados; comparar autoridade e comandos, não restaurar controlador monolítico. |
| developer_git.py, developer_git_security.py | Workspace, objetos Git, sandbox e controladores especializados; comparar restrições de Git e segurança. |
| developer_conflict_editor.py, ConflictEditor.tsx | developer_conflicts.py, controlador de fontes e GUI do operador; confirmar cobertura do editor e ausência de autoridade HTTP. |
| developer_multifile.py | developer_native_build.py; conferir seleção e limites de fontes. |
| developer_native_review.py | developer_human_review.py e developer_operator_gui.py; conferir identidade da revisão e confirmação humana. |
| test_developer.py, test_developer_git_security.py | Suítes especializadas atuais; mapear cenários, não duplicar automaticamente. |
| local-developer.md | Documentação histórica substituída parcialmente pela matriz v87 e guias atuais; confrontar contratos e lacunas. |

Nota: dez caminhos ausentes incluem dois testes e um documento; agrupamento da matriz não equivale a equivalência funcional. A contagem deriva da comparação de árvores; conferir classificação antes da conclusão.

R1: revisão de developer_access.py confirma que a política era verificada antes da leitura SQLite de disponibilidade, mas a checagem final verificava somente stop/generation/epoch/release. Revogação de política durante a leitura, sem mudança de epoch, podia permitir que check() retornasse normalmente. Revalidar política explícita ALLOW e identidade do diretório/banco após a leitura, sob lock do Guardian, sem ampliar autoridade nem manter o lock durante nova leitura do banco de aplicação. Seis regressões parametrizadas (execução, leitura, escrita x DENY/APPROVAL_REQUIRED). Não é garantia de atomicidade de todo efeito externo; controladores ainda precisam revalidar antes de efeitos e usar publicação autorizada. Testes locais pendentes. Não alterar schema, UI, produção ou master.

R1: 144 passed, 2 native opt-in skipped, 1 warning, 17.86s, EXIT_CODE 0. Initial command exit 4 due nonexistent test filename, corrected without code changes. R2: developer_sandbox._execute_command accepted duplicated systemctl fields and could accept completion after blocking status poll or cleanup exceeded deadline. Revalidate permission/deadline after poll, cleanup and bounded output read; require exactly four unique status fields. run_task now requires task-specific policy APPROVAL_REQUIRED throughout admission and execution, including policy changes without epoch. Nine new tests (four policy cases, five status/deadline/revocation cases); preserve service cleanup and existing isolation/limits. Test both previously skipped native fixtures with explicit NEXUS_TEST_NATIVE_DEVELOPER=1, after inspecting their scope. Not a guarantee that arbitrary external workspace writers cannot mutate source, or that untrusted unittest output certifies actual test coverage. No production deployment.
