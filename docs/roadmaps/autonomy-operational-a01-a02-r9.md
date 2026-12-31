# R9 — prontidão para autonomia persistente

31/12/2026, Brasília. NEXUS, A01/A02, PR #167 em feature/operational-autonomy-a01-a02-r1. Auditoria da R8 em 025188518e289e28a10c2e6ce6cac9f8e24d8a42, oito commits à frente e nenhum atrás da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0. O commit R9 e os resultados do CI são identificados na PR.

**Decisão técnica recomendada — manter a execução supervisionada.** A candidata recupera estado de projetos após interrupção. Ativar missões recorrentes com efeitos reais ainda exige trabalho e homologação. A01/A02 identificam entregas do projeto. A0–A5 identificam níveis da arquitetura [Mission](../architecture/nexus-mission.md). Aprovar uma entrega não concede um nível de permissão.

## Achados prioritários

### 1. Reserva de inferência durante o G6 — corrigido na candidata

O caminho POST /api/v1/agents/dots/dispatch chega ao motor de planejamento com modelo, mas estava fora da seleção de rotas do middleware em um perfil gerenciado. Com reserva exclusiva temporária, o teste de admissão alcançou o manipulador simulado e recebeu 200. Isso demonstra ausência da barreira nesse caminho. Não demonstra que um modelo tenha rodado no ensaio do proprietário.

A R9 adiciona o caminho à seleção existente em apps/backend/nexus/inference_admission.py, inclusive quando há barra final. Nos testes, a reserva ativa ou o marcador remanescente devolvem 409 antes de entrar no manipulador. Uma requisição em andamento impede a aquisição exclusiva. Revogação e consulta de evidências ficam disponíveis. A identidade gerenciada do teste é simulada, com trava e marcador reais no diretório temporário. A correção não foi instalada na #166 nem no Launcher. A cobertura desta rota HTTP não certifica todos os clientes nativos e chamadas diretas a provedores.

### 2. Inicialização concorrente da fila de especialistas — bloqueio aberto

Em apps/backend/nexus/agents.py, AgentTasks.__init__ interrompe execuções e Dots pendentes ao abrir o banco. Em um ensaio isolado, uma segunda instância sobre o mesmo arquivo mudou a tarefa da primeira de running para interrupted. A tentativa de publicar pela primeira retornou falso. É uma limitação de disponibilidade e continuidade. O teste usa duas instâncias da classe no mesmo processo e uma transição sintética. Não demonstra dois Launchers ativos nem dupla inferência. A proteção para projetos formais em project_activity.py não se estende automaticamente a essa fila.

Antes de permitir vários donos, definir e comprovar propriedade exclusiva ou reserva por execução com detecção de abandono. Critérios para a próxima revisão em perfil descartável:

- Um segundo leitor não interrompe o executor vivo. Um segundo executor não publica nem assume a mesma tarefa.
- Após queda real do dono, a recuperação registra uma interrupção única. A confirmação de Dot anterior perde validade. Um estado incerto exige reconciliação antes de qualquer novo efeito.
- Parada e revogação continuam disponíveis sob contenção. O reinício de um observador não reativa a tarefa. Testar concorrência, queda, reabertura repetida e isolamento de perfis.

A R9 preserva o comportamento de recuperação da fila. Remover a interrupção de inicialização isoladamente deixaria tarefas abandonadas como ativas.

## Evidências e limites

| Área | Resultado em perfil descartável | Decisão para persistência |
| --- | --- | --- |
| Projetos e concorrência | Um processo filho reserva a única tentativa e aguarda antes da publicação. Outro processo encontra a tarefa ativa e recebe recusa ao tentar executar. | Manter a trava de projeto. |
| Queda abrupta | Encerramento forçado só do filho de teste. Duas reaberturas preservam uma interrupção, projeto pausado, tentativa consumida e ausência de resultado. | Passou para o especialista local fixo. Perda física de energia e efeitos externos seguem sem prova. |
| Guardian compartilhado | Parada e retomada por outro processo entre verificações. Uma nova instância observa a parada. O executor original perde o direito de publicar mesmo após a retomada. | Preservar a revalidação na publicação. Não infere cancelamento de uma requisição física ao modelo. |
| Dot vinculado ao projeto | Ao reabrir, Dots na fila e em execução ficam interrompidos, com histórico e sem recibo de conclusão. O vínculo antigo não autoriza retomada. | Consentimento unitário. dot_permissions_persistent.py recusa project_ref. |
| Agenda e proposta | Dois dias de uma série foram contabilizados uma vez por dia, mesmo com releitura. Sem permissão de projeto, a ocorrência vinculada não foi coletada. Salvar e reler a revisão não despachou tarefas. | agenda_scheduler.claim_due deduplica lembretes. Uma entrega de lembrete não é uma execução de missão. |
| Recursos | Existem orçamento de tentativas, admissão local, perfil de agente e reserva de inferência. | Faltam evidências de orçamento agregado por missão e descendentes, prioridade interativa e comportamento prolongado sob pressão de RAM e VRAM. |
| Continuidade dos efeitos | Há checkpoint e recibos para o fluxo formal, com retenção limitada. | Não foi demonstrada reconciliação geral de efeitos por operação, revisão e ocorrência após queda entre efeito e recibo. |

## Condições para reavaliar

1. Concluir a decisão de homologação da base e o ensaio físico previsto na [R8](autonomy-operational-a01-a02-r8.md). Seguir os marcos condicionais M0–M6 e [PQD-001](../governance/NEXUS-PQD-001.md).
2. Resolver a propriedade da fila. Antes de qualquer ativação, revisar contrato de missão, perfil, origem do gatilho, escopo, prazo, orçamento agregado, expiração, deduplicação e política de reconciliação. Reaproveitar Projects, Agenda, Agents e Guardian.
3. Testar primeiro sem efeitos externos. Repetir ocorrência, simular tarefa sem recibo, revogar escopo, esgotar orçamento, alternar perfil e comprovar ausência de atividade não autorizada. Ensaio com modelo local real, medição de memória, resistência e revisão independente continuam pendentes.

## Reproduzir e verificar

Na cópia completa da candidata, com dependências do backend já disponíveis, executar em apps/backend:

```sh
python -m pytest -q tests/test_inference_admission.py tests/test_project_persistence_readiness.py tests/test_project_coordination.py tests/test_project_dot.py
```

Cópia parcial local, Python 3.12. Antes da correção, a suíte de admissão registrou 3 falhas e 35 aprovações. Após a correção e ampliação, as quatro suítes retornaram 0 com 71 aprovações e um aviso de compatibilidade do plugin AnyIO com pytest. Compilação Python dos quatro arquivos aprovada. O teste de processos com Guardian compartilhado exige POSIX. O transporte Ollama, a disponibilidade de RAM e a identidade de admissão são simulados nos testes correspondentes. Nenhuma execução de modelo físico.

Nenhum agendador novo, migração, alteração de Guardian, PQD-001, instalação ativa ou automação. Sem merge ou deploy. Reverter o commit R9 na candidata reabriria a lacuna da reserva. Manter o bloqueio operacional até reavaliação.
