/**
 * Types des réponses de l'API FastAPI (miroir des schémas Pydantic de backend/app/schemas).
 * Un champ renommé côté API doit l'être ici aussi : TypeScript signale alors chaque usage.
 */

export type Kind = "anime" | "manga" | "manhwa" | "manhua";
export type ListStatus = "planning" | "in_progress" | "completed" | "paused" | "dropped";

export const LIST_STATUSES: readonly ListStatus[] = [
  "in_progress",
  "planning",
  "completed",
  "paused",
  "dropped",
];

export interface MediaSummary {
  id: number;
  kind: Kind;
  title: string;
  title_alt: string | null;
  format: string | null;
  episodes: number | null;
  chapters: number | null;
  start_year: number | null;
  cover_url: string | null;
  /** Couleur dominante AniList : choisit le ton de la jaquette de secours, jamais affichée. */
  cover_color?: string | null;
  popularity: number | null;
}

interface CriticalEpisode {
  critical_episode: number;
  critical_drop_share: number;
  initial_drop_risk: number | null;
  point_of_no_return: number | null;
  drop_rate: number;
  nb_drops: number;
  nb_completed: number;
}

export interface MediaDetail extends MediaSummary {
  synopsis: string | null;
  genres: string[];
  critical: CriticalEpisode | null;
  drop_curve: { episode: number; nb_drops: number; cumulative_share: number }[];
  /** Dernier relevé MyAnimeList (ADR 017) ; null hors saison en cours et watchlist. */
  latest_stats: { snapshot_date: string; score: number | null; members: number | null } | null;
}

/** GET /me/drop-risk/{id} (backend/app/schemas/demo.py, DropRiskResponse). */
export interface DropRisk {
  media_id: number;
  status: "ok" | "insufficient_data";
  message: string | null;
  probability: number | null;
  threshold: number | null;
  at_risk: boolean | null;
  entries_used: number;
  critical_episode: number | null;
  point_of_no_return: number | null;
}

/** GET /users/{pseudo} (backend/app/schemas/users.py). */
export interface PublicProfile {
  pseudo: string;
  member_since: string;
  counts: Record<ListStatus, number>;
  episodes_watched: number;
  drop_rate: number | null;
  top_genres: string[];
  recent_scores: { media: MediaSummary; score: number }[];
}

export interface ListEntry {
  media: MediaSummary;
  status: ListStatus;
  progress: number;
  dropped_at: number | null;
  score: number | null;
  review: string | null;
  started_at: string | null;
  finished_at: string | null;
  updated_at: string;
  /** Épisode où la plupart lâchent (mart) : repère sur la barre ; absent sans données. */
  critical_episode?: number | null;
  /** Série (ADR 019) : Ma liste regroupe les saisons ; absente si l'œuvre n'a pas de saga. */
  series?: SeriesRef | null;
}

/** Corps de PUT /me/list/{media_id} : l'entrée ENTIÈRE (un champ absent est remis à vide).
 *  Lecture seule exclue : l'API refuse tout champ inconnu (422). */
export type ListEntryUpdate = Omit<
  ListEntry,
  "media" | "updated_at" | "critical_episode" | "series"
>;

export interface ListPage {
  total: number;
  counts: Record<ListStatus, number>;
  items: ListEntry[];
}

export interface Me {
  id: number;
  email: string;
  pseudo: string;
  created_at: string;
  onboarding_done: boolean;
  list_size: number;
  profile_public: boolean;
}

export interface RecoItem {
  media: MediaSummary;
  score: number;
  because: string | null;
  /** Suite d'abord recommandée, remplacée par la 1re saison pas encore vue (ADR 019). */
  series_next?: string | null;
}

export interface RecoResponse {
  strategy: "als" | "popularity" | "content";
  reason: string;
  liked_used: number;
  liked_ignored: number[];
  items: RecoItem[];
}

interface TrendingItem {
  mal_id: number;
  title: string;
  cover_url: string | null;
  score: number | null;
  members: number | null;
  episodes: number | null;
  media_id: number | null;
}

/** POST /me/assistant (backend/app/schemas/assistant.py, phase 14). */
export interface AssistantSource {
  n: number;
  path: string;
  heading: string;
}

export interface AssistantFacts {
  title: string;
  kind: string;
  start_year: number | null;
  genres: string[];
  strategy: "als" | "content" | "popularity";
  because: string | null;
  series_next?: string | null;
  shared_genres: string[];
  drop_risk: {
    probability: number;
    at_risk: boolean;
    critical_episode: number | null;
    point_of_no_return: number | null;
  } | null;
}

export interface AssistantResponse {
  type: "ask" | "explain";
  answer: string;
  /** Modèle open source qui a répondu ; null quand aucune source n'a été trouvée. */
  model: string | null;
  sources: AssistantSource[];
  facts: AssistantFacts | null;
}

export interface TrendingResponse {
  source: string;
  /** Date du relevé quotidien servi (AAAA-MM-JJ). */
  fetched_at: string;
  stale: boolean;
  items: TrendingItem[];
}

/** Saison d'une série, dans l'ordre de visionnage (chantier sagas, ADR 019). */
export interface SeriesEntry extends MediaSummary {
  series_order: number;
}

/** « Dans la même saga » (GET /media/{id}/saga ; null si l'œuvre est seule). */
export interface SagaInfo {
  name: string | null;
  total: number;
  series: SeriesEntry[];
  others: MediaSummary[];
  others_total: number;
}

/** Série d'une entrée de liste : première saison (id, titre) et position de l'œuvre. */
export interface SeriesRef {
  id: number;
  order: number;
  name: string;
}
