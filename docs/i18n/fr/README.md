# NEXUS

[Português (Brasil)](../../../README.md) · [English](../en/README.md) · [Español](../es/README.md) · [Français](../fr/README.md) · [Русский](../ru/README.md) · [日本語](../ja/README.md) · [简体中文](../zh-CN/README.md)

[Wiki NEXUS](wiki.md) · [Contribution, sécurité et licences](participation.md)

**Intelligence personnelle locale, évolutive et sous contrôle humain.**

NEXUS (Neural Engine for eXecution, Understanding and System) est un projet d’assistant IA personnel réunissant dialogue, mémoire, connaissances, planification, outils et agents sur l’ordinateur. Il vise un fonctionnement sans dépendance obligatoire à l’IA en nuage et transforme les connaissances en actions vérifiables, avec permissions explicites, traces et récupération, sans remplacer l’autorité humaine.

## Ce qui distingue NEXUS

- Local-first : traitement local par défaut et intégrations externes facultatives.
- Contrôle humain : Guardian contrôle autorisation, révocation et arrêt ; les compétences n’accordent pas de permissions.
- Indépendance technologique : modèles et outils remplaçables, sans promesse de compatibilité universelle.
- Continuité : mémoire persistante, apprentissage supervisé, traces et récupération.
- Évolution vérifiable : critères qualité, tests et examen indépendant.

## Capacités et orientations

- Dialogue et connaissances : chat local Ollama, mémoire persistante et apprentissage supervisé.
- Organisation et exécution : agents, planification, tâches, ressources et intégrations contrôlées ; disponibilité selon la révision.
- Compétences : opérations déclaratives versionnées, examen et activation séparés ; pas d’exécution arbitraire de code.
- Développement : développement et validation supervisés ; indépendance et résilience à démontrer.
- Objectifs d’extension : rédaction, révision, livres, jeux originaux, sites web, images, vidéo, audio, publicité, VPN, P2P, partage autorisé et sécurité défensive. Ces fonctions ne sont pas toutes livrées ni validées.

## Architecture et Linux

Foundation est la ligne locale officielle. Bureau React/TypeScript/Tauri (Rust), backend Python/FastAPI, SQLite et chat Ollama local. L’historique et les sauvegardes de l’ancien système sont préservés. Prérequis : Python 3.12+, uv, Node.js 22, npm, Rust/Cargo, bibliothèques Tauri 2 sous Linux, Ollama et un modèle local. Maintenir les services en loopback ; le matériel requis dépend du modèle.

Backend: `127.0.0.1:8765` · SQLite: `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db`.

Depuis la racine du dépôt, lancer le backend et le bureau dans deux terminaux :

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

À la racine, `bash scripts/validate-foundation.sh` teste backend et frontend et compile le frontend ; `--native` ajoute les tests Rust du transport de chat (arrêt Guardian inclus), la compilation native et le smoke test de la fenêtre Tauri. `scripts/install-autostart.sh --enable-standalone` active seulement le backend autonome pour la prochaine session, sans démarrer le service ; ne pas l’utiliser avec une installation gérée. Foundation ne migre pas les anciennes bases au démarrage.

## Documentation et participation

- [README canonique en portugais](../../../README.md)
- [Wiki (portugais)](../../wiki/README.md)
- [Catalogue des capacités (portugais)](../../wiki/capabilities.md)
- [Installation et récupération](../../guides/mvp-installation-recovery.md)
- [Roadmap](../../roadmaps/README.md)
- [Constitution — cadre de gouvernance](../../../CONSTITUTION.md)
- [Constitution révision 2 — traduction informative](constitution-r2.md)
- [PQD-001](../../governance/NEXUS-PQD-001.md)
- [Contribution](../../../CONTRIBUTING.md)
- [Sécurité](../../../SECURITY.md)
- [État des licences](../../../LICENSING.md)
- [Instructions aux agents](../../../AGENTS.md)

Projet en développement et validation progressive. Une proposition n’est pas une fonction disponible ; une révision candidate n’est pas une version installée. Licence définitive en attente. Le texte portugais prévaut ; les références peuvent être en portugais ou anglais.
