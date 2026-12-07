/**
 * Recherche d'une œuvre par titre (DESIGN.md § 5.12, chantier sagas lot 0). Règles pures,
 * testées à part de la page : seuil, adresse partageable, textes annoncés.
 */

/** Même seuil que l'API (GET /media/search, min_length=2) : en dessous, on n'appelle pas. */
export const SEARCH_MIN = 2;
/** Plafond de l'API (api.search_limit_max) : au-delà, elle tronque. */
export const SEARCH_LIMIT = 50;
/** Longueur maximale acceptée par l'API (max_length=100). */
const QUERY_MAX = 100;

/** Saisie nettoyée : espaces en trop retirés, longueur bornée (sinon 422 de l'API). */
export function normalizeQuery(raw: string | null | undefined): string {
  return (raw ?? "").trim().replace(/\s+/g, " ").slice(0, QUERY_MAX).trimEnd();
}

/** Adresse de la page de résultats ; sans recherche, pas de « ?q= » vide. */
export function searchHref(query: string): string {
  return query ? `/recherche?${new URLSearchParams({ q: query })}` : "/recherche";
}

export function resultsStatus(count: number, query: string): string {
  if (count >= SEARCH_LIMIT) {
    // Liste tronquée par l'API : dire « 50 résultats » laisserait croire qu'il n'y en a pas d'autres.
    return `Les ${SEARCH_LIMIT} premiers résultats pour « ${query} ». Précise le titre pour affiner.`;
  }
  return `${count} résultat${count > 1 ? "s" : ""} pour « ${query} ».`;
}

export function emptyMessage(query: string): string {
  return `Aucune œuvre ne correspond à « ${query} ». Essaie le titre japonais ou anglais.`;
}
