/**
 * Fiche œuvre (écran STABLE, DESIGN.md § 4) : toujours dans cet ordre — en-tête (jaquette,
 * titre, méta, ajout) → risque de drop → courbe → communauté → dans la même saga (si elle
 * existe) → dans le même esprit.
 *
 * Rendu côté serveur, sans cookie (catalogue public) ; seuls l'ajout, la note et le risque de
 * drop, propres au compte, sont des îlots client (account-panels.tsx).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { cache, Suspense } from "react";

import { Cover } from "@/components/cover";
import { DropCurve } from "@/components/drop-curve";
import { MediaTile, MediaTileSkeleton } from "@/components/media-tile";
import { apiFetch } from "@/lib/api";
import { PAGE } from "@/lib/layout";
import { ApiError } from "@/lib/errors";
import { formatInt, formatPercent, mediaMeta } from "@/lib/format";
import { othersRemainder, sagaSummary, seriesPosition } from "@/lib/saga";
import type { MediaDetail, MediaSummary, SagaInfo, SeriesEntry } from "@/lib/types";

import { CoverSuggestion, DropRiskPanel, EntryPanel } from "./account-panels";


type Params = Promise<{ id: string }>;

// Une seule requête par rendu (métadonnées + page). null : œuvre inconnue ou identifiant invalide.
const getMedia = cache(async (id: string): Promise<MediaDetail | null> => {
  if (!/^[1-9]\d{0,9}$/.test(id)) return null;
  try {
    return await apiFetch<MediaDetail>(`/media/${id}`);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
});

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const media = await getMedia((await params).id).catch(() => null);
  return { title: media?.title ?? "Œuvre introuvable" };
}

export default function Page({ params }: { params: Params }) {
  return (
    <Suspense fallback={<FicheSkeleton />}>
      <Fiche params={params} />
    </Suspense>
  );
}

function FicheSkeleton() {
  return (
    <div className={`${PAGE} grid gap-8 py-12 md:grid-cols-12`} aria-hidden="true">
      <div className="aspect-2/3 rounded-md bg-surface md:col-span-4 lg:col-span-3" />
      <div className="flex flex-col gap-4 md:col-span-8">
        <div className="h-12 w-2/3 rounded-md bg-surface" />
        <div className="h-4 w-1/3 rounded-sm bg-surface" />
      </div>
    </div>
  );
}

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="flex flex-col gap-6 border-t border-line pt-6">
      <h2 id={id} className="font-display text-h2 font-semibold">
        {title}
      </h2>
      {children}
    </section>
  );
}

async function Fiche({ params }: { params: Params }) {
  const media = await getMedia((await params).id);
  if (!media) notFound();
  const { critical, latest_stats: stats } = media;

  return (
    <article className={`${PAGE} flex flex-col gap-12 py-12`}>
      <header className="grid gap-8 md:grid-cols-12">
        <div className="flex w-2/3 flex-col gap-2 md:col-span-4 md:w-full lg:col-span-3">
          <Cover media={media} eager largeSlot />
          <CoverSuggestion mediaId={media.id} />
        </div>
        <div className="flex flex-col gap-4 md:col-span-8 lg:col-span-9">
          <p className="text-meta font-semibold tracking-meta text-ink-2 uppercase">
            {mediaMeta(media)}
          </p>
          <h1 className="font-display text-h1 font-bold">{media.title}</h1>
          {media.title_alt && <p className="text-ink-2">{media.title_alt}</p>}
          {media.genres.length > 0 && <p className="text-ink-2">{media.genres.join(" · ")}</p>}
          <EntryPanel mediaId={media.id} title={media.title} />
          {media.synopsis && <p className="max-w-prose text-body">{media.synopsis}</p>}
        </div>
      </header>

      <Section id="risque" title="Ton risque de drop">
        <DropRiskPanel mediaId={media.id} />
      </Section>

      <Section id="courbe" title="Où les gens lâchent">
        <DropCurve media={media} />
      </Section>

      <Section id="communaute" title="Communauté">
        {critical || stats ? (
          <dl className="grid grid-cols-2 gap-6 md:grid-cols-3">
            {critical && (
              <>
                <Stat label="Taux de drop" value={formatPercent(critical.drop_rate, 0)} />
                <Stat label="Ont lâché" value={formatInt(critical.nb_drops)} />
                <Stat label="Sont allés au bout" value={formatInt(critical.nb_completed)} />
              </>
            )}
            {stats?.score !== null && stats?.score !== undefined && (
              <Stat label="Note MyAnimeList" value={`${stats.score.toLocaleString("fr-FR")}/10`} />
            )}
            {stats?.members !== null && stats?.members !== undefined && (
              <Stat label="Membres MyAnimeList" value={formatInt(stats.members)} />
            )}
          </dl>
        ) : (
          <p className="text-ink-2">Pas encore de statistiques pour cette œuvre.</p>
        )}
        <p className="text-small text-ink-2">
          {critical && "Taux de drop : lâchés / (lâchés + terminés), données MyAnimeList 2020. "}
          {stats && `Note et membres : MyAnimeList, relevé du ${new Date(stats.snapshot_date).toLocaleDateString("fr-FR", { timeZone: "UTC" })}.`}
        </p>
      </Section>

      {/* Absente si l'œuvre n'a pas de saga : rien ne s'affiche pendant le chargement non plus
          (pas de squelette pour une section qui peut ne pas exister). */}
      <Suspense fallback={null}>
        <Saga mediaId={media.id} />
      </Suspense>

      <Section id="esprit" title="Dans le même esprit">
        <Suspense fallback={<SimilarSkeleton />}>
          <Similar mediaId={media.id} />
        </Suspense>
      </Section>
    </article>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="text-small text-ink-2">{label}</dt>
      <dd className="font-display text-h2 font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

