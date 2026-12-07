import { describe, expect, it } from "vitest";

import { assistantError, factLines, modelLabel, sourceLabel } from "@/lib/assistant";
import { ApiError } from "@/lib/errors";

describe("assistantError (DESIGN.md § 7)", () => {
  it("plafond quotidien atteint", () => {
    expect(assistantError(new ApiError(429, "x", 3600))).toBe(
      "Tu as posé beaucoup de questions aujourd'hui. Réessaie demain.",
    );
  });
  it("assistant indisponible (quota gratuit, panne)", () => {
    expect(assistantError(new ApiError(503, "x"))).toBe(
      "L'assistant ne répond pas pour le moment. Réessaie dans quelques minutes.",
    );
  });
  it("œuvre sortie des recos", () => {
    expect(assistantError(new ApiError(404, "x"))).toBe("Cette œuvre n'est plus dans tes recos.");
  });
  it("le reste suit les messages communs", () => {
    expect(assistantError(new TypeError("fetch"))).toMatch(/Vérifie ta connexion/);
  });
});

describe("sourceLabel", () => {
  it("garde le titre complet de la section", () => {
    const source = { n: 1, path: "docs/decisions/016-power-bi.md", heading: "ADR 016 — Power BI › Décisions" };
    expect(sourceLabel(source)).toBe("ADR 016 — Power BI › Décisions");
  });
  it("texte avant le premier titre : le nom du fichier", () => {
    expect(sourceLabel({ n: 2, path: "docs/data.md", heading: "docs/data.md" })).toBe("data.md");
  });
});

describe("modelLabel", () => {
  it("retire l'éditeur du nom", () => {
    expect(modelLabel("openai/gpt-oss-120b")).toBe("gpt-oss-120b");
    expect(modelLabel("qwen/qwen3.8-27b")).toBe("qwen3.8-27b");
  });
});

describe("factLines", () => {
  const facts = {
    title: "Monster",
    kind: "anime",
    start_year: 2004,
    genres: ["Mystery", "Drama"],
    strategy: "als" as const,
    because: "Death Note",
    shared_genres: ["Mystery"],
    drop_risk: { probability: 0.31, at_risk: true, critical_episode: 3, point_of_no_return: 9 },
  };

  it("dit les faits en français, sans jargon", () => {
    expect(factLines(facts)).toEqual([
      "Proche de Death Note, que tu as aimé",
      "Genres en commun : Mystery",
      "Risque de drop : élevé",
      "Épisode critique : 3",
    ]);
  });

  it("n'affiche que les faits connus", () => {
    expect(factLines({ ...facts, because: null, shared_genres: [], drop_risk: null })).toEqual([
      "Recommandé par le modèle ALS (goûts proches sur MyAnimeList)",
    ]);
  });
});

describe("factLines — sagas (ADR 019)", () => {
  it("dit qu'on propose une saison à voir avant la suite (pas forcément la 1re)", () => {
    const facts = {
      title: "Anime 8",
      kind: "anime",
      start_year: 2010,
      genres: [],
      strategy: "als" as const,
      because: null,
      series_next: "Anime 7",
      shared_genres: [],
      drop_risk: null,
    };
    expect(factLines(facts)).toEqual(["À voir d'abord : la suite (Anime 7) viendra après"]);
  });
});
