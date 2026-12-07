import { describe, expect, it } from "vitest";

import { groupNote, groupSeasons, toggleLabel } from "@/lib/list-groups";
import type { ListEntry, SeriesRef } from "@/lib/types";

function entry(id: number, series: SeriesRef | null = null): ListEntry {
  return {
    media: {
      id, kind: "anime", title: `Œuvre ${id}`, title_alt: null, format: "TV", episodes: 12,
      chapters: null, start_year: 2010, cover_url: null, popularity: 1,
    },
    status: "in_progress", progress: 0, dropped_at: null, score: null, review: null,
    started_at: null, finished_at: null, updated_at: "2026-12-07T10:00:00Z", series,
  };
}

const s = (order: number): SeriesRef => ({ id: 10, order, name: "Bakemonogatari" });

describe("saisons regroupées dans Ma liste (DESIGN.md § 5.13)", () => {
  it("regroupe les saisons d'une série, la plus avancée en tête de groupe", () => {
    const items = groupSeasons([entry(1), entry(12, s(2)), entry(2), entry(11, s(1)), entry(13, s(3))]);
    expect(items.map((i) => i.type)).toEqual(["entry", "series", "entry"]);
    const group = items[1];
    if (group.type !== "series") throw new Error("groupe attendu");
    // À la place de la première saison rencontrée (la liste est triée par dernière modification).
    expect(group.lead.media.id).toBe(13);
    expect(group.others.map((e) => e.media.id)).toEqual([11, 12]);
    expect(group.name).toBe("Bakemonogatari");
  });

  it("une saison seule dans l'onglet reste une ligne normale", () => {
    expect(groupSeasons([entry(12, s(2)), entry(1)]).map((i) => i.type)).toEqual(["entry", "entry"]);
  });

  it("textes du groupe, au singulier comme au pluriel", () => {
    expect(groupNote("Bakemonogatari", 2)).toBe(
      "Série Bakemonogatari · 2 autres saisons dans cet onglet",
    );
    expect(groupNote("Bakemonogatari", 1)).toBe(
      "Série Bakemonogatari · 1 autre saison dans cet onglet",
    );
    expect(toggleLabel(false, 2)).toBe("Afficher les 2 autres saisons");
    expect(toggleLabel(true, 2)).toBe("Masquer les 2 autres saisons");
    expect(toggleLabel(false, 1)).toBe("Afficher l'autre saison");
    expect(toggleLabel(true, 1)).toBe("Masquer l'autre saison");
  });
});
