# Confidentialité — Tsuzuku

*Brouillon de la page de confidentialité (affichée par le front en phase 8). Décisions
techniques : [ADR 008](decisions/008-comptes-et-listes.md).*

## Ce que Tsuzuku enregistre
| Donnée | Pourquoi |
|---|---|
| Email | te connecter ; jamais affiché publiquement, jamais partagé |
| Pseudo | t'identifier dans l'appli, et sur ton profil public si tu l'ouvres |
| Mot de passe | **jamais stocké en clair** : seulement son empreinte argon2id, qui ne permet pas de le retrouver |
| Ta liste (statut, progression, épisode ou chapitre de drop, note, critique, dates) | te montrer ta liste, calculer tes recommandations et ton risque de drop |
| Tes choix d'onboarding | premières recommandations |
| Date de création du compte | — |

Aucun traceur tiers, aucune publicité, aucun cookie de mesure d'audience. Le seul cookie est
celui de ta session (`tsuzuku_session`), strictement nécessaire à la connexion : il est
illisible par les scripts de la page et n'est envoyé qu'en HTTPS.

## Usage des données
- Profil public : **fermé par défaut**. Si tu coches « Rendre mon profil public » (*Compte*), qui
  a le lien voit ton pseudo, ton mois d'inscription, tes chiffres (épisodes vus, taux de drop),
  tes genres favoris et tes dix dernières notes. Jamais ton email ni tes critiques. Tu peux le
  refermer à tout moment : il disparaît aussitôt (pas de cache).
- Recommandations et risque de drop : calculés à partir de **ta** liste uniquement.
- Statistiques de l'appli (tableau de bord, phase 13) : **agrégées et anonymes** (par exemple,
  « œuvres les plus ajoutées »), jamais au niveau d'un compte.
- Couvertures et fiches : servies depuis MyAnimeList (API officielle) et AniList, crédités en pied
  de page ; ces sites ne reçoivent aucune donnée de ton compte.
- Assistant (phase 14, ADR 018) : quand tu demandes « Pourquoi cette reco ? » ou poses une
  question, le texte nécessaire part chez **Groq** (modèle open source, serveurs aux États-Unis) :
  le titre et les genres de l'œuvre, le titre d'une œuvre que tu as aimée, ton risque de drop, ou
  ta question. Jamais ton email, ton pseudo ni tes critiques. Rétention désactivée chez Groq (Zero
  Data Retention) ; rien ne part sans ton clic.

- Jaquettes proposées : l'adresse de l'image et l'œuvre, liées à ton compte le temps de la
  vérification ; incluses dans ton export, effacées avec ton compte. La personne qui les vérifie
  voit ton pseudo, jamais ton email.

## Tes droits (RGPD)
- **Accès et portabilité** : *Paramètres → Exporter mes données* télécharge un fichier JSON avec
  ton profil, ta liste, tes choix d'onboarding et tes propositions de jaquettes (`GET /me/export`).
- **Effacement** : *Paramètres → Supprimer mon compte* (mot de passe demandé) efface
  immédiatement et définitivement ton compte, ta liste et tes choix (`DELETE /me`). Rien n'est
  conservé.
- **Rectification** : tu modifies ta liste à tout moment.

## Sécurité
Mots de passe hachés (argon2id), session dans un cookie `httpOnly` + `Secure` + `SameSite=Lax`,
connexion limitée après plusieurs échecs, journaux sans email ni mot de passe.

## Hébergement (phase 11)
- Site : Vercel (fonctions en Europe, région de Francfort).
- API et tâches de mise à jour du catalogue : Google Cloud Run, région de Francfort (UE).
- Base de données : Neon (Postgres), région de Francfort (UE).
- Assistant : Groq (États-Unis), seulement sur ton clic, sans conservation (voir plus haut).
Tes données de compte sont stockées et traitées dans l'UE (base et API à Francfort) ; le réseau de
diffusion de Vercel, lui, est mondial. Aucun de ces services ne reçoit de données à des fins
publicitaires. Contact du responsable : voir le dépôt GitHub du projet.