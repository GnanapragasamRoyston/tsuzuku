# ADR 019 — Séries et sagas : relations AniList, regroupement de Ma liste, recos par saga

**Date** : 2026-12-07 · **Statut** : accepté (plan validé par Royston le 2026-12-07 : « ok vas-y
lots 1 à 4 », avec une barre de recherche en plus ; le lot 5, Power BI, est reporté)

## Contexte
Demandé le 2026-12-04 (exemple de Royston : Fate). Le catalogue traite chaque saison comme une
œuvre isolée. Conséquences : « Pour toi » remplit ses cartes avec les suites d'une série qu'on
aime, propose une saison 2 à qui n'a pas vu la 1, et Ma liste aligne cinq lignes pour une même
série. Le dataset MyAnimeList 2020 n'a pas de relations entre œuvres ; AniList les expose
(`relations`, `relationType(version: 2)`), gratuitement, dans l'API GraphQL déjà utilisée en
phase 6 (ADR 007).

## Décisions
- **Deux niveaux.** Une **série** = les saisons d'une même œuvre, du même type (anime avec
  anime, manga avec manga), reliées par SEQUEL / PREQUEL. Une **saga** = toute la franchise :
  composante connexe (union-find) du graphe des relations gardées. Ma liste regroupe par série,
  la fiche montre la saga, les recos dédoublonnent par saga.
- **Relations gardées** : SEQUEL, PREQUEL, PARENT, SIDE_STORY, SPIN_OFF, ALTERNATIVE, SUMMARY,
  COMPILATION, CONTAINS, ADAPTATION, SOURCE. **Exclues : CHARACTER et OTHER**, qui relient des
  franchises différentes (caméos, crossovers) et fusionneraient le catalogue en une saga
  géante. Vérifié sur la base locale (`reports/exploration_2026-12-07.json`) : la plus grande
  saga est Mobile Suit Gundam (117 œuvres), aucune fusion entre franchises dans les dix plus
  grandes ; Fate/Zero reste dans la saga Fate/stay night par d'autres liens que CHARACTER. La
  liste est réglable (`sagas.relations` dans `settings.yaml`) sans toucher au code ; un type
  inconnu d'AniList y est refusé (une faute de frappe réduirait toutes les sagas sans bruit).
- **Ordre d'une série = ordre de SORTIE**, les liens SEQUEL / PREQUEL départagent une même
  année (tri topologique, puis tri stable par année). Écarté : l'ordre chronologique de
  l'histoire. Mesuré : il plaçait Bakemonogatari en N° 5, derrière les films Kizumonogatari
  (préquelle sortie en 2016) ; une préquelle tournée après suppose d'avoir vu l'original, et
  « commencer par le début » doit proposer Bakemonogatari. Un cycle (données incohérentes) est
  cassé à l'œuvre la plus ancienne.
- **Nom d'une saga = sa première œuvre principale sortie** (format TV ou MANGA) ; à défaut (que
  des films, par exemple), la première sortie. Mesuré : sans ce filtre, « Romance Dawn » (one-shot
  pilote, 1996) nommait One Piece et « Naruto Pilot » nommait Naruto.
