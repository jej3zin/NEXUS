# NEXUS

O **NEXUS Foundation** é a versão oficial para uso local. O backend FastAPI
fica em `apps/backend` e o aplicativo React/Tauri em `apps/desktop`.
O código em `app/backend` e `app/frontend` pertence à versão legada.

| Versão | API local | Banco SQLite |
| --- | --- | --- |
| Foundation | `127.0.0.1:8765` | `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db` |
| Legado | `127.0.0.1:8000` | `data/database/nexus.db` na raiz do repositório |

O script `scripts/install-autostart.sh --enable-standalone` habilita apenas o
backend Foundation independente para a próxima sessão, sem iniciar serviços.
Não use com uma instalação gerenciada. O legado permanece intacto. Os bancos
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

## Validar e recuperar

Na raiz do repositório, `bash scripts/validate-foundation.sh` roda os testes do
backend e do frontend e compila o frontend. Use `--native` para incluir os testes
Rust do transporte de chat (incluindo a interrupção pelo Guardian), o build e o
smoke test da janela Tauri em um Linux com os pré-requisitos instalados.

Consulte o [guia de instalação e recuperação](docs/guides/mvp-installation-recovery.md)
para backup e rollback e a [documentação da Beta](docs/architecture/beta-v0.9.md)
para os pré-requisitos do teste nativo.
