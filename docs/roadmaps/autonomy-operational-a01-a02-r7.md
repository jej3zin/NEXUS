# Autonomia operacional A01/A02 R7 — recomendações de recuperação

31/12/2026, Brasília. PR #167, feature/operational-autonomy-a01-a02-r1, base R6 7621a1e2fd823d24eb1004995aff898854c8bde5. PR #166 preservada.

## Uso e limites

Em Projetos, abra o projeto e consulte Recuperação operacional. A seção aparece quando há uma orientação relevante. Atualizar recomendações relê o projeto, histórico e lista pelos controles existentes e limpa a seleção de lote. Na auditoria de Projetos e em Tarefas do especialista, falhas consultivas aparecem no histórico do Dot vinculado, quando disponível.

- Divergência de checkpoint, repasse inválido, orçamento esgotado e dependências pendentes de uma tarefa com falha exigem conferência humana. Projetos pausados orientam a avaliar a retomada quando há recibo e nenhuma intervenção prioritária.
- Entregas manuais prontas e resultados aguardando aceite pedem revisão. A avaliação de nova tentativa exige decisão compatível da coordenação, recibo presente, orçamento, dependências aceitas e executor livre. Autorizar a tentativa devolve a tarefa ao estado pendente. A execução é separada.
- Os dados refletem a última leitura. O painel confere formato e consistência, sem validar a autenticidade de recibos. A validação definitiva pertence ao backend e ao Guardian na ação confirmada. Nenhuma recomendação envia comando, concede permissão ou contém recibo de autorização. Um Dot exige novo consentimento.
- Se a consulta de auditoria do projeto atual falhar ou indicar checkpoint diferente, as recomendações são ocultadas até a releitura do projeto. Falhas tardias de outras seleções são descartadas. A interface não monitora mudanças externas continuamente.

## Validação e continuidade

Cópia isolada, Node 24. TypeScript estrito nos módulos do painel, Vitest (22 testes, oito novos), Vite e python -m py_compile smoke_native.py retornaram 0. Corrigida inferência de tipo literal na fixture antes da validação final. React em jsdom com ponte simulada confirmou troca de projeto durante leitura, ocultação por erro, recuperação por atualização e chamadas apenas de leitura. Smoke nativo ampliado para verificar retomada, revisão manual, atualização sem alterações e descarte após divergência.

Conferir CI no SHA da revisão. Homologação física posterior depende de autorização. Sem alteração de Guardian, PQD-001, Launcher, backend ou instalação ativa. Reversão via Git do commit R7. Sem merge ou deploy.
