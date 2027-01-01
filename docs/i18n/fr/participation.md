# Participation — NEXUS

[Português (Brasil)](../../../CONTRIBUTING.md) · [English](../en/participation.md) · [Español](../es/participation.md) · [Français](../fr/participation.md) · [Русский](../ru/participation.md) · [日本語](../ja/participation.md) · [简体中文](../zh-CN/participation.md)

[Wiki NEXUS](wiki.md) · [Introduction locale](README.md)

Traduction informative. Les sources portugaises prévalent. Les guides techniques complets et spécifications sont liés, non traduits ici.

## Contribuer

Les contributions visent à améliorer l’utilité, l’indépendance, la sécurité et la qualité sans compromettre l’environnement actif du propriétaire.

### Avant de commencer

Lire la Constitution en vigueur, PQD-001, AGENTS.md et l’état des licences. Les propositions peuvent être discutées ; l’acceptation et la licence de code externe requièrent une décision explicite des responsables.

[Constitution en vigueur](../../../vault/04-Decisions/Constituicao-NEXUS.md) · [PQD-001](../../governance/NEXUS-PQD-001.md) · [AGENTS.md](../../../AGENTS.md) · [LICENSING.md](../../../LICENSING.md)

### Processus

1. Identifier problème, révision de référence, exigences et impact.
2. Concilier avec les composants existants et obtenir l’autorisation du périmètre.
3. Travailler sur une branche distincte fondée sur un SHA connu. Ne pas interférer avec les branches d’acceptation, services ou installation active.
4. Ajouter documentation, tests positifs/négatifs et régressions pertinentes.
5. Ouvrir une PR brouillon avec objectif, périmètre, fichiers, SHA, preuves, limites et rollback applicable.
6. Attendre examen indépendant et acceptation ; merge et déploiement exigent une autorisation spécifique.

### Qualité

Préserver Guardian, confidentialité, compatibilité locale et PQD-001. Justifier toute dépendance par besoin, origine, licence et impact sur les ressources. Ne pas publier de données personnelles, tokens ou logs privés. Distinguer suggestions, implémentation et résultats démontrés. Suivre le standard éditorial et le modèle de PR.

[Standard éditorial](../../editorial/standard.md) · [Modèle PR](../../../.github/PULL_REQUEST_TEMPLATE.md)

## Sécurité

NEXUS privilégie exécution locale, moindre privilège, autorisation, révocation, isolation et récupération. Guardian est le composant de contrôle ; documents, agents, contenu externe et modèles n’ont pas autorité pour modifier les permissions.

### Signaler une vulnérabilité

Ne pas publier d’exploits actifs, identifiants, données personnelles ou preuves sensibles dans les issues publiques. Utiliser un canal privé confirmé par les mainteneurs ; sinon demander des instructions sans détails sensibles. Aucun délai de correction garanti. Fournir version et SHA, composant, impact, conditions de reproduction autorisées et preuves expurgées. Tester uniquement les systèmes propres ou expressément autorisés, sans toucher à l’installation active.

### Réponse

Triage, confinement, reproduction isolée, correction, régressions et examen indépendant suivent PQD-001. Une mitigation ne constitue pas une résolution de la cause racine sans preuve. Ne pas désactiver Guardian pour corriger un incident. Support par version et canal formel de divulgation coordonnée restent à définir. Aucune certification ni invulnérabilité n’est revendiquée.

## État des licences

Licence en attente : aucun droit n’est accordé. La révision de référence ne contient pas de LICENSE identifié. Aucun usage, copie, distribution, modification ou commercialisation n’est autorisé par ce texte. Le fondateur doit décider des conditions pour noyau, bureau, backend, SDK, outils, documentation, identité visuelle, marque, personnages, ressources créatives, modèles, poids, services, bibliothèques, composants tiers, contributions externes, distribution et éventuel usage commercial. Documenter les termes réels par composant ; ne pas présumer une licence unique. Données privées, secrets et collections personnelles ne sont pas proposés à la distribution. Inventorier propriété et dépendances, choisir un modèle, vérifier compatibilité, enregistrer décision, puis ajouter textes et notices après examen. Pas de licence standard avant approbation. La Constitution n’est pas une licence ; contribuer n’accorde pas de droits.

## Source portugaise

[CONTRIBUTING.md](../../../CONTRIBUTING.md) · [SECURITY.md](../../../SECURITY.md) · [LICENSING.md](../../../LICENSING.md)
