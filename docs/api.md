# API — Tsuzuku

API FastAPI qui sert le catalogue, la saison en cours, les comptes et les listes, les
recommandations et le risque de drop. Le **mode démo** (profil passé dans la requête) reste
disponible sans compte. Vue d'ensemble : [README](../README.md) ; architecture :
[architecture.md](architecture.md).

## Lancement

Lancement : `make up` (base), `make spark` (catalogue, requis par les migrations),
`make api-keys` (une fois), puis `make api-up` (API dans Docker, migrations comprises) ou
`make migrate && make api` (en local). Il faut les artefacts de
`make train` et `make reco` dans `models/`. Documentation interactive (Swagger) :
http://localhost:8000/docs

## Catalogue et mode démo (phase 5)

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/health` | vivacité : toujours 200, `status` à `degraded` si la base ou un modèle manque |
| GET | `/health/ready` | disponibilité : 503 si la base ou un modèle manque |
| GET | `/media/search?q=…` | recherche par titre (filtre `kind` facultatif) |
| GET | `/media/popular?kind=…&limit=&offset=` | œuvres les plus populaires d'un ou plusieurs types (rangées de l'accueil, onboarding) |
| GET | `/media/{media_id}` | fiche d'une œuvre : genres, épisode critique, courbe de drop |
| GET | `/trending` | saison en cours (dernier relevé MyAnimeList en base, ADR 017), reliée au catalogue |
| POST | `/demo/recommendations` | recommandations à partir de titres aimés |
| POST | `/demo/drop-risk` | risque de drop d'une œuvre à partir de la liste de l'utilisateur |

```bash
curl "http://localhost:8000/media/search?q=death%20note&kind=anime"

# media_id = identifiant interne (catalog.media.id), pas le MAL_ID. Ceux-ci (Death Note, Naruto,
# Steins;Gate, Shingeki no Kyojin, Sword Art Online, FMA: Brotherhood) sont ceux de la base de dev
# du 2026-11-20 ; ailleurs, les relire avec /media/search.
curl -X POST http://localhost:8000/demo/recommendations \
  -H "Content-Type: application/json" \
  -d '{"liked": [{"media_id": 1337}, {"media_id": 11}, {"media_id": 4954, "score": 10},
                 {"media_id": 6551}, {"media_id": 5788}, {"media_id": 3447}], "k": 10}'
```

La réponse indique la stratégie suivie (`als` ou `popularity`) et pourquoi. Règle : sous 5 animes
**aimés** (note ≥ 8, ou choisis sans note) connus du modèle, l'API sert la popularité, car avec
3 titres l'ALS fait moins bien qu'elle ([ADR 006](decisions/006-api-data.md)). Un manga, un
manhwa ou un anime plus récent que les données d'entraînement reçoit `insufficient_data` au lieu
d'un risque de drop chiffré.

`/trending` sert le dernier relevé en base (`catalog.media_daily_stats`, animes de la saison),
daté, marqué « ancien » au-delà de 2 jours ; aucun appel externe pendant une requête
([ingestion.md](ingestion.md)).

## Comptes et listes (phase 7)

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/auth/register`, `/auth/login`, `/auth/logout` | inscription, connexion (cookie de session), déconnexion de toutes les sessions |
| GET / PATCH / DELETE | `/me` | profil ; réglage du profil public (opt-in, phase 9) ; suppression du compte et de ses données (mot de passe demandé) |
| GET | `/me/export` | export RGPD en JSON (profil, liste, onboarding) |
| GET | `/me/list?status=&limit=&offset=` | ma liste, par statut, paginée |
| GET | `/me/list/{media_id}` | une seule entrée (fiche œuvre), 404 si absente |
| POST / PUT / DELETE | `/me/list/{media_id}` | ajouter (POST : jamais d'écrasement) ou modifier une œuvre (statut, progression, « lâché à l'épisode X », note, critique, dates) ; la retirer |
| POST | `/me/onboarding` | au moins 10 œuvres aimées |
| GET | `/me/recommendations?kind=anime` | recos depuis l'onboarding et la liste : ALS pour les animes ; `kind=manga`, `manhwa`, `manhua` (un ou plusieurs) : recos par le contenu (phase 10), profil tiré de toute la liste |
| GET | `/me/drop-risk/{media_id}` | risque de drop depuis ma liste |
| GET | `/media/{id}/similar?k=` | « Dans le même esprit » : voisins par le contenu, tous types (phase 10), hors œuvres de la même saga |
| GET | `/media/{id}/saga` | « Dans la même saga » : saisons de la série dans l'ordre de sortie, puis le reste de la franchise ; `null` pour une œuvre seule ([ADR 019](decisions/019-sagas.md)) |
| POST | `/media/{id}/cover-suggestions` | proposer une jaquette (URL d'un domaine autorisé, modération) |
| GET | `/users/{pseudo}` | profil public (phase 9) : chiffres, genres favoris, dernières notes ; même 404 pour un profil privé ou inconnu |
| POST | `/me/assistant` | assistant IA (phase 14) : « Pourquoi cette reco ? » ou question sur le projet ; 503 si le quota gratuit est atteint ([ADR 018](decisions/018-assistant-ia.md)) |

## Sécurité

Sécurité ([ADR 008](decisions/008-comptes-et-listes.md)) : mots de passe hachés en argon2id,
session JWT dans un cookie `httpOnly` + `Secure` + `SameSite=Lax`, révoquée à la déconnexion,
connexion limitée après 5 échecs, aucun email ni mot de passe dans les journaux. Les tables du
schéma `app` sont créées par des migrations Alembic ; `catalog` et `mart` restent au pipeline.
Données et droits : [privacy.md](privacy.md).

En production ([ADR 014](decisions/014-deploiement.md)), l'API refuse tout appel qui ne vient
pas du front (secret partagé, 403) ; la limite de connexion compte par visiteur, avec l'IP
transmise par le relais (vérifié en production).

## Jaquettes proposées

« Proposer une jaquette » (fiche œuvre) : une URL d'image d'AniList, MyAnimeList ou Kitsu, mise en
file de modération ; rien ne s'affiche avant validation (`make covers-review`,
`make covers-approve ID=…`, `make covers-reject ID=…`). L'API ne télécharge jamais l'URL.
Choix : [ADR 012](decisions/012-qualite-des-jaquettes.md).
