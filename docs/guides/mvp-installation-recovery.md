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

## Operação local
Terminal 1, em apps/backend: `uv run uvicorn nexus.main:app --host 127.0.0.1 --port 8765`. Terminal 2, em apps/desktop: iniciar o binário compilado em src-tauri/target/release/nexus-desktop. Inicie Ollama localmente para chat; não exponha portas à rede. O token local é criado pelo backend: nunca copie para logs ou repositório.

## Backup, atualização e rollback
Encerre processos NEXUS antes da troca de versão. Mantenha a revisão anterior e um snapshot consistente em diretório privado (modo 0700). O SQLite padrão está em `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db`. Na base Beta atual, a ferramenta `uv run python -m nexus.database_backup ORIGEM DESTINO` cria um snapshot verificado em um arquivo novo, sem sobrescrever existentes. Teste a restauração em um diretório XDG separado antes de promover uma atualização. Preserve também vault e configurações necessários separadamente; não inclua credenciais em artefatos de distribuição. A cópia preserva a versão do snapshot. A migração é executada ao iniciar uma versão compatível do backend.

Para rollback, pare backend e desktop, conserve a base atual para diagnóstico e restaure o snapshot compatível em diretório novo. Inicie a revisão anterior usando o XDG_DATA_HOME de recuperação, confira integridade e dados antes de voltar a operar. Nunca sobrescreva a base original nem use uma migração destrutiva não validada. Nenhuma atualização automática é habilitada.


### Cópias pela interface

Em **Atlas de Controle → Armazenamento**, crie uma cópia manual ou confirme uma frequência diária ou semanal. O backend só publica uma cópia após verificar a integridade SQLite. Cada período programado tem um único arquivo, inclusive após reinício. O período diário começa à meia-noite UTC e o semanal começa na segunda-feira UTC. A criação depende do backend ativo e do Guardian. O diretório privado `nexus/foundation/backups` admite até dez cópias. Mova as cópias que deseja preservar para outro armazenamento privado antes de alcançar esse limite.

O backend atual migra bancos compatíveis para o schema 7. Preserve uma cópia compatível com a revisão anterior antes de promover a atualização. Teste a recuperação em um diretório XDG separado.

A **Âncora de Configuração** restaura escala, avatar e preferências espectrais. O snapshot SQLite e a âncora deixam de fora a identidade de assinatura. O material criptografado de assinatura e os registros de revogação ficam no diretório privado `nexus/foundation/seal-identity`, que exige proteção e cópia separadas. Preserve a frase secreta em um local independente. O verificador só conhece as revogações registradas nesta instalação.

## Limitações e gates
Plugin de terceiros e isolamento devem satisfazer os gates da #10; recuperação, funcionamento offline e testes da #11 permanecem obrigatórios. A versão estável exige validação de instalação congelada com os locks revisados, testes completos, smoke test no hardware alvo, notas de versão e aprovação do commit exato. O preflight é apenas uma verificação estrutural; não certifica dependências, segurança, funcionamento ou autorização de release.

## Build assistido
Execute `bash scripts/release/build_linux.sh --help` para consultar os requisitos. O script exige Linux, usuário sem root, Node 22, ferramentas de build e lockfiles versionados sem alterações locais. Por padrão usa caches dos gerenciadores de pacotes; `--allow-network` permite baixar dependências explicitamente. A opção offline configura os gerenciadores, não é uma barreira de rede para scripts de dependências; para isolamento real utilize ambiente de build sem rede. Não instala pacotes do sistema, não inicia processos NEXUS nem publica release. Valida testes backend/frontend, regressões Rust do transporte de chat e build, e recusa alterações nos locks. O build completo ainda requer validação Linux.

## Compatibilidade de dados
O backend migra bancos Foundation dos esquemas SQLite 1 e 2 para o 3 em uma transação. O esquema 3 reúne os objetos persistentes dos módulos e verifica suas definições antes de aceitar o banco. Bancos sem versão, de versão desconhecida ou com objetos incompatíveis são recusados. Guarde um snapshot da versão em uso antes de atualizar. Para voltar à versão anterior do aplicativo, restaure o snapshot anterior em um diretório XDG separado. Se o Guardian foi parado depois do snapshot, mantenha a parada ao retomar o ambiente.
