# Independência P02 — R1: consistência de evidência do Local CI

Checkpoint 2026-12-29 (BRT). Escopo: Developer/Local CI, melhoria
incremental do controlador existente, sem autorização de integração,
instalação, execução na máquina do proprietário ou mudança de autoridade.

## Base e continuidade

- Base fixa master: `f22ff27e81def5618ca5b9a7497e82228ead199c`.
- P01 R6: PR #157 draft; documentação
  `220ac43353d394e53eedadb765318e9f9e54bbc4`, runtime congelado
  `65e90722d236be95b576dda6d3c36708805f3b8e`. CI de ambas as revisões
  observada verde. Revisão independente e homologação física pendentes.
  P02 não promove, modifica nem depende do merge de P01.
- Revisados AGENTS, README, Constituição, PQD, Mission, handoff, contratos
  do monitor/executor/ciclo cognitivo, R2b (#153) e auditoria v105.
- Reutilizar `development-cycle.py`, `cognitive-cycle.py` e executor
  offline existente; não criar novo supervisor, banco, fila ou política.
  #39/#86, #60, #63, #142, #153 e #157 não alteram os três caminhos Python
  deste lote nas listas de arquivos consultadas. #142 altera o produtor
  do relatório (orçamento/telemetria), sem alterar as formas revisadas
  de conclusão; compatibilidade integrada permanece a verificar.

## P0: problema, critérios e contrato

O relatório bloqueado podia carregar artefato, erro de exportação e
falha de check simultaneamente, ou resultados após negação gráfica,
e ainda ser classificado como falha apta à revisão/correção. Prefixo
truncado de checks bem-sucedidos também era tratado como bloqueio normal.
Um relatório contraditório jamais deve servir de evidência para reparo,
lição ou validação. Não se afirma que a falha ocorreu em produção.

Critérios (contrato do produtor `validate-candidate.py` da base):

1. Preflight booleano; se houver resultado gráfico, exigir objeto com
   booleano. Preservar ausência histórica do campo gráfico.
2. Preflight efetivamente negado: somente zero checks, sem artefato ou
   erro de exportação; bloqueio de ambiente, não falha de código.
3. Check falho: sequência ordenada, termina na falha, preflight apto,
   sem artefato/erro de exportação; revisão e nova autorização continuam
   obrigatórias. Aceitar replay com código original de check não zero.
4. Exportação bloqueada: todos os checks completos e verdes, preflight
   apto, sem artefato, erro textual não vazio.
5. Sucesso: todos os checks, preflight apto, artefato de quatro campos
   exatos, verificação independente do digest, sem erro de exportação.
6. Contradição: ValueError; ciclo registra interrupção, sem reparo,
   segunda tentativa, proposta de aprendizagem ou resultado final.

## P1/P2: implementação e evidência

Caminhos: `scripts/local-ci/development-cycle.py` (classificador);
`scripts/local-ci/test_development_cycle.py` (fixture de bloqueio de
exportação alinhada ao produtor); `apps/backend/tests/test_development_report_contract.py`
(testes stdlib descobertos também pelo pytest do backend).
Blobs da base conferidos: controlador edd5674387ecef05bf026d41b658307b86dfd343,
fixture 738f2cb5a23da6bf503aa9a63d0f3597d278d729.

Comandos efetivamente executados no workspace remoto parcial (Python
3.12.16), sem rede/runtime/Guardian/systemd local:

- `python -B p02-work/baseline/apps/backend/tests/test_development_report_contract.py -v`:
  4 métodos, 18 falhas de subtestes/integração, exit 1. SHA-256 do log:
  20e94efcac6dfe4429ea15012d391eb27c4186d7c0bfa9efd3b8f9a6b40ce55e.
- Mesmo comando em `p02-work/candidate`: 4 métodos PASS, 0 falhas, exit 0.
  SHA-256 do log: da45a96837bbc745770350cebd8ac700ea16e13b405040c6ffe64aae0e12a499.
  Cenários sintéticos cobrem formas válidas (inclusive replay e campo
  gráfico omitido), 14 contradições de bloqueio, três sucessos contraditórios,
  e interrupção do ciclo antes de reparar.
- AST dos três arquivos: PASS. Blobs candidatos:
  controlador `3d05b10e84b755e82c3167089f76ce67bb19ef82`,
  fixture `439f8da100f851e563b48163bb331174c78a7702`,
  testes `57da58b577da26713305217fd50479409cb5b22a`.

## P3/P4R/P5: pendências e próximo gate

Revisão do próprio autor conferiu formas efetivamente produzidas pelo
executor e a chamada de replay em cognitive-cycle. Não é revisão
independente. Não há pytest instalado no workspace parcial; suíte
Local CI integral, backend/desktop completos, verificação nativa e
homologação no hardware alvo não foram executados aqui. CI da PR deve
ser vinculada ao head exato, sem supor que seus workflows substituem
Local CI integral. Antes de promover, revisar regressões dos relatórios
históricos, #142 e do bridge cognitivo; testar na máquina em perfil
descartável e manter revisão de autorização/Guardian.

Próxima revisão concreta: verificar recibos duráveis de tentativa antes
de qualquer nova correção e antes do resultado final inclusive em
sucesso único, bloqueio e cancelamento. Reproduzir falha e avaliar
contratos existentes antes de implementar; não introduzir retomada
automática de operação interrompida nem duplicar diário. P02 não está
concluído. O rollback da proposta ainda não integrada é abandonar
o candidato isolado; não modificar master ou release ativa.
