# ADR 018 — Assistant IA : explications des recos et questions sur la doc, sans rien de payant

**Date** : 2026-12-06 · **Statut** : accepté (plan validé par Royston le 2026-12-06 ; consigne :
« rien de payant »)

## Contexte
Phase 14 (SPEC § 10) : explication des recos en langage naturel, RAG sur la documentation du
projet, fournisseur de LLM configurable par variable d'environnement et choisi par Royston.
Royston refuse tout service payant. L'API tourne sur Cloud Run (1 vCPU, 1 Gio, sans GPU) dans un
budget de 5 € par mois : héberger un modèle soi-même n'est pas possible à un niveau utile.

## Décisions
- **Fournisseur : Groq, offre gratuite** (choisi par Royston), modèles open source :
  `qwen/qwen3.8-27b` en premier, `openai/gpt-oss-120b` puis `openai/gpt-oss-20b` en relais.
  Ordre choisi sur les mesures (`reports/assistant_eval.json`, 18 questions, 2026-12-07) : Qwen
  cite une source dans toutes ses réponses (1,00 contre 0,78 et 0,89), un document attendu dans
  0,83 (contre 0,67 et 0,61), en 1,08 s de médiane. Relu à la main : quand la doc ne contient
  pas la réponse, Qwen le dit ; gpt-oss-120b a présenté une liste inventée comme sûre.
  Vérifié le 2026-12-06 (clé de Royston, pages officielles) :
  - limites lues dans les en-têtes : 1 000 requêtes par jour et 8 000 tokens par minute par
    modèle ; pas de carte bancaire pour l'offre gratuite ;
  - aucune conservation des requêtes par défaut ; **Zero Data Retention activé** par Royston
    (Data Controls → Global ZDR) ; données hébergées aux États-Unis ;
  - l'usage en production n'est pas interdit par la documentation.
- **Relais automatique entre modèles gratuits** : sur une limite atteinte (429), une erreur
  serveur ou un délai dépassé, la requête passe au modèle suivant (chacun a son propre quota).
  Les offres gratuites changent (leçon de Jikan, ADR 017) : un fournisseur gratuit de plus
  (OpenRouter, GitHub Models) s'ajoute par configuration, sans toucher au code.
- **API compatible OpenAI, appelée en `httpx`** (déjà une dépendance de l'API) : pas de SDK de
  plus pour un seul appel HTTP. `LLM_PROVIDER=groq|none` choisit le fournisseur ; `none` désactive
  l'assistant (503, le front masque la fonction). Clé : `GROQ_API_KEY` (`.env`, secret GCP).
- **Explication d'une reco = reformulation de faits calculés par Tsuzuku**, jamais d'invention :
  l'œuvre aimée la plus proche (`because`, déjà calculé par l'ALS ou les embeddings), les genres
  en commun avec les œuvres aimées, le risque de drop et l'épisode critique pour un anime. Les
  faits sont renvoyés avec l'explication (transparence). Aucune critique en texte libre n'est
  envoyée au modèle (vie privée, injection de prompt).
- **RAG sur la doc par recherche lexicale BM25 en mémoire** : README, SPEC, ADR, LEARNING,
  architecture… découpés par titre au démarrage de l'API, mots normalisés (minuscules, accents
  retirés, mots vides français). Le corpus est petit (une vingtaine de fichiers) ; un RAG
  vectoriel demanderait d'embarquer PyTorch dans l'API (≈ 1 Go, démarrage à froid plus lent),
  l'API n'ayant aucun modèle d'embedding en ligne aujourd'hui. Mesuré avant d'être retenu
  (rappel des passages attendus sur un jeu de questions, `reports/assistant_eval.json`). La
  réponse cite ses passages ; sans passage pertinent, l'assistant le dit au lieu d'inventer.
- **Garde-fous** : comptes connectés seulement ; plafonds par compte et global par jour (limiteur
  existant, `settings.yaml`), sous le quota de Groq ; question de 500 caractères au plus ; le
  prompt système borne l'assistant à Tsuzuku et sa documentation.

## Alternatives écartées
- **Claude (API Anthropic)** : payant, refusé par Royston. Le code reste ouvert à un autre
  fournisseur.
- **Modèle hébergé soi-même** : sans GPU, seuls de très petits modèles tournent, nettement en
  dessous du niveau voulu ; un GPU dans le cloud sort du budget.
- **Offre gratuite de Gemini** : Google utilise les données de l'offre gratuite pour améliorer
  ses produits.
- **Dépôts « LLM gratuit » non officiels** (sessions réutilisées, relais « GPT illimité ») :
  contraires aux conditions d'utilisation des fournisseurs, et un relais voit passer les données
  des membres.
- **Routeur gratuit tiers** (dépôts GitHub) : l'idée du relais est reprise, mais codée et testée
  ici plutôt que de dépendre d'un petit projet externe.

## Conséquences
- Le quota gratuit borne l'usage (≈ 2 à 3 questions par minute avec passages, 1 000 par jour par
  modèle) : assez pour un portfolio, pas pour un fort trafic.
- **Plafonds en mémoire de l'API**, comme la limite de connexion (ADR 008) : remis à zéro à un
  redémarrage et propres à chaque instance (2 au plus sur Cloud Run). Limite assumée : sans rien
  de payant, le pire cas est un assistant indisponible jusqu'au lendemain, Groq coupant lui-même
  à son quota. Une question sans réponse (tous les modèles en échec) est rendue au plafond.
- **Déploiement** : le secret `groq-api-key` doit exister avant le déploiement qui le monte
  (`bootstrap.sh groq_secret`), sinon Cloud Run refuse la révision.
- **Recherche réglée sur le jeu de questions** (radical de 6 lettres, titre compté double) :
  mesurée sur les mêmes 18 questions, la valeur est un peu optimiste ; un jeu de test séparé
  viendra avec plus de questions.
- La page de confidentialité mentionne l'envoi de titres d'œuvres de la liste (sur demande du
  membre) à Groq, aux États-Unis, sans conservation.
