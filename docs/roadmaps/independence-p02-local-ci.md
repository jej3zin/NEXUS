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

## R2 — integridade dos recibos duráveis (29/12/2026 BRT)

R1 confirmado no head `130dcffbcb37486ccc7390662e24b1a9e79c6de4`,
PR #158 draft, master `f22ff27e81def5618ca5b9a7497e82228ead199c`:
Foundation 52518367447 PASS; validation 52518367492 PASS.

**Achado reproduzido:** antes de R2, apenas o fluxo de aprendizado
após múltiplas tentativas relia os resultados persistidos. Um recibo
alterado, excluído ou substituído podia ser usado para reparar/executar
um candidato ou concluir uma tentativa única (até um cancelamento
posterior podia produzir resultado com evidências inconsistentes).
Não há evidência de ocorrência em produção.

**Correção e critérios:** fixar SHA-256 dos bytes canônicos dos recibos
já publicados (ciclo, início, resultado de tentativa, reparo e proposta
de aprendizado). Reusar a leitura privada estrita existente e checar
conteúdo/digest antes e depois dos callbacks de confirmação, execução
e reparo, antes de publicar lição ou resultado. Conferir autorização
existente em cada fronteira; em divergência interromper o fluxo, sem
novo reparo/tentativa ou conclusão. Não mudar linhas de autoridade,
esquema, limites de tentativas, autorização por candidato, rollback,
Guardian, executor ou política de memória. Preservar recibos existentes
e arquivos de interrupção onde o contrato já os emite. Não introduzir
reexecução automática, nem alegar autenticação criptográfica de origem,
transação multi-arquivo ou defesa contra um processo host privilegiado:
é uma verificação de integridade durante o ciclo, não garantia
contra alteração posterior ao último gate ou após encerramento.

**Validação reproduzível (workspace isolado parcial; Python 3.12.16):**
- `python -B p02-r2/baseline/apps/backend/tests/test_development_receipt_integrity.py -v`:
  10 métodos, 17 falhas de métodos/subtestes, exit 1.
  SHA-256 do log: 12364b0e7645e4184849654817584f834a131563f291582f9b7d757c6eaa1e4f.
- Mesmo comando em `p02-r2/candidate`: 10/10 métodos PASS, exit 0.
  SHA-256: 6d8963ca4d1d6db398d6a19ebd22f8d35ba92d203ff0ad3adefea4f93a42b7a8.
  Inclui bytes alterados, remoção, link simbólico, cancelamento,
  início/ciclo/resultado/reparo inconsistentes, alteração durante
  execução e após callback de reparo, casos válidos e autorização
  das duas tentativas; apenas adapters sintéticos.
- `python -B p02-r2/candidate/apps/backend/tests/test_development_report_contract.py -v`:
  regressão R1 4/4 PASS, exit 0.
  SHA-256: df7efae780f9999329143f67f37e24c8460e8189608b26b88d990ac287a4e321.
- AST dos quatro Python locais: PASS. Blobs novos verificados:
  controlador `bbbd6dd3acf95bdd50baf1681889dd962ad05a0a`, testes
  `8c6da6bf3b1e05e1cb49e5fd1b491b13153ff0c1`.

**Auditoria do autor:** consumidores em cognitive-cycle reutilizam
run_cycle e o mesmo schema de evidência; as condições de autorização
continuam explícitas. Leitura adicional é limitada pelo número máximo
existente de tentativas e pelo tamanho de relatório. Não medido
benchmark de recursos. A suíte pytest integral não foi executada aqui
(ambiente parcial, pytest ausente); CI do novo SHA, revisão independente,
compatibilidade integrada #142/#153 e homologação real no Launcher
continuam pendentes. Sem merge/deploy. Próximo gate: após CI, confrontar
requisitos P02 e contratos de auditoria/recuperação do bridge cognitivo,
preparar protocolo físico reproduzível e resolver somente lacunas
demonstradas. Não declarar P02 concluído pela CI.

---

## R3 — encerramento técnico e protocolo de homologação (29/12/2026 BRT)

