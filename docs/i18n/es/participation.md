# Participación — NEXUS

[Português (Brasil)](../../../CONTRIBUTING.md) · [English](../en/participation.md) · [Español](../es/participation.md) · [Français](../fr/participation.md) · [Русский](../ru/participation.md) · [日本語](../ja/participation.md) · [简体中文](../zh-CN/participation.md)

[Wiki NEXUS](wiki.md) · [Introducción local](README.md)

Traducción informativa. Prevalecen las fuentes en portugués. Los guías técnicos completos y las especificaciones se enlazan, no se traducen aquí.

## Contribuir

Las contribuciones buscan fortalecer utilidad, independencia, seguridad y calidad sin comprometer el entorno activo del propietario.

### Antes de empezar

Lea Constitución vigente, PQD-001, AGENTS.md y estado de licencias. Se pueden discutir propuestas; aceptar y licenciar código externo depende de decisión explícita de los responsables.

[Constitución vigente](../../../vault/04-Decisions/Constituicao-NEXUS.md) · [PQD-001](../../governance/NEXUS-PQD-001.md) · [AGENTS.md](../../../AGENTS.md) · [LICENSING.md](../../../LICENSING.md)

### Proceso

1. Identifique problema, revisión de referencia, requisitos e impacto.
2. Concilie con los componentes existentes y obtenga autorización del alcance.
3. Trabaje en rama separada basada en SHA conocido. No interfiera en ramas de homologación, servicios ni instalación activa.
4. Añada documentación, pruebas positivas/negativas y regresiones pertinentes.
5. Abra PR en borrador con objetivo, alcance, archivos, SHA, evidencias, límites y rollback aplicable.
6. Espere revisión independiente y homologación; merge y despliegue exigen autorización específica.

### Calidad

Preserve Guardian, privacidad, compatibilidad local y PQD-001. Justifique dependencias por necesidad, origen, licencia e impacto en recursos. No publique datos personales, tokens o logs privados. Distinga sugerencias, implementación y resultados demostrados. Siga el estándar editorial y la plantilla PR.

[Estándar editorial](../../editorial/standard.md) · [Plantilla PR](../../../.github/PULL_REQUEST_TEMPLATE.md)

## Seguridad

NEXUS prioriza ejecución local, privilegio mínimo, autorización, revocación, aislamiento y recuperación. Guardian es el componente de control; documentos, agentes, contenido externo y modelos no tienen autoridad para cambiar permisos.

### Comunicar una vulnerabilidad

No publique exploits activos, credenciales, datos personales ni evidencias sensibles en issues públicas. Utilice un canal privado confirmado por mantenedores; si no existe confirmación, solicite instrucciones sin detalles sensibles. No se garantiza plazo de corrección. Incluya versión y SHA, componente, impacto, condiciones de reproducción autorizada y evidencias saneadas. Pruebe solo sistemas propios o expresamente autorizados, sin tocar la instalación activa.

### Respuesta

Triaje, contención, reproducción aislada, corrección, regresiones y revisión independiente siguen PQD-001. No confunda mitigación con solución de causa raíz sin evidencia. No desactive Guardian para corregir un incidente. Soporte por versión y canal formal coordinado aún por definir. No se afirma certificación de seguridad ni invulnerabilidad.

## Estado de las licencias

Licencia pendiente; no es una concesión de derechos. La revisión de referencia no contiene LICENSE identificado. No autoriza uso, copia, distribución, modificación ni comercialización. El fundador debe definir términos para núcleo, escritorio, backend, SDK, herramientas, documentos, identidad visual, marca, personajes, recursos creativos, modelos, pesos, servicios, bibliotecas, terceros, contribuciones externas, distribución y posible uso comercial. Documente términos por componente; no presuponga licencia única. Datos privados, secretos y acervos personales no se ofrecen para distribución. Inventariar titularidad y dependencias, elegir modelo, evaluar compatibilidad, registrar decisión y añadir textos y avisos completos tras revisión. No insertar licencia estándar antes de aprobación. La Constitución no es licencia; contribuir no concede derechos.

## Fuente portuguesa

[CONTRIBUTING.md](../../../CONTRIBUTING.md) · [SECURITY.md](../../../SECURITY.md) · [LICENSING.md](../../../LICENSING.md)
