# NEXUS — Instruções operacionais para agentes

Aplicação: agentes de desenvolvimento, auditoria e documentação neste repositório. Este arquivo não concede autoridade ou permissões e não substitui controles técnicos, políticas do ambiente ou instruções de maior autoridade.

A [referência constitucional fundamental](CONSTITUTION.md) orienta a arquitetura, agentes e habilidades; verifique o texto vigente e não trate minutas ou traduções como autoridade.

## 1. Contexto obrigatório

- Ler o [README](README.md), a [Constituição vigente](vault/04-Decisions/Constituicao-NEXUS.md), o [handoff](docs/roadmaps/AGENT-HANDOFF.md) e a documentação canônica necessária. Priorizar PQD-001 e Mission da revisão candidata, se presentes; snapshots em `docs/roadmaps/continuity-snapshots/v1` são referências históricas.
- Confirmar projeto, objetivo autorizado, base, branch, SHA, estado do workspace, requisitos e evidências. Uma PR aberta, fechada ou integrada não prova implementação completa. Não carregar o Vault pessoal indiscriminadamente.
- Comunicar em português brasileiro. O proprietário aprova direção, design, decisões e homologação. Executar comandos rotineiros autorizados sem interrupções desnecessárias; pedir autorização quando necessária.

## 2. Restrições permanentes

- NEXUS offline por padrão. Rede, transferência de dados e serviços externos exigem autorização específica. Agentes em nuvem não recebem acesso automático a conteúdo privado. Não ler, registrar ou enviar credenciais, histórico privado, dados sensíveis ou arquivos fora do escopo.
- Preservar Guardian independente, menor privilégio, sandbox, limites, cancelamento e falha segura. Não contornar controles, ampliar permissões, modificar políticas protegidas ou autoaprovar mudanças. Respeitar revogação e parada.
- Não alterar release ativa, banco de produção, configurações globais, serviços ou ensaios em andamento. Instalação de dependências, comandos privilegiados, publicação, merge/deploy e operações destrutivas exigem autorização aplicável.
- Priorizar estabilização e independência da V1. Não abrir frentes conceituais, duplicar módulos, restaurar legado indiscriminadamente ou antecipar V2–V4 sem decisão. Reconciliar funcionalidades e dependências existentes antes de implementar.
- Preferir mudanças pequenas, rastreáveis, reversíveis e adequadas ao hardware local; preservar identidade e design oficial, segurança, privacidade e recuperação.

## 3. Execução e qualidade

Seguir [PQD-001](docs/governance/NEXUS-PQD-001.md): planejar critérios → implementar em workspace/branch isolados → validar → auditar → corrigir e otimizar → revalidar → homologação independente → merge autorizado → validar pós-merge.

Executar somente comandos e testes permitidos no ambiente disponível; verificar código de saída, logs e artefatos. Vincular evidências ao SHA exato e distinguir teste real, simulação, estimativa e teste não executado. Não fabricar resultados ou apresentar porcentagens como prova.

## 4. Documentação

Consulte o [guia de papéis de agentes](docs/agents/README.md), o [catálogo editorial de habilidades](docs/skills/README.md) e o [índice de arquitetura](docs/architecture/README.md). Papéis, categorias e modelos editoriais não concedem permissões e não substituem os contratos existentes.

Aplicar o [padrão editorial proposto](docs/editorial/standard.md) aos documentos novos ou revisados. Escrever instruções normativas, não diálogos. Separar apresentação pública, especificações, propostas, decisões e evidências. Não reescrever registros históricos como fatos atuais. A revisão constitucional em proposta não altera a autoridade vigente.

## 5. Handoff e bloqueios

Registrar conclusão ou impedimento conforme o [protocolo de handoff](docs/roadmaps/AGENT-HANDOFF.md#4-protocolo-de-handoff), preservando fontes canônicas e dados privados. Relatar alterações, SHA, evidências, limites, riscos e próxima ação. Em conflito ou ausência de autoridade, interromper a ação afetada e solicitar decisão.
