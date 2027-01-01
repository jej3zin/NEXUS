# Workspace e operações locais

**Referência editorial:** revisão `891c3ccb5ba87985ef3736e2f2b1f43e87ffbdc3`. Organiza funções de trabalho, agenda e manutenção da Foundation. Não autoriza instalação, alteração de serviços, exclusão ou execução de testes na máquina ativa.

## Serviços do ecossistema

O [Ecossistema de Aplicativos](../ECOSYSTEM.md) define planejamento aprovado para Workspace, Agenda & Planner, Maintenance, Web Intelligence e Monitor. A visão integrada não equivale à entrega de todos os recursos previstos.

| Fonte | Capacidade descrita | Limite |
| --- | --- | --- |
| [Workspace v1.15](workspace-v1.15.md) | Notas Markdown, tabelas tipadas, decisões no SQLite, vínculos, revisões e intercâmbio supervisionado com vault gerenciado. | Implementação descrita não significa todos os testes aprovados. Sem edição de terceiros, colaboração entre instalações ou diretórios arbitrários. Monitor opt-in e somente leitura; nada é sobrescrito automaticamente. |
| [Agenda v1.16](agenda-scheduler-v1.16.md) | Eventos civis de dia inteiro, séries diárias/semanais, fuso IANA, exportação/importação limitada de ICS, lembretes e vínculo de projeto/tarefa. | Vínculo não agenda execução. A reserva anterior ao aviso pode não aparecer se o app encerrar; histórico de disparo não atesta exibição. Avisos de sessão devem ser reativados após restart/stop, conforme contrato. |
| [Agenda legada v104](legacy-agenda-v104.md) | Importador de snapshot SQLite e arquivo inerte histórico, reconciliação parcial com a origem. | Não transformar registros arquivados em eventos atuais ou ativar notificações. Resultados sintéticos e systemctl simulado não validam dados reais ou serviços. |
| [Maintenance v1.17](maintenance-v1.17.md) | Integridade SQLite, prévia e cópias gerenciadas, relatório, observação de recursos e plano de atualização/recuperação. | Quick check não certifica todo o estado; estimativa SQLite não cobre Vault e configurações. Observador inicial não é segundo serviço nem efetua correção automática. |
| [Self-Maintenance v1.0.1](self-maintenance-v1.0.1.md) | Preview e apply confirmado de arquivos elegíveis sob logs/cache/tmp; limites por execução. | Não equivale a limpeza do SO, VACUUM, exclusão de backups/origens ou execução periódica automática. |
| [Managed close V119](managed-close-v119.md) | Fechamento explícito gerenciado mediante contexto comprovado e stop fixo das unidades. | Crash, kill, logout e instância não gerenciada são cenários distintos; submissão do stop não prova encerramento físico. |
| [Beta v0.9](beta-v0.9.md) | Procedimento local de backup consistente usando API SQLite, verificação e restauração isolada. | Backup contém dados privados, não tokens, Vault ou todos os recursos externos. Smoke não testa modelo Ollama real, NVIDIA ou desempenho. |

## Persistência e recuperação

Identificar armazenamento canônico, arquivos derivados, estado do perfil e cópias externas. Não copiar indiscriminadamente um banco ativo nem misturar dados de perfis. Backup deve ser verificável e restauração isolada testada. No Workspace, arquivos externos jamais devem ser sobrescritos silenciosamente; conflitos de revisão exigem reconciliação.

O plano de atualização e referências locais de Git não são autorização nem prova de autenticidade do pacote. Confirme base, SHA, origem, estado das evidências, Guardian e PQD-001 antes de qualquer mudança autorizada.

## Continuidade e escopo

Consultar [guia de instalação e recuperação](../guides/mvp-installation-recovery.md), [Constituição vigente](../../vault/04-Decisions/Constituicao-NEXUS.md), [PQD-001](../governance/NEXUS-PQD-001.md) e [índice de arquitetura](README.md). Não interferir nos ensaios ou release ativa.
