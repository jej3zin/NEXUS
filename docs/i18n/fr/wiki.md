# Wiki NEXUS

[Português (Brasil)](../../wiki/README.md) · [English](../en/wiki.md) · [Español](../es/wiki.md) · [Français](../fr/wiki.md) · [Русский](../ru/wiki.md) · [日本語](../ja/wiki.md) · [简体中文](../zh-CN/wiki.md)

NEXUS est un projet d’IA personnelle locale unissant connaissance et action sous contrôle humain. Son architecture vise l’indépendance technologique, la confidentialité, la continuité et une évolution vérifiable.

[Introduction locale](README.md) · [Contribution, sécurité et licences](participation.md)

Traduction informative. Les sources portugaises prévalent. Les guides techniques complets et spécifications sont liés, non traduits ici.

## Capacités et compétences

Une compétence est une capacité délimitée, avec entrées, résultats attendus, périmètre d’autorisation et vérification. Proposer une compétence n’implique pas qu’elle puisse être activée ou exécutée.

### Base documentée

| Domaine | Référence |
| --- | --- |
| Chat avec modèle local | [Foundation](../../../README.md) |
| Agents et outils | [Agents](../../architecture/agents-v0.5.md) |
| Apprentissage supervisé | [Learning](../../architecture/learning-v0.6.md) |
| Mémoire | [Memory](../../architecture/advanced-memory-v1.6.md) |
| Compétences déclaratives | [Skills v1.2](../../architecture/skills-evolution-v1.2.md) |
| Sélection de modèles | [Model Router](../../architecture/model-router-v1.7.md) |
| Organisation et agenda | [Agenda](../../architecture/agenda-scheduler-v1.16.md) |
| Maintenance | [Self-maintenance](../../architecture/self-maintenance-v1.0.1.md) |

Les références décrivent des révisions précises, leurs limites et travaux en attente. L’implémentation décrite commence par des opérations fixes, des versions immuables, des tests de fixtures, un examen et une activation distincts ; ce n’est pas un langage d’exécution arbitraire. Chaque révision exige ses propres preuves d’acceptation.

### Familles d’extension

| Famille | Exemples d’objectifs |
| --- | --- |
| Écriture et langue | livres, rédaction, révision, traduction, scénarios, recherche éditoriale |
| Développement | programmation, jeux originaux, sites, applications, tests et documentation |
| Audiovisuel et marketing | images, illustration, design, vidéo, audio, publicité et présentations |
| Connaissances et productivité | bibliothèque, recherche, projets, agenda, tableurs et analyse |
| Réseaux et confidentialité | VPN, P2P, décentralisation, partage autorisé et confidentialité |
| Sécurité défensive | audit, diagnostic et analyse de vulnérabilités en environnement autorisé |
| Opération locale | automatisation supervisée, sauvegardes, maintenance et surveillance |

Ce sont des objectifs d’extension et non des fonctions intégralement livrées. L’adoption dépend de la priorité, de l’autorisation, du matériel, des droits d’usage, de l’intégration et de l’acceptation. L’indépendance de NEXUS reste la priorité opérationnelle. Une compétence ne peut accorder de permissions, contourner Guardian, masquer des défaillances ni dépasser le périmètre autorisé.

## Architecture

Foundation associe une interface native à des services locaux. La stratégie consiste à rendre le noyau opérationnel indépendant d’un fournisseur unique et à permettre des intégrations contrôlées.

| Couche | Responsabilité |
| --- | --- |
| Bureau React/Tauri | interaction, affichage de l’état et commandes utilisateur |
| Backend FastAPI | API locale authentifiée, règles, persistance et orchestration |
| SQLite | données persistantes et traces locales |
| Ollama | inférence locale pour le chat ; modèles et exigences variables |
| Guardian | autorisation, révocation et interruption |
| Agents, mémoire et compétences | capacités supervisées et périmètre délimité |
| Mission | proposition de coordination d’objectifs persistants sans dupliquer les moteurs existants |

Flux conceptuel : utilisateur → bureau → backend → autorisation et sélection de capacité → exécution limitée → résultat et preuve. Cette vue architecturale ne prouve pas la couverture de tous les mécanismes. Le fonctionnement hors ligne par défaut ne rend pas toutes les intégrations externes accessibles sans internet.

[Ecossistema](../../ECOSYSTEM.md) · [Guardian](../../architecture/guardian-v0.4.md) · [Mission](../../architecture/nexus-mission.md) · [NCP-001](../../roadmaps/NCP-001.md)

## Premiers pas

Foundation vise Linux en local. Le développement utilise Python 3.12+, uv, Node.js 22, npm, Rust/Cargo et les bibliothèques Tauri 2. Le chat utilise Ollama avec un modèle local. Matériel et mémoire dépendent du modèle et de l’usage ; aucun minimum non validé n’est publié.

Suivre les commandes et le guide d’installation/récupération pour sauvegarde et retour arrière. Les installations gérées ont leurs propres procédures. Maintenir l’API en loopback.

[Introduction locale](README.md) · [Backend](../../../apps/backend/README.md) · [Desktop](../../../apps/desktop/README.md) · [Installation et récupération](../../guides/mvp-installation-recovery.md)

Vérifier modèle, permissions, ressources et révision. Révoquer les autorisations inutiles. Ne pas partager les tokens ni la base privée. Valider en isolation avant de mettre à jour l’installation active. En cas d’échec, conserver logs et SHA. Une PR ou CI réussie n’équivaut pas à l’acceptation physique du Launcher.

## Gouvernance

L’autorité du propriétaire, le contrôle humain, la vérité vérifiable et la sécurité guident NEXUS. Son indépendance est opérationnelle et technologique, jamais indépendante de la volonté du propriétaire. La Constitution approuvée le 01/12/2026 reste applicable ; R2 est un projet soumis au fondateur sans effet normatif automatique. Les changements normatifs exigent une décision explicite. La documentation ne délègue pas de permissions et n’autorise ni publication, ni merge, ni déploiement.

- [Référence constitutionnelle](../../../CONSTITUTION.md)
- [Constitution en vigueur](../../../vault/04-Decisions/Constituicao-NEXUS.md)
- [Traduction du projet R2](constitution-r2.md)
- [PQD-001](../../governance/NEXUS-PQD-001.md)
- [NCP-001](../../roadmaps/NCP-001.md)
- [Contribution, sécurité et licences](participation.md)

## Source portugaise

[Wiki](../../wiki/README.md) · [Capacités et compétences](../../wiki/capabilities.md) · [Architecture](../../wiki/architecture.md) · [Premiers pas](../../wiki/getting-started.md) · [Gouvernance](../../wiki/governance.md)

## Références techniques (portugais)

- [Rôles des agents](../../agents/README.md)
- [Catalogue éditorial de 36 catégories de compétences](../../skills/README.md)
- [Index de l’architecture technique](../../architecture/README.md)

Ces catégories ne sont pas des compétences exécutables et ces documents ne confèrent aucune permission.

- [Navigation technique et familles de capacités](technical-overview.md)
