# Wiki NEXUS

[Português (Brasil)](../../wiki/README.md) · [English](../en/wiki.md) · [Español](../es/wiki.md) · [Français](../fr/wiki.md) · [Русский](../ru/wiki.md) · [日本語](../ja/wiki.md) · [简体中文](../zh-CN/wiki.md)

NEXUS es un proyecto de IA personal local que une conocimiento y acción bajo control humano. Su arquitectura busca independencia tecnológica, privacidad, continuidad y evolución verificable.

[Introducción local](README.md) · [Contribución, seguridad y licencias](participation.md)

Traducción informativa. Prevalecen las fuentes en portugués. Los guías técnicos completos y las especificaciones se enlazan, no se traducen aquí.

## Capacidades y habilidades

Una habilidad es una capacidad delimitada con entradas, resultados esperados, alcance de autorización y verificación. Proponerla no implica que pueda activarse o ejecutarse.

### Base documentada

| Dominio | Referencia |
| --- | --- |
| Chat con modelo local | [Foundation](../../../README.md) |
| Agentes y herramientas | [Agents](../../architecture/agents-v0.5.md) |
| Aprendizaje supervisado | [Learning](../../architecture/learning-v0.6.md) |
| Memoria | [Memory](../../architecture/advanced-memory-v1.6.md) |
| Habilidades declarativas | [Skills v1.2](../../architecture/skills-evolution-v1.2.md) |
| Selección de modelos | [Model Router](../../architecture/model-router-v1.7.md) |
| Organización y agenda | [Agenda](../../architecture/agenda-scheduler-v1.16.md) |
| Mantenimiento | [Self-maintenance](../../architecture/self-maintenance-v1.0.1.md) |

Las referencias describen revisiones concretas, con límites y pendientes. La implementación descrita comienza con operaciones fijas, versiones inmutables, pruebas con fixtures, revisión y activación separadas; no es un lenguaje de ejecución arbitraria. La homologación de cada revisión requiere evidencias propias.

### Familias de expansión

| Familia | Ejemplos de objetivos |
| --- | --- |
| Escritura y lenguaje | libros, redacción, revisión, traducción, guiones, investigación editorial |
| Desarrollo | programación, juegos originales, sitios, aplicaciones, pruebas y documentación |
| Audiovisual y marketing | imágenes, ilustración, diseño, vídeo, audio, publicidad y presentaciones |
| Conocimiento y productividad | biblioteca, investigación, proyectos, agenda, hojas de cálculo y análisis |
| Redes y privacidad | VPN, P2P, descentralización, intercambio autorizado y privacidad |
| Seguridad defensiva | auditoría, diagnóstico y análisis de vulnerabilidades en entornos autorizados |
| Operación local | automatización supervisada, copias, mantenimiento y monitorización |

Son objetivos de expansión, no funciones completamente entregadas. Su adopción depende de prioridades, autorización, hardware, derechos de uso, integración y homologación. La independencia de NEXUS sigue siendo prioritaria. Una habilidad no puede conceder permisos, eludir Guardian, ocultar fallos ni actuar fuera del alcance autorizado.

## Arquitectura

Foundation combina una interfaz nativa con servicios locales. Busca mantener el núcleo independiente de un único proveedor y permitir integraciones controladas.

| Capa | Responsabilidad |
| --- | --- |
| Escritorio React/Tauri | interacción, estado y controles del usuario |
| Backend FastAPI | API local autenticada, reglas, persistencia y orquestación |
| SQLite | datos persistentes y registros locales |
| Ollama | inferencia local de chat; modelos y requisitos variables |
| Guardian | autorización, revocación e interrupción |
| Agentes, memoria y habilidades | capacidades supervisadas y alcance delimitado |
| Mission | propuesta de coordinación de objetivos persistentes sin duplicar motores existentes |

Flujo conceptual: usuario → escritorio → backend → autorización y selección de capacidad → ejecución limitada → resultado y evidencia. Es una visión de arquitectura, no prueba de cobertura de todos los mecanismos. Funcionar sin conexión por defecto no implica que toda integración externa esté disponible sin internet.

[Ecossistema](../../ECOSYSTEM.md) · [Guardian](../../architecture/guardian-v0.4.md) · [Mission](../../architecture/nexus-mission.md) · [NCP-001](../../roadmaps/NCP-001.md)

## Primeros pasos

Foundation se orienta a Linux local. El desarrollo usa Python 3.12+, uv, Node.js 22, npm, Rust/Cargo y bibliotecas Tauri 2. El chat usa Ollama con modelo local. Hardware y memoria dependen del modelo y uso; no se publican mínimos no homologados.

Siga los comandos y la guía de instalación y recuperación para copias y reversión. Las instalaciones gestionadas tienen procedimientos propios. Mantenga la API en loopback.

[Introducción local](README.md) · [Backend](../../../apps/backend/README.md) · [Desktop](../../../apps/desktop/README.md) · [Instalación y recuperación](../../guides/mvp-installation-recovery.md)

Compruebe modelo, permisos, recursos y revisión. Revoque permisos innecesarios. No comparta tokens ni el banco privado. Valide de forma aislada antes de actualizar la instalación activa. Ante fallos conserve logs y SHA. Una PR o CI aprobada no equivale a homologación física del Launcher.

## Gobernanza

La autoridad del propietario, el control humano, la verdad verificable y la seguridad orientan NEXUS. La independencia es operativa y tecnológica, nunca respecto a la voluntad del propietario. La Constitución del 1/12/2026 sigue vigente; R2 es borrador sujeto a revisión del fundador sin efecto normativo automático. Los cambios normativos exigen decisión explícita. La documentación no delega permisos ni autoriza publicación, merge o despliegue.

- [Referencia constitucional](../../../CONSTITUTION.md)
- [Constitución vigente](../../../vault/04-Decisions/Constituicao-NEXUS.md)
- [Traducción del borrador R2](constitution-r2.md)
- [PQD-001](../../governance/NEXUS-PQD-001.md)
- [NCP-001](../../roadmaps/NCP-001.md)
- [Contribución, seguridad y licencias](participation.md)

## Fuente portuguesa

[Wiki](../../wiki/README.md) · [Capacidades y habilidades](../../wiki/capabilities.md) · [Arquitectura](../../wiki/architecture.md) · [Primeros pasos](../../wiki/getting-started.md) · [Gobernanza](../../wiki/governance.md)

## Referencias técnicas (portugués)

- [Papeles de agentes](../../agents/README.md)
- [Catálogo editorial de 36 categorías de habilidades](../../skills/README.md)
- [Índice de arquitectura técnica](../../architecture/README.md)

Estas categorías no son habilidades ejecutables y los documentos no conceden permisos.

- [Navegación técnica y familias de capacidades](technical-overview.md)
