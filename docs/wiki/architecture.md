# Arquitetura

O NEXUS Foundation combina uma interface nativa com serviços locais. A estratégia é manter o núcleo operacional independente de um provedor único e permitir integrações controladas.

| Camada | Responsabilidade |
| --- | --- |
| Desktop React/Tauri | interação, visualização de estado e controles do usuário |
| Backend FastAPI | API local autenticada, regras, persistência e orquestração |
| SQLite | dados persistentes e registros locais |
| Ollama | inferência local para chat; modelos e requisitos variam |
| Guardian | autorização, revogação e interrupção |
| Agentes, memória e habilidades | capacidades supervisionadas e escopo delimitado |
| Mission | proposta de coordenação de objetivos persistentes, sem duplicar motores existentes |

Fluxo conceitual: usuário → desktop → backend → autorização e seleção de capacidade → execução limitada → resultado e evidência. O fluxo é uma visão arquitetural, não prova de cobertura de todos os mecanismos.

Leia [Ecossistema](../ECOSYSTEM.md), [Guardian](../architecture/guardian-v0.4.md), [Mission](../architecture/nexus-mission.md) e [NCP-001](../roadmaps/NCP-001.md). O funcionamento offline por padrão não significa que toda integração externa esteja disponível sem internet.
