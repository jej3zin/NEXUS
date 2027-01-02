# Autonomia operacional — A01/A02 R3

31/12/2026. Base R2: PR #167, `caa56c83849ddfd4538cf468793ccf31227e6fcb` (Foundation e Validation aprovados). PR #166 congelada em `cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0`.

## Auditoria e contrato

Projects já possui checkpoint, decisões, orçamento e dependências verificadas. Dots já possui pré-validação de recursos, revisão descartável, consentimento explícito, vínculo de modelo/perfil/objetivo e revalidação de execução. R3 reaproveita esses mecanismos e a fila existente de agentes.

- Projetos ativos oferecem proposta apenas para tarefa de especialista pronta, dentro do orçamento e com fontes aceitas válidas. O objetivo canônico contém a tarefa, critério de aceite e identidades das fontes; não exporta notas, excertos ou objetivo integral do projeto.
- Seleção explícita de Dot textual Ollama compatível, sem Skill. Pré-validação sem fila ou inferência; consentimento por tarefa, sem autorização persistente, de sessão ou reaproveitada. Referência exata ao projeto, tarefa e checkpoint vinculada ao recibo e registro da fila.
- Revalidação da referência, objetivo, papel, estado e Guardian antes de enfileirar, iniciar e publicar. Alterações concorrentes do projeto invalidam a proposta; falha não publica resultado. A checagem na fila ocorre na mesma transação SQLite da alteração.
- Resultado consultivo separado; não consome orçamento, aceita ou conclui a tarefa de projeto, nem cria uma segunda fila. Para execução formal, permanece o fluxo existente de Projects. Nenhuma alteração de Guardian, PQD-001 ou permissões.

## Evidências

17 testes locais de unittest aprovados (6 novos de vínculo Dot e 11 de coordenação) com SQLite e Guardian reais, sem inferência. Compilação sintática Python aprovada. Teste HTTP completo com transporte de modelo simulado, teste frontend e smoke nativo de seleção sem despacho implícito acrescentados; execução integral depende do CI neste SHA. Não é homologação física.

## Pendências

Validar CI e revisar regressões. Testar modelo físico, consumo de recursos e revogação no Launcher somente após homologação da candidata congelada e com autorização separada. Não há execução automática persistente nem promoção automática do resultado. Nenhum merge, deploy ou alteração de instalação ativa.
