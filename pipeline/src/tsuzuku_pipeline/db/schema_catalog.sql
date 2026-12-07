-- Schéma catalog : œuvres et genres. Possédé par pipeline/ (ADR 003) ; Alembic (phase 7) ne gère
-- que le schéma app. Idempotent : rejouable à chaque `make spark`.

CREATE SCHEMA IF NOT EXISTS catalog;

CREATE TABLE IF NOT EXISTS catalog.media (
    -- Identifiant interne stable : les listes des utilisateurs (app.list_entry) pointeront dessus.
    -- On ne le dérive pas de mal_id car mangas et animes ont des MAL_ID qui se chevauchent.
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind          text NOT NULL CHECK (kind IN ('anime', 'manga', 'manhwa', 'manhua')),
    mal_id        integer,
    anilist_id    integer UNIQUE,
    title         text NOT NULL,
    title_alt     text,
    synopsis      text,
    episodes      integer CHECK (episodes >= 0),
    chapters      integer CHECK (chapters >= 0),
    airing_status text,
    format        text,
    duration_min  real,
    start_year    integer,
    creators      text[] NOT NULL DEFAULT '{}',
    source        text,
    age_rating    text,
    cover_url     text,
    popularity    integer,
    -- Qui a créé la ligne (ex. 'mal_kaggle_2020', plus tard 'jikan', 'anilist'). Permet de
    -- retirer les œuvres sorties d'une source (ex. nouvellement classées adultes) sans toucher
    -- à celles des autres sources.
    data_source   text NOT NULL,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    -- Clé naturelle de l'upsert : un MAL_ID est unique à l'intérieur d'un type d'œuvre.
    CONSTRAINT media_kind_mal_id_key UNIQUE (kind, mal_id)
);

-- data_source est arrivée après la 1re version. Ajout seulement si absente (un ALTER TABLE
-- verrouille la table même quand il ne change rien). Les lignes déjà présentes venaient toutes
-- du dataset Kaggle : c'est leur valeur de rattrapage, puis le défaut est retiré.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'catalog' AND table_name = 'media' AND column_name = 'data_source'
    ) THEN
        ALTER TABLE catalog.media ADD COLUMN data_source text NOT NULL DEFAULT 'mal_kaggle_2020';
        ALTER TABLE catalog.media ALTER COLUMN data_source DROP DEFAULT;
    END IF;
END $$;

-- Qualité des jaquettes (2026-11-22, ADR 012). cover_source : origine de l'image ('anilist',
-- 'jikan', ou 'suggestion' = proposée par un utilisateur et validée par Royston, jamais écrasée
-- par une synchro). cover_color : couleur dominante fournie par AniList (#rrggbb), ramenée par le
-- front à un ton de la palette « jaquette » de DESIGN.md (jamais affichée brute).
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'catalog' AND table_name = 'media' AND column_name = 'cover_source'
    ) THEN
        ALTER TABLE catalog.media ADD COLUMN cover_source text
            CONSTRAINT media_cover_source_check
            CHECK (cover_source IN ('anilist', 'jikan', 'suggestion'));
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'catalog' AND table_name = 'media' AND column_name = 'cover_color'
    ) THEN
        ALTER TABLE catalog.media ADD COLUMN cover_color text
            CONSTRAINT media_cover_color_check CHECK (cover_color ~ '^#[0-9a-f]{6}$');
    END IF;
END $$;

-- Rattrapage idempotent (ne touche que les lignes concernées) : l'image par défaut d'AniList
-- (« default.jpg ») n'est pas une jaquette ; la source des jaquettes déjà en base se déduit de
-- leur hôte (CDN AniList, sinon MyAnimeList via Jikan).
UPDATE catalog.media SET cover_url = NULL, cover_source = NULL, cover_color = NULL
WHERE cover_url ~ '/default\.[a-z]+$';
UPDATE catalog.media
SET cover_source = CASE WHEN cover_url LIKE 'https://s4.anilist.co/file/anilistcdn/%'
                        THEN 'anilist' ELSE 'jikan' END