Runtime congelado: `4d6cd5c9d73664fb940e8aae021ad67fc15b4c40`.
PR #158 aberta, draft; base `f22ff27e81def5618ca5b9a7497e82228ead199c`.
CI do SHA exato: Foundation 52521109861 e validation 52521109863
completed/success. Jobs backend/desktop (Foundation), backend/frontend
(validation) PASS; smoke nativo de UI/IPC em runner GitHub PASS, não
homologação nativa do Local CI no Launcher. Log job 162490485803:
4218 passed, 37 skipped, 2 warnings, 1299 subtests passed, 374.18s.
Confirmados no log os 10 métodos R2 e 4 R1 aprovados. Reviews e threads
vazios na consulta; a auditoria a seguir é do autor, não independente.

| Capacidade P02 | Evidência disponível | Gate restante |
|---|---|---|
| Inventário/diagnóstico/proposta de patch restritos | Auditoria v107 R1–R5 e testes Developer existentes | Revisão independente do candidato integrado |
| Materialização local de árvore exata, sem rede, escopo e revisão | cognitive-cycle, test_cognitive_fullstack e evidência histórica R2a/R2b #153 | Revalidar no SHA congelado |
| Execução isolada com aprovação e limite de tentativas | development-cycle, validate-candidate, supervisor e políticas atuais | Ensaio real de Local CI e revogação |
| Classificação coerente de sucesso, falha e bloqueio | R1: reprodução de 18 falhas, regressões PASS local e CI | Suíte Local CI integral e execução real |
| Recibos íntegros antes de reparo, nova tentativa e finalização | R2: reprodução de 17 falhas, 10/10 métodos PASS local e CI | Conferência independente e fluxo real |
| Nova validação após correção, artefato separado, revisão humana | Bridge cognitivo, verificação de digest/tipo, CI e evidências históricas | Repetir ciclo controlado em perfil descartável |
| Aprendizado como proposta, não permissão ou causalidade | Lição pendente, functional bridge e revisão separada | Aprendizado contínuo pertence ao P03 |
| Promoção, rollback, continuidade e desempenho | Nenhuma promoção pela candidata; contratos existentes | PQD P5–P8 e pilares P04/P05/P08 |

### Compatibilidade revisada

- #153 está fechada e merged; a comparação de seu head
  `53e592e4e3fd0e16bcab109e33dae513f344f444` com master fixado
  confirma ancestralidade (ahead 34, behind 0). Seus sete caminhos
  não sobrepõem os três de R2. Testes do bridge no próprio candidato
  participam do backend CI. Não repetir a integração histórica.
- #142 permanece aberta; head
  `7eb5b61b8a02c95409f47911b66d3cdbfe917233`. Seus quatro caminhos
  são supervisor, teste do supervisor, teste de orçamento e
  validate-candidate. Produtor conserva formas de preflight, checks,
  artifact e export_error; adiciona telemetria de tarefas antes/depois
  do smoke. R1 não proíbe metadados extras no relatório/preflight e R2
  não muda o produtor; compatibilidade por leitura de contrato, não
  teste integrado. Não mesclar #142 incidentalmente.
- O bridge funcional relê result/candidate/manifest, cada resultado e
  relatório executor, reclassifica, revalida artefato e árvore exata,
  e revalida antes da publicação funcional. A política de aprendizado
  continua independente. audit-cognitive-cycle.py exige código
  protegido idêntico ao do ciclo histórico; o development-cycle
  alterado por R1/R2 não deve ser usado para simular uma auditoria de
  V100. Preservar o checkout histórico para tais evidências;
  não relaxar o comparador de manifestos.
- Sem achado de incompatibilidade concreta por essa leitura. A CI não
  executa disco/Guardian/systemd do proprietário nem todo Local CI
  de scripts/local-ci; não anunciar resistência ou independência
  total com base nos testes de aplicação.

### Aceite físico reproduzível (preparado, não executado)

1. Revisor distinto do autor confirma SHA/base, diff e critérios PQD,
   resultado dos testes, proteção de contexto, Guardian, privilégios,
   cancelamento, limite de tentativas e retenção dos recibos.
2. Operador autorizado prepara checkout descartável do runtime acima,
   sem instalação ativa, Vault pessoal, HDs, credenciais ou serviços
   de produção. Confirma HEAD e worktree limpo. Perfil de teste
   descartável, usuário normal, sandbox real, caches e toolchain
   previamente instalados/revisados; egress bloqueado, modelo local
   já instalado e digest integral conferido. Confirmar folga de
   SSD/RAM e limites de serviços antes de iniciar; ausência de
   pré-requisito significa bloqueio, nunca baixar/instalar ou alterar
   limites automaticamente. Não iniciar se houver outro ensaio ativo.
