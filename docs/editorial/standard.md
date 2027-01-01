# Padrão editorial do NEXUS — proposta

Objetivo: documentação institucional clara, autônoma e rastreável, adequada a usuários, colaboradores e agentes. O conteúdo deve ser compreensível sem acesso a conversas anteriores.

## Classes de documentos

| Classe | Público e estrutura |
| --- | --- |
| Apresentação | Usuários: finalidade, diferenciais, capacidades, limites, como começar e links. |
| Wiki e guia | Usuários: objetivo, requisitos, passos, resultados e solução de problemas. |
| Especificação | Desenvolvedores: escopo, contratos, requisitos, segurança, testes e limites. |
| Instruções para agentes | Agentes: autoridade, pré-condições, ações permitidas, proibições, validação, handoff. |
| Norma e decisão | Responsáveis: autoridade, estado, versão, efeito, princípios e procedimento de revisão. |
| Roadmap | Responsáveis: prioridades, dependências, critérios de aceite e estado verificável. |
| Evidência e checkpoint | Auditores: data, SHA, comandos, resultados, limitações e integridade. |

## Regras

1. Usar linguagem direta e institucional em português brasileiro para apresentação e guias novos; preservar identificadores, contratos, comandos e citações técnicas. Não traduzir nomes de APIs ou campos.
2. Remover saudações, diálogo, referências a conversas sem contexto e promessas não comprovadas dos documentos de onboarding. Não apagar registro histórico ou decisão para estilizar.
3. Distinguir proposta, aprovado, implementado, verificado, homologado, integrado e instalado. Esses estados não são equivalentes.
4. Manter caminhos, links relativos, âncoras, termos oficiais, versões, SHAs, datas, evidências e comandos exatos. Conferir links novos na árvore candidata; marcar links históricos vinculados à revisão de origem.
5. Não alterar normas vigentes por mera revisão de estilo. Propor mudanças constitucionais ou de política em documento separado.
6. Não incluir dados privados, segredos ou detalhes pessoais desnecessários. Não carregar ou modificar Vault pessoal em lote.
7. Preservar snapshots e checkpoints. Quando uma especificação antiga precisar atualização, referenciar sua revisão e alterar somente após conferência técnica.
8. Toda mudança deve ser pequena, revisável, testada no escopo aplicável e sem interferência na instalação ou homologação. Não alegar testes que não foram executados.

## Modelos de escrita técnica

- [Componente](templates/component.md)
- [Agente](templates/agent.md)
- [Habilidade](templates/skill.md)

Os modelos são editoriais, não schemas executáveis. O [índice técnico](../architecture/README.md) organiza fontes versionadas. A [conciliação R4](reconciliation-r4.md) identifica ambiguidades sem alterar contratos.

## Traduções

Usar português brasileiro como fonte canônica, preservar estados, comandos, identificadores e limites de autoridade, registrar a revisão da fonte e sinalizar traduções desatualizadas. Seguir a [política internacional](../i18n/README.md). Traduções são informativas e não mudam normas vigentes.

## Fluxo editorial

Inventariar → classificar → conferir fontes → reescrever documentos de entrada → checar links e afirmações → revisar especificações técnicas por domínio → obter aceite dos responsáveis. Evidência histórica é preservada e indexada, não reescrita. Consulte o [inventário](markdown-inventory.md).
