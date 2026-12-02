# NEXUS

O **NEXUS Foundation** é a versão oficial para uso local. O backend FastAPI
fica em `apps/backend` e o aplicativo React/Tauri em `apps/desktop`.
O código em `app/backend` e `app/frontend` pertence à versão legada.

| Versão | API local | Banco SQLite |
| --- | --- | --- |
| Foundation | `127.0.0.1:8765` | `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db` |
| Legado | `127.0.0.1:8000` | `data/database/nexus.db` na raiz do repositório |

O script `scripts/install-autostart.sh` instala o serviço legado na porta 8000.
Para uma instalação nova do Foundation, use as instruções abaixo. Os bancos
são separados e a inicialização do Foundation não migra dados do legado.

## Rodar o Foundation no Linux

Instale Python 3.12+, uv, Node.js 22, npm, Rust/Cargo e as bibliotecas de
desenvolvimento do Tauri 2 para sua distribuição. Para o chat, execute o
Ollama local com um modelo já instalado. Mantenha os serviços em loopback.

Em um terminal, a partir da raiz do repositório:

```bash
cd apps/backend
uv sync --locked
uv run --locked python -m uvicorn nexus.main:app --host 127.0.0.1 --port 8765
```

Em outro terminal, a partir da raiz do repositório:

```bash
cd apps/desktop
npm ci
npm run tauri -- dev
```

## Iniciar e encerrar juntos (Linux)

Após instalar as dependências acima, compile o desktop uma vez com
`npm run tauri -- build --no-bundle` em `apps/desktop`. Na raiz do repositório:

```bash
python3 scripts/launch-foundation.py
```

Para desenvolvimento, use `python3 scripts/launch-foundation.py --dev` com
as dependências npm já instaladas. Não execute o backend separadamente:
a porta 8765 precisa estar livre. O launcher abre o desktop somente depois
de a API autenticada e o SQLite responderem saudáveis, encerra os dois grupos
de processos ao fechar a janela e trata SIGINT, SIGTERM e SIGHUP. Ele não
encerra Ollama, o legado nem processos externos. O encerramento normal
permite que o Uvicorn finalize requisições; existe um limite de espera.
Os comandos separados acima continuam úteis para diagnóstico.
O launcher é o ponto de entrada desta integração; a abertura direta do
binário Tauri ainda não inicia o backend. O atalho gráfico usa esse launcher. Encerramento forçado do
próprio launcher com SIGKILL não permite executar sua limpeza.

## Validar e recuperar

Na raiz do repositório, `bash scripts/validate-foundation.sh` roda os testes do
backend e do frontend e compila o frontend. Use `--native` para incluir os testes
Rust do transporte de chat (incluindo a interrupção pelo Guardian), o build e o
smoke test da janela Tauri em um Linux com os pré-requisitos instalados.

Consulte o [guia de instalação e recuperação](docs/guides/mvp-installation-recovery.md)
para backup e rollback e a [documentação da Beta](docs/architecture/beta-v0.9.md)
para os pré-requisitos do teste nativo.

### Menu de aplicativos e início de sessão

Depois de compilar o desktop, instale o atalho para o usuário atual:

```bash
python3 scripts/foundation-shortcut.py install
```

Abra **NEXUS Foundation** pelo menu do Linux. Uma segunda abertura solicita
foco na janela existente. Quando disponível, o gerenciador systemd do
usuário supervisiona o launcher em `nexus-foundation-session.service`;
consulte o diagnóstico com `journalctl --user -u nexus-foundation-session.service -b`.
O atalho usa supervisão direta em sessões gráficas sem esse gerenciador.

Para iniciar o NEXUS também no login gráfico:

```bash
python3 scripts/foundation-shortcut.py enable-autostart
```

Use `disable-autostart` para desativar o início no login ou `uninstall`
para remover as duas entradas. Use `--binary /caminho/nexus-desktop` ao
instalar um atalho para um binário compilado fora do diretório padrão.

A sessão gerenciada oferece **Configurações → Inicialização → Reiniciar
front e back**. Após a primeira inicialização saudável, o supervisor
mantém a janela aberta durante até duas tentativas de recuperação do
backend. Três falhas consecutivas de saúde, espaçadas em dez segundos,
ou a saída do processo acionam a recuperação. Fechar a janela encerra
a sessão. Os grupos de processos pertencentes ao launcher recebem um
prazo de encerramento antes de uma nova inicialização.
