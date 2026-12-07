# Ingestion — Tsuzuku

Deux DAG Airflow (2.11, dans Docker) gardent le catalogue à jour. Le code métier vit dans
`pipeline/src/tsuzuku_pipeline/ingestion/` et se teste sans Airflow ; les DAG ne font
qu'enchaîner les tâches. En production, le même code tourne en jobs Cloud Run lancés par Cloud
Scheduler (Airflow reste l'orchestrateur de dev et de démo, SPEC § 9 ;
[deploy.md](deploy.md)). Vue d'ensemble : [README](../README.md).

## Lancement

Lancement : `make up` (base), `make airflow-keys` (une seule fois : clés et mot de passe admin
aléatoires écrits dans `.env`, jamais affichés), puis `make airflow-up`. Interface :
http://localhost:8080, identifiants `AIRFLOW_ADMIN_USER` / `AIRFLOW_ADMIN_PASSWORD` dans `.env`.
Lancer un DAG sans attendre son planning : `make airflow-trigger DAG=anilist_catalog_sync`.
Vérifier que les DAG se chargent : `make airflow-test`.

## Les deux DAG

| DAG | Planning | Tâches | Sortie |
|---|---|---|---|
| `mal_daily_ingest` | tous les jours, 06:00 UTC | `collect` → `fetch_stats` → `load` → `quality_check` → `synopses` | stats MAL de la saison en cours + watchlist → `catalog.media_daily_stats` ; synopsis tronqués du dataset 2020 réparés dans `catalog.media` |
| `anilist_catalog_sync` | le lundi, 05:00 UTC | `fetch_pages` → `load` → `quality_check` → `anime_covers` → `relations` → `sagas` | 5 000 titres les plus populaires (manga, manhwa, manhua) → `catalog.media`, genres, tags ; relations entre œuvres → séries et sagas |

Principes : réponses brutes écrites d'abord dans `data/raw/<source>/<date>/` (une tâche se relance
seule, sans rappeler l'API ; seule exception, `synopses`, qui note chaque anime demandé dans
`catalog.synopsis_fetch`) ; upserts idempotents (relancer ne crée aucun doublon) ; limites de
débit respectées (1 requête/s pour MyAnimeList, 2,1 s entre deux appels AniList, retries avec
`Retry-After`) ; contrôle qualité et rapport JSON à chaque exécution (`reports/ingestion/`) ; les
colonnes du dataset 2020 utilisées par le modèle de drop ne sont jamais modifiées.

## AniList, exécuté pour de vrai

**AniList, exécuté pour de vrai** (source : `reports/exploration_2026-11-20.json`, mesure
`anilist_first_runs`) : 5 000 titres récupérés en 100 pages (3,5 minutes pour la récupération à
la 1re exécution). Catalogue final : 3 715 mangas, 1 103 manhwas et 182 manhuas, avec 344 tags
(36 233 liens œuvre-tag). Une relance sur le même intervalle a donné 0 insertion et 5 000 mises à
jour : l'upsert est bien idempotent.

## MyAnimeList à la place de Jikan

**MyAnimeList à la place de Jikan** ([ADR 017](decisions/017-api-officielle-myanimelist.md)) :
l'API bénévole Jikan, prévue au départ, n'acceptait plus aucune connexion (ni de chez Royston, ni
depuis Google Cloud ; mesure `jikan_first_run` de la phase 6, puis échecs quotidiens du job de
production). Le job lit maintenant l'API officielle MyAnimeList (identifiant d'application, même
source que le dataset d'entraînement).

`/trending` sert le dernier relevé en base (`catalog.media_daily_stats`, animes de la saison),
daté, marqué « ancien » au-delà de 2 jours (`api.trending_max_age_days`) ; plus aucun appel
externe pendant une requête.

## Réparation des synopsis (tâche `synopses`)

Une partie des synopsis du dataset Kaggle 2020 est tronquée au début (le texte commence au
milieu d'une phrase). La dernière tâche de `mal_daily_ingest` les répare depuis l'API officielle
MyAnimeList : au plus 900 œuvres et 15 minutes par exécution quotidienne, les plus populaires
d'abord, jusqu'à épuisement de la file. Même passage à la main : `make synopses`. Choix et
limites : [ADR 020](decisions/020-synopsis.md).

Mesures de la réparation complète en base locale le 2026-12-07
(`reports/exploration_2026-12-07.json`, entrées `synopsis_truncation` et `synopsis_repair_local`) :

- 5 266 synopsis tronqués sur 15 461 dans le CSV (34 %), tous demandés à MyAnimeList ;
- 4 605 retrouvés à l'identique (`restored`), 613 remplacés par le texte réécrit depuis chez MAL
  (`replaced`), 6 réponses inutilisables, 42 fiches absentes : 48 synopsis restent tronqués ;
- 8 passages, dont 5 arrêtés par la limite de 15 minutes (de 540 à 900 animes par passage) ;
  20 échecs passagers, tous redemandés au passage suivant. En production, la file se vide donc
  en une semaine environ.

## Relations et sagas (tâches `relations` et `sagas`)

Les deux dernières tâches de `anilist_catalog_sync` récupèrent les relations entre œuvres
d'AniList (lots de 50 œuvres par requête GraphQL, 2,1 s entre deux requêtes, au plus 250
requêtes par passage) puis calculent les **séries** (saisons d'une même œuvre, ordre de sortie)
et les **sagas** (toute la franchise) dans `catalog.media_saga`. Les liens « personnage commun »
et « autre » sont exclus. Même calcul à la main : `make sagas`. Mesures de la 1re récupération
(base locale, `reports/exploration_2026-12-07.json`) : 21 412 œuvres demandées, 18 912 trouvées,
31 974 relations, 430 requêtes, environ 15 minutes. En production, le premier remplissage
(au plus 250 requêtes par passage) a été fait à la main le 2026-12-07 en deux exécutions du job
`tsuzuku-anilist-weekly` (14 puis 12 minutes) ; les lundis suivants ne demandent que les œuvres
nouvelles. Choix et limites : [ADR 019](decisions/019-sagas.md).

## Jaquettes

Couvertures : le dataset 2020 n'a pas d'images. `make covers` (et le DAG AniList chaque semaine)
les récupère sur AniList par identifiant MAL, dans la plus grande taille proposée ; les
œuvres sans image ont une jaquette de secours composée (palette « jaquette » de DESIGN.md).
Couverture par type, source et popularité : `make covers-report` →
`reports/covers_coverage.json`. Titres : le titre anglais d'abord (« Solo Leveling »), le romaji
reste cherchable. Choix : [ADR 012](decisions/012-qualite-des-jaquettes.md).

Choix et limites de l'ingestion : [ADR 007](decisions/007-airflow-ingestion.md).
