# NEXUS Agents — v0.5.0

**Estado na revisão de origem:** implementação inicial descrita; CI e smoke test nativo pendentes. Referência histórica, não certificação do runtime atual.

## Objetivo e escopo

Organizar tarefas tipadas de agentes com ciclo de vida explícito, filas limitadas, separação planner/executor, autorização Guardian e auditoria. Persistência do estado, cancelamento e testes de regressão são requisitos antes de merge.

## Implementação registrada

- Fila persistente limitada, execução e cancelamento explícitos.
- Tarefas interrompidas após reinicialização.
- Verificações do Guardian e painel no desktop nativo.
- Papéis com respostas consultivas determinísticas; não são planos gerados por LLM.

## Limites e validação

Sem execução arbitrária de ferramentas ou acesso externo até validação do isolamento e das aprovações de escopo. A implementação descrita não possui scheduler autônomo, ferramentas externas ou execução genérica. Pressupõe um único processo de backend. CI e validação smoke nativa permanecem pendentes na revisão de origem.

## Referências

- [Texto original fixado na revisão de origem](https://github.com/jej3zin/NEXUS/blob/2a2fa22c2211a190b50796f6d143097be53f4999/docs/architecture/agents-v0.5.md).
- [Guia de papéis de agentes](../agents/README.md) e [planejamento v1.3](strategic-planning-v1.3.md) para contexto, sem substituir esta revisão histórica.
