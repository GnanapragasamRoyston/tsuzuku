"""Séries et sagas (chantier sagas, ADR 019), en lecture : catalog.media_saga est calculée par le
pipeline (jobs.sagas_build) chaque lundi après les relations AniList.

Série = les saisons d'une même œuvre (même type), dans l'ordre de visionnage (series_order).
Saga = toute la franchise ; son nom est le titre de sa première œuvre sortie (saga_id).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.db.models import Media, MediaSaga

# Année inconnue : après les autres (« du plus ancien au plus récent »).
_NO_YEAR = 10_000

# Formats qui ne sont pas une saison à regarder avant la suite (catalog.media.format).
NOT_A_SEASON = ("Special", "TV Special", "Music", "PV", "CM", "ONE_SHOT")


def series_refs(session: Session, media_ids: Iterable[int]) -> dict[int, dict[str, Any]]:
    """{media_id: {id, order, name}} : la série de chaque œuvre (id et titre de sa première
    saison, position), pour regrouper les saisons de Ma liste. Absentes : œuvres sans saga."""
    ids = list(set(media_ids))
    if not ids:
        return {}
    head = aliased(Media)
    rows = session.execute(
        select(MediaSaga.media_id, MediaSaga.series_id, MediaSaga.series_order, head.title)
        .join(head, head.id == MediaSaga.series_id)
        .where(MediaSaga.media_id.in_(ids))
    ).all()
    return {m: {"id": s, "order": o, "name": t} for m, s, o, t in rows}


def saga_member_ids(session: Session, media_id: int) -> set[int]:
    """Œuvres de la même saga (elle comprise) ; vide si l'œuvre est seule."""
    saga_id = select(MediaSaga.saga_id).where(MediaSaga.media_id == media_id).scalar_subquery()
    return set(session.scalars(select(MediaSaga.media_id).where(MediaSaga.saga_id == saga_id)))


def saga_of(session: Session, media_id: int, max_others: int) -> dict[str, Any] | None:
    """La saga d'une œuvre pour sa fiche, None si elle est seule.

    series : les saisons de SA série dans l'ordre (vide si elle est seule dans sa série) ;
    others : le reste de la saga, du plus ancien au plus récent, max_others au plus."""
    own = session.get(MediaSaga, media_id)
    if own is None:
        return None
    rows = session.execute(
        select(Media, MediaSaga.series_id, MediaSaga.series_order)
        .join(MediaSaga, MediaSaga.media_id == Media.id)
        .where(MediaSaga.saga_id == own.saga_id)
    ).all()
    name = next((m.title for m, _, _ in rows if m.id == own.saga_id), None)
    series = sorted(
        ((m, order) for m, series_id, order in rows if series_id == own.series_id),
        key=lambda x: (x[1], x[0].id),
    )
    others = sorted(
        (m for m, series_id, _ in rows if series_id != own.series_id),
        key=lambda m: (m.start_year if m.start_year is not None else _NO_YEAR, m.id),
    )
    return {
        "name": name,
        "total": len(rows),
        "series": series if len(series) > 1 else [],
        "others": others[:max_others],
        "others_total": len(others),
    }


# --- Recos : une œuvre par saga, en commençant par le début (lot 4) -----------------------------


@dataclass(frozen=True)
class Membership:
    saga_id: int
    series_id: int
    series_order: int


def regroup(
    candidates: list[int],
    membership: dict[int, Membership],
    chains: dict[int, list[tuple[int, int]]],
    known: set[int],
    k: int,
) -> list[tuple[int, int | None]]:
    """[(candidat gardé, remplaçant ou None)] : k au plus, dans l'ordre du modèle.

    `chains` = {series_id: [(series_order, media_id)]} des vraies saisons (sans spéciaux), triées.
    - une seule carte par saga (la mieux classée) : sinon les suites d'une série qu'on aime
      rempliraient « Pour toi » ;
    - un candidat dont une saison antérieure n'est ni dans la liste ni aimée est remplacé par la
      première de ces saisons (`known` = liste + choix d'onboarding) : on ne conseille pas de
      commencer par la 2, ni par un récap de la 1.
    """
    seen_sagas: set[int] = set()
    picks: list[tuple[int, int | None]] = []
    for media_id in candidates:
        own = membership.get(media_id)
        replacement = None
        if own is not None:
            if own.saga_id in seen_sagas:
                continue
            seen_sagas.add(own.saga_id)
            # Comparaison par position dans la série : vaut aussi pour un candidat absent de la
            # chaîne (un spécial), qui ne sert lui-même jamais de remplaçant.
            replacement = next(
                (
                    m
                    for order, m in chains.get(own.series_id, [])
                    if order < own.series_order and m not in known
                ),
                None,
            )
        picks.append((media_id, replacement))
        if len(picks) == k:
            break
    return picks


def regroup_recos(
    session: Session, items: list[dict[str, Any]], known: set[int], k: int
) -> list[dict[str, Any]]:
    """Applique `regroup` aux recos d'un moteur (ALS ou contenu). Une carte remplacée garde son
    score et son « parce que » et porte `series_next` = le titre de la suite d'abord proposée."""
    ids = [it["media"].id for it in items]
    rows = (
        session.scalars(select(MediaSaga).where(MediaSaga.media_id.in_(ids))).all() if ids else []
    )
    membership = {r.media_id: Membership(r.saga_id, r.series_id, r.series_order) for r in rows}
    series_ids = {m.series_id for m in membership.values()}
    chains: dict[int, list[tuple[int, int]]] = {}
    if series_ids:
        # Seules les vraies saisons peuvent remplacer une suite : pas un récap, un clip ou un
        # pilote (vu en prod : « SAO: Extra Edition » proposé avant SAO II). Un format inconnu
        # (NULL) reste dans la chaîne.
        for r in session.scalars(
            select(MediaSaga)
            .join(Media, Media.id == MediaSaga.media_id)
            .where(MediaSaga.series_id.in_(series_ids))
            .where(Media.format.is_(None) | Media.format.not_in(NOT_A_SEASON))
            .order_by(MediaSaga.series_order, MediaSaga.media_id)
        ):
            chains.setdefault(r.series_id, []).append((r.series_order, r.media_id))
    picks = regroup(ids, membership, chains, known, k)
    wanted = [r for _, r in picks if r is not None]
    replacements = (
        {m.id: m for m in session.scalars(select(Media).where(Media.id.in_(wanted)))}
        if wanted
        else {}
    )
    by_id = {it["media"].id: it for it in items}
    out = []
    for media_id, replacement in picks:
        item = {**by_id[media_id], "series_next": None}
        if replacement in replacements:
            item["series_next"] = item["media"].title
            item["media"] = replacements[replacement]
        out.append(item)
    return out


# Candidats demandés au moteur par carte affichée : une seule carte par saga en écarte une partie.
CANDIDATES_PER_CARD = 3


def finish_recos(
    session: Session, result: dict[str, Any], liked: Iterable[Any], exclude: Iterable[int], k: int
) -> None:
    """Recos d'un moteur → k cartes, une par saga, en commençant par le début des séries.
    `known` = toute la liste (exclue des recos) + les choix d'onboarding (aimés)."""
    known = set(exclude) | {item.media_id for item in liked}
    result["items"] = regroup_recos(session, result["items"], known, k)