WHERE cover_source IS NULL AND cover_url IS NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'media_cover_source_matches_url'
    ) THEN
        -- Une jaquette a toujours une origine, et une origine sans jaquette n'a pas de sens.
        ALTER TABLE catalog.media ADD CONSTRAINT media_cover_source_matches_url
            CHECK ((cover_url IS NULL) = (cover_source IS NULL));
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS catalog.genre (
    id   integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS catalog.media_genre (
    media_id bigint  NOT NULL REFERENCES catalog.media (id) ON DELETE CASCADE,
    genre_id integer NOT NULL REFERENCES catalog.genre (id) ON DELETE CASCADE,
    PRIMARY KEY (media_id, genre_id)
);
-- La PK couvre « genres d'une œuvre » ; cet index couvre « œuvres d'un genre ».
CREATE INDEX IF NOT EXISTS media_genre_genre_id_idx ON catalog.media_genre (genre_id);

-- Tags AniList (phase 6) : plus fins que les genres (« Time Travel », « Tragedy »…). Serviront aux
-- recos basées sur le contenu (phase 10). rank = pertinence du tag pour l'œuvre (0-100, AniList).
CREATE TABLE IF NOT EXISTS catalog.tag (
    id   integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS catalog.media_tag (
    media_id bigint  NOT NULL REFERENCES catalog.media (id) ON DELETE CASCADE,
    tag_id   integer NOT NULL REFERENCES catalog.tag (id) ON DELETE CASCADE,
    rank     smallint CHECK (rank BETWEEN 0 AND 100),
    PRIMARY KEY (media_id, tag_id)
);
CREATE INDEX IF NOT EXISTS media_tag_tag_id_idx ON catalog.media_tag (tag_id);

-- Embeddings des œuvres (phase 10, ADR 013) : recos par le contenu et « Dans le même esprit ».
-- 384 dimensions (les deux modèles candidats). text_hash = empreinte (modèle + texte embarqué) :
-- `make embeddings` ne recalcule que ce qui a changé. Pas d'index ANN : ~21 000 lignes, la
-- recherche exacte est rapide et ne perd aucun résultat quand on filtre (type, déjà vus).
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS catalog.media_embedding (
    media_id   bigint PRIMARY KEY REFERENCES catalog.media (id) ON DELETE CASCADE,
    model      text        NOT NULL,
    text_hash  text        NOT NULL,
    embedding  vector(384) NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Statistiques quotidiennes (DAG mal_daily_ingest, ADR 017) : une ligne par œuvre et par jour.
-- La valeur de source 'jikan' est historique : elle désigne les données MyAnimeList fraîches.
-- Clé (date, œuvre) : relancer le DAG le même jour met la ligne à jour au lieu de la doubler.
CREATE TABLE IF NOT EXISTS catalog.media_daily_stats (
    snapshot_date date    NOT NULL,
    media_id      bigint  NOT NULL REFERENCES catalog.media (id) ON DELETE CASCADE,
    score         real    CHECK (score BETWEEN 0 AND 10),
    members       integer CHECK (members >= 0),
    watching      integer CHECK (watching >= 0),
    completed     integer CHECK (completed >= 0),
    on_hold       integer CHECK (on_hold >= 0),
    dropped       integer CHECK (dropped >= 0),
    plan_to_watch integer CHECK (plan_to_watch >= 0),
    source        text    NOT NULL,  -- ex. 'jikan' (statistiques MyAnimeList)
    fetched_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (snapshot_date, media_id)
);
-- « Historique d'une œuvre » (courbes Power BI) : la PK couvre « toutes les œuvres d'un jour ».
CREATE INDEX IF NOT EXISTS media_daily_stats_media_idx
    ON catalog.media_daily_stats (media_id, snapshot_date);

-- in_season : l'anime faisait partie de la saison en cours (/seasons/now) ce jour-là, par opposition
-- aux animes de la watchlist. /trending filtre dessus.
-- Ajout conditionnel (colonne arrivée après la 1re version de la table), sans verrou inutile.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'catalog' AND table_name = 'media_daily_stats'
          AND column_name = 'in_season'
    ) THEN
        ALTER TABLE catalog.media_daily_stats ADD COLUMN in_season boolean NOT NULL DEFAULT true;
    END IF;
END $$;

-- Relations AniList (chantier sagas, lot 1, ADR 019) : telles que reçues, une ligne par lien
-- (« related est <relation_type> de media », sens d'AniList). L'œuvre liée est désignée par ses
-- identifiants AniList / MAL, pas par notre id : elle peut être hors catalogue. Le tri entre liens
-- gardés et ignorés (CHARACTER, OTHER) se fait au calcul des sagas, pas ici.
CREATE TABLE IF NOT EXISTS catalog.media_relation (
    media_id           bigint  NOT NULL REFERENCES catalog.media (id) ON DELETE CASCADE,
    related_anilist_id integer NOT NULL,
    related_mal_id     integer,
    related_type       text    NOT NULL CHECK (related_type IN ('ANIME', 'MANGA')),
    relation_type      text    NOT NULL,
    PRIMARY KEY (media_id, related_anilist_id, relation_type)
);

-- Dernière demande de relations par œuvre, trouvée ou non : une œuvre inconnue d'AniList n'est
-- pas redemandée chaque semaine, une œuvre connue l'est après relations_refresh_days.
CREATE TABLE IF NOT EXISTS catalog.relation_fetch (
    media_id   bigint      PRIMARY KEY REFERENCES catalog.media (id) ON DELETE CASCADE,
    found      boolean     NOT NULL,
    fetched_at timestamptz NOT NULL DEFAULT now()
);

-- Séries et sagas calculées (jobs.sagas_build) : seules les œuvres d'une saga de 2 œuvres ou plus
-- ont une ligne. saga_id = la première œuvre sortie (elle donne son nom à la saga) ; series_id = la
-- première saison de la série (point d'entrée), series_order = position de visionnage.
CREATE TABLE IF NOT EXISTS catalog.media_saga (
    media_id     bigint   PRIMARY KEY REFERENCES catalog.media (id) ON DELETE CASCADE,
    saga_id      bigint   NOT NULL REFERENCES catalog.media (id) ON DELETE CASCADE,
    series_id    bigint   NOT NULL REFERENCES catalog.media (id) ON DELETE CASCADE,
    series_order smallint NOT NULL CHECK (series_order >= 1)
);
-- « Toutes les œuvres de la saga » (fiche) et « toutes les saisons de la série » (Ma liste).
CREATE INDEX IF NOT EXISTS media_saga_saga_idx ON catalog.media_saga (saga_id);
CREATE INDEX IF NOT EXISTS media_saga_series_idx ON catalog.media_saga (series_id);

-- Synopsis tronqués du dataset 2020 (ADR 020) : chaque anime demandé à MyAnimeList est noté, avec
-- le résultat, pour n'être demandé qu'une fois (restored = début retrouvé ; replaced = texte
-- réécrit chez MAL depuis 2020, version actuelle prise ; unusable = réponse vide ou tronquée,
-- laissé tel quel ; missing = absent de MAL).
CREATE TABLE IF NOT EXISTS catalog.synopsis_fetch (
    media_id   bigint      PRIMARY KEY REFERENCES catalog.media (id) ON DELETE CASCADE,
    outcome    text        NOT NULL
               CHECK (outcome IN ('restored', 'replaced', 'unusable', 'missing')),
    fetched_at timestamptz NOT NULL DEFAULT now()
);
