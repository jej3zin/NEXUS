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
npm run tauri -- build --no-bundle
```

Não substitua `--locked` ou `npm ci` por resolução livre para contornar uma falha de release. Validar também o build nativo, as dependências de sistema e o lock do Cargo após a compilação. Os três lockfiles estão versionados e a versão candidata está sincronizada em 1.0.0 nos quatro manifests. O preflight deve falhar se esses arquivos estiverem ausentes ou inconsistentes. Isso não equivale a uma release publicada.

## Operação local
Terminal 1, em apps/backend: `uv run uvicorn nexus.main:app --host 127.0.0.1 --port 8765`. Terminal 2, em apps/desktop: iniciar o binário compilado em src-tauri/target/release/nexus-desktop. Inicie Ollama localmente para chat; não exponha portas à rede. O token local é criado pelo backend: nunca copie para logs ou repositório.

## Backup, atualização e rollback
Encerre processos NEXUS antes da troca de versão. Mantenha a revisão anterior e um snapshot consistente em diretório privado (modo 0700). O SQLite padrão está em `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db`. Na base Beta atual, a ferramenta `uv run python -m nexus.database_backup ORIGEM DESTINO` cria um snapshot verificado em um arquivo novo, sem sobrescrever existentes. Teste a restauração em um diretório XDG separado antes de promover uma atualização. Preserve também vault e configurações necessários separadamente; não inclua credenciais em artefatos de distribuição. A ferramenta atual não é backup integral nem migração entre schemas diferentes.

Para rollback, pare backend e desktop, conserve a base atual para diagnóstico e restaure o snapshot compatível em diretório novo. Inicie a revisão anterior usando o XDG_DATA_HOME de recuperação, confira integridade e dados antes de voltar a operar. Nunca sobrescreva a base original nem use uma migração destrutiva não validada. Nenhuma atualização automática é habilitada.

## Limitações e gates
Plugin de terceiros e isolamento devem satisfazer os gates da #10; recuperação, funcionamento offline e testes da #11 permanecem obrigatórios. A versão estável exige validação de instalação congelada com os locks revisados, testes completos, smoke test no hardware alvo, notas de versão e aprovação do commit exato. O preflight é apenas uma verificação estrutural; não certifica dependências, segurança, funcionamento ou autorização de release.

## Build assistido
Execute `bash scripts/release/build_linux.sh --help` para consultar os requisitos. O script exige Linux, usuário sem root, Node 22, ferramentas de build e lockfiles versionados sem alterações locais. Por padrão usa caches dos gerenciadores de pacotes; `--allow-network` permite baixar dependências explicitamente. A opção offline configura os gerenciadores, não é uma barreira de rede para scripts de dependências; para isolamento real utilize ambiente de build sem rede. Não instala pacotes do sistema, não inicia processos NEXUS nem publica release. Valida testes e build e recusa alterações nos locks. O build completo ainda requer validação Linux.

## Compatibilidade de dados
A versão da aplicação candidata é 1.0.0; o schema SQLite permanece 1. O backend recusa bancos sem schema ou de versão incompatível antes de inicializar os stores. Não realiza migrações automáticas. Use snapshot compatível em diretório separado; uma migração futura exige script específico, backup e validação.

## Ensaio de importação da Agenda legada

Com o serviço legado encerrado, crie um snapshot SQLite consistente da base
`data/database/nexus.db` em um arquivo novo e privado. Prepare uma base
Foundation de teste iniciando o backend com um `XDG_DATA_HOME` isolado e pare
o backend antes de importar. Em `apps/backend`, execute:

```bash
uv run --locked python -m nexus.agenda_import /caminho/legado-snapshot.db /caminho/foundation-teste/nexus.db
```

O comando informa quantos lembretes e notificações foram copiados para a
tabela de importação. Repetir com o mesmo snapshot retorna zero para ambos
os tipos. Para consultar os registros, abra a Agenda local no desktop e selecione
**Carregar agenda importada**. A cópia preserva a pausa e o histórico. O
disparo de lembretes fica pendente de integração com o scheduler. Eventos de dia inteiro do WebView ficam
fora dessa importação SQLite.