const SIMILAR_GRID = "grid grid-cols-2 gap-x-6 gap-y-8 md:grid-cols-3 lg:grid-cols-6";

function SimilarSkeleton() {
  return (
    <div className={SIMILAR_GRID}>
      {Array.from({ length: 6 }, (_, i) => (
        <MediaTileSkeleton key={i} />
      ))}
    </div>
  );
}

/** Saisons de la série, puis le reste de la saga (DESIGN.md § 5.13, ADR 019). */
async function Saga({ mediaId }: { mediaId: number }) {
  let saga: SagaInfo | null;
  try {
    saga = await apiFetch<SagaInfo | null>(`/media/${mediaId}/saga`);
  } catch {
    return null; // bloc de découverte : en cas d'erreur, rien plutôt qu'un bloc faux
  }
  if (!saga) return null;
  const remainder = othersRemainder(saga.others_total, saga.others.length);
  return (
    <section aria-labelledby="saga" className="flex flex-col gap-6 border-t border-line pt-6">
      <div className="flex flex-col gap-2">
        <h2 id="saga" className="font-display text-h2 font-semibold">
          Dans la même saga
        </h2>
        <p className="text-small text-ink-2">{sagaSummary(saga.name, saga.total)}</p>
      </div>
      {saga.series.length > 0 && (
        <div className="flex flex-col gap-4">
          <h3 className="font-display text-h3 font-semibold">Les saisons</h3>
          <ol className={SIMILAR_GRID}>
            {saga.series.map((m) => (
              <li key={m.id} aria-current={m.id === mediaId ? "page" : undefined}>
                <SeriesTile media={m} current={m.id === mediaId} />
              </li>
            ))}
          </ol>
        </div>
      )}
      {saga.others.length > 0 && (
        <div className="flex flex-col gap-4">
          <h3 className="font-display text-h3 font-semibold">Autour de la saga</h3>
          <ul className={SIMILAR_GRID}>
            {saga.others.map((m) => (
              <li key={m.id}>
                <MediaTile media={m} />
              </li>
            ))}
          </ul>
          {remainder && <p className="text-small text-ink-2">{remainder}</p>}
        </div>
      )}
    </section>
  );
}

/** Tuile d'une saison : son numéro au-dessus du titre ; la saison affichée n'est pas un lien. */
function SeriesTile({ media, current }: { media: SeriesEntry; current: boolean }) {
  const position = (
    <p className="text-meta font-semibold tracking-meta text-ink-2 uppercase">
      {seriesPosition(media.series_order)}
      {current && " · Tu es ici"}
    </p>
  );
  if (current) {
    return (
      <div className="flex flex-col gap-2">
        <Cover media={media} />
        {position}
        <p className="font-semibold leading-snug">{media.title}</p>
      </div>
    );
  }
  return (
    <Link href={`/oeuvre/${media.id}`} prefetch={false} className="group flex flex-col gap-2">
      <Cover media={media} className="group-hover:border-line-strong" />
      {position}
      <p className="font-semibold leading-snug group-hover:underline">{media.title}</p>
    </Link>
  );
}

/** Voisins par le contenu (phase 10), tous types : un anime peut mener à un manhwa. */
async function Similar({ mediaId }: { mediaId: number }) {
  let items: MediaSummary[];
  try {
    items = (await apiFetch<{ items: MediaSummary[] }>(`/media/${mediaId}/similar`)).items;
  } catch {
    // Bloc de découverte : en cas d'erreur, on n'affiche simplement rien de faux.
    return <p className="text-ink-2">Impossible de charger les œuvres proches pour l&apos;instant.</p>;
  }
  if (items.length === 0) {
    return <p className="text-ink-2">Pas encore d&apos;œuvres proches de celle-ci.</p>;
  }
  return (
    <ul className={SIMILAR_GRID}>
      {items.map((m) => (
        <li key={m.id}>
          <MediaTile media={m} />
        </li>
      ))}
    </ul>
  );
}
