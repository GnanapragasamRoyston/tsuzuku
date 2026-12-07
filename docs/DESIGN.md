# DESIGN.md — Tsuzuku, direction « Journal de bord »

Source de vérité de tout le front (phases 8 et suivantes). Le code n'utilise que les tokens de la
section 8 : une couleur, une police, un espacement ou un rayon absent d'ici n'existe pas.
**Statut : validé par Royston le 2026-11-21.** Direction choisie parmi deux propositions (maquette :
<https://claude.ai/artifact/BegS6PrFj1rhKj7ebxGDH8>, planches « A · Accueil » et « A · Fiche »).

**Intention.** Tsuzuku se lit comme le carnet d'un fan : grands titres en serif, filets fins,
sections numérotées comme les pages d'un magazine. Les chiffres qui comptent (risque de drop,
notes, épisodes) sont composés comme des titres, pour se lire d'un coup d'œil. L'interface reste
discrète : la couleur signale, elle ne décore pas.

**Retours intégrés après la maquette (2026-11-21)** :
- *« Trop boîte et pointu »* : rayons adoucis (4, 6 et 10 px au lieu de 0 à 4 px) et moins de
  cadres. Les blocs sont séparés par l'espace et des filets, rarement par des boîtes fermées.
  **Écart assumé** avec la règle « 0 à 4 px maximum » de `PROMPT_DESIGN.md`, à la demande de
  Royston.
- *« Trop de corail »* : le corail a désormais un budget strict (§ 1.3). Les grands chiffres
  éditoriaux, les numéros de section et les liens sont en encre, plus en corail.

---

## 1. Palette

### 1.1 Couleurs

