# Autonomia operacional — A01/A02 R1

Registro em 31/12/2026. Base congelada: PR #166, `cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0`.
Autorização do proprietário: desenvolvimento paralelo isolado, sem merge, deploy, alteração do Launcher, Guardian/PQD-001 ou interferência na resistência. A denominação V1.4 Autonomia Operacional é de trabalho; a numeração histórica v1.4 de cognição permanece intacta. A arquitetura Mission prevê implementação operacional após homologação da base; esta revisão prepara componentes passivos reutilizáveis, sem ativar Mission, scheduler ou execução persistente.

## Auditoria antes de implementar

| Capacidade | Evidência de código na base | Lacuna |
|---|---|---|
| Projetos e tarefas | projects.py / projects_api.py | DAG, checkpoints HMAC de recuperação, revisão e orçamento existentes. Faltava um resumo de decisões a partir do estado canônico e vincular o lote selecionado à revisão lida. |
| Planner | project_planning.py | Proposta assistida e revisada, seleção local de modelo. Não duplicar. |
| Especialistas | agents.py / agent_controls.py / projects.py | advisory local fixo, repasse limitado de dependências aceitas, ticket de disponibilidade e perfil. Não equivale à inferência livre entre Dots. |
| Dots | dot_preflight.py / dot_dispatch.py / dot_permissions_persistent.py / agents_api.py | Prévia, consentimento específico, revogação e binding. Não ampliar grants nem converter repasse em consentimento. |
| Autonomia e Mission | autonomy_preview.py / docs/architecture/nexus-mission.md | Revisões de propostas; missão persistente e execução recorrente ainda não homologadas. |

## Entrega

A01: GET de projeto deriva visão de coordenação no mesmo snapshot SQLite do checkpoint. Lista tarefa manual, revisão, dependência, orçamento, inatividade, execução registrada ou bloqueio. Seleciona até três candidatas independentes dentro do orçamento para revisão. Interface prepara seleção sem rodar o lote. POST batch recebe checkpoint opcional (compatibilidade com clientes antigos); quando informado, divergência rejeita antes de reivindicar tarefa. O desktop atualizado sempre envia o checkpoint recebido ao preparar a execução. Reaproveita controle de revisão, tickets, lease e confirmação.

A02: mostra especialista previsto e referências de outros especialistas aceitas para dependências diretas de tarefas candidatas, reutilizando accepted_agent_inputs. Não inclui excertos adicionais nem concede autorização. Disponibilidade, recursos, contratos e Guardian continuam verificados pelo executor. Não inicia Dots, não cria filas nem altera permissões. Não afirma conclusão da coordenação autônoma plena.

## Evidência

- Teste local `python -m unittest discover -s tests -p test_project_coordination.py -v` em apps/backend, com dependências Python individuais conferidas contra a base. Resultado: 4 testes aprovados (SQLite e Guardian reais; RAM simulada para execução advisory sem inferência).
- Caso HTTP adicional em test_projects_api.py. CI completo e testes frontend/Rust pendentes no momento da criação do commit.
- Sincronização do checkpoint é proteção contra estado desatualizado, não credencial. Existe compatibilidade com clientes antigos que não enviam o campo. A visão é observação de snapshot e pode ficar antiga; não certifica disponibilidade ou recursos futuros.
- Nenhum teste no Launcher, inferência real, mudança de schema ou alteração de instalação.

## Próximos passos

Validar CI no SHA exato. Testar integração visual e revisão de lote no desktop isolado. Revisar o contrato de delegação limitada para Dots com autorização específica e receipts, reutilizando os mecanismos existentes. Planejar cadência e persistência Mission somente conforme os gates da base e o PQD-001. Nenhuma integração antes de aceite independente e autorização explícita.
