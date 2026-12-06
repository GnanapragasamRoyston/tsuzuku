/**
 * « Pourquoi cette reco ? » (DESIGN.md § 5.11) : explication générée par un modèle open source à
 * partir de faits calculés par Tsuzuku, affichés en dessous (transparence). Une seule demande par
 * carte : le bouton disparaît une fois l'explication affichée.
 */
"use client";

import { Button } from "@/components/ui/button";
import { useExplain } from "@/hooks/use-assistant";
import { useRedirectOn401 } from "@/hooks/use-me";
import { useOnline } from "@/hooks/use-online";
import { assistantError, factLines, modelLabel } from "@/lib/assistant";

export function RecoExplain({ mediaId, title }: { mediaId: number; title: string }) {
  const explain = useExplain();
  const online = useOnline();
  useRedirectOn401(explain.error); // session expirée : vers la connexion (revue)
  const answer = explain.data;
  return (
    <div className="flex flex-col gap-2">
      {!answer && (
        <Button
          variant="quiet"
          className="self-start"
          loading={explain.isPending}
          disabled={!online}
          aria-label={`Pourquoi ${title} t'est recommandé ?`}
          onClick={() => explain.mutate(mediaId)}
        >
          Pourquoi cette reco ?
        </Button>
      )}
      <div role="status">
        {answer && (
          <div className="flex flex-col gap-2">
            <p className="text-body text-ink">{answer.answer}</p>
            {answer.facts && (
              <details className="text-small text-ink-2">
                <summary className="cursor-pointer">Faits utilisés</summary>
                <ul className="mt-1 list-disc pl-5">
                  {factLines(answer.facts).map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              </details>
            )}
            {answer.model && (
              <p className="text-small text-ink-2">
                Généré par un modèle open source ({modelLabel(answer.model)}) à partir de ces faits.
              </p>
            )}
          </div>
        )}
        {explain.error && <p className="text-small text-ink-2">{assistantError(explain.error)}</p>}
      </div>
    </div>
  );
}
