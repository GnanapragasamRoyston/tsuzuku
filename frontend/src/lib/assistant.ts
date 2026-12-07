/**
 * Assistant IA (phase 14, ADR 018) : textes affichés autour des réponses générées
 * (DESIGN.md § 5.11 et § 7). Les réponses elles-mêmes viennent d'un modèle open source (Groq).
 */
import { ApiError, messageFor } from "@/lib/errors";
import type { AssistantFacts, AssistantSource } from "@/lib/types";

export function assistantError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429) return "Tu as posé beaucoup de questions aujourd'hui. Réessaie demain.";
    if (error.status === 503) return "L'assistant ne répond pas pour le moment. Réessaie dans quelques minutes.";
    if (error.status === 404) return "Cette œuvre n'est plus dans tes recos.";
  }
  return messageFor(error);
}

/** « openai/gpt-oss-120b » → « gpt-oss-120b » : l'éditeur n'apprend rien au lecteur. */
export function modelLabel(model: string): string {
  return model.split("/").pop() ?? model;
}

/** Titre complet de la section ; pour le texte avant le premier titre, le nom du fichier. */
export function sourceLabel(source: AssistantSource): string {
  return source.heading === source.path ? (source.path.split("/").pop() ?? source.path) : source.heading;
}

const STRATEGY: Record<AssistantFacts["strategy"], string> = {
  als: "Recommandé par le modèle ALS (goûts proches sur MyAnimeList)",
  content: "Recommandé par le contenu (résumé, genres et tags proches de ce que tu aimes)",
  popularity: "Recommandé parmi les plus populaires (ton profil est encore court)",
};

/** Faits envoyés au modèle, affichés tels quels sous l'explication (transparence). */
export function factLines(facts: AssistantFacts): string[] {
  const lines: string[] = [];
  if (facts.because) lines.push(`Proche de ${facts.because}, que tu as aimé`);
  if (facts.series_next) lines.push(`À voir d'abord : la suite (${facts.series_next}) viendra après`);
  if (facts.shared_genres.length) lines.push(`Genres en commun : ${facts.shared_genres.join(", ")}`);
  if (facts.drop_risk) {
    lines.push(`Risque de drop : ${facts.drop_risk.at_risk ? "élevé" : "faible"}`);
    if (facts.drop_risk.critical_episode) lines.push(`Épisode critique : ${facts.drop_risk.critical_episode}`);
  }
  return lines.length ? lines : [STRATEGY[facts.strategy]];
}
