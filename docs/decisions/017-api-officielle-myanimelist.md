# ADR 017 — API officielle MyAnimeList à la place de Jikan

**Date** : 2026-12-04 · **Statut** : accepté (plan validé par Royston le 2026-12-04 ; identifiant
d'application créé par Royston)

## Contexte
Le job quotidien (phase 6) prenait la saison en cours et les statistiques des animes chez Jikan,
une API bénévole et non officielle qui lit les pages de MyAnimeList. `api.jikan.moe` n'accepte
plus aucune connexion : `ConnectTimeout` depuis le réseau de Royston comme depuis Google Cloud,
à chaque exécution du job de production entre le 29/11 et le 04/12 (au moins), alors que le site
vitrine `jikan.moe` répond. Conséquences : aucun anime sorti après 2020 n'entrait dans le
catalogue, la section « saison en cours » du site et la page 4 du Power BI étaient vides, et le
critère de fin de la phase 6 (« 1re exécution réussie ») n'était pas rempli.

Jikan avait été choisi pour rester sur la source des données d'entraînement (MyAnimeList) sans
clé ; AniList avait été écarté comme repli (autre population, échelle de popularité différente,
alors que le modèle de drop utilise le rang de popularité MAL, ADR 004).

## Décision
- **API officielle MyAnimeList v2** (`https://api.myanimelist.net/v2`), même source que le
  dataset : mêmes identifiants, même rang de popularité, mêmes comptes par statut.
- **Authentification** : en-tête `X-MAL-CLIENT-ID` avec l'identifiant d'application
  (`MAL_CLIENT_ID` dans `.env`, secret GCP `mal-client-id` lisible par le seul compte
  d'ingestion). Aucun compte MyAnimeList n'est connecté : le « client secret » n'est pas utilisé.
- **Endpoints, vérifiés par de vrais appels le 2026-12-04** (la documentation se construit dans le
  navigateur et n'a pas pu être lue automatiquement) :
  - `GET /anime/season/{année}/{saison}?limit=500&fields=…&nsfw=false` : 213 animes pour
    l'automne 2026 en une page, séries en cours incluses ; **sans** les statistiques ;
  - `GET /anime/{id}?fields=mean,num_list_users,statistics` : comptes par statut (en cours,
    terminés, en pause, lâchés, prévus). Un appel par anime, comme avec Jikan (~4 min par jour
    à 1 appel par seconde).
  - Aucune limite de débit annoncée (pas d'en-tête de quota) : 1 appel par seconde, comme avant.
- **Formats convertis vers les libellés du dataset 2020** : comptes reçus en texte, durée en
  secondes, codes en minuscules (`tv` → `TV`, `pg_13` → `PG-13 - Teens 13 or older`,
  `finished_airing` → `Finished Airing`). Le catalogue garde un seul vocabulaire.
- **Redirections suivies** : 5 fiches sur 213 répondaient `307` à la 1re exécution réelle.
- **Base inchangée** : les valeurs `'jikan'` (origine des fiches, des jaquettes et des relevés)
  restent, avec le sens « données MyAnimeList fraîches ». Les renommer demanderait de migrer une
  contrainte `CHECK` et des lignes existantes pour aucun gain. Le code, lui, porte le nom de la
  vraie source : `mal_client`, `mal_daily_ingest`, tâche `mal-daily`, job `tsuzuku-mal-daily`.
- **`/trending` sans appel externe** : l'API sert le dernier relevé en base, daté, marqué
  `stale` au-delà de `trending_max_age_days` ; 503 clair s'il n'y en a aucun. L'ancien repli en
  direct sur Jikan est supprimé : l'API n'a pas à détenir l'identifiant MyAnimeList, et une
  requête du site ne dépend plus d'un service tiers.
- **Alerte sur l'échec d'un job Cloud Run** (e-mail) : le job Jikan a échoué chaque jour sans que
  personne ne soit prévenu, la sonde ne surveillant que l'API.

## Alternatives écartées
- **AniList** : déjà utilisé sans clé, mais autre population que MyAnimeList ; ses chiffres et son
  échelle de popularité ne se comparent pas au dataset d'entraînement.
- **Attendre le retour de Jikan** : aucune date, service bénévole ; le catalogue restait figé.
- **Garder un repli en direct dans `/trending`** : il aurait fallu donner l'identifiant à l'API
  web, pour un cas (base vide) que le job quotidien couvre.

## Conséquences
- Royston a créé l'identifiant d'application (non commercial) sur https://myanimelist.net/apiconfig.
- Le genre « Isekai » existe maintenant chez MyAnimeList (thème) : utile plus tard, sans changer
  la phase 13 (segment par tag AniList, ADR 016).
- Si MyAnimeList change un format, les tests de conversion (`test_ingestion_mal.py`, réponses
  copiées des vraies) le montreront ; le contrôle qualité du job échoue au-delà de 20 % d'échecs.