3. Em checkout isolado já provisionado, sem flags live herdadas,
   executar de apps/backend:
   ```sh
   .venv/bin/python -m pytest -q tests/test_development_report_contract.py tests/test_development_receipt_integrity.py tests/test_cognitive_fullstack.py tests/test_developer_access.py tests/test_developer_cognition.py ../../scripts/local-ci/test_development_cycle.py
   .venv/bin/python -m pytest -q ../../scripts/local-ci
   .venv/bin/python -m pytest -q
   ```
   Registrar exit codes e contagem de skips. Testes live opt-in devem
   permanecer desabilitados nesse lote. Nunca executar na instalação ativa.
4. Para o ensaio diagnóstico físico, somente após aceite da revisão
   e autorização específica, reutilizar o teste existente
   test_live_cognitive_fullstack (fixture profile cria estado e
   Guardian descartáveis). Preparar caminho privado canônico 0700
   NEXUS_FULLSTACK_STATE com offline-bundle revisado pelo mecanismo
   já existente; nenhum download automático. NEXUS_TRUSTED_SHA deve
   ser exatamente o runtime congelado, NEXUS_LIVE_MODEL e
   NEXUS_LIVE_DIGEST devem identificar o modelo local confirmado.
   Em terminal interativo normal, a partir de apps/backend:
   ```sh
   env -u NEXUS_TEST_LIVE_FUNCTIONAL_LEARNING -u NEXUS_TEST_LIVE_EXPERIENCE_REUSE -u NEXUS_TEST_LIVE_EVALUATION \
     NEXUS_TRUSTED_SHA=4d6cd5c9d73664fb940e8aae021ad67fc15b4c40 \
     NEXUS_TEST_LIVE_FULLSTACK=1 NEXUS_TEST_LIVE_DIAGNOSTIC=1 \
     .venv/bin/python -m pytest -s -q tests/test_cognitive_fullstack.py::test_live_cognitive_fullstack
   ```
   As três variáveis de ambiente relativas a estado/modelo/digest
   acima devem estar definidas antes, sem credenciais. O operador
   revisa cada confirmação YES individualmente; ausência de
   autorização encerra. Não responder automaticamente.
5. Critério positivo: defeito sintético controlado, primeiro check
   falho de frontend, diagnóstico vinculado ao relatório, patch
   exato, segunda tentativa autorizada, todos os checks completos,
   artefato confirmado, cadeia de recibos consistente, lição pendente
   sem escrita de memória/integração. Preservar SHA de runtime, seed,
   candidato, relatório, controlador, artefato e logs sanitizados.
   Uma recusa, falta de recursos, resposta inválida ou erro do
   executor deve ser registrada como bloqueio ou falha; não como PASS.
6. Critério negativo: na suíte descartável conferir adulteração,
   remoção e symlink de recibo, revogação/cancelamento, ausência de
   segundo efeito e resultado final incoerente. Exercitar revogação
   real durante validação apenas com controles oficiais da instância
   descartável, em ensaio separado autorizado; não manipular estado
   ativo nem desabilitar proteção. Se não for possível, marcar não testado.
   Registrar CPU/RAM/SSD, duração e eventuais pressões reais, não
   assumir desempenho histórico. Preservar evidências e não remover
   arquivos automaticamente. Repetição em outro SHA exige rever gates.
7. Revisão independente e aceite humano ao final; rollback da
   candidata não promovida é abandono isolado. Não mesclar ou instalar.

**Estado:** P02 R1/R2 implementados, CI verde no runtime congelado,
protocolo preparado; sem testes locais novos ou execução física nesta
rodada. P02 ainda não homologado e não constitui autonomia irrestrita.
P01 também aguarda sua homologação independente. P03 pode avançar em
candidata isolada sem integrar P01/P02. P04–P08 seguem pendentes.
Estimativa global histórica (64%) não recalculada. Próxima tarefa:
inventariar aprendizado funcional e propostas/evidência/revisão já
existentes; localizar lacuna reproduzível sem duplicar memória ou
ampliar autoridade. P03 não pode promover lições pendentes.
