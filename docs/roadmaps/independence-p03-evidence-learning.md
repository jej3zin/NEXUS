# Independência P03 — R1: consentimento vinculado à evidência

Checkpoint 29/12/2026 (BRT). Pilar: aprendizado baseado em evidências,
revisão humana e proveniência. Escopo incremental em candidata
isolada, sem alteração de Guardian, política, memória ativa, autoridade,
modelos, instalação ou promoção.

## Continuidade e inventário

Base master `f22ff27e81def5618ca5b9a7497e82228ead199c`.
P01 #157 runtime congelado `65e90722d236be95b576dda6d3c36708805f3b8e`
e doc R6 `220ac43353d394e53eedadb765318e9f9e54bbc4`, CI PASS.
P02 #158 runtime congelado `4d6cd5c9d73664fb940e8aae021ad67fc15b4c40`
e doc R3 `4305c64aaaf87a13262804721fd5295e4a08c276`. R2 CI PASS,
R3 Foundation 52524881486 e validation 52524881494 PASS no SHA exato.
Ambas requerem revisão independente e homologação física; nenhuma
promoção. P03 não depende dos merges anteriores.

Reutilizar developer_learning / developer_functional_learning,
LearningStore, API/Guardian e avaliação existentes. Observação
textual (admissão de patch) não é validação funcional, nem aprovação
de memória. Evidência funcional não comprova causalidade, não
autoriza execução e precisa de revisão separada. PR #121 aberta
altera learning.py e outros módulos de memória/embeddings, nenhum
dos quatro caminhos Python aqui; compatibilidade integrada ainda a
verificar. #153 já integrada na base; não duplicar retry ou bridge.
Não reimplementar armazenamento ou ranking.

## P0 — achado e critérios antes da correção

O publicador textual calcula o digest e a linha da evidência antes
da confirmação, mas entrega a mesma referência mutável ao callback.
Uma alteração aceita pode deixar o objeto retornado por observe
diferente dos bytes persistidos (inclusive functional_validation).
O publicador funcional também calcula a linha antes da confirmação,
mas valida a observação vinculada usando o objeto mutável depois
do callback e das rechecagens.

O bridge real inclui rechecagem independente, e não há registro de
incidente na produção ou exploração por um modelo. A falha foi
reproduzida na interface Python em cenários sintéticos de callbacks.
O objetivo é proteger o contrato de identidade por construção,
não substituir a verificação do executor, Guardian ou revisão humana.

Critérios:
1. Fixar identidade pelo conteúdo canônico já validado; callback recebe
   uma cópia profunda independente daquele conteúdo.
2. Alteração nos bytes canônicos da visão de revisão ou do objeto do
   chamador, antes/depois da confirmação ou rechecagem funcional,
   interrompe com PermissionError antes de concessão/publicação.
3. Revalidar após as rechecagens e antes da escrita; verificar ligação
   textual a partir do conteúdo fixado, não de referência mutável.
4. Evidência coerente continua pendente, idempotente, sem memória
   escrita nem autoridade de execução. Recusa/revogação permanecem
   bloqueantes; sem novas permissões, tabelas ou esquemas.
5. Não alegar assinatura, proteção contra processo privilegiado/
   same-UID malicioso ou atomicidade de mutações concorrentes; o gate
   verifica a identidade canônica nos limites síncronos do contrato.

## P1/P2 — implementação e testes

Quatro caminhos modificados:
- apps/backend/nexus/developer_learning.py: helper comum de confirmação
  exata e rechecagem da identidade antes da transação textual.
- apps/backend/nexus/developer_functional_learning.py: reutiliza helper,
  revalida após recheck; linkage com o JSON pré-fixado.
- apps/backend/tests/test_developer_learning.py: dois casos com fixture
  existente (claim funcional e digest alterados pelo callback).
- apps/backend/tests/test_developer_functional_learning.py: cinco casos
  (artefato, lista aninhada, objeto original, mutação no primeiro e
  segundo recheck).

Blobs da base conferidos respectivamente:
e4983a57bc6e7254ecf909f5214f62b5bda3784a,
7d908a23f7301c57236a58598740e1c8700548d5,
e0d7940bb75dcf2adef24c84e67959777f4e2f8c,
ec83bf2eeb19ea90b356b54ad434a801192169dd.

