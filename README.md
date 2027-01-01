# NEXUS

**Idioma / Language:** Português (Brasil) · [English](docs/i18n/en/README.md) · [Español](docs/i18n/es/README.md) · [Français](docs/i18n/fr/README.md) · [Русский](docs/i18n/ru/README.md) · [日本語](docs/i18n/ja/README.md) · [简体中文](docs/i18n/zh-CN/README.md)

**Inteligência pessoal local, evolutiva e sob controle humano.**

NEXUS (Neural Engine for eXecution, Understanding and System) é um projeto de assistente de inteligência artificial para o computador pessoal. Seu objetivo é reunir diálogo, memória, conhecimento, planejamento, ferramentas e agentes em um ambiente que possa funcionar sem depender obrigatoriamente de serviços de IA na nuvem.

O NEXUS não é apenas uma interface de chat: sua arquitetura busca transformar conhecimento em ações verificáveis, com permissões explícitas, histórico e recuperação. A autonomia existe para servir à pessoa, não para substituir sua autoridade.

## O que distingue o NEXUS

- **Local-first:** processamento local por padrão, com integrações externas opcionais.
- **Controle humano:** Guardian estabelece autorizações, revogação e parada; uma habilidade não concede permissões.
- **Independência tecnológica:** modelos e ferramentas substituíveis são um objetivo arquitetural, sem promessa de compatibilidade universal.
- **Continuidade:** memória persistente, aprendizado supervisionado, registros de execução e recuperação.
- **Evolução verificável:** mudanças e novas habilidades passam por critérios de qualidade, testes e revisão independente.

## Capacidades

| Área | Base e direção |
| --- | --- |
| Conversação e conhecimento | Chat com Ollama local, memória persistente e aprendizado supervisionado. |
| Organização e execução | Agentes, planejamento, tarefas, recursos e integrações controladas; disponibilidade varia por revisão. |
| Habilidades (skills) | Catálogo de operações declarativas versionadas, com revisão e ativação separadas; não equivale a execução arbitrária de código. |
| Desenvolvimento | Fluxo de desenvolvimento e validação supervisionado; independência e resistência ainda exigem comprovação. |
| Criação e produção | Escrita, revisão, jogos, sites, imagens, vídeos e áudio são áreas de expansão; não constituem uma oferta integral já homologada. |
| Redes e privacidade | Pesquisa, comunicação, VPN, P2P e distribuição autorizada são áreas de estudo, sujeitas a validação e autorização. |

Consulte o [catálogo de capacidades](docs/wiki/capabilities.md) para distinguir base implementada, objetivos e propostas. A existência de código ou documentação não certifica a homologação de uma versão.

## Arquitetura

O NEXUS Foundation é a linha oficial para uso local. O aplicativo desktop utiliza React, TypeScript e Tauri/Rust; o backend utiliza Python/FastAPI, SQLite e Ollama para chat local. O código legado foi retirado da árvore oficial da V1, com histórico e backups preservados.

| Serviço | Localização |
| --- | --- |
| Backend Foundation | `apps/backend`, API `127.0.0.1:8765` |
| Desktop | `apps/desktop` |
| Banco SQLite | `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db` |

## Começar no Linux

Instale Python 3.12+, uv, Node.js 22, npm, Rust/Cargo e as bibliotecas de desenvolvimento do Tauri 2 para sua distribuição. Para o chat, execute o Ollama local com um modelo já instalado. Mantenha os serviços em loopback.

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

O script `scripts/install-autostart.sh --enable-standalone` habilita apenas o backend independente para a próxima sessão, sem iniciar serviços. Não use com uma instalação gerenciada. Os bancos são separados; inicializar o Foundation não migra dados do legado.

Na raiz, `bash scripts/validate-foundation.sh` executa testes do backend e frontend e compila o frontend. A opção `--native` inclui testes Rust de transporte de chat (inclusive interrupção pelo Guardian), build e smoke test da janela Tauri em Linux com os pré-requisitos.

## Documentação e participação

- [Wiki e guia de leitura](docs/wiki/README.md)
- [Instalação, backup e recuperação](docs/guides/mvp-installation-recovery.md) · [Pré-requisitos da Beta](docs/architecture/beta-v0.9.md)
- [Roadmaps e continuidade](docs/roadmaps/README.md)
- [Constituição — referência fundamental](CONSTITUTION.md) · [PQD-001](docs/governance/NEXUS-PQD-001.md)
- [Contribuição](CONTRIBUTING.md) · [Segurança](SECURITY.md) · [Licenciamento](LICENSING.md)
- [Instruções para agentes](AGENTS.md)

**Estado:** projeto em desenvolvimento e homologação progressiva. Não trate recursos planejados como disponíveis nem uma revisão candidata como versão instalada. O licenciamento definitivo está pendente de decisão do fundador.
