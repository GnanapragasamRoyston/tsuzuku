"""Séries et sagas à partir des relations AniList (chantier sagas, lot 1, ADR 019).

- **Série** : les saisons d'une même œuvre, du même type (anime avec anime, manga avec manga),
  reliées par SEQUEL / PREQUEL, dans l'ordre de sortie. Sert à regrouper « Ma liste » et à
  recommander la saison 1 plutôt que la 2.
- **Saga** : toute la franchise. En plus des suites : PARENT, SIDE_STORY, SPIN_OFF, ALTERNATIVE,
  SUMMARY, COMPILATION, CONTAINS, et ADAPTATION / SOURCE entre anime et manga. Sont exclus
  CHARACTER (un caméo) et OTHER (lien vague) : ils relient des franchises différentes
  (crossovers) et fusionneraient tout le catalogue.

Une saga est une composante connexe du graphe des relations gardées (union-find). Calcul pur,
testé sans base ; le job (jobs.sagas_build) lit les relations et écrit catalog.media_saga.
"""

import heapq
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

# Types de relation AniList (relationType(version: 2)), pour valider la configuration.
ANILIST_RELATIONS = frozenset({
    "ADAPTATION", "PREQUEL", "SEQUEL", "PARENT", "SIDE_STORY", "CHARACTER", "SUMMARY",
    "ALTERNATIVE", "SPIN_OFF", "OTHER", "SOURCE", "COMPILATION", "CONTAINS",
})  # fmt: skip
SERIES_RELATIONS = frozenset({"SEQUEL", "PREQUEL"})
SAGA_RELATIONS = SERIES_RELATIONS | frozenset({
    "PARENT", "SIDE_STORY", "SPIN_OFF", "ALTERNATIVE", "SUMMARY", "COMPILATION", "CONTAINS",
    "ADAPTATION", "SOURCE",
})  # fmt: skip

# Année inconnue : après toutes les autres (une œuvre sans date n'est pas « la première sortie »).
NO_YEAR = 10_000

# Formats « principaux » qui peuvent nommer une saga : la série TV ou le manga, pas un pilote
# (ONE_SHOT), un clip ou un spécial. Une saga sans œuvre principale prend sa première sortie.
NAME_FORMATS = frozenset({"TV", "MANGA"})


@dataclass(frozen=True)
class Work:
    id: int
    kind: str
    start_year: int | None
    rank: int | None = None  # rang de popularité (1 = la plus populaire), None si inconnu
    format: str | None = None  # TV, MANGA, Movie, ONE_SHOT… (catalog.media.format)


@dataclass(frozen=True)
class Membership:
    saga_id: int  # œuvre qui donne son nom à la saga : la première œuvre principale sortie
    series_id: int  # première saison de la série (point d'entrée)
    series_order: int  # position dans la série, à partir de 1


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[int, int] = {}

    def find(self, x: int) -> int:
        self.parent.setdefault(x, x)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        # Compression de chemin : les recherches suivantes sont directes.
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: int, b: int) -> None:
        self.parent[self.find(a)] = self.find(b)

    def groups(self) -> list[list[int]]:
        by_root: dict[int, list[int]] = defaultdict(list)
        for x in self.parent:
            by_root[self.find(x)].append(x)
        return list(by_root.values())


def _release_key(work: Work) -> tuple[int, int]:
    return (work.start_year if work.start_year is not None else NO_YEAR, work.id)


def _series_order(members: list[int], works: dict[int, Work],
                  before: dict[int, set[int]]) -> list[int]:  # fmt: skip
    """Tri topologique (« X avant Y ») ; à égalité, l'année de sortie puis l'identifiant. Un cycle
    (données incohérentes) est cassé en prenant la plus ancienne œuvre restante."""
    indegree = {m: 0 for m in members}
    for a in members:
        for b in before.get(a, ()):
            indegree[b] += 1
    ready = [(_release_key(works[m]), m) for m in members if indegree[m] == 0]
    heapq.heapify(ready)
    order: list[int] = []
    done: set[int] = set()
    while len(order) < len(members):
        if not ready:  # cycle : on le casse au plus ancien
            m = min((m for m in members if m not in done), key=lambda m: _release_key(works[m]))
            heapq.heappush(ready, (_release_key(works[m]), m))
        _, m = heapq.heappop(ready)
        if m in done:
            continue
        done.add(m)
        order.append(m)
        for b in before.get(m, ()):
            indegree[b] -= 1
            if indegree[b] == 0 and b not in done:
                heapq.heappush(ready, (_release_key(works[b]), b))
    return order


def build_groups(
    works: dict[int, Work],
    edges: Iterable[tuple[int, int, str]],
    saga_relations: Iterable[str] = SAGA_RELATIONS,
) -> dict[int, Membership]:
    """Appartenance de chaque œuvre à sa série et à sa saga.

    `edges` : (a, b, relation) = « b est <relation> de a » (sens d'AniList : sur la fiche de a,
    b apparaît comme SEQUEL). Les œuvres seules (saga d'une œuvre) ne sont pas renvoyées.
    """
    kept = set(saga_relations) | SERIES_RELATIONS  # une série est toujours dans sa saga
    saga, series = _UnionFind(), _UnionFind()
    before: dict[int, set[int]] = defaultdict(set)  # a → {œuvres qui viennent après a}
    for a, b, relation in edges:
        if a == b or a not in works or b not in works or relation not in kept:
            continue
        saga.union(a, b)
        if relation in SERIES_RELATIONS and works[a].kind == works[b].kind:
            series.union(a, b)
            first, then = (a, b) if relation == "SEQUEL" else (b, a)
            before[first].add(then)

    result: dict[int, Membership] = {}
    for members in saga.groups():
        if len(members) < 2:
            continue
        # Le nom : la première œuvre PRINCIPALE sortie (sinon un pilote nomme la saga : « Romance
        # Dawn » pour One Piece) ; à égalité, la plus populaire, puis l'identifiant.
        main = [m for m in members if works[m].format in NAME_FORMATS] or members
        name_id = min(main, key=lambda m: (
            works[m].start_year if works[m].start_year is not None else NO_YEAR,
            works[m].rank if works[m].rank is not None else NO_YEAR * 100,
            m,
        ))  # fmt: skip
        by_series: dict[int, list[int]] = defaultdict(list)
        for m in members:
            by_series[series.find(m)].append(m)
        for chain in by_series.values():
            # Ordre de SORTIE (une préquelle tournée après suppose l'original vu) ; le tri est
            # stable : à année égale, l'ordre des liens SEQUEL / PREQUEL départage.
            order = sorted(
                _series_order(chain, works, before), key=lambda m: _release_key(works[m])[0]
            )
            for position, m in enumerate(order, start=1):
                result[m] = Membership(saga_id=name_id, series_id=order[0], series_order=position)
    return result
