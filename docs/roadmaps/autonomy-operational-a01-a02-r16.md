# R16 — auditoria operacional por especialista

31/12/2026, horário de Brasília. NEXUS V1.4 A01/A02. PR #167 em rascunho na branch feature/operational-autonomy-a01-a02-r1 sobre master. Base R15 b51449fc620ba4fdcbcd6129a228f56c50373cf6. SHA candidato e evidências do CI registrados na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## O que mudou

A R15 já identificava liberações e retenções. A tela de desempenho somava apenas os Dots na seleção, que exibe até 50 vínculos recentes. A R16 acrescenta ao relatório do projeto uma consulta a todas as admissões de Dots daquele ID, até o limite de 60. Agrupa por papel do especialista, sem inferir desempenho do modelo nem misturar propostas com tentativas formais. As medianas e eventos continuam limitados à seleção detalhada.

- project_evidence.py usa a mesma transação de leitura, com projects.read e agents.read. Verifica vínculos, estados, evidências disponíveis, marca de envio, medições e reservas. O consolidado inclui apenas papéis e contagens numéricas, ou um código fixo de inconsistência. Não replica objetivos, identificadores individuais, modelos, notas ou respostas.
- auditChecks.ts e delegations.ts verificam atribuição, cardinalidade, cobertura dos registros visíveis, estados, dimensões e soma dos débitos contra o saldo do projeto. Relatórios anteriores sem o campo opcional continuam legíveis. O consolidado não acompanha uma seleção individual.
- SpecialistAudit.tsx, DelegationHistory.tsx e DelegationSummary.tsx separam o consumo medido das reservas. Exibem lacunas, cancelamentos, falhas, interrupções, contagem parcial, saldo comprometido e próximos passos de conferência. Quando há divergência, a visão do projeto omite os totais conflitantes e informa o que revisar. SpecialistEvidence.tsx também orienta a revisão de transições e contadores no painel geral do especialista, usando apenas os dados já acessíveis nessa tela.
- A consulta não executa tarefas, não concede autorização, não altera o saldo, não gera reembolsos e não muda regras de admissão. As recomendações não estabelecem a causa de uma interrupção nem comprovam que um processo externo parou.

## Interpretação

| Registro | Tratamento |
|---|---|
| Contadores completos | Soma a duração e os tokens de entrada e saída, inclusive zero informado |
| Contagem parcial | Soma a duração medida. Exclui os tokens dessa chamada da soma medida e apresenta o compromisso conservador quando existe orçamento |
| Reserva aberta ou mantida após o término | Separa tempo e tokens reservados do uso medido |
| Liberação antes do envio | Conta a admissão e a liberação sem somar consumo |
| Histórico incompleto | Indica a lacuna. Uma sequência parcial não gera recibo de conclusão |
| Contradição entre fontes | Omite os grupos e orienta a conferência de admissões, vínculo, envio, medição ou saldo |

Em projetos com limites de recursos, o registro durável conserva os totais conciliados mesmo quando os eventos ou as amostras da R13 saem da janela global. Sem esses limites, o consumo cobre apenas as amostras disponíveis nas últimas 2.000 medições da instalação. A ausência de amostra não prova consumo zero. A conferência não detecta substituição simultânea e coerente de todas as fontes. O número de consultas atribuídas por projeto é limitado, mas localizar vínculos na base depende do tamanho total do histórico.

## Validação isolada

Linux e Python 3.12, workspace parcial, dados sintéticos, SQLite real e Guardian de teste. Provedor e hardware simulados. Em apps/backend com pytest temporário, saída 0 nos dois comandos.

```bash
python -m compileall -q nexus tests
python -m pytest -q tests/test_{agent_basic_admission,agents_persistence,agent_ownership,agent_planning,dot_dispatch,project_dot,project_coordination,projects,project_persistence_readiness,inference_admission,specialist_benchmark,dot_preflight,model_router_execution,agent_budget,model_router,schema,agent_usage,dot_persistent_permissions,knowledge_chunk_migration}.py --tb=short
```

304 aprovações e dois avisos de compatibilidade AnyIO/pytest e Starlette/httpx. test_project_dot.py cobre três papéis, 60 admissões com 50 em tela, leitura com PRAGMA query_only e comparação do conteúdo antes e depois, descarte de medições, zero informado, alteração de vínculo, contagem inconsistente, chamada duplicada, integridade do recibo e resposta HTTP. Em cópia temporária da interface, node_modules/.bin/tsc --noEmit e npm test com saída 0 e 37 aprovações. SpecialistAudit.test.tsx cobre contratos inválidos, seleção individual, orientação sem controles de execução e compatibilidade.

Ensaio adicional Python e Vitest, saída 0. Quinze relatórios de duas bases sintéticas passaram pelo leitor TypeScript e renderização React. Após remover as amostras temporárias de duas séries de 60 admissões, o projeto com limites manteve 330 tokens medidos de 15 chamadas completas, 15 chamadas parciais, 15 reservas retidas e 15 liberações. O projeto sem limites identificou 60 consultas sem medição disponível. Um vínculo alterado produziu aviso sem consolidado.

## Retorno e continuidade

O esquema SQLite permanece em 25. Para retornar, usar os componentes da R15 em ambiente de teste isolado, sem migração de dados. Não foram alterados Guardian, PQD-001, Launcher, instalação ativa ou ensaios externos. Sem merge, deploy ou ativação de Mission. Próxima validação recomendada em ambiente descartável autorizado com modelo real e instalador oficial. Conferir a cobertura de medições no desktop durante interrupção e retomada e medir o custo da leitura em histórico longo.
