# NEXUS

[Português (Brasil)](../../../README.md) · [English](../en/README.md) · [Español](../es/README.md) · [Français](../fr/README.md) · [Русский](../ru/README.md) · [日本語](../ja/README.md) · [简体中文](../zh-CN/README.md)

[Wiki NEXUS](wiki.md) · [Contribución, seguridad y licencias](participation.md)

**Inteligencia personal local, evolutiva y bajo control humano.**

NEXUS (Neural Engine for eXecution, Understanding and System) es un proyecto de asistente de IA personal que reúne conversación, memoria, conocimiento, planificación, herramientas y agentes en el ordenador. Busca funcionar sin depender obligatoriamente de IA en la nube y transformar conocimiento en acciones verificables, con permisos explícitos, registros y recuperación, sin sustituir la autoridad humana.

## Qué distingue a NEXUS

- Local-first: procesamiento local por defecto e integraciones externas opcionales.
- Control humano: Guardian controla autorización, revocación y parada; las habilidades no conceden permisos.
- Independencia tecnológica: modelos y herramientas sustituibles como objetivo, no compatibilidad universal.
- Continuidad: memoria persistente, aprendizaje supervisado, registros y recuperación.
- Evolución verificable: criterios de calidad, pruebas y revisión independiente.

## Capacidades y objetivos

- Conversación y conocimiento: chat local con Ollama, memoria persistente y aprendizaje supervisado.
- Organización y ejecución: agentes, planificación, tareas, recursos e integraciones controladas; disponibilidad según revisión.
- Habilidades: operaciones declarativas versionadas, revisión y activación separadas; sin ejecución arbitraria de código.
- Desarrollo: desarrollo y validación supervisados; independencia y resiliencia aún requieren pruebas.
- Expansión: escritura y revisión, libros, juegos originales, sitios web, imágenes, vídeo, audio, publicidad, VPN, P2P, distribución autorizada y seguridad defensiva. No están todos entregados ni homologados.

## Arquitectura y Linux

Foundation es la línea oficial local. Escritorio React/TypeScript/Tauri (Rust), backend Python/FastAPI, almacenamiento SQLite y chat local Ollama. Se conservan historial y copias del legado. Requisitos: Python 3.12+, uv, Node.js 22, npm, Rust/Cargo, bibliotecas Linux de Tauri 2 y Ollama con un modelo local. Mantener servicios en loopback; el hardware depende del modelo.

Backend: `127.0.0.1:8765` · SQLite: `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db`.

Desde la raíz del repositorio, iniciar backend y escritorio en terminales separados:

```bash
cd apps/backend
uv sync --locked
uv run --locked python -m uvicorn nexus.main:app --host 127.0.0.1 --port 8765
```

```bash
cd apps/desktop
npm ci
npm run tauri -- dev
```

En la raíz, `bash scripts/validate-foundation.sh` ejecuta pruebas y compila el frontend; `--native` añade pruebas Rust de transporte de chat (incluida interrupción por Guardian), compilación nativa y smoke test de la ventana Tauri. `scripts/install-autostart.sh --enable-standalone` habilita solo el backend independiente para la próxima sesión, sin iniciar servicios; no usarlo con instalación gestionada. Foundation no migra las bases antiguas al iniciarse.

## Documentación y participación

- [README canónico en portugués](../../../README.md)
- [Wiki (portugués)](../../wiki/README.md)
- [Catálogo de capacidades (portugués)](../../wiki/capabilities.md)
- [Instalación y recuperación](../../guides/mvp-installation-recovery.md)
- [Roadmap](../../roadmaps/README.md)
- [Constitución — marco de gobernanza](../../../CONSTITUTION.md)
- [Constitución revisión 2 — traducción informativa](constitution-r2.md)
- [PQD-001](../../governance/NEXUS-PQD-001.md)
- [Contribución](../../../CONTRIBUTING.md)
- [Seguridad](../../../SECURITY.md)
- [Estado de licencias](../../../LICENSING.md)
- [Instrucciones para agentes](../../../AGENTS.md)

Proyecto en desarrollo y homologación progresiva. Las propuestas no son funciones disponibles ni una revisión candidata equivale a una versión instalada. Licenciamiento definitivo pendiente. Prevalece el texto portugués; las referencias pueden estar en portugués o inglés.
