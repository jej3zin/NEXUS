# NEXUS MVP — instalação e recuperação (candidata)

Status: preparação de release. Não é anúncio da v1.0.0. As PRs #10 e #11 precisam estar mescladas e validadas antes da publicação.

## Requisitos e instalação a partir de código revisado

Linux, Python 3.12+, uv, Node.js 22, npm, Rust/Cargo, bibliotecas de desenvolvimento do Tauri 2 e Ollama local. Instale os pré-requisitos pelo gerenciador de pacotes da distribuição seguindo a documentação oficial. Não execute instaladores remotos como root. A preparação pode requerer rede autorizada; a operação cotidiana deve ser local.

A partir da raiz de uma revisão aprovada, com os três lockfiles versionados:

```sh
python3 scripts/release/release_preflight.py
cd apps/backend
uv sync --locked
uv run pytest -v
cd ../desktop
npm ci
npm test
npm run build
cargo check --locked --manifest-path src-tauri/Cargo.toml
cargo test --locked --manifest-path src-tauri/Cargo.toml chat_stream::tests::
npm run tauri -- build --no-bundle
```

Não substitua `--locked` ou `npm ci` por resolução livre para contornar uma falha de release. Validar também o build nativo, as dependências de sistema e o lock do Cargo após a compilação. Os três lockfiles estão versionados e a versão candidata está sincronizada em 1.0.0 nos quatro manifests. O preflight deve falhar se esses arquivos estiverem ausentes ou inconsistentes. Isso não equivale a uma release publicada.

## Operação local a partir do código (não gerenciada)

Não misture esta modalidade com a instalação gerenciada descrita abaixo. Ambas usam a porta 8765; encerre explicitamente uma antes de iniciar a outra. Não mate processos alheios para liberar portas.

Terminal 1, em apps/backend: `uv run uvicorn nexus.main:app --host 127.0.0.1 --port 8765`. Terminal 2, em apps/desktop: iniciar o binário compilado em src-tauri/target/release/nexus-desktop. Inicie Ollama localmente para chat; não exponha portas à rede. O token local é criado pelo backend: nunca copie para logs ou repositório.

Para habilitar apenas o backend de checkout no próximo login, use `bash scripts/install-autostart.sh --enable-standalone` como usuário normal. O instalador recusa instalações gerenciadas e unidades conflitantes, preserva o legado e não inicia serviços. Confira a porta 8765 antes de iniciar manualmente. A inicialização do desktop em conjunto pertence ao controlador gerenciado; não está certificada por este instalador.

## Backup, atualização e rollback
Encerre processos NEXUS antes da troca de versão. Mantenha a revisão anterior e um snapshot consistente em diretório privado (modo 0700). O SQLite padrão está em `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db`. Na base Beta atual, a ferramenta `uv run python -m nexus.database_backup ORIGEM DESTINO` cria um snapshot verificado em um arquivo novo, sem sobrescrever existentes. Teste a restauração em um diretório XDG separado antes de promover uma atualização. Preserve também vault e configurações necessários separadamente; não inclua credenciais em artefatos de distribuição. A cópia preserva a versão do snapshot. A migração é executada ao iniciar uma versão compatível do backend.

Para rollback, pare backend e desktop, conserve a base atual para diagnóstico e restaure o snapshot compatível em diretório novo. Inicie a revisão anterior usando o XDG_DATA_HOME de recuperação, confira integridade e dados antes de voltar a operar. Nunca sobrescreva a base original nem use uma migração destrutiva não validada. Nenhuma atualização automática é habilitada.

## Limitações e gates
Plugin de terceiros e isolamento devem satisfazer os gates da #10; recuperação, funcionamento offline e testes da #11 permanecem obrigatórios. A versão estável exige validação de instalação congelada com os locks revisados, testes completos, smoke test no hardware alvo, notas de versão e aprovação do commit exato. O preflight é apenas uma verificação estrutural; não certifica dependências, segurança, funcionamento ou autorização de release.

## Build assistido
Execute `bash scripts/release/build_linux.sh --help` para consultar os requisitos. O script exige Linux, usuário sem root, Node 22, ferramentas de build e lockfiles versionados sem alterações locais. Por padrão usa caches dos gerenciadores de pacotes; `--allow-network` permite baixar dependências explicitamente. A opção offline configura os gerenciadores, não é uma barreira de rede para scripts de dependências; para isolamento real utilize ambiente de build sem rede. Não instala pacotes do sistema, não inicia processos NEXUS nem publica release. Valida testes backend/frontend, regressões Rust do transporte de chat e build, e recusa alterações nos locks. O validador integral `scripts/validate-foundation.sh --native` cobre todos os targets de teste Rust e smoke nativo; ambos são complementares. O build completo ainda requer validação Linux.

