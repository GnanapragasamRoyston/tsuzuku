# ADR 020 — Synopsis tronqués du dataset 2020 : réparation depuis l'API MyAnimeList

**Date** : 2026-12-07 · **Statut** : accepté (Royston a choisi le 2026-12-07 de corriger les
synopsis avant de finir le README de la phase 15)

## Contexte
Les captures de la phase 15 montraient la fiche de Fate/Zero avec un synopsis qui commençait par
« h the promise of granting any wish… » au lieu de « With the promise… ». Le défaut vient du CSV
Kaggle (`anime_with_synopsis.csv`, colonne `sypnopsis`) : ni Spark, ni le chargement, ni l'API ne
coupent le texte. Un tiers des synopsis du fichier commencent par une minuscule, donc au milieu
d'un mot (mesure dans `reports/exploration_2026-12-07.json`, entrée `synopsis_truncation`). Ces
textes sont affichés sur les fiches et entrent dans les embeddings des recos par le contenu
(ADR 013).

## Décision
- **Source : l'API officielle MyAnimeList** (`GET /anime/{mal_id}?fields=synopsis`), déjà utilisée
  par le job quotidien (ADR 017), gratuite, et source du dataset. L'appel se fait par `mal_id` :
  la réponse est toujours la fiche de la même œuvre.
- **Détection** : un synopsis qui commence par une lettre minuscule est tronqué (aucune fiche MAL
  complète ne commence ainsi).
- **Réparation** (`ingestion/synopsis.py`, calcul pur et testé) ; chaque anime reçoit l'un de ces
  résultats :
  - `restored` : le texte tronqué apparaît à 12 caractères au plus du début de la fiche actuelle,
    donc c'est le même texte auquel il manquait quelques lettres ;
  - `replaced` : MAL a réécrit le synopsis depuis 2020 (vu sur Death Note, Naruto, Your Lie in
    April). La version actuelle, complète, remplace la tronquée, et elle est comptée à part ;
  - `unusable` : réponse vide ou elle-même tronquée, l'ancien texte reste ;
  - `missing` : fiche illisible chez MAL (404, ou autre erreur client définitive : 403…),
    l'ancien texte reste.

  La réponse passe par le même nettoyage que les synopsis de l'ingestion quotidienne
  (`clean_text` : balises, entités, espaces), qui retire aussi la mention finale
  « [Written by MAL Rewrite] ». Elle est absente du dataset : sans ce retrait, seules les fiches
  réparées l'auraient affichée.
- **Rythme** : tâche `synopses` à la fin de `mal_daily_ingest`. Deux budgets par exécution : au
  plus 900 animes (`ingestion.mal.synopsis_max_per_run`, 15 minutes à une requête par seconde) et
  au plus 15 minutes (`synopsis_max_minutes`), car le job Cloud Run est tué à 30 minutes. Les plus
  populaires passent en premier : ce sont les fiches les plus vues. Même passage à la main :
  `make synopses`.
- **Une seule demande par anime** : chaque résultat est noté dans `catalog.synopsis_fetch`, et un
  anime noté n'est plus redemandé. Un échec passager (réseau, 5xx, quota 429) n'est pas noté, et
  l'anime est redemandé le lendemain.
- **Une panne n'empêche pas le reste du job** : au-delà de `max_failure_share` des animes du
  passage (3 échecs au moins), la tâche **s'arrête sans échouer**, et le rapport l'indique
  (`stopped`, `failures`). C'est une tâche de rattrapage : la faire échouer relancerait tout le job
  quotidien (Cloud Run, une relance), dont les statistiques du jour sont déjà chargées.
- **Un rechargement ne défait pas la réparation** : `make spark` relit le CSV et met à jour
  `catalog.media` par upsert. Un synopsis noté `restored` ou `replaced` n'y est pas écrasé
  (`db/loader.py`, même principe que les jaquettes validées), sinon il redeviendrait tronqué sans
  jamais être redemandé.

## Alternatives écartées
- **AniList** (déjà utilisé pour les mangas) : ses descriptions sont rédigées autrement que celles
  de MAL. On ne pourrait pas vérifier qu'il s'agit du même texte, et le style changerait d'une
  fiche à l'autre.
- **N'accepter que `restored`** (première version de ce chantier) : les synopsis réécrits chez MAL
  restaient tronqués. Or ce sont surtout des animes très populaires, donc les fiches les plus
  vues. Comme l'appel se fait par `mal_id`, prendre la version actuelle ne risque pas de mélanger
  deux œuvres.
- **Corriger dans Spark** : le CSV ne contient pas les lettres perdues ; seule une source externe
  peut les rendre.
- **Tout réparer d'un coup en production** : près de 2 heures d'appels en local (8 passages),
  au-delà de la limite de 30 minutes. Le job quotidien finit la file en une semaine environ, sans
  rien changer à l'infrastructure.

## Mesures
Réparation complète en base locale le 2026-12-07 (`reports/exploration_2026-12-07.json`,
entrées `synopsis_truncation` et `synopsis_repair_local`) :

| Mesure | Valeur |
|---|---|
| Synopsis tronqués dans le CSV | 5 266 sur 15 461 (34 %) |
| `restored` (même texte, début retrouvé) | 4 605 |
| `replaced` (texte réécrit chez MAL) | 613 |
| `unusable` / `missing` | 6 / 42 |
| Encore tronqués après réparation | 48 |
| Passages / arrêtés par la limite de 15 min | 8 / 5 |
| Échecs passagers (redemandés ensuite) | 20 |

Un passage demande de 540 à 900 animes : un échec passager coûte jusqu'à 5 essais, d'où la
limite en temps. La production vide donc la file en une semaine environ.

## Conséquences et limites
- Les embeddings ne sont recalculés qu'au prochain `make embeddings` (ADR 013) : jusque-là, les
  recos par le contenu utilisent l'ancien texte.
- Un synopsis `replaced` décrit l'œuvre telle que MAL la présente aujourd'hui, et non plus le texte
  de 2020. Le dataset sert à l'entraînement, pas à l'affichage ; aucun modèle n'utilise le synopsis
  à part les embeddings.
- `make db-publish` (catalogue local → production) recopie `catalog.media` **et**
  `catalog.synopsis_fetch` ensemble : la production reste cohérente, avec l'état réparé de la
  base locale.
