import { describe, expect, it } from "vitest";

import {
  SEARCH_LIMIT,
  SEARCH_MIN,
  emptyMessage,
  normalizeQuery,
  resultsStatus,
  searchHref,
} from "@/lib/search";

describe("recherche (DESIGN.md § 5.12)", () => {
  it("nettoie la saisie : espaces en trop, longueur bornée comme l'API", () => {
    expect(normalizeQuery("  Steins;Gate  ")).toBe("Steins;Gate");
    expect(normalizeQuery("one   piece")).toBe("one piece");
    expect(normalizeQuery("x".repeat(150))).toHaveLength(100);
    expect(normalizeQuery(null)).toBe("");
    expect(normalizeQuery(`${"x".repeat(99)}  y`)).toBe("x".repeat(99)); // pas d'espace final après la coupe
  });

  it("adresse partageable, sans paramètre vide", () => {
    expect(searchHref("frieren")).toBe("/recherche?q=frieren");
    expect(searchHref("Steins;Gate 0")).toBe("/recherche?q=Steins%3BGate+0");
    expect(searchHref("")).toBe("/recherche");
    expect(searchHref("f")).toBe("/recherche?q=f");
  });

  it("annonce le nombre de résultats, au singulier comme au pluriel", () => {
    expect(resultsStatus(12, "frieren")).toBe("12 résultats pour « frieren ».");
    expect(resultsStatus(1, "frieren")).toBe("1 résultat pour « frieren ».");
    // L'API plafonne : au plafond, on ne prétend pas qu'il n'y en a pas d'autres.
    expect(resultsStatus(SEARCH_LIMIT, "test")).toBe(
      `Les ${SEARCH_LIMIT} premiers résultats pour « test ». Précise le titre pour affiner.`,
    );
  });

  it("message sans résultat, avec la piste du titre d'origine", () => {
    expect(emptyMessage("frieren")).toBe(
      "Aucune œuvre ne correspond à « frieren ». Essaie le titre japonais ou anglais.",
    );
  });

  it("même seuil que l'API (2 caractères)", () => {
    expect(SEARCH_MIN).toBe(2);
  });
});
