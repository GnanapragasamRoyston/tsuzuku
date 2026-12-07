/**
 * Recherche d'une œuvre (DESIGN.md § 5.12, chantier sagas lot 0) : écran stable, champ « Titre »,
 * résultats pendant la frappe, adresse partageable (?q=). Publique : la fiche l'est aussi.
 */
"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Cover } from "@/components/cover";
import { INPUT_CLASS } from "@/components/ui/text-field";
import { useDebounced } from "@/hooks/use-debounced";
import { apiFetch } from "@/lib/api";
import { messageFor } from "@/lib/errors";
import { mediaMeta } from "@/lib/format";
import {
  SEARCH_LIMIT,
  SEARCH_MIN,
  emptyMessage,
  normalizeQuery,
  resultsStatus,
  searchHref,
} from "@/lib/search";
import type { MediaSummary } from "@/lib/types";

function SkeletonRows() {
  return (
    <ul aria-hidden="true">
      {Array.from({ length: 3 }, (_, i) => (
        <li key={i} className="flex gap-4 border-b border-line py-4">
          <div className="aspect-2/3 w-22 rounded-md bg-surface" />
          <div className="flex flex-1 flex-col gap-2">
            <div className="h-6 w-1/2 rounded-sm bg-surface" />
            <div className="h-4 w-1/3 rounded-sm bg-surface" />
          </div>
        </li>
      ))}
    </ul>
  );
}

export function SearchPage() {
  const router = useRouter();
  const urlQuery = normalizeQuery(useSearchParams().get("q"));
  const [text, setText] = useState(urlQuery);
  const [seenUrlQuery, setSeenUrlQuery] = useState(urlQuery);
  const query = normalizeQuery(useDebounced(text));

  // Adresse changée de l'extérieur (champ de l'en-tête depuis une autre page, alors que celle-ci
  // reste montée en arrière-plan) : le champ la reprend. Ajustement pendant le rendu (motif React
  // « état dérivé d'une prop »), pas dans un effet : pas d'affichage intermédiaire.
  if (urlQuery !== seenUrlQuery) {
    setSeenUrlQuery(urlQuery);
    if (urlQuery !== normalizeQuery(text)) setText(urlQuery);
  }

  // L'adresse suit la recherche une fois la frappe arrêtée (query === saisie) : replace, pas push,
  // pour que « retour » depuis une fiche ramène aux résultats sans rejouer chaque lettre.
  useEffect(() => {
    if (query !== normalizeQuery(text) || query === urlQuery) return;
    router.replace(searchHref(query), { scroll: false });
  }, [query, text, urlQuery, router]);

  const enabled = query.length >= SEARCH_MIN;
  const results = useQuery({
    queryKey: ["search", "all", query],
    queryFn: () =>
      apiFetch<{ items: MediaSummary[] }>(
        `/media/search?${new URLSearchParams({ q: query, limit: String(SEARCH_LIMIT) })}`,
      ),
    enabled,
  });
  const items = results.data?.items ?? [];

  let status = "";
  if (enabled && results.data) {
    status = items.length ? resultsStatus(items.length, query) : emptyMessage(query);
  }

  return (
    <div className="mx-auto flex max-w-page flex-col gap-8 px-5 pt-12 md:px-8 lg:px-10">
      <div className="flex flex-col gap-4">
        <h1 className="font-display text-h1 font-bold">Rechercher une œuvre</h1>
        <form
          role="search"
          className="flex max-w-form flex-col gap-2"
          // Entrée ne recharge pas la page : la recherche part déjà pendant la frappe.
          onSubmit={(e) => e.preventDefault()}
        >
          <label htmlFor="recherche-titre" className="text-small font-semibold text-ink-2">
            Titre
          </label>
          <input
            id="recherche-titre"
            type="search"
            enterKeyHint="search"
            maxLength={100}
            autoFocus={!urlQuery}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="ex. Frieren"
            aria-describedby="recherche-etat"
            className={INPUT_CLASS}
          />
        </form>
      </div>

      <div className="flex flex-col gap-4 pb-12">
        {/* Toujours présent : un role="status" ajouté après coup n'est pas toujours annoncé. */}
        <p id="recherche-etat" role="status" className="text-ink-2">
          {enabled ? status : "Tape au moins 2 lettres du titre."}
        </p>
        {enabled &&
          (results.error ? (
            <p className="text-ink-2">{messageFor(results.error)}</p>
          ) : results.isPending ? (
            <SkeletonRows />
          ) : (
            items.length > 0 && (
              <ul>
                {items.map((m) => (
                  <li
                    key={m.id}
                    className="flex items-start gap-4 border-b border-line py-4 transition-colors duration-150 hover:bg-hover md:px-4"
                  >
                    <Cover media={m} size="list" />
                    <div className="flex min-w-0 flex-col gap-2">
                      {/* Le titre est le lien vers la fiche, comme dans Ma liste (§ 5.2). */}
                      <Link
                        href={`/oeuvre/${m.id}`}
                        prefetch={false}
                        className="text-ui font-semibold hover:underline"
                      >
                        {m.title}
                      </Link>
                      <p className="text-meta font-semibold tracking-meta text-ink-2 uppercase">
                        {mediaMeta(m)}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )
          ))}
      </div>
    </div>
  );
}