Validação local parcial, Python 3.12.16, sem dependências instaladas:
probe stdlib `p03-r1/consent_probe.py` extrai por AST as funções reais
de publicação/validação, canonical e ALLOWED_PATHS da base/candidata,
com SQLite descartável real, autorização, identidade de modelo,
timestamps e ambiente gerenciado simulados. Não é teste da integração
real com Guardian. O probe ficou no workspace de trabalho, não é
produto ou novo controlador; regressões equivalentes adicionadas às
fixtures existentes e serão executadas pela CI.

- `python -B p03-r1/consent_probe.py p03-r1/baseline -v`:
  4 métodos, 7 falhas de subtestes, exit 1.
  Log SHA-256 775cc8a10026ed8522ae39d5a40e3914ac2ea27f4fff97425d3afa7bed47dc51.
- `python -B p03-r1/consent_probe.py p03-r1/candidate -v`:
  4/4 métodos PASS, 7 casos negativos e fluxo positivo/idempotente,
  exit 0. Log SHA-256
  a6debf9b961d3425415b37cb3350e5a703a8159974f77c727e29c9850d52c880.
  Probe SHA-256 a1d8fd489d7ffe4464895128329d179e1ddf79aba8dcdd5ecdf55a1866fef6be.
- AST dos cinco arquivos disponíveis PASS (inclui dependência
  developer_cognition.py inalterada).

Blobs candidatos:
ebd9a6a654a096212b5938d06db0b9df51074760,
57e444d56e96bf08cab84bedb09bdb99ed9cb983,
3bcfcde991406e8ea6617d6ddd9d6a95b2af8ca9,
5017d2da165786bd558c416c9f804b404381b70a.

## P3/P4R/P5 — revisão e continuidade

Revisão do autor do diff e contratos: sem alteração da policy,
aprovação por escopo, SQLite pending/review, retenção ou modelos.
O consentimento recusa mutações ao invés de aceitar duas identidades.
Não é revisão independente. Não houve benchmark, pytest no workspace
parcial, inferência real, execução Launcher, alteração de HD ou
serviço. CI da PR, testes integrais, compatibilidade #121 e
homologação física pendentes. As evidências históricas com manifestos
protegidos devem continuar verificadas no checkout correspondente,
não pelo código alterado.

Próximo gate: confirmar CI no SHA exato e revisar coerência da
leitura de experiência aprovada (approved_context / select_reuse),
incluindo snapshot SQLite, proveniência e revalidação de revogação.
Reproduzir lacuna antes de qualquer novo patch, sem ampliar escopo.
Se não houver achado concreto, consolidar critérios de P03 e
protocolo físico reaproveitando o bridge existente; não inventar
melhoria. Rollback da proposta isolada: não promover. P03 ainda não
concluído. P04–P08 pendentes.

## R2 local — leitura coerente de experiências aprovadas

29/12/2026, America/Sao_Paulo. NEXUS, PQD-001 v1.0.0, P03.
Workspace isolado `/tmp/codex-oficial-uCWEITUB/p03`, branch
`audit/p03-approved-read-local`, árvore inicial limpa. Escopo autorizado
de auditoria, correção e testes locais. Base master da PR
`f22ff27e81def5618ca5b9a7497e82228ead199c`, ponto de partida
`4935c06b15e6c138fc2e077b39de5a07b67486f4`. GitHub confirmou
rascunhos abertos com Foundation e validation concluídos com sucesso
nos respectivos HEADs, sem comentários de coordenação nas três PRs.

| PR | HEAD | Foundation | validation |
| --- | --- | --- | --- |
| #157 | 220ac43353d394e53eedadb765318e9f9e54bbc4 | 52473032285 | 52473032273 |
| #158 | 4305c64aaaf87a13262804721fd5295e4a08c276 | 52524881486 | 52524881494 |
| #159 | 4935c06b15e6c138fc2e077b39de5a07b67486f4 | 52527100330 | 52527100382 |

### Critérios e reprodução

A proposta, o vínculo textual e a memória ativa devem vir do mesmo
snapshot. Cada nova leitura deve verificar novamente identidade,
conteúdo canônico, fonte, confiança e escopo. A parada e retomada
do Guardian durante a verificação deve impedir a entrega. O reuso
explícito exige ainda perfil de modelo exato, confirmação e rechecagem
antes e depois da inferência. O recibo vincula IDs e digest do contexto.
A orientação permanece sem autoridade de execução.