- **Données** : `catalog.media_relation` (relations brutes), `catalog.relation_fetch` (date de
  récupération, trouvée ou non), `catalog.media_saga` (saga, série, position), schéma idempotent
  appliqué par le pipeline et par le job de migration. Les animes sont demandés par `idMal_in`
  (beaucoup d'animes du dataset 2020 n'ont pas d'id AniList en base), les mangas par `id_in`.
- **Ingestion** : deux tâches de plus dans le job hebdomadaire `anilist_catalog_sync`
  (`relations` puis `sagas`). Lots de 50 œuvres par requête GraphQL (mesuré le 2026-12-07 : 50
  œuvres, 515 relations, 0,5 s), 2,1 s entre deux requêtes (limite AniList : 30 par minute).
  Chaque lot est validé dès son arrivée : un job interrompu reprend où il en était. Relations
  rafraîchies après 28 jours (`relations_refresh_days`). **Au plus 250 requêtes par passage**
  (`relations_max_batches`, ≈ 9 min) : le job Cloud Run a 30 min par tentative, et en cas de
  relance il refait toute la chaîne (catalogue, jaquettes) avant les relations ; le reste attend
  le lundi suivant, et le calcul des sagas tourne quand même sur ce qui est en base. Le calcul des sagas remplace
  `media_saga` d'un bloc, dans une transaction : l'API voit l'ancien calcul ou le nouveau.
- **Rapport de contrôle** (`reports/ingestion/sagas_<date>.json`) : couverture relue en base,
  répartition des tailles, dix plus grandes sagas avec leur composition, et les sagas de
  franchises à surveiller (`sagas.inspect` : Fate, Gundam, Bakemonogatari…). C'est lui qui a
  révélé les deux défauts corrigés ci-dessus.
- **Recos** : une seule carte par saga (la mieux classée par le modèle) ; une suite dont le
  début n'est ni dans la liste ni dans les choix d'onboarding est remplacée par la **première
  saison manquante**, qui garde le score et le « parce que » de la suite, avec la mention « À voir
  d'abord : la suite (X) viendra après. » (pas « début de la série » : si la saison 1 est vue,
  c'est la 2 qui remplace la 3). Le moteur (ALS ou contenu) est interrogé sur 3 fois
  plus de candidats que de cartes affichées (`CANDIDATES_PER_CARD`), pour que le dédoublonnage
  ne vide pas la liste. L'explication « Pourquoi cette reco ? » refait le même calcul, sinon la
  1re saison affichée serait « hors des recos » (404).
  Seules les vraies saisons (TV, film, OAV, ONA, manga) peuvent remplacer une suite : pas un
  récap, un clip ou un pilote (`NOT_A_SEASON`). Vu en production le 2026-12-07 : le récap « Sword
  Art Online: Extra Edition » (format Special) était proposé « à voir d'abord » avant SAO II.
  À l'inverse, un spécial recommandé lui-même cède la carte à la première vraie saison non vue
  qui le précède dans la série (on ne commence pas par le récap de la saison 1).
- **Fiche** : section « Dans la même saga » (saisons numérotées « N° 2 », puis le reste de la
  saga, 12 œuvres au plus) ; « Dans le même esprit » n'y reprend plus les œuvres de la saga.
- **Ma liste** : dans un onglet, les saisons d'une même série se replient sous la plus avancée.

## Mesures (base locale, 2026-12-07, `reports/exploration_2026-12-07.json`)
- 1re récupération : 21 412 œuvres demandées (16 408 animes, 5 004 mangas), 18 912 trouvées sur
  AniList, 31 974 relations ; 430 requêtes (329 lots d'animes, 101 de mangas), environ 15 minutes
  (09:56:41 → 10:11:42).
- Calcul : 19 615 liens entre deux œuvres du catalogue, 2 408 sagas regroupant 9 402 œuvres,
  1 573 séries d'au moins deux saisons. Tailles : 1 239 sagas de 2 œuvres, 846 de 3 à 5,
  217 de 6 à 10, 87 de 11 à 25, 14 de 26 à 50, 5 de plus de 50.

## Conséquences et limites
- **Production** : 430 requêtes au premier remplissage, donc 2 lundis (250 puis 180) avant que
  toutes les sagas soient complètes. Les dates de récupération s'étalent ainsi sur deux
  semaines, et le budget plafonne de même chaque rafraîchissement (capacité : 1 000 requêtes par
  cycle de 4 semaines, pour 430 nécessaires).
- Une œuvre absente d'AniList (2 500 sur 21 412 en local) reste seule : pas de saga, comportement
  d'avant.
- Les relations AniList sont saisies par des bénévoles : une saga peut être incomplète ou
  contenir une œuvre « éloignée » (spin-off lointain). Le rapport de contrôle sert à le voir ; la
  liste des relations se règle sans code.
- Le rapport `relations_<date>.json` est écrasé par une relance le même jour (0 œuvre à
  rafraîchir) ; la couverture est donc aussi relue en base dans le rapport des sagas.
- Reporté : le lot 5 (sagas dans Power BI).