| Token | Hex | Rôle |
|---|---|---|
| `bg` | `#0D0E13` | fond principal (noir encre bleuté) |
| `surface` | `#15161D` | bandeaux, champs, panneaux |
| `raised` | `#1C1D26` | éléments posés sur une surface (menu ouvert, ligne survolée) |
| `hover` | `#23242F` | survol d'un élément interactif sur `surface` |
| `line` | `#2A2B36` | filets de séparation (décoratifs) |
| `line-strong` | `#707282` | bord des champs, des boutons secondaires, des cases (éléments d'interface) |
| `ink` | `#ECEAE4` | texte principal, grands chiffres, filet de titre de section |
| `ink-2` | `#A6A4A0` | texte secondaire, métadonnées, placeholders |
| `disabled` | `#5C5B59` | texte et bords désactivés (exemptés de contraste par WCAG) |
| `accent` | `#FF6B57` | corail du logo : **signal** uniquement (§ 1.3) |
| `accent-hover` | `#FF8573` | survol d'un bouton corail |
| `on-accent` | `#14142B` | texte posé sur le corail (bleu nuit du logo) |
| `good` | `#7DB4F0` | « bon signe » : risque faible, point de non-retour |
| `chart` | `#6E7182` | barres ordinaires de la courbe de drop |
| `jacket-wine` · `jacket-umber` · `jacket-moss` | `#3A1F2A` · `#3A2A1C` · `#26301F` | fond de la jaquette de secours (§ 5.1) |
| `jacket-teal` · `jacket-indigo` · `jacket-plum` | `#1A2F31` · `#1F2440` · `#2F2140` | fond de la jaquette de secours (§ 5.1) |

Bleu et corail plutôt que vert et rouge : ils restent distincts pour les daltoniens les plus
courants (deutéranopie, protanopie) et diffèrent aussi en luminosité.

### 1.2 Contrastes vérifiés (WCAG 2.2 AA)

Calculés avec la formule de luminance relative de WCAG (script : 26 paires le 2026-11-21, 38 avec les jaquettes le 2026-11-22). Seuils :
4,5:1 pour le texte, 3:1 pour le texte ≥ 24 px (ou ≥ 18,66 px gras) et les éléments d'interface.

| Premier plan | Fond | Ratio | Usage autorisé |
|---|---|---|---|
| `ink` | `bg` / `surface` / `raised` / `hover` | 16,02 / 14,99 / 13,93 / 12,79 | tout texte |
| `ink-2` | `bg` / `surface` / `raised` / `hover` | 7,75 / 7,25 / 6,73 / 6,18 | tout texte |
| `accent` | `bg` / `surface` / `raised` | 6,88 / 6,43 / 5,98 | texte de signal, marqueurs |
| `on-accent` | `accent` / `accent-hover` | 6,43 / 7,60 | libellé des boutons corail |
| `good` | `bg` / `surface` / `raised` | 8,87 / 8,30 / 7,71 | texte et marqueurs « bon signe » |
| `line-strong` | `bg` / `surface` / `raised` / `hover` | 4,06 / 3,79 / 3,53 / 3,24 | bords de champs et de contrôles (≥ 3:1) |
| `chart` | `bg` / `surface` | 3,99 / 3,73 | barres de données (≥ 3:1) |
| `ink` | les 6 `jacket-*` | 11,43 à 12,61 | titre de la jaquette de secours |
| `ink-2` | les 6 `jacket-*` | 5,52 à 6,09 | type et année de la jaquette de secours |

**Combinaisons interdites** :
- `ink` sur `accent` (2,33) : jamais de texte blanc sur le corail, toujours `on-accent` ;
- `accent` contre `chart` (1,72) et `good` contre `chart` (2,22) : la barre critique et la barre
  de non-retour ne se distinguent PAS par la couleur seule. Elles portent toujours un libellé
  (§ 5.6) ;
- `line` (1,37) ne délimite jamais un élément interactif : seulement des séparations ;
- `disabled` (2,84) uniquement pour un élément désactivé, jamais pour du texte à lire.

### 1.3 Budget du corail

Le corail sert à **signaler**. Sur un écran, il n'apparaît que pour :
1. **l'action principale**, une seule par écran (« Ajouter à ma liste », « Créer mon journal ») ;
2. **l'élément actif** de la navigation : un trait de 2 px sous l'onglet, pas un fond ;
3. **le risque de drop « à risque »** : le libellé et son marqueur. Le chiffre, lui, reste en
   `ink` ;
4. **l'épisode critique** sur la courbe, et sur la barre de progression **seulement quand c'est le
   prochain épisode** (repère + alerte de la ligne, § 5.2) : sinon le repère est neutre, sans quoi
   une liste de dix séries dépasserait le budget ;
5. **les erreurs** (message de champ, échec d'enregistrement).

Jamais en corail : titres, mots mis en valeur, numéros de section, grands chiffres éditoriaux,
liens, survols, icônes, bordures de panneaux, fonds de section. Les actions secondaires sont en
contour `line-strong`.

Contrôle : si plus de **trois** zones corail sont visibles à la fois dans une fenêtre de 1440 px,
l'écran est revu.

### 1.4 Logo

Fichiers fournis par Royston, rangés dans `docs/design/brand/` (sources) et copiés dans
`frontend/public/brand/` (servis) à la création du front :

| Fichier | Usage |
|---|---|
| `tsuzuku-logo-dark.svg` | en-tête du site (fond sombre, mot en `#F2F2FA`), hauteur 40 à 48 px |
| `tsuzuku-logo-light.svg` | documents sur fond clair (README, export) |
| `tsuzuku-logo-dark-bg.svg/.png`, `tsuzuku-logo-light-bg.svg/.png` | aperçus de partage (Open Graph), captures |
| `tsuzuku-icon.svg` | favicon, en-tête mobile |
| `tsuzuku-icon-180.png` | `apple-touch-icon` |
| `tsuzuku-icon-192.png`, `tsuzuku-icon-512.png` | manifeste web (icônes d'application) |

Le mot « tsuzuku » n'est jamais recomposé dans une police du site : on utilise toujours le
fichier. Le carré corail du logo est la seule surface corail pleine autorisée hors boutons ; on
ne le recolore pas et on ne le déforme pas. Il n'entre pas dans le budget du corail (§ 1.3).

---

## 2. Typographie

Deux familles Google Fonts, chargées par `next/font/google` (auto-hébergées, sans requête vers
Google côté visiteur, donc sans traceur tiers) :

- **Fraunces** (serif éditoriale variable, axes `opsz` et `wght`) : titres, grands chiffres,
  numéros de section, notes.
- **Source Sans 3** (sans-serif humaniste d'Adobe, très lisible en petite taille, chiffres
  tabulaires disponibles) : texte, interface, formulaires, métadonnées.

### 2.1 Échelle

Rem calculés sur 16 px. Les tailles `display` et `figure` varient de façon fluide entre 375 et
1440 px (`clamp`).

| Token | Taille | Interligne | Police, graisse | Usage |
|---|---|---|---|---|
| `figure` | clamp(4.5rem → 7.5rem) | 0.9 | Fraunces 800 | LE chiffre d'un écran (risque de drop, stat d'affiche) |
| `display` | clamp(2.75rem → 4.75rem) | 1.02 | Fraunces 800, `letter-spacing: -0.02em` | titre d'accueil, titre d'une fiche |
| `h1` | 2.75rem (44) | 1.1 | Fraunces 700 | titre de page (Ma liste, Pour toi) |
| `h2` | 1.875rem (30) | 1.2 | Fraunces 600 | titre de section |
| `h3` | 1.5rem (24) | 1.25 | Fraunces 600 | sous-section, stat moyenne |
| `lead` | 1.1875rem (19) | 1.5 | Source Sans 3 400 | chapeau |
| `body` | 1.0625rem (17) | 1.55 | Source Sans 3 400 | texte courant |
| `ui` | 1rem (16) | 1.4 | Source Sans 3 600 | boutons, onglets, champs |
| `small` | 0.875rem (14) | 1.45 | Source Sans 3 400 | aide, légendes |
| `meta` | 0.8125rem (13) | 1.4 | Source Sans 3 600, capitales, `letter-spacing: 0.08em` | métadonnées (« TV · 12 ÉP. · 2014 ») |

Pas de texte sous 13 px. Pas d'italique en dehors de Fraunces (titres d'œuvre cités dans une
phrase : `<cite>` en Fraunces italique).

### 2.2 Règle des chiffres

- **Chiffre d'écran** (risque de drop, stat d'affiche) : Fraunces 800, `figure`, chiffres
  alignés et tabulaires (`font-variant-numeric: lining-nums tabular-nums`), couleur `ink`.
  Toujours accompagné d'un libellé en texte (« À risque », « Faible »).
