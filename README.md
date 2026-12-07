# Tsuzuku 続く

> Suivi d'animes, mangas et manhwas, façon Letterboxd, qui recommande quoi regarder ou lire et
> **prévient avant le décrochage** : risque de drop personnel, épisode critique, point de non-retour.

**En ligne : [tsuzuku-eight.vercel.app](https://tsuzuku-eight.vercel.app)** — installable sur
téléphone en PWA ([/installer](https://tsuzuku-eight.vercel.app/installer)).

**In English:** Tsuzuku is a Letterboxd-style tracker for anime, manga and manhwa that recommends what
to watch or read next and warns users before they are likely to drop a series. It is built on a Big Data
pipeline: 109 M MyAnimeList interactions processed with PySpark, a drop-risk classifier (scikit-learn),
implicit ALS recommendations (Spark MLlib), content-based recommendations (embeddings + pgvector), daily
ingestion with Airflow, a FastAPI backend and a Next.js PWA on Cloud Run, Neon and Vercel free tiers.

<table>
<tr><td width="50%"><img src="docs/screenshots/accueil.png" alt="Accueil de Tsuzuku : titre « Note ce que tu regardes. On te dit quand tu vas décrocher. », bouton « Commencer avec 10 titres » et rangée des animes populaires"></td>
<td width="50%"><img src="docs/screenshots/fiche-drop.png" alt="Fiche de Fate/Zero : histogramme « Où les gens lâchent » par épisode, épisode critique en corail et point de non-retour en bleu"></td></tr>
<tr><td><img src="docs/screenshots/fiche-saga.png" alt="Section « Dans la même saga » de la fiche Fate/Zero : saisons de la saga Fate/stay night numérotées dans l'ordre de sortie, l'œuvre consultée marquée « tu es ici »"></td>
<td><img src="docs/screenshots/pour-toi.png" alt="Page « Pour toi » : recommandation à la une, Attack on Titan Season 2, avec « Parce que tu as aimé Attack on Titan » et le lien « Pourquoi cette reco ? »"></td></tr>
<tr><td><img src="docs/screenshots/ma-liste.png" alt="Ma liste : onglets par statut, Fate/Zero en cours avec sa progression, boutons « +1 ép. » et « J'ai lâché », recommandations « Pour toi » dans la colonne de droite"></td>
<td><img src="powerbi/screenshots/02-courbes-drop.png" alt="Tableau de bord Power BI : courbe de drop de Toradora!, épisode critique 3 (corail), point de non-retour 11 (bleu)"></td></tr>
</table>
<p align="center">
<img src="docs/screenshots/fiche-375.png" width="260" alt="Fiche Fate/Zero sur mobile (375 px) : jaquette, lien « Proposer une jaquette », progression et barre de navigation en bas d'écran">
<img src="docs/screenshots/ma-liste-375.png" width="260" alt="Ma liste sur mobile (375 px) : onglets par statut, Fate/Zero en cours, puis les recommandations « Pour toi »">
</p>

## En chiffres

| Indicateur | Valeur | Source |
|---|---|---|
| Interactions MyAnimeList brutes | 109 224 747 | [data_quality.json](reports/data_quality.json) |
| Utilisateurs distincts dans les listes | 325 770 | [data_quality.json](reports/data_quality.json) |
| Animes après filtre des contenus adultes | 16 214 | [data_quality.json](reports/data_quality.json) |
| Animes avec épisode critique calculé | 3 339 | [marts_summary.json](reports/marts_summary.json) |
| Modèle de drop : PR-AUC au test (plancher) | 0,432 (0,056) | [drop_metrics.json](reports/drop_metrics.json) |
| Modèle de drop : ROC-AUC au test | 0,901 | [drop_metrics.json](reports/drop_metrics.json) |
| Notes servant à l'ALS | 56 272 898 | [reco_metrics.json](reports/reco_metrics.json) |
| ALS implicite : NDCG@10 au test (popularité) | 0,493 (0,193) | [reco_metrics.json](reports/reco_metrics.json) |
| Catalogue AniList : mangas / manhwas / manhuas | 3 715 / 1 103 / 182 | [exploration_2026-11-20.json](reports/exploration_2026-11-20.json) |
| Sagas (au moins 2 œuvres) / œuvres regroupées | 2 408 / 9 402 | [exploration_2026-12-07.json](reports/exploration_2026-12-07.json) |
| Assistant : bon document dans les 3 premiers passages | 89 % des 18 questions | [assistant_eval.json](reports/assistant_eval.json) |

Toutes les phases : [reports/key_figures.md](reports/key_figures.md) (`make figures`, sans recalcul).

## Architecture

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

Schémas Postgres et détails : [docs/architecture.md](docs/architecture.md).

## Stack

- **Données et ML** : Python 3.11, PySpark 3.5 (Java 17), Spark MLlib (ALS), scikit-learn, sentence-transformers, Apache Airflow 2.11
- **Back** : FastAPI, PostgreSQL 16 + pgvector, SQLAlchemy 2 + Alembic, argon2
- **Front** : Next.js 16 (App Router, TypeScript), Tailwind v4, TanStack Query, Serwist (PWA)
- **Qualité** : pytest, Vitest, Playwright + axe-core, ruff, pip-audit, bandit, GitHub Actions
- **Production** : Vercel, Google Cloud Run + Cloud Storage + Cloud Scheduler, Neon ; Power BI Desktop
- **Monorepo** : `pipeline/`, `backend/`, `packages/tsuzuku-ml` (code ML partagé pipeline ↔ API : fold-in, features de drop, artefacts), `frontend/`, `config/` (`settings.yaml` : seeds, seuils, chemins ; `watchlist.yaml`), `infra/`, `docs/`, `reports/`, `powerbi/`

## Ce que fait chaque brique

- **Données et Spark.** Dataset « Anime Recommendation Database 2020 » (Kaggle `hernan4444/anime-recommendation-database-2020`, licence **CC0-1.0**, collecté sur MyAnimeList début 2020) → Parquet en couches staging/clean, contenus adultes exclus partout (`Rating` en `Rx` ou genre `Hentai`), rapport qualité ; Spark calcule ensuite les marts (courbes de drop, épisode critique, rétention) chargés dans Postgres. [ADR 002](docs/decisions/002-donnees-brutes-parquet.md), [ADR 003](docs/decisions/003-marts-drop-et-chargement-postgres.md), [docs/data.md](docs/data.md), [reports/data_quality.md](reports/data_quality.md).
- **Modèle de drop.** Classifieur « cet utilisateur va-t-il lâcher cet anime ? », features calculées par Spark sur tout le jeu, trois modèles scikit-learn comparés, artefact servi par l'API. [ADR 004](docs/decisions/004-modele-de-drop.md).
- **Recommandation ALS.** Popularité vs ALS explicite et implicite (Spark MLlib) ; un nouvel utilisateur est projeté par *fold-in* (moindres carrés NumPy), sans réentraîner. Sous 5 animes aimés connus du modèle, l'API sert la popularité. [ADR 005](docs/decisions/005-recommandation-als.md), [ADR 006](docs/decisions/006-api-data.md).
- **Recos par le contenu.** Mangas et manhwas n'ont pas d'historique d'interactions : embeddings multilingues (`multilingual-e5-small`) de titre, genres, tags et synopsis dans pgvector, recherche exacte, score hybride avec la popularité ; cross-média (« tu as aimé l'anime X → manhwa Y »). [ADR 013](docs/decisions/013-recos-par-le-contenu.md).
- **Ingestion.** Deux DAG Airflow : `mal_daily_ingest` (saison en cours par l'API officielle MyAnimeList, puis réparation des synopsis tronqués) et `anilist_catalog_sync` (5 000 titres manga, manhwa, manhua, jaquettes, relations → séries et sagas). Réponses brutes d'abord, upserts idempotents, contrôle qualité à chaque exécution. [docs/ingestion.md](docs/ingestion.md), [ADR 007](docs/decisions/007-airflow-ingestion.md), [ADR 017](docs/decisions/017-api-officielle-myanimelist.md), [ADR 020](docs/decisions/020-synopsis.md).
- **API.** FastAPI : catalogue, saison en cours, comptes et listes, recos, risque de drop, mode démo sans compte. Mots de passe en argon2id, session JWT en cookie `httpOnly`, export et suppression RGPD. [docs/api.md](docs/api.md), [ADR 008](docs/decisions/008-comptes-et-listes.md), [docs/privacy.md](docs/privacy.md).
- **Front et PWA.** Next.js, direction visuelle « Journal de bord » ([docs/DESIGN.md](docs/DESIGN.md)) imposée par le code : valeurs par défaut de Tailwind supprimées, et un test refuse toute couleur, police ou valeur en dur et recalcule les contrastes. Pages : accueil (populaires, mangas et manhwas, un chiffre de drop réel en affiche, saison en cours), inscription et connexion (cookie de session jamais visible du JavaScript), onboarding (au moins 10 œuvres aimées), Ma liste (« +1 ép. », « J'ai lâché », passage en « Terminé » au dernier épisode, saisons regroupées), fiche œuvre (risque de drop personnel, courbe de drop par épisode avec épisode critique et point de non-retour, communauté, note sur 10, « Dans la même saga », « Dans le même esprit »), recherche, Pour toi, profil public (privé par défaut), compte. Le navigateur ne parle qu'au front, qui relaie `/api/*` (même origine, pas de CORS). Service worker Serwist : Ma liste et les fiches déjà vues restent lisibles hors ligne ; cache privé effacé à la déconnexion. Tests : `make web-test` (Vitest) et `make web-e2e` (Playwright sur une base de test et la vraie API : inscription → onboarding → recos → ajout → +1 épisode → fiche et note → profil public → Pour toi, avec axe-core et un contrôle de débordement à 375 et 1440 px). [ADR 009](docs/decisions/009-front-next.md), [ADR 011](docs/decisions/011-front-partie-2.md), [ADR 010](docs/decisions/010-pwa-plutot-que-stores.md), [ADR 015](docs/decisions/015-pwa.md).
- **Production.** Vercel, Cloud Run et Neon, déploiement à chaque CI verte, sans clé de service (voir [Production](#production), [ADR 014](docs/decisions/014-deploiement.md)).
- **Power BI.** Tableau de bord en 6 pages (SPEC § 11, [powerbi/tsuzuku.pbix](powerbi/tsuzuku.pbix)), connecté à la base de production : [vue d'ensemble](powerbi/screenshots/01-vue-ensemble.png), courbes de drop, [studios et genres](powerbi/screenshots/03-studios-genres.png), [saison en cours](powerbi/screenshots/04-saison.png) (capture prise avant le 1er relevé MyAnimeList), [modèles](powerbi/screenshots/05-modeles.png), [activité](powerbi/screenshots/06-activite.png) (vide sous 5 comptes, par anonymat). Rapport en code : relations et mesures posées par l'API Tabular, pages écrites au format PBIR par [build_report.py](powerbi/build_report.py) ([measures.dax](powerbi/measures.dax), taux toujours recalculés à partir des comptes ; [theme.json](powerbi/theme.json), couleurs du site). Seule surface lue : le schéma `bi` (15 vues aux noms stables : sur `catalog` et `mart` dans [views_powerbi.sql](pipeline/src/tsuzuku_pipeline/db/views_powerbi.sql), sur l'activité des comptes en migration Alembic), via le rôle lecture seule `tsuzuku_bi` (`make bi-role`, refusé sur les comptes et les tables brutes, testé), en mode Import (un rafraîchissement réveille Neon quelques secondes, au lieu d'une requête par clic en DirectQuery) ; aucune identité dans les vues, aucune ligne calculée sur moins de 5 comptes. Classements limités aux animes sortis avant 2020 et terminés par au moins 100 comptes (une série en diffusion en 2020 frôlait 100 % de drop). [ADR 016](docs/decisions/016-power-bi.md), [powerbi/GUIDE.md](powerbi/GUIDE.md).
- **Assistant IA.** « Pourquoi cette reco ? » sur chaque carte de Pour toi, et la page **Demande à Tsuzuku** (RAG sur la doc du projet découpée par titre, recherche BM25 en mémoire, sans modèle d'embedding dans l'API). Modèles open source sur l'**offre gratuite de Groq**, relais entre modèles si un quota est atteint. Pas d'invention : une explication reformule des faits calculés par Tsuzuku, affichés sous le texte ; une réponse ne s'appuie que sur des passages cités, et sans passage pertinent le modèle n'est pas appelé. Comptes connectés seulement, plafonds quotidiens, aucune critique ni donnée de compte envoyée, rétention désactivée chez Groq. [ADR 018](docs/decisions/018-assistant-ia.md).
- **Sagas.** Les saisons d'une même œuvre forment une **série**, toute la franchise (films, spin-off, adaptations manga ↔ anime) une **saga**, calculées chaque lundi à partir des relations AniList. Pour toi n'affiche qu'une carte par saga et remplace une suite dont le début n'a pas été vu par la première saison manquante (« À voir d'abord : la suite (X) viendra après. ») ; Ma liste replie les saisons sous la plus avancée. [ADR 019](docs/decisions/019-sagas.md).

## Résultats

### Modèle de drop

Cible : un couple (utilisateur, anime) Completed ou Dropped est-il un drop ? Population : 71 M
lignes, dont 5,91 % de drops. scikit-learn s'entraîne sur 3 % des utilisateurs (9 576
utilisateurs, 2 114 716 lignes). Split par utilisateur 70 / 15 / 15 ; hyperparamètres, modèle final
et seuil choisis sur la validation ; test évalué une seule fois (313 245 lignes, 5,60 % de drops).

| Modèle (test) | PR-AUC | ROC-AUC | F1 drop | Précision | Rappel | Brier | ECE |
|---|---|---|---|---|---|---|---|
| `DummyClassifier` (plancher) | 0,056 | 0,500 | 0,106 | 0,056 | 1,000 | 0,0529 | 0,0012 |
| `LogisticRegression` | 0,361 | 0,869 | 0,396 | 0,347 | 0,462 | 0,0437 | 0,0065 |
| `HistGradientBoostingClassifier` (retenu) | 0,432 | 0,901 | 0,437 | 0,395 | 0,489 | 0,0404 | 0,0053 |

F1, précision et rappel au seuil choisi sur la validation (0,241 pour le modèle retenu). ECE de
0,0053 sans pondération des classes : la calibration isotonique, disponible, n'a pas été activée.
Importance par permutation (perte de PR-AUC au test) : `user_drop_rate` 0,301 (taux de drop
historique de l'utilisateur, hors ligne prédite), `episodes` 0,215, `popularity` 0,124,
`start_year` 0,089 ; cela dit quelles variables comptent, pas le sens de leur effet, et les
variables corrélées (parts de genre) sont sous-estimées.
Détails : [drop_metrics.json](reports/drop_metrics.json), figures [roc.png](reports/figures/roc.png), [pr.png](reports/figures/pr.png),
[calibration.png](reports/figures/calibration.png), [importance.png](reports/figures/importance.png).

### Recommandation ALS

56 272 898 notes de 264 532 utilisateurs sur 10 859 animes (filtre itératif : utilisateurs ≥ 20
notes, animes ≥ 50 notes), split par utilisateur 80 / 10 / 10. Les utilisateurs de validation et de
test ne sont **jamais vus par l'ALS** : vecteur calculé par fold-in sur 80 % de leurs notes, on
cherche à retrouver les 20 % masquées (pertinent si note ≥ 8). Popularité : nombre de notes ≥ 8
dans le train ; ALS implicite : note − 5 comme signal. Choix sur la NDCG@10 de validation ; test évalué une seule fois (26 446 utilisateurs classés).

| Modèle (test, K = 10) | Précision@10 | Rappel@10 | NDCG@10 | Couverture@10 |
|---|---|---|---|---|
| Popularité (baseline) | 0,164 | 0,091 | 0,193 | 0,006 |
| ALS explicite (rank 128, regParam 0,05) | 0,173 | 0,115 | 0,212 | 0,445 |
| ALS implicite (rank 128, regParam 0,05) (retenu) | 0,418 | 0,260 | 0,493 | 0,213 |

RMSE sur les 1 129 026 notes masquées : 1,096 pour l'ALS explicite contre 1,503 pour la moyenne de
l'anime (l'ALS implicite ne prédit pas de note), mais l'ALS explicite classe à peine mieux que la
popularité : une bonne RMSE ne fait pas une bonne liste. Onboarding (seulement *n* animes aimés, note
par défaut 8), NDCG@10 :

| Animes aimés | Utilisateurs | Popularité | ALS explicite | ALS implicite |
|---|---|---|---|---|
| 3 | 26 547 | 0,193 | 0,135 | 0,175 |
| 5 | 26 512 | 0,193 | 0,171 | 0,214 |
| 10 | 26 236 | 0,194 | 0,200 | 0,281 |
| 20 | 23 806 | 0,203 | 0,210 | 0,363 |

Avec 3 titres l'ALS implicite fait moins bien que la popularité, à partir de 5 il passe devant
(d'où la règle des 5 titres). Limite : le meilleur `rank` (128) est au bord de la grille, un rank plus grand n'a pas été exploré.
Détails : [reco_metrics.json](reports/reco_metrics.json), figures [reco_grid.png](reports/figures/reco_grid.png),
[reco_ndcg_at_k.png](reports/figures/reco_ndcg_at_k.png), [reco_recall_at_k.png](reports/figures/reco_recall_at_k.png), [reco_onboarding.png](reports/figures/reco_onboarding.png).

### Autres résultats

- **Recos par le contenu** (même protocole que l'ALS) : NDCG@10 au test de 0,027 en contenu pur, 0,182 en hybride avec la popularité (β = 0,3), contre 0,193 pour la popularité seule : l'hybride s'en approche sans la battre ; les animes restent servis par l'ALS. [content_reco_metrics.json](reports/content_reco_metrics.json), [ADR 013](docs/decisions/013-recos-par-le-contenu.md).
- **Assistant IA**, modèle choisi sur les mêmes 18 questions ([assistant_eval.json](reports/assistant_eval.json)) :

| Modèle (Groq, gratuit) | Cite une source | Cite un document attendu | Temps médian |
|---|---|---|---|
| Qwen 3.8 27B (retenu) | 100 % | 83 % | 1,08 s |
| gpt-oss-120b | 78 % | 67 % | 0,71 s |
| gpt-oss-20b | 89 % | 61 % | 0,55 s |

- **Sagas** (base locale, 2026-12-07, [exploration_2026-12-07.json](reports/exploration_2026-12-07.json)) : 21 412 œuvres demandées à AniList, 18 912 trouvées, 31 974 relations (430 requêtes, environ 15 minutes) ; 2 408 sagas regroupant 9 402 œuvres, 1 573 séries d'au moins 2 saisons ; la plus grande, Mobile Suit Gundam, compte 117 œuvres. Choix vérifiés sur ce catalogue : liens « personnage commun » et « autre » exclus (ils fusionnaient des franchises), série dans l'ordre de **sortie** (l'ordre de l'histoire mettait les films Kizumonogatari avant Bakemonogatari), saga nommée d'après sa première série TV ou son manga (sinon le one-shot « Romance Dawn » nommait One Piece).
- **Power BI**, taux de drop par segment (animes du mart, [powerbi_summary.json](reports/powerbi_summary.json)) : Isekai (absent du dataset MAL 2020 : tag AniList, récupéré par `make anime-tags` pour 3 236 animes sur 3 339) 6,8 % sur 200 animes, Shounen (genre MAL) 7,0 % sur 690, ni l'un ni l'autre 7,9 % sur 2 478, tous 7,5 % sur 3 339.

## Limites

- **Dataset figé en 2020** : les œuvres récentes n'ont aucun historique d'interactions ; elles reçoivent `insufficient_data` au lieu d'un risque de drop chiffré.
- **Pas de données publiques d'interactions manga/manhwa** : recos par le contenu seulement, pas de risque de drop pour les œuvres à lire.
- **Censure à droite et sous-déclaration** : les spectateurs encore en cours sont ignorés, et MAL sous-déclare les drops (voir [Définitions](#définitions-indicateurs-de-drop)).
- **Synopsis tronqués** : 34 % des synopsis du dataset (5 266 sur 15 461) étaient coupés au début par le CSV Kaggle. Ils sont réparés depuis l'API MyAnimeList par le job quotidien ([ADR 020](docs/decisions/020-synopsis.md)). En base locale : 4 605 retrouvés à l'identique, 613 remplacés par le texte que MAL a réécrit depuis, 48 encore tronqués ([exploration_2026-12-07.json](reports/exploration_2026-12-07.json)).
- **Offres gratuites** : quotas Groq (plafonds quotidiens de l'assistant), compute Neon limité ; le premier chargement après une période sans visite prend environ 5 s (l'API et la base se réveillent : 0 € au repos).
- **Relations AniList saisies par des bénévoles** : une saga peut être incomplète ; une œuvre absente d'AniList reste seule.
- **Pas de publication sur les stores** (SPEC § 8.1) : installation en PWA depuis le navigateur.
- **Power BI Desktop** ne tourne que sous Windows.

## Relancer le projet

Prérequis : WSL2 ou Linux (ou macOS), Docker, `make`, [uv](https://docs.astral.sh/uv/), Java 17 (PySpark),
Node 24 LTS (front), un jeton Kaggle dans `~/.kaggle/access_token` (`chmod 600`). Variables d'environnement :
[.env.example](.env.example), copié en `.env` (jamais commité) par `make setup`.

```bash
make setup       # environnements Python (uv) + .env créé depuis .env.example
make up          # docker compose up : Postgres 16 + pgvector
make db-check    # vérifie l'extension et les schémas
make data        # Kaggle → Parquet (staging/clean), filtre adulte, rapport qualité
make spark       # marts (courbes de drop, épisode critique, rétention) + catalogue → Postgres
make train       # modèle de drop : features Spark, 3 modèles scikit-learn, métriques, artefact
make reco        # popularité vs ALS explicite/implicite, fold-in, facteurs exportés
make embeddings  # embeddings des œuvres → pgvector
make api-keys    # secret des sessions (JWT_SECRET) ajouté à .env, jamais affiché
make migrate     # migrations Alembic du schéma app
make api         # API en local (http://localhost:8000/docs), ou make api-up (Docker)
make web         # front (http://localhost:3000), dans un autre terminal
make test        # pytest ; make lint, make web-test, make web-e2e pour le reste
```

Ingestion : `make airflow-keys`, `make airflow-up` (http://localhost:8080), `make airflow-trigger DAG=anilist_catalog_sync` ;
sans Airflow : `make covers`, `make sagas`, `make synopses`. Toutes les commandes : `make help`.

## Définitions (indicateurs de drop)

Calculés par `make spark` sur les lignes **Completed** et **Dropped** (issue connue) ; seuils
dans `config/settings.yaml`, choix dans l'[ADR 003](docs/decisions/003-marts-drop-et-chargement-postgres.md).

| Indicateur | Définition |
|---|---|
| taux de drop | dropped / (dropped + completed) |
| taux de complétion | completed / commencés (watching + completed + on hold + dropped) |
| progression au drop | épisodes vus / épisodes de l'anime (si connu) |
| courbe de drop | nombre de drops par épisode atteint et part cumulée ; l'épisode 0 = lâché avant de commencer |
| épisode critique | épisode ≥ 1 qui concentre le plus de drops (animes ≥ 3 épisodes et ≥ 50 drops après le début) |
| risque de départ | part de ceux qui lâchent parmi ceux qui ont commencé (épisode 1) |
| point de non-retour | 1er épisode à partir duquel le risque de lâcher est **divisé par 4** par rapport au départ |

Les spectateurs encore en cours sont ignorés (censure à droite) ; MAL sous-déclare les drops par
rapport aux Completed, d'où la définition relative du point de non-retour. Volumes : [marts_summary.json](reports/marts_summary.json).

## Production

Front sur Vercel (fonctions à Francfort) ; API, migrations et ingestion planifiée sur Google Cloud
Run (service + jobs) avec Cloud Scheduler ; base Neon (Postgres 16 + pgvector) ; modèles dans un
bucket Cloud Storage privé, copiés au démarrage de l'API. Tout est à Francfort. Choix :
[ADR 014](docs/decisions/014-deploiement.md) ; mise en place et dépannage : [docs/deploy.md](docs/deploy.md).

- Déploiement à chaque CI verte sur `main` (`.github/workflows/deploy.yml`) : images, **migration avant l'API**, API, jobs d'ingestion, test de fumée ; GitHub → Google Cloud sans clé (Workload Identity Federation).
- L'API refuse tout appel qui ne vient pas du front (secret partagé, 403) ; sécurité détaillée dans [docs/api.md](docs/api.md).
- Démarrage de l'API mesuré dans les journaux de Cloud Run : 2,9 à 3,5 s, dont 1,4 à 1,9 s de copie des modèles.
- Surveillance : sonde `/health/ready` toutes les 15 min avec alerte e-mail, alerte de budget à 5 €.

## Documentation

- [docs/SPEC.md](docs/SPEC.md) : cahier des charges ; [docs/architecture.md](docs/architecture.md) : architecture et schémas Postgres
- [docs/data.md](docs/data.md) : dictionnaire et règles de nettoyage ; [docs/ingestion.md](docs/ingestion.md) : DAG et sources fraîches
- [docs/api.md](docs/api.md) : routes, exemples, sécurité ; [docs/deploy.md](docs/deploy.md) : mise en place et dépannage
- [docs/decisions/](docs/decisions/) : décisions techniques (ADR 001 à 020)
- [docs/LEARNING.md](docs/LEARNING.md) : journal d'apprentissage, phase par phase ; [powerbi/GUIDE.md](powerbi/GUIDE.md) : le tableau de bord, visuel par visuel
- [docs/DESIGN.md](docs/DESIGN.md) : design system ; [docs/privacy.md](docs/privacy.md) : données et droits