Achado de consistência, impacto em disponibilidade da consulta.
Em `approved_context` o SELECT inicial terminava antes de ler o
vínculo e a memória. Com SQLite WAL descartável, uma segunda conexão
gravou conteúdo inválido na observação textual entre consultas. A
leitura viu a proposta original e o vínculo posterior, lançando
ValueError. A alteração é sintética, fora da API pública, sem incidente
observado em produção. `select_reuse` já usava BEGIN e passou.
A leitura iniciada antes da gravação pode devolver a visão anterior
consistente. A próxima deve rejeitar o vínculo inválido. A revogação
do Guardian é verificada fora desse snapshot, antes da devolução.

Correção local `1479ce91bf9557d473b0e469a1c69f343fadd4d1`,
árvore `0dbb6375e4ba2d2dcf269203cc6ebb424063cb99`.
Em `apps/backend/nexus/developer_functional_learning.py`, BEGIN
na conexão somente leitura antes da primeira consulta, fechamento
antes do check final. Em `apps/backend/tests/test_developer_functional_learning.py`,
quatro regressões parametrizadas sobre os dois leitores. Blobs Git
respectivos `b9e66720787449154a7e908f0c2ebc6550fdb3a7` e
`6af83ee28b95f883f6fbb35c2f8427ffe56bcc01`. Sem mudança de schema,
política, permissões, retenção ou controle de execução.

### Validação local

Python 3.12.16, pytest 9.2.0, Git 2.98.0, dependências disponíveis
em cache selecionadas pelo uv.lock. Bubblewrap com namespaces isolados,
sem rede, ambiente limpo, HOME e dados de teste em /tmp, checkout
e dependências somente leitura. Guardian e SQLite reais em perfil
sintético, inferência simulada. Comandos no backend com
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 e prefixo
`python -B -m pytest -q -p no:cacheprovider`.

- R1, cinco módulos abaixo sem cognitive_fullstack, exit 0, 191 passed
  em 21,04 s. R1 com novos testes, argumentos
  `tests/test_developer_functional_learning.py -k approved_read --tb=short`,
  exit 1, 1 falha em snapshot de context, 3 passed, 54 desmarcados.
- R2, argumentos
  `tests/test_developer_functional_learning.py tests/test_developer_learning.py tests/test_developer_cognition.py tests/test_developer_access.py tests/test_learning.py tests/test_cognitive_fullstack.py --tb=short -rs`.
  Primeira execução exit 1, 214 passed, 3 skipped, 38 erros no fetch
  local de fixtures do bridge. O sandbox omitira /bin. Após mapear
  /bin para /usr/bin, o caso test_full_tree_candidate_preserves_unselected_blobs
  passou isoladamente. Repetição completa exit 0, 252 passed,
  3 skipped em 33,90 s. Um aviso de depreciação Starlette/httpx.
  Skips explícitos de aceite nativo e duas sondas de precisão do modelo.
- `git diff HEAD^ HEAD --check` exit 0. Conferidos os blobs após
  o commit. Revisão própria do diff. O custo da transação de leitura
  sob contenção no modo DELETE ainda precisa de medição.

### Continuidade

O HEAD remoto da #159 continuava em R1 na segunda consulta.
R2 está local, sem push, merge, instalação, alteração de serviços
ou execução física. A #121 continua aberta e altera learning.py e
advanced_memory.py. Compatibilidade integrada pendente. Antes de
publicar, coordenar com a outra automação, conferir novamente HEAD,
base e sobreposições. Se houver divergência, revalidar em nova cópia.
Rollback por abandono da candidata isolada.

Próximo gate P03: revisão independente e CI do SHA coordenado.
Em ambiente físico descartável autorizado, reutilizar o bridge de
test_cognitive_fullstack.py com modelo local identificado, dados
sintéticos e autorização específica. Comparar pendente, rejeitada,
aprovada, perfil divergente, vínculo inválido e revogação durante
a leitura e a inferência. Conferir recibos, ausência de dados brutos
no prompt, bloqueio de efeitos, latência e contenção contra R1.
Registrar versões, digests, tempos e aceite humano. P01–P03 aguardam
homologação. P04 começa pelo inventário de backup, restauração e
recuperação em branch própria da base. P05–P08 pendentes.