- **Notes** : `8/10` en Fraunces 600 ; le « /10 » en `ink-2`, à 60 % de la taille.
- **Progression et compteurs dans les listes** : Source Sans 3 600 tabulaire
  (`tabular-nums`) : les colonnes « 7 / 24 » restent alignées d'une ligne à l'autre.
- Format français : espace fine insécable pour les milliers (`145 908`), virgule décimale
  (`2,8 %`), espace insécable avant `%`. Fait par `Intl.NumberFormat("fr-FR")`, jamais à la main.

---

## 3. Grille et rythme

### 3.1 Grille

| Largeur | Colonnes | Gouttière | Marge | Contenu max |
|---|---|---|---|---|
| mobile (< 768 px) | 4 | 16 px | 20 px | — |
| tablette (768–1023 px) | 8 | 24 px | 32 px | — |
| desktop (≥ 1024 px) | 12 | 24 px | 40 px | 1240 px, centré |

Breakpoints Tailwind : `md` = 768 px, `lg` = 1024 px, `xl` = 1280 px. On conçoit à 375 px puis on
élargit (mobile d'abord).

### 3.2 Espacements

Échelle fixe en multiples de 4 px, **aucune autre valeur** :

`0 · 4 · 8 · 12 · 16 · 24 · 32 · 48 · 64 · 96 · 128` (tokens `0`, `1`, `2`, `3`, `4`, `6`, `8`,
`12`, `16`, `24`, `32`).

Rythme vertical : 64 px entre sections sur desktop, 48 px sur mobile ; 96 px sous le titre
d'accueil. Dans un composant : 8 à 16 px.

**Marges de grille** (§ 3.1) : `5` = 20 px (mobile) et `10` = 40 px (desktop), plus `safe` =
zone de sécurité du bas d'écran sous la barre de navigation mobile, et `nav` = hauteur de cette
barre (64 px + zone de sécurité), pour poser un élément fixé en bas juste au-dessus. `9` = 36 px
(logo mobile).

**Tailles de composants** (ajoutées au début de la phase 8, mêmes multiples de 4) : `11` = 44 px
(cible tactile minimale), `18` = 72 px (barre de navigation desktop), `22` = 88 px (jaquette dans
une ligne de liste), `40` = 160 px (jaquette en rangée). Largeurs maximales : `page` = 1240 px,
`prose` = 560 px (texte courant), `form` = 480 px (formulaires), `search` = 240 px (champ de
recherche de la barre haute, § 5.9).

### 3.3 Rayons

| Token | Valeur | Usage |
|---|---|---|
| `none` | 0 | filets, courbe de drop, tableaux |
| `sm` | 4 px | barres de progression, étiquettes, cases à cocher |
| `md` | 6 px | boutons, champs, jaquettes, onglets |
| `lg` | 10 px | panneaux, menus déroulants, boîtes de dialogue |
| `full` | 9999 px | avatar et pastille de focus de l'icône seulement |

### 3.4 Profondeur

Pas d'ombre portée diffuse. La hiérarchie vient du fond (`bg` → `surface` → `raised`) et des
filets. Seule exception : un menu ou un dialogue ouvert reçoit
`0 8px 24px rgb(0 0 0 / 0.45)`, pour se détacher de ce qu'il recouvre.

---

## 4. Éditorial ou stable

| Écran | Mode | Ce qui peut varier |
|---|---|---|
| Accueil | éditorial | alternance de sections : titre à gauche avec grand vide à droite, rangée de jaquettes, grille asymétrique (une jaquette double + quatre simples), bandeau d'affiche pleine largeur avec un chiffre `figure` |
| Pour toi | éditorial | une reco « à la une » en grand, puis des rangées ; sections numérotées N° 01, N° 02 |
| Profil public | éditorial | grands chiffres de stats, genres favoris en liste typographique |
| Ma liste | **stable** | toujours : onglets de statut → liste de lignes identiques ; rien ne bouge d'une visite à l'autre |
| Fiche œuvre | **stable** | toujours dans cet ordre : en-tête (jaquette, titre, méta, ajout) → risque de drop → courbe → communauté → dans la même saga (§ 5.13, seulement si l'œuvre en a une) → dans le même esprit (rangée de jaquettes, phase 10) |
| Onboarding | **stable** | filtres → grille régulière → barre de progression fixe en bas |
| Formulaires (inscription, connexion, paramètres), `/installer`, `/hors-ligne` | **stable** | une colonne, 480 px max, libellés au-dessus des champs |

Un écran stable n'utilise ni asymétrie, ni chiffre `figure` décoratif, ni bandeau d'affiche.

---

## 5. Composants signature

États communs à tous les éléments interactifs :

| État | Rendu |
|---|---|
| repos | voir chaque composant |
| survol | changement de couleur de fond (`surface` → `hover`) ou de texte (`ink-2` → `ink`), ou soulignement ; jamais d'agrandissement ni d'ombre |
| focus clavier | contour `2px solid ink`, décalé de 2 px (`outline-offset: 2px`), rayon du composant ; visible seulement au clavier (`:focus-visible`) |
| désactivé | texte et bord `disabled`, fond inchangé, `cursor: not-allowed`, attribut `disabled` (ou `aria-disabled` + raison en texte à côté) |
| chargement | squelette : bloc `surface` à la forme du contenu, sans texte ; bouton : libellé remplacé par « Un instant… », `aria-busy="true"`, largeur figée |

### 5.1 Jaquette (2:3)
- `aspect-ratio: 2 / 3`, rayon `md`, bord `1px line`, image `object-fit: cover`. `alt=""` : le
  titre est toujours écrit à côté de la jaquette, il serait sinon lu deux fois par les lecteurs
  d'écran (revue de la phase 8). Une jaquette seule, sans titre visible, porterait le titre en
  `alt`.
- **Sans image** (dataset 2020, image absente ou en erreur) : une composition voulue, pas une
  erreur. Fond d'un des six tons `jacket-*` ; en haut, type et année en `meta` `ink-2`
  (« MANHWA · 2018 ») ; en bas, un filet `ink` de 2 px sur 24 px puis le titre en Fraunces 600
  `h3` (coupé à 3 lignes). Le ton vient de la couleur dominante fournie par AniList, ramenée au
  ton de teinte la plus proche (jamais affichée brute) ; sans couleur, le titre choisit le ton,
  toujours le même pour une œuvre (`lib/jacket.ts`). Même taille que l'image : la grille ne saute
  pas. Dans une ligne de liste (88 px) : type seul en haut, titre en `small`.
- Survol (si c'est un lien) : bord `line-strong`, titre souligné sous la jaquette.
- Chargement : squelette `surface` 2:3.
- Tailles : 160 px de large en rangée desktop, 2 colonnes sur mobile, 88 px dans une ligne de liste.
- **Jamais agrandie au-delà de sa source** : dans un emplacement plus large qu'une rangée (reco
  à la une de Pour toi, en-tête de fiche, tête de rangée de l'accueil), une petite image AniList
  (230 px, seule image connue pour ~7 000 animes, ADR 012) reste à 160 px au lieu d'être étirée et
  floue. Le titre et le texte gardent leur taille « à la une ». Les grilles ne sont pas touchées.

### 5.2 Ligne de liste (Ma liste)
- Grille : jaquette 88 px · titre et méta · progression, actions sous la progression (toutes les
  barres ont la même largeur d'une ligne à l'autre).
- Progression : « 7 / 24 ép. » tabulaire + barre de 4 px (rayon `sm`, fond `line`, remplissage
  `ink-2`). Lâché : barre figée, libellé « Lâché à l'ép. 3 ».
- Actions : « +1 ép. » (bouton secondaire, une seule frappe) et « J'ai lâché » (bouton discret).
  Au dernier épisode, « +1 ép. » propose « Marquer comme terminé ».
- **Choisir l'épisode directement** (en cours et prévu ; même contrôle sur la fiche œuvre) :
  - **barre glissable** quand le total est connu : même piste de 4 px, poignée ronde de 16 px
    `ink` ; zone tactile de 44 px de haut. Le compteur suit pendant le glissement ;
    enregistrement au relâchement (doigt, souris) ou 600 ms après la dernière touche (clavier :
    flèches ±1, Page haut/bas ±10, Début/Fin). Focus : contour `ink` de 2 px autour de la piste ;
  - **champ** : le compteur est un bouton (« 7 / 24 ép. · Changer ») qui ouvre « Épisode atteint
    [ 7 ] / 24 » + « Enregistrer » (secondaire) et « Annuler » (discret) ; Entrée enregistre,
    Échap annule, le focus revient sur le compteur. Seul moyen (avec « +1 ») si le total est
    inconnu ;
  - mêmes règles que « +1 » : le dernier épisode termine l'œuvre, le premier fait passer une
    œuvre prévue en cours ; revenir en arrière est permis ;
  - **repère de l'épisode critique** : trait vertical de 4 × 12 px sur la piste. `ink` tant
    qu'il est loin, `good` une fois passé, `accent` quand c'est le prochain épisode, avec alors
    l'alerte de la ligne en `small` `accent` sous la barre (§ 7). Jamais la couleur seule : la
    barre annonce « épisode critique : 9 » aux lecteurs d'écran.
  - Hors ligne : barre et champ désactivés, comme les autres actions (§ 5.10).
- Rappel facultatif sous la progression, en `small` : « Encore 3 épisodes avant le point de non-retour. »
  (en `good` une fois le point passé).
- Survol de la ligne : fond `hover`. Ligne entière jamais cliquable : le titre est le lien.

### 5.3 Note
- Affichage : `8/10` (§ 2.2). Pas d'étoiles.
- Saisie : groupe de 10 boutons radio stylés en segments (rayon `md` aux extrémités), libellé
  « Ta note ». Sélection : fond `raised`, chiffre en `ink`, bord `ink`. Une note vide se dit
  « Pas encore noté ».

### 5.4 Indicateur de risque de drop
Trois états, **toujours chiffre + libellé**, jamais la couleur seule :

| Statut API | Chiffre | Libellé et marqueur |
|---|---|---|
| `ok`, probabilité ≥ seuil | `figure` en `ink` | « À risque », trait vertical de 4 px en `accent` à gauche du libellé |
| `ok`, probabilité < seuil | `figure` en `ink` | « Risque faible », trait en `good` |
| `insufficient_data` | aucun chiffre | « Pas encore assez de données » + raison en `ink-2` |

Toujours sous le chiffre : « Seuil du modèle : 24 % » et une phrase d'explication. Format
compact (ligne de liste, carte de reco) : chiffre en `h3` + libellé.

### 5.5 Courbe de drop par épisode
- Barres verticales, une par épisode atteint (0 = « avant de commencer »), couleur `chart`,
  rayon `none`, axe bas `1px ink`, pas d'axe vertical (valeurs écrites au-dessus des barres sur
  desktop, au survol et au focus sur mobile).
- **Épisode critique** : barre `accent` + libellé texte sous le graphique (« Épisode 1 —
  critique. 21 % des drops tombent ici. »).
- **Point de non-retour** : barre `good` + libellé texte (« Épisode 7 — point de non-retour. »).
- Accessibilité : `role="img"` et `aria-label` résumant pic et repères, plus un tableau
  équivalent masqué visuellement (`sr-only`).
- Au-delà de 26 épisodes : regroupement par tranches (1–5, 6–10…) pour garder des barres
  lisibles sur mobile.
- Valeurs au-dessus des barres sur desktop **jusqu'à 13 barres** ; au-delà elles se
  chevaucheraient et passent au survol, comme sur mobile (ajouté en phase 9). Le tableau `sr-only`
  donne toujours toutes les valeurs.
- Chargement : squelette `surface` de la hauteur du graphique.

### 5.6 Onglets
- Texte `ui` en `ink-2`, actif en `ink` avec trait de 2 px `accent` dessous ; compteur
  tabulaire (« En cours · 3 »).
- Rôles ARIA `tablist` / `tab` / `tabpanel`, flèches gauche/droite pour changer d'onglet.
- Mobile : défilement horizontal, sans barre visible, onglet actif ramené dans la vue.

### 5.7 Boutons
| Variante | Repos | Survol |
|---|---|---|
| primaire (une par écran) | fond `accent`, texte `on-accent` 600, rayon `md` | fond `accent-hover` |
| secondaire | fond transparent, bord `1px line-strong`, texte `ink` | fond `hover` |
| discret | texte `ink` souligné, sans fond | texte `ink`, soulignement plus épais |
| destructif (supprimer le compte) | bord `1px accent`, texte `accent` | fond `hover` |

Hauteur min 44 px, padding horizontal 16 à 24 px. Bouton icône seule : 44 × 44 px,
`aria-label` obligatoire.

### 5.8 Champs
- Libellé au-dessus (`small` 600 `ink-2`), champ `surface`, bord `1px line-strong`, rayon `md`,
  hauteur 44 px, texte `body` `ink`, placeholder `ink-2` (un exemple, jamais le libellé).
- Survol : bord `ink-2`. Focus : contour § 5. Erreur : bord `accent` + message dessous en `accent`
  `small`, relié par `aria-describedby`, précédé de « Erreur : » pour les lecteurs d'écran.
- Aide permanente sous le champ en `ink-2` (« 10 caractères minimum »).

### 5.9 Navigation
- **Desktop** : barre haute de 72 px, logo complet à gauche (`tsuzuku-logo-dark.svg`, 48 px de
  haut, lien vers l'accueil avec `aria-label="Tsuzuku, accueil"`), liens texte `ui` (Découvrir, Ma liste,
  Pour toi), lien actif `ink` + trait `accent` 2 px, compte à droite (menu `lg`). Pour un
  visiteur, « Créer mon journal » en bouton **secondaire** : l'action principale corail est dans
  la page (une seule par écran, § 1.3).
- **Mobile** : barre basse fixe de 64 px + zone de sécurité (`env(safe-area-inset-bottom)`),
  4 entrées icône + libellé (Découvrir, Ma liste, Pour toi, Profil ; Profil mène à Compte, d'où un
  lien ouvre le profil public ; Connexion pour un visiteur), fond `surface`, filet
  `line` en haut ; actif : icône et libellé `ink` + trait 2 px `accent` au-dessus. En haut de
  page : le logo complet à 36 px de haut (l'icône seule sous 360 px de large).
- Lien d'évitement « Aller au contenu » en premier élément focusable.
- **Recherche** (§ 5.12) : desktop (≥ 1024 px), champ « Rechercher une œuvre » dans la barre
  haute, entre le logo et les liens (token `search` = 240 px, style § 5.8, icône loupe `ink-2` à
  gauche ; Entrée ouvre `/recherche?q=…`) ; mobile et tablette (la barre tablette est déjà pleine),
  bouton icône loupe 44 × 44 px en haut à droite (`aria-label="Rechercher une œuvre"`), qui ouvre
  `/recherche`. Ni l'un ni l'autre sur `/recherche` (un seul champ par écran). La barre basse
  garde ses 4 entrées.

### 5.10 Hors ligne et installation (phase 12, PWA)
- **Bandeau hors ligne** : sous l'en-tête, pleine largeur, fond `surface`, filet `line` en bas,
  texte `small` `ink` ; ni corail, ni icône d'alerte (ce n'est pas une erreur). Annoncé une fois
  (`role="status"`). Texte : « Hors ligne. Ta liste et les fiches déjà vues restent
  consultables ; les modifications reviendront avec le réseau. » + « Dernière synchro : il y a
  2 h » en `ink-2` quand elle est connue. Disparaît au retour du réseau.
- **Actions désactivées hors ligne** (+1 ép., J'ai lâché, note, ajout, proposer une jaquette) :
  état « désactivé » du § 5 (`disabled`, texte et bord `disabled`) ; la raison est le bandeau.
- **Invitation à installer** (jamais à la première visite : après l'onboarding ou un premier
  ajout) : bloc discret en haut de « Ma liste », fond `surface`, rayon `lg`, titre `ui` 600,
  une phrase en `ink-2`. Android : bouton **secondaire** « Installer l'appli » (le corail reste à
  l'action principale de l'écran) + bouton discret « Plus tard ». iPhone : mini-guide en deux
  étapes numérotées (« Touche Partager », « Puis Sur l'écran d'accueil »), lien « Tout savoir »
  vers `/installer`. « Plus tard » le masque 14 jours.
- **Pages `/installer` et `/hors-ligne`** : écrans *stables* de type formulaire (une colonne,
  480 px max) ; titre `h1`, étapes en liste numérotée, aucun visuel décoratif.

### 5.11 Assistant (phase 14, ADR 018)
Deux usages, toujours présentés comme des **réponses générées**, jamais comme la voix de l'équipe :
- **« Pourquoi cette reco ? »** sur chaque carte de « Pour toi » (bouton **discret**, sous
  « Parce que tu as aimé X »). Au clic : état chargement du § 5 (« Un instant… »,
  `aria-busy`), puis, sous le bouton, l'explication en `body` `ink` (2 à 3 phrases), annoncée
  par `role="status"`. Dessous, un `<details>` « Faits utilisés » (`small` `ink-2`) liste les
  faits envoyés au modèle, et une ligne `small` `ink-2` dit d'où vient le texte : « Généré par un
  modèle open source (qwen3.8-27b) à partir de ces faits. », avec le modèle qui a réellement
  répondu (renvoyé par l'API : un modèle de relais peut prendre le relais) Le bouton disparaît une fois
  l'explication affichée (pas de nouvelle demande pour la même carte).
- **Page `/assistant`, « Demande à Tsuzuku »** : écran *stable* de type formulaire (une colonne,
  560 px max, token `prose` : une réponse se lit comme un paragraphe). `h1`, une phrase d'introduction en `ink-2`, champ multiligne « Ta question »
  (§ 5.8, 3 lignes, aide « 500 caractères au plus »), bouton **primaire** « Demander » (la seule
  action corail de l'écran). Sous le champ, trois questions d'exemple en boutons discrets qui
  remplissent le champ. La réponse s'affiche dans un bloc `surface`, rayon `lg`, filet `line` :
  texte `body`, puis « Sources » en liste numérotée (`small` : « [1] ADR 016 — Power BI › Mode
  Import »), puis la ligne d'origine du texte comme ci-dessus.
- Accès : comptes connectés (comme Pour toi). Lien vers `/assistant` en bas de « Pour toi » et
  dans le pied de page ; pas d'entrée de plus dans la barre mobile (4 entrées, § 5.9).
- Erreurs (§ 7) : plafond atteint, assistant indisponible, aucune source trouvée (pas une erreur :
  texte en `ink-2`). Jamais de corail pour une erreur de l'assistant.

### 5.12 Recherche (chantier sagas, lot 0)
- Page **`/recherche`**, publique : écran *stable*, une colonne de largeur `page`. Champ
  « Titre » (§ 5.8) prérempli depuis `?q=`, résultats pendant la frappe (300 ms après la
  dernière touche, 2 caractères au moins) ; l'adresse suit la recherche (`?q=`), pour la partager
  ou revenir en arrière.
- Résultats : liste de lignes (jaquette 88 px, titre-lien vers la fiche en `ui` 600, méta en
  `meta` : « MANHWA · 120 CHAP. · 2018 », comme partout), triées par popularité, 50 au plus
  (plafond de l'API). Annoncés par `role="status"` : « 12 résultats pour « frieren ». » ; au
  plafond, « Les 50 premiers résultats pour « one ». Précise le titre pour affiner. »
  Chargement : 3 lignes squelettes.
- États : moins de 2 caractères, une phrase d'aide en `ink-2` ; aucun résultat, « Aucune œuvre ne
  correspond à « xxx ». Essaie le titre japonais ou anglais. » (le titre d'origine est cherché
  aussi). Jamais de corail.

### 5.13 Sagas et saisons (chantier sagas, lots 2 à 4, ADR 019)
Une **série** = les saisons d'une même œuvre (même type), dans l'ordre de visionnage ; une
**saga** = toute la franchise (séries, films, spin-off, adaptations manga ↔ anime). Le nom d'une
saga est le titre de sa première œuvre **principale** sortie (série TV ou manga : un one-shot
pilote ne nomme pas la saga, « ONE PIECE » et non « Romance Dawn »).
- **Fiche, section « Dans la même saga »** (avant « Dans le même esprit », absente si l'œuvre est
  seule) : sous le titre `h2`, une ligne `small` `ink-2` « Saga Bakemonogatari · 14 œuvres ».
  Puis, si la série compte au moins 2 saisons, « Les saisons » (`h3`) : liste **numérotée**
  (`<ol>`) de tuiles, dans l'ordre de visionnage, numéro en `meta` au-dessus du titre (« N° 2 » :
  une série peut mêler saisons, films et OAV, « Saison 2 » serait faux pour un film) ; l'œuvre
  affichée n'est pas un lien et porte `aria-current="page"` + « Tu es ici » en `meta`. Puis
  « Autour de la saga » (`h3`) : le reste, du plus ancien au plus récent, même grille que « Dans
  le même esprit », 12 tuiles au plus, et sous la grille « Et 23 autres œuvres de la saga. » en
  `small` `ink-2` s'il en reste. « Dans le même esprit » n'y reprend aucune œuvre de la saga.
- **Ma liste, saisons regroupées** : dans un même onglet, les œuvres d'une même série forment un
  groupe. La saison la plus avancée dans l'ordre reste une ligne normale (§ 5.2, actions
  comprises : rien ne se cache derrière un clic pour « +1 ép. ») ; au-dessus d'elle, une ligne
  `small` `ink-2` « Série Bakemonogatari · 2 autres saisons dans cet onglet » et un bouton discret
  « Afficher les 2 autres saisons » (`aria-expanded`) qui déplie les autres lignes, en retrait de
  24 px avec un filet `line` à gauche. Repli par défaut ; l'état n'est pas mémorisé.
- **Pour toi** : une seule œuvre par saga. Si la reco est une suite dont le début n'est pas dans
  ta liste, la carte propose la **première saison manquante** à la place, avec en `small` `ink-2`
  « À voir d'abord : la suite (Nisemonogatari) viendra après. » La même indication figure
  dans les faits de « Pourquoi cette reco ? ». Jamais de corail pour ces indications.

---

## 6. Mouvement

- Durées : 150 ms (survol, focus), 200 ms (onglets, menus), 250 ms maximum (dialogues,
  apparition d'une ligne).
- Courbe : `cubic-bezier(0.2, 0, 0, 1)` (sortie douce), sans rebond ni dépassement.
- Propriétés animées : `opacity`, `color`, `background-color`, `border-color`, `transform`
  (translation de 4 à 8 px pour une apparition) ; jamais `width`/`height` ni d'agrandissement.
- La barre de progression glisse vers sa nouvelle valeur après « +1 ép. » (200 ms).
- `prefers-reduced-motion: reduce` : durées ramenées à 0 ms, squelettes sans pulsation.

---

## 7. Ton éditorial

Tutoiement, phrases courtes, vocabulaire de fan (épisode, arc, drop, lâcher, manhwa, binge).
Pas de formule marketing, pas de point d'exclamation en série, pas d'emoji. On dit ce qui se
passe et ce que la personne peut faire.

Exemples de micro-textes :

| Où | Texte |
|---|---|
| bouton principal, fiche | Ajouter à ma liste |
| accueil, haut de page, visiteur | Commencer avec 10 titres · J'ai déjà un compte (discret) |
| accueil, haut de page, connecté | Voir mes recos · Ma liste (discret) ; onboarding pas fait : Choisir mes 10 titres · Ma liste |
| bouton, ligne de liste | +1 ép. |
| bouton, ligne de liste | J'ai lâché |
| compteur, ligne de liste | 7 / 24 ép. · Changer |
| champ, ligne de liste | Épisode atteint (Chapitre atteint pour un manga) |
| champ, saisie refusée | Entre un nombre entre 0 et 24. |
| état vide, Ma liste › Lâché | Rien de lâché pour l'instant. Tu tiens bon. |
| état vide, Ma liste › En cours | Rien en cours. Trouve ta prochaine série dans Pour toi. |
| onboarding, compteur | Encore 4 titres et tes recos sont prêtes. |
| alerte d'épisode critique, ligne de liste | Prochain épisode : le 25. C'est là que la plupart lâchent Death Note. |
| point de non-retour passé | Tu as passé l'épisode 7 : la plupart vont au bout. |
| erreur réseau | Impossible d'enregistrer. Vérifie ta connexion et réessaie. |
| erreur de connexion | Email ou mot de passe incorrect. |
| trop de tentatives | Trop d'essais. Réessaie dans 5 minutes. |
| risque sans données | Pas encore assez de données pour les manhwas. On ne va pas inventer un chiffre. |
| fiche, sous la jaquette | Proposer une jaquette |
| hors ligne, bandeau | Hors ligne. Ta liste et les fiches déjà vues restent consultables ; les modifications reviendront avec le réseau. |
| invitation à installer | Garde Tsuzuku sur ton écran d'accueil : il s'ouvre comme une appli, même sans réseau. |
| proposition envoyée | Merci, on la vérifie avant de l'afficher. |
| assistant, bouton sur une reco | Pourquoi cette reco ? |
| assistant, page | Demande à Tsuzuku · Pose une question sur le fonctionnement de Tsuzuku : recos, risque de drop, données, déploiement. Les réponses viennent de la documentation du projet. |
| assistant, origine du texte | Généré par un modèle open source (qwen3.8-27b) à partir de ces faits. (le modèle réel) |
| recherche, barre haute | Rechercher une œuvre |
| recherche, aide | Tape au moins 2 lettres du titre. |
| recherche, aucun résultat | Aucune œuvre ne correspond à « frieren ». Essaie le titre japonais ou anglais. |
| recherche, résultats | 12 résultats pour « frieren ». |
| recherche, plafond atteint | Les 50 premiers résultats pour « one ». Précise le titre pour affiner. |
| assistant, plafond atteint | Tu as posé beaucoup de questions aujourd'hui. Réessaie demain. |
| assistant, indisponible | L'assistant ne répond pas pour le moment. Réessaie dans quelques minutes. |
| fiche, saga | Saga Bakemonogatari · 14 œuvres · N° 2 · Tu es ici · Et 23 autres œuvres de la saga. |
| Ma liste, saisons regroupées | Série Bakemonogatari · 2 autres saisons dans cet onglet · Afficher les 2 autres saisons |
| Pour toi, saison à voir avant la suite | À voir d'abord : la suite (Nisemonogatari) viendra après. |

---

## 8. Traduction technique

Tailwind CSS v4 (configuration en CSS par `@theme`, version installée par Next.js) et
shadcn/ui, dont les variables sont reliées aux mêmes tokens. **Les valeurs par défaut de
Tailwind sont supprimées** (`--color-*: initial`, etc.) : `bg-red-500`, `rounded-xl` ou `p-5`
n'existent pas, seule la palette ci-dessous compile.

`frontend/src/app/globals.css` :

```css
@import "tailwindcss";

@theme {
  /* Couleurs : uniquement celles de DESIGN.md § 1 */
  --color-*: initial;
  --color-bg: #0D0E13;
  --color-surface: #15161D;
  --color-raised: #1C1D26;
  --color-hover: #23242F;
  --color-line: #2A2B36;
  --color-line-strong: #707282;
  --color-ink: #ECEAE4;
  --color-ink-2: #A6A4A0;
  --color-disabled: #5C5B59;
  --color-accent: #FF6B57;
  --color-accent-hover: #FF8573;
  --color-on-accent: #14142B;
  --color-good: #7DB4F0;
  --color-chart: #6E7182;
  --color-transparent: transparent;

  /* Polices : variables posées par next/font (layout.tsx) */
  --font-*: initial;
  --font-display: var(--font-fraunces), Georgia, serif;
  --font-body: var(--font-source-sans), system-ui, sans-serif;

  /* Tailles § 2.1 */
  --text-*: initial;
  --text-figure: clamp(4.5rem, 3.2rem + 5.6vw, 7.5rem);
  --text-figure--line-height: 0.9;
  --text-display: clamp(2.75rem, 2rem + 3.2vw, 4.75rem);
  --text-display--line-height: 1.02;
  --text-h1: 2.75rem;    --text-h1--line-height: 1.1;
  --text-h2: 1.875rem;   --text-h2--line-height: 1.2;
  --text-h3: 1.5rem;     --text-h3--line-height: 1.25;
  --text-lead: 1.1875rem; --text-lead--line-height: 1.5;
  --text-body: 1.0625rem; --text-body--line-height: 1.55;
  --text-ui: 1rem;       --text-ui--line-height: 1.4;
  --text-small: 0.875rem; --text-small--line-height: 1.45;
  --text-meta: 0.8125rem; --text-meta--line-height: 1.4;

  /* Espacements § 3.2 : seuls ces pas existent */
  --spacing-*: initial;
  --spacing-0: 0px;   --spacing-1: 4px;   --spacing-2: 8px;   --spacing-3: 12px;
  --spacing-4: 16px;  --spacing-6: 24px;  --spacing-8: 32px;  --spacing-12: 48px;
  --spacing-16: 64px; --spacing-24: 96px; --spacing-32: 128px;

  /* Rayons § 3.3 */
  --radius-*: initial;
  --radius-none: 0;
  --radius-sm: 4px;
  --radius-md: 6px;
  --radius-lg: 10px;
  --radius-full: 9999px;

  /* Breakpoints § 3.1 */
  --breakpoint-*: initial;
  --breakpoint-md: 768px;
  --breakpoint-lg: 1024px;
  --breakpoint-xl: 1280px;

  /* Mouvement § 6 */
  --ease-out: cubic-bezier(0.2, 0, 0, 1);
  --duration-fast: 150ms;
  --duration-base: 200ms;
  --duration-slow: 250ms;
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0ms !important;
    transition-duration: 0ms !important;
  }
}

:focus-visible {
  outline: 2px solid var(--color-ink);
  outline-offset: 2px;
}
```

**Garde-fous automatiques** (tests du front, lancés en CI) :
- un test qui parcourt `frontend/src` et échoue sur toute valeur arbitraire Tailwind de couleur,
  de rayon ou d'espacement (`bg-[#…]`, `rounded-[…]`, `p-[…]`), sur tout code hexadécimal hors
  de `globals.css`, et sur `font-family` en dur ;
- un test qui relit ce tableau de contrastes à partir des tokens de `globals.css` et échoue si
  une paire autorisée passe sous son seuil (un token modifié sans revérification casse la CI) ;
- les tests Playwright passent `axe-core` sur chaque écran (contrastes, rôles, libellés).

**Écart à signaler, jamais silencieux** : toute demande qui contredit ce document est signalée
avant d'être codée, avec deux options : adapter la demande ou mettre à jour `DESIGN.md`.
