# Architecture — Tsuzuku

```mermaid
flowchart LR
    subgraph sources[Sources]
        K[Kaggle CSV 2020<br/>109 M interactions MAL]
        MAL[API officielle<br/>MyAnimeList]
        A[API GraphQL<br/>AniList]
    end

    subgraph pipeline[pipeline/]
        S[PySpark<br/>nettoyage, Parquet, features]
        M[Marts analytiques<br/>courbes de drop]
        D[Modèle de drop<br/>scikit-learn]
        R[Recommandation ALS<br/>Spark MLlib]
        E[Embeddings<br/>sentence-transformers]
        AF[Ingestion<br/>Airflow en dev<br/>Cloud Run Jobs en prod]
    end

    subgraph pg[PostgreSQL 16 + pgvector, Neon en prod]
        C[(catalog<br/>œuvres, stats, sagas,<br/>embeddings)]
        MA[(mart)]
        AP[(app)]
        BI[(bi<br/>vues lecture seule)]
    end

    ART[(Artefacts modèles<br/>models/ ou Cloud Storage)]
    API[backend/ FastAPI<br/>Cloud Run]
    LLM[Groq, offre gratuite<br/>assistant IA]
    WEB[frontend/ Next.js<br/>PWA, Vercel]
    PBI[Power BI Desktop]
    U((Utilisateurs))

    K --> S
    S --> M --> MA
    S --> D --> ART
    S --> R --> ART
    MAL -->|quotidien : saison en cours,<br/>synopsis réparés| AF
    A -->|hebdo : mangas, manhwas,<br/>jaquettes, relations| AF
    AF -->|upserts, séries et sagas| C
    C --> E --> C
    ART --> API
    C --> API
    MA --> API
    AP <--> API
    API <--> LLM
    API <--> WEB <--> U
    C & MA & AP --> BI
    BI -->|rôle tsuzuku_bi, mode Import| PBI
```

Sources et choix : API officielle MyAnimeList à la place de Jikan
([ADR 017](decisions/017-api-officielle-myanimelist.md)), synopsis réparés par le job quotidien
([ADR 020](decisions/020-synopsis.md)), relations AniList → séries et sagas
([ADR 019](decisions/019-sagas.md)), PWA et service worker ([ADR 015](decisions/015-pwa.md)),
Power BI sur des vues en lecture seule ([ADR 016](decisions/016-power-bi.md)), assistant sur
l'offre gratuite de Groq ([ADR 018](decisions/018-assistant-ia.md)), production Vercel, Cloud
Run et Neon ([ADR 014](decisions/014-deploiement.md)). Détail de l'ingestion :
[ingestion.md](ingestion.md) ; routes de l'API : [api.md](api.md).

## Schémas Postgres

- **catalog** : œuvres, genres, tags, embeddings, stats quotidiennes MyAnimeList
- **app** : comptes, listes et choix d'onboarding des utilisateurs Tsuzuku (tables `users`,
  `list_entry`, `onboarding_choice`), créés et modifiés **uniquement** par les migrations Alembic
  de l'API ; `catalog` et `mart` appartiennent au pipeline ([ADR 008](decisions/008-comptes-et-listes.md))
- **mart** : agrégats analytiques produits par Spark (courbes de drop, rétention, runs de modèles)
- **bi** : vues lues par Power BI, seule surface accessible au rôle lecture seule `tsuzuku_bi`
  ([ADR 016](decisions/016-power-bi.md))

Détail des tables : [SPEC.md § 5](SPEC.md).

Les métadonnées d'Airflow (runs, états des tâches) vivent dans une base séparée, `airflow`, sur
le même serveur Postgres.

## Ingestion (phase 6)

- **`mal_daily_ingest`** (tous les jours, 06:00 UTC) : saison en cours + watchlist (API officielle
  MyAnimeList, [ADR 017](decisions/017-api-officielle-myanimelist.md) ; Jikan jusqu'au 2026-12-04)
  → `catalog.media` (nouveaux animes) et `catalog.media_daily_stats` (une ligne par anime et par
  jour, colonne `in_season`).
- **`anilist_catalog_sync`** (le lundi, 05:00 UTC) : titres les plus populaires d'AniList →
  `catalog.media` (manga, manhwa, manhua), `catalog.media_genre`, `catalog.media_tag`, puis
  couvertures manquantes des animes par idMal (tâche `anime_covers`, phase 8), relations entre
  œuvres puis séries et sagas → `catalog.media_saga` (tâches `relations` et `sagas`, ADR 019).
- **`mal_daily_ingest`** finit par la tâche `synopses` : synopsis tronqués du dataset 2020
  réparés depuis l'API MyAnimeList, au plus 900 par jour (ADR 020).
- Chaque tâche écrit d'abord la réponse brute dans `data/raw/<source>/<date>/`, puis charge par
  upsert (sauf `synopses`, qui note chaque anime demandé dans `catalog.synopsis_fetch`) ; un
  rapport de contrôle va dans `reports/ingestion/`.
- **`/trending`** lit le dernier snapshot de `catalog.media_daily_stats` (saison seulement),
  daté et marqué « ancien » au-delà de 2 jours ; aucun appel externe pendant une requête.
- L'embedding des œuvres (flèche `catalog → Embeddings`) est un traitement par lots hors
  Airflow, relancé à la main (`make embeddings` en local, copié en production par
  `make db-publish`, ADR 013) : une œuvre ingérée ou un synopsis
  réparé n'est pris en compte par les recos par le contenu qu'au passage suivant.

Choix et limites : [ADR 007](decisions/007-airflow-ingestion.md).

## Front (phase 8)

- Le navigateur ne parle qu'à `frontend/` (Next.js), qui relaie `/api/*` vers `backend/` :
  même origine, cookie de session `httpOnly` envoyé tout seul, pas de CORS.
- Accueil rendu côté serveur (sections en streaming) ; pages de compte côté navigateur
  (TanStack Query). `proxy.ts` renvoie vers la connexion sans cookie ; l'API reste seule juge.
- Tokens et composants : [DESIGN.md](DESIGN.md). Choix et limites : [ADR 009](decisions/009-front-next.md).
