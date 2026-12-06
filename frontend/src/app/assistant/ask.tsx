/**
 * « Demande à Tsuzuku » (DESIGN.md § 5.11) : écran stable de type formulaire. Les réponses sont
 * générées par un modèle open source à partir des passages de la documentation, cités en
 * dessous (RAG, ADR 018). Comptes connectés seulement.
 */
"use client";

import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { INPUT_CLASS } from "@/components/ui/text-field";
import { useAsk } from "@/hooks/use-assistant";
import { useRedirectOn401 } from "@/hooks/use-me";
import { useOnline } from "@/hooks/use-online";
import { assistantError, modelLabel, sourceLabel } from "@/lib/assistant";

const MAX = 500;
const EXAMPLES = [
  "Comment est calculé l'épisode critique ?",
  "Pourquoi Power BI est-il en mode Import ?",
  "Comment sont recommandés les mangas ?",
];

export function AskPage() {
  const [question, setQuestion] = useState("");
  const ask = useAsk();
  const online = useOnline();
  const fieldId = useId();
  useRedirectOn401(ask.error);
  const answer = ask.data;

  return (
    <div className="mx-auto flex w-full max-w-prose flex-col gap-8 px-5 py-12">
      <div className="flex flex-col gap-3">
        <h1 className="font-display text-h1 font-bold">Demande à Tsuzuku</h1>
        <p className="text-ink-2">
          Pose une question sur le fonctionnement de Tsuzuku : recos, risque de drop, données,
          déploiement. Les réponses viennent de la documentation du projet.
        </p>
      </div>

      <form
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (question.trim().length >= 3) ask.mutate(question.trim());
        }}
      >
        <div className="flex flex-col gap-2">
          <label htmlFor={fieldId} className="text-small font-semibold text-ink-2">
            Ta question
          </label>
          <textarea
            id={fieldId}
            rows={3}
            maxLength={MAX}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ex. : comment est calculé l'épisode critique ?"
            aria-describedby={`${fieldId}-aide`}
            className={`${INPUT_CLASS} py-2`}
          />
          <p id={`${fieldId}-aide`} className="text-small text-ink-2">
            {MAX} caractères au plus.
          </p>
        </div>
        <div className="flex flex-wrap gap-x-4">
          {EXAMPLES.map((example) => (
            <Button key={example} type="button" variant="quiet" onClick={() => setQuestion(example)}>
              {example}
            </Button>
          ))}
        </div>
        <Button
          type="submit"
          variant="primary"
          className="self-start"
          loading={ask.isPending}
          disabled={!online || question.trim().length < 3}
        >
          Demander
        </Button>
      </form>

      <div role="status">
        {ask.error && <p className="text-ink-2">{assistantError(ask.error)}</p>}
        {answer && (
          <div className="flex flex-col gap-4 rounded-lg border border-line bg-surface p-6">
            <p className={answer.model ? "text-body text-ink" : "text-body text-ink-2"}>{answer.answer}</p>
            {answer.sources.length > 0 && (
              <div className="flex flex-col gap-1">
                <h2 className="text-small font-semibold text-ink-2">Sources</h2>
                <ol className="flex flex-col gap-1 text-small text-ink-2">
                  {answer.sources.map((s) => (
                    <li key={s.n}>
                      [{s.n}] {sourceLabel(s)}
                    </li>
                  ))}
                </ol>
              </div>
            )}
            {answer.model && (
              <p className="text-small text-ink-2">
                Généré par un modèle open source ({modelLabel(answer.model)}) à partir de ces passages.
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