## Compatibilidade de dados
O candidato histórico dos ensaios v33–v46 usava `SCHEMA_VERSION = 12`. A integração Developer posterior ao v48 introduz `SCHEMA_VERSION = 13` e a migration 12→13; o inicializador aplica as migrations 1 a 12 em uma transação, a partir de versões históricas suportadas pelo código, e verifica as definições dos objetos esperados antes de aceitar o banco atual. A presença das migrations não certifica todos os upgrades históricos: validar cópias isoladas de cada versão suportada antes de homologar G7. Bancos sem versão, de versão desconhecida ou com objetos incompatíveis são recusados. Guarde um snapshot da versão em uso antes de atualizar. Para voltar à versão anterior do aplicativo, restaure o snapshot anterior em um diretório XDG separado. Se o Guardian foi parado depois do snapshot, mantenha a parada ao retomar o ambiente.

## Evidências e pendências da consolidação v1.x (04/12/2026)

No SHA `b8af0107935b01026371ac7ab33ff7523d403af2`, preflight estrutural EXIT0 e 11/11 testes de preflight/orquestração; suíte integral 816/816, 23 cenários smoke reportados e EXIT0. O ambiente local usou Node 26.13.1/npm 12.2.3. Essa evidência não altera o requisito Node 22 do script de release e da CI: testar a versão de referência isoladamente, sem substituir o Node do sistema. Bundle desativado na configuração atual; build sem bundle não certifica instalação de pacote. `src-tauri/build.rs` gera um PNG substituto se `icons/icon.png` não existir; não tratá-lo como logo DA001 aprovada. Inspecionar `src-tauri/gen/` e o PNG não rastreados antes de decidir seu destino; não usar limpeza indiscriminada. Validar logo oficial e distribuição em etapa própria. Este registro é histórico; consulte as evidências posteriores e os limites do fluxo gerenciado abaixo. Não modificar bancos reais para homologação.


## Fluxo gerenciado — candidato #129 (06/12/2026)

**Estado:** implementação em revisão, não instrução de implantação aprovada. Os
ensaios v41/v43/v46 usam pacotes reais, dados sintéticos, serviços transitórios
e isolamento de rede; não instalam unidades persistentes nem certificam a
distribuição Linux. Não execute a migração em produção antes do aceite G1–G8.

### Contratos e caminhos

O controlador de instalação é executado por usuário normal a partir de um
checkout independente revisado, com Python do backend e dependências fixadas.
O candidato não escolhe o controlador. O Local CI atual não autoriza
instalação autônoma; modos manual e supervisionado requerem revisão e aprovação
explícitas, com Guardian independente.

```text
~/.local/share/nexus/
  security/guardian.db
  security/migration.lock
  managed/
    install.lock
    current -> releases/<sha>
    pending-install.json          # somente durante transação pendente
    releases/<sha>/
      approved-release
      release-format
      runtime/python/bin/python3.12
      apps/backend/nexus/
      apps/desktop/src-tauri/target/release/nexus-desktop
    approvals/<sha>.sha256
    approvals/<sha>.json
    state/<sha>/nexus/foundation/nexus.db
    backups/
~/.local/state/nexus-local-ci/events.db
```

Diretórios de dados e arquivos sensíveis privados (0700/0600);
binários executáveis 0700. O digest de aprovação fica fora da árvore do
release. O formato portátil é `nexus-local-release-v1`, não um pacote
AppImage/deb/pacman assinado. O controlador fixou o caminho padrão de
`XDG_DATA_HOME` para as unidades; não adote configurações alternativas
sem revisão. Os auxiliares persistentes esperados são
`launch-managed.py`, `managed_services.py`, `release_integrity.py` em
`~/.local/lib/nexus-local-ci`; unidades
`nexus-managed-backend.service` e `nexus-managed-desktop.service` em
`~/.config/systemd/user`. A conferência exige bytes iguais aos revisados,
propriedade/permissões corretas, sem links, drop-ins ou recarga pendente.
Provisionamento persistente ainda depende de homologação específica.
Não habilitar timers de instalação nem criar outro serviço de descoberta.

### Sequência de preparação e ativação

1. Validar a origem/ancestralidade e o commit exato. Preparar seed offline
   independente e revisada com `offline-bundle.py`. Executar
   `acceptance-test.py --repo ... --base ... --head ... --state ... --confirm-test --export-release`
   em checkout isolado; exigir código zero, plano completo, relatório e
   artefato identificados. O relatório não autoriza instalação.
2. Revisar código, segurança e proveniência; conferir SHA do relatório, do
   executor, da seed e do artefato por canal independente. Preparar somente
   via `stage_release.py` com esses quatro hashes, base/head e confirmação
   de artefato revisado. O staging não altera `current`, não inicia serviços
   e recusa substituição de release/aprovação existentes.
3. Preparar origem privada independente (vazia inicializada pelo schema ou
   cópia quiescente revisada). Provisionar o Guardian independente por
   `nexus.guardian_storage.provision_guardian` em procedimento revisado;
   migração conserva auditoria, inicia parado e exige retomada explícita.
   Não copiar banco de segurança do backup de aplicação, nem reativá-lo
   automaticamente. Ainda não existe instalador de distribuição que faça
   todo esse provisionamento.
