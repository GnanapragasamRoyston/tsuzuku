/**
 * Textes des sagas (DESIGN.md § 5.13, ADR 019). Une série = les saisons d'une œuvre dans l'ordre ;
 * une saga = toute la franchise, nommée d'après sa première œuvre principale (série TV ou manga).
 */
import { formatInt } from "@/lib/format";

export function sagaSummary(name: string | null, total: number): string {
  return `Saga${name ? ` ${name}` : ""} · ${formatInt(total)} œuvres`;
}

/** « N° 2 » plutôt que « Saison 2 » : une série peut contenir des films et des OAV. */
export function seriesPosition(order: number): string {
  return `N° ${order}`;
}

/** Œuvres de la saga non montrées (grille tronquée), ou null s'il n'en reste pas. */
export function othersRemainder(total: number, shown: number): string | null {
  const rest = total - shown;
  if (rest <= 0) return null;
  return rest === 1
    ? "Et 1 autre œuvre de la saga."
    : `Et ${formatInt(rest)} autres œuvres de la saga.`;
}

/** Reco : la suite proposée par le modèle est remplacée par la 1re saison pas encore vue (la 1 de
 * la série, ou la 2 si la 1 est vue) : « début de la série » serait faux dans le second cas. */
export function seriesNextNote(next: string): string {
  return `À voir d'abord : la suite (${next}) viendra après.`;
}
