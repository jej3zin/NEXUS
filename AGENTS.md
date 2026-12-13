# AGENTS.md — NEXUS

Instruções de colaboração para Codex e demais agentes de desenvolvimento. Aplicar ao repositório sem substituir controles técnicos, autorizações do proprietário, políticas do ambiente ou instruções de maior autoridade. Estas instruções não concedem permissões.

## Antes de trabalhar

- Ler [contexto e handoff](docs/roadmaps/AGENT-HANDOFF.md), README, [Constituição](vault/04-Decisions/Constituicao-NEXUS.md) e a documentação canônica necessária ao escopo. Priorizar PQD e Mission da revisão candidata, se presentes; as cópias em docs/roadmaps/continuity-snapshots/v1 são referências históricas. Não carregar o Vault pessoal indiscriminadamente.
- Confirmar projeto, branch, SHA, base, estado do workspace, tarefa autorizada, evidências e requisitos. Não assumir que PR aberta, fechada ou merged prova implementação completa.
- Comunicar-se em português brasileiro. O proprietário define objetivos, design, decisões e homologação. Trabalhar dentro do escopo aprovado sem pedir intervenção a cada comando rotineiro permitido; solicitar aprovação quando necessária.

## Regras permanentes

- Offline por padrão no NEXUS; rede, transferência de dados e serviços externos somente sob autorização específica. Agentes em nuvem não recebem automaticamente acesso ao conteúdo privado. Não ler, registrar ou enviar credenciais, histórico privado, dados sensíveis ou arquivos fora do escopo.
- Guardian independente, menor privilégio, sandbox, limites, cancelamento e falha segura. Não contornar controles, ampliar permissões, alterar políticas protegidas ou autoaprovar mudanças. Respeitar revogação e parada.
- Não alterar release ativa, banco de produção, configurações globais, serviços ou ensaios em andamento. Não instalar dependências, executar comandos privilegiados, publicar, realizar merge/deploy ou operações destrutivas sem autorização aplicável.
- Priorizar estabilização da V1. Não abrir nova frente conceitual, duplicar módulos, restaurar código legado indiscriminadamente nem avançar a V2–V4 sem decisão. Reconciliar funcionalidades e dependências existentes antes de implementar.
- Preferir alterações pequenas, rastreáveis, reversíveis e compatíveis com hardware local; preservar design oficial, segurança, privacidade e recuperação.

## Fluxo de desenvolvimento

Planejar com critérios de aceite → implementar em workspace/branch isolados → validar → auditar → corrigir e otimizar → revalidar → apresentar para homologação independente → merge autorizado → validar pós-merge.

Executar apenas comandos e testes permitidos no ambiente disponível; verificar código de saída, logs e artefatos. Vincular evidências ao SHA exato, registrar limitações e diferenciar testes reais, simulados, não executados e estimativas. Nunca fabricar resultados. Não substituir evidência por percentual.

Ao concluir ou bloquear uma etapa, registrar checkpoint segundo [AGENT-HANDOFF.md](docs/roadmaps/AGENT-HANDOFF.md#4-protocolo-de-handoff). Preservar fontes canônicas e dados privados. Reportar alterações, resultados, riscos e próximo passo. Em caso de conflito relevante ou ausência de autoridade, parar a ação afetada e solicitar decisão.

Princípio: menos promessas, mais capacidades demonstradas.
