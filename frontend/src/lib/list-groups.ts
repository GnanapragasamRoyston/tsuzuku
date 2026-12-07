/**
 * Saisons regroupées dans Ma liste (DESIGN.md § 5.13, ADR 019). Dans un onglet, les œuvres d'une
 * même série forment un groupe : la saison la plus avancée reste une ligne normale (ses actions
 * restent à un clic), les autres se déplient sous elle.
 */
import type { ListEntry } from "@/lib/types";

export type ListItem =
  | { type: "entry"; entry: ListEntry }
  | { type: "series"; seriesId: number; name: string; lead: ListEntry; others: ListEntry[] };

/** Groupes à la place de leur première entrée rencontrée : l'ordre de la liste (dernière
 *  modification d'abord) est gardé. Une saison seule dans l'onglet reste une ligne normale. */
export function groupSeasons(entries: ListEntry[]): ListItem[] {
  const bySeries = new Map<number, ListEntry[]>();
  for (const e of entries) {
    if (!e.series) continue;
    bySeries.set(e.series.id, [...(bySeries.get(e.series.id) ?? []), e]);
  }
  const items: ListItem[] = [];
  const placed = new Set<number>();
  for (const e of entries) {
    const members = e.series ? bySeries.get(e.series.id) : undefined;
    if (!e.series || !members || members.length < 2) {
      items.push({ type: "entry", entry: e });
      continue;
    }
    if (placed.has(e.series.id)) continue;
    placed.add(e.series.id);
    const ordered = [...members].sort((a, b) => (a.series?.order ?? 0) - (b.series?.order ?? 0));
    items.push({
      type: "series",
      seriesId: e.series.id,
      name: e.series.name,
      lead: ordered[ordered.length - 1],
      others: ordered.slice(0, -1),
    });
  }
  return items;
}

export function groupNote(name: string, others: number): string {
  return others === 1
    ? `Série ${name} · 1 autre saison dans cet onglet`
    : `Série ${name} · ${others} autres saisons dans cet onglet`;
}

export function toggleLabel(open: boolean, others: number): string {
  const verb = open ? "Masquer" : "Afficher";
  return others === 1 ? `${verb} l'autre saison` : `${verb} les ${others} autres saisons`;
}
