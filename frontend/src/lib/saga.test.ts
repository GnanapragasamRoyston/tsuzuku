import { describe, expect, it } from "vitest";

import { othersRemainder, sagaSummary, seriesNextNote, seriesPosition } from "@/lib/saga";

describe("sagas (DESIGN.md § 5.13)", () => {
  it("résume la saga : son nom et son nombre d'œuvres", () => {
    expect(sagaSummary("Bakemonogatari", 14)).toBe("Saga Bakemonogatari · 14 œuvres");
    expect(sagaSummary(null, 2)).toBe("Saga · 2 œuvres");
  });

  it("numérote les saisons sans dire « saison » (une série mêle saisons et films)", () => {
    expect(seriesPosition(2)).toBe("N° 2");
  });

  it("annonce ce qui n'est pas montré, ou rien", () => {
    expect(othersRemainder(35, 12)).toBe("Et 23 autres œuvres de la saga.");
    expect(othersRemainder(13, 12)).toBe("Et 1 autre œuvre de la saga.");
    expect(othersRemainder(12, 12)).toBeNull();
  });

  it("explique qu'une reco commence la série au lieu de sa suite (DESIGN.md § 7)", () => {
    expect(seriesNextNote("Anime 7")).toBe("À voir d'abord : la suite (Anime 7) viendra après.");
  });
});