4. `managed-install.py bootstrap` exige origem quiescente, revisão explícita,
   relatório/hashes exatos e lista de arquivos não transitórios revisados.
   Faz snapshot, prepara estado independente, testa a saúde restaurada e
   seleciona o release; serviços permanecem parados. A inicialização
   posterior é uma ação separada pelo controlador `managed_services.py start`.
   Nunca alternar manualmente o link `current`.
5. Em atualização, usar `managed-install.py inventory` para revisar a lista
   completa de arquivos persistentes; `install` exige base selecionada,
   candidato diferente, revisão e os hashes correspondentes. O lease
   exclusivo do Foundation bloqueia snapshot enquanto há backend atual
   ativo; escritores antigos que não honram o lease devem ser encerrados
   explicitamente. Configurações não inventariadas bloqueiam a preparação.
   Token e locks transitórios não são transferidos.
6. Em falha pré-commit, restaurar a seleção anterior mantendo os dados
   originais; a retomada é condicionada ao Guardian. Em falha pós-commit,
   o candidato pode ter recebido escritas: parar serviços, preservar estado
   novo e registrar bloqueio, nunca reverter silenciosamente. Se houver
   marcador pendente, `managed-install.py recover --confirm-recovery` é
   a operação explícita de recuperação, não apagar o marcador à mão.
   Se não houver marcador, mas a publicação falhou, revisar o journal,
   seleção, integridade, Guardian e dados antes de autorizar novo startup.
   Não excluir backups, releases, diretórios preparados ou legado para
   contornar um bloqueio.

As opções concretas de cada CLI estão em `--help`; os comandos acima
descrevem os contratos e não são uma autorização para executá-los em
produção. A instalação gerenciada usa autenticação local e verifica
identidade do release. A aprovação do teste não atesta a assinatura
do artefato nem garante isolamento de todo código em operação normal.

### Evidência rastreável e bloqueios

| Evidência | Escopo observado |
|---|---|
| [v33–v41](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7451364252) | 12 schemas, backup/recuperação, exportação, atualização e rollback backend isolado |
| [v42–v43](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7451725554) | Correção Xvfb, IPC de ambos os releases, atualização e rollback desktop/backend |
| [v44–v46](https://github.com/jej3zin/NEXUS/pull/129#issuecomment-7451910455) | 74, 66 e 26 testes direcionados; lease; marcador; bootstrap real de perfil vazio e startup explícito |

O pacote do v46 é `1fad98a3d457d1e0b19f115522fdf0526df92901`; o
controlador é `c3f87a4c8f6dad3209939a4d310704bc2fe14af9`. Resultados não
são automaticamente atribuídos ao HEAD posterior. Reexecutar os gates
afetados, testar o ciclo completo com o controlador atualizado, validar
provisionamento persistente e distribuição, resolver dependências de PRs,
revisar independentemente e obter aceite humano antes do merge.


### Migração Developer — candidato posterior ao v48

Os domínios developer e developer_runs de #60 foram reconciliados sem
reaproveitar os números históricos 6→7→8 daquela branch experimental.
A nova migration 12→13 é aditiva e transacional. Registros existentes
compatíveis permanecem, revisões aprovadas anteriormente voltam a open
e runs em execução passam a interrupted; isso não restaura autorização.
Objetos incompatíveis bloqueiam a transação inteira. Bancos experimentais
de outras branches não são automaticamente homologados pelo número de schema.

A admissão gerenciada do Developer verifica seleção, identidade dos dados,
Guardian compartilhado, disponibilidade/revisão do agente e lease do
diretório. Ainda não está conectada ao sandbox, API ou IPC; não há
nova capacidade de execução disponível ao usuário nesta etapa.

**Importante:** os pacotes v25/v39 são schema 12. Não usar o inicializador
v13 para gerar o perfil de entrada daqueles pacotes antigos. Revalidar
migração e rollback com fonte v12 e candidato exportado v13, em fixture
descartável. Evidência v33–v46 permanece histórica e não certifica a
nova migração ou o release atual. A validação de 13 schemas, instalação,
recuperação e integração precisa ser repetida antes de homologar G7.


## Ensaio de recuperação do arquivo da Agenda legada (v104)

Não use o banco de produção para esta homologação. Com o legado quiescente,
prepare um snapshot SQLite consistente em arquivo novo e privado. Prepare
uma base Foundation descartável em um XDG_DATA_HOME separado, usando schema
compatível, e encerre o backend de teste antes da importação. Em apps/backend:

```sh
uv run --locked python -m nexus.agenda_import /caminho/legado-snapshot.db /caminho/foundation-teste/nexus.db
```

A importação é transacional, conserva a origem e registra a pausa e o histórico.
Repetir o mesmo snapshot retorna zero novos registros; colisões com conteúdo
diferente são rejeitadas. Limites: 10.000 registros por tipo e 16 KiB por payload.
Após iniciar apenas o perfil descartável, abra Agenda local > Agenda importada
e consulte os dois tipos de registro. O arquivo é somente leitura na interface,
não alimenta o scheduler, não altera eventos atuais e não dispara avisos.
A conversão para eventos ativos exige revisão própria. Não desligue o serviço
legado nem apague arquivos originais com base neste ensaio.
