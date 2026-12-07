"""Séries et sagas à partir des relations AniList (chantier sagas, lot 1, ADR 019).

Série = suite de saisons d'un même type (SEQUEL / PREQUEL), dans l'ordre de visionnage.
Saga = toute la franchise (séries, films, spin-off, adaptations manga ↔ anime). Calcul pur : pas
de base, pas de réseau.
"""

from tsuzuku_pipeline.ingestion.sagas import SAGA_RELATIONS, Membership, Work, build_groups

SERIES = {"SEQUEL", "PREQUEL"}


def _works(*rows):
    return {r[0]: Work(id=r[0], kind=r[1], start_year=r[2], rank=r[3] if len(r) > 3 else None)
            for r in rows}  # fmt: skip


def test_seasons_form_an_ordered_series_inside_a_cross_media_saga():
    works = _works((1, "anime", 2009), (2, "anime", 2011), (3, "anime", 2014), (10, "manga", 2006))
    edges = [
        (1, 2, "SEQUEL"),
        (2, 3, "SEQUEL"),
        (3, 2, "PREQUEL"),
        (1, 10, "SOURCE"),
        (10, 1, "ADAPTATION"),
    ]
    groups = build_groups(works, edges, SAGA_RELATIONS)
    # Le nom de la saga vient de sa première œuvre sortie : ici le manga (2006).
    assert groups[1] == Membership(saga_id=10, series_id=1, series_order=1)
    assert groups[2] == Membership(saga_id=10, series_id=1, series_order=2)
    assert groups[3] == Membership(saga_id=10, series_id=1, series_order=3)
    assert groups[10] == Membership(saga_id=10, series_id=10, series_order=1)


def test_prequel_links_alone_give_the_same_order():
    works = _works((5, "anime", 2015), (6, "anime", 2013), (7, "anime", 2017))
    edges = [(5, 6, "PREQUEL"), (7, 5, "PREQUEL")]
    groups = build_groups(works, edges, SAGA_RELATIONS)
    assert [w for w, _ in sorted(groups.items(), key=lambda kv: kv[1].series_order)] == [6, 5, 7]
    assert {m.series_id for m in groups.values()} == {6}


def test_character_and_other_links_do_not_merge_franchises():
    """Un caméo (CHARACTER) ou un lien vague (OTHER) ne fait pas une saga : sinon les crossovers
    fusionneraient des franchises entières."""
    works = _works((1, "anime", 2010), (2, "anime", 2012))
    assert build_groups(works, [(1, 2, "CHARACTER"), (2, 1, "OTHER")], SAGA_RELATIONS) == {}


def test_standalone_works_and_unknown_targets_are_left_out():
    """Une œuvre seule n'a pas de saga ; une relation vers une œuvre hors catalogue est ignorée."""
    works = _works((1, "anime", 2010), (2, "anime", 2012))
    assert build_groups(works, [(1, 999, "SEQUEL")], SAGA_RELATIONS) == {}


def test_a_sequel_of_another_type_joins_the_saga_but_not_the_series():
    works = _works((1, "anime", 2010), (2, "manga", 2012))
    groups = build_groups(works, [(1, 2, "SEQUEL")], SAGA_RELATIONS)
    assert groups[1].saga_id == groups[2].saga_id == 1
    assert (groups[1].series_id, groups[2].series_id) == (1, 2)


def test_a_cycle_in_the_data_still_gives_a_stable_order():
    """Données AniList incohérentes (A suite de B et B suite de A) : pas de boucle infinie, ordre
    par année puis identifiant."""
    works = _works((4, "anime", 2012), (3, "anime", 2010))
    edges = [(3, 4, "SEQUEL"), (4, 3, "SEQUEL")]
    groups = build_groups(works, edges, SAGA_RELATIONS)
    assert (groups[3].series_order, groups[4].series_order) == (1, 2)
    assert groups[3].series_id == groups[4].series_id == 3


def test_branches_are_ordered_by_release_year():
    """Une saison 1 suivie d'un film et d'une saison 2 : l'ordre suit l'année de sortie."""
    works = _works((1, "anime", 2010), (2, "anime", 2013), (3, "anime", 2011))
    edges = [(1, 2, "SEQUEL"), (1, 3, "SEQUEL")]
    groups = build_groups(works, edges, SAGA_RELATIONS)
    assert [groups[i].series_order for i in (1, 3, 2)] == [1, 2, 3]


def test_saga_name_ties_are_broken_by_popularity_then_id():
    """Même année : l'œuvre la plus populaire (rang le plus petit) donne son nom, sinon l'id."""
    works = _works((1, "anime", 2006, 500), (2, "manga", 2006, 20), (3, "anime", None, 1))
    groups = build_groups(works, [(1, 2, "SOURCE"), (1, 3, "SIDE_STORY")], SAGA_RELATIONS)
    assert {m.saga_id for m in groups.values()} == {2}
    assert SERIES <= SAGA_RELATIONS  # une série est toujours dans sa saga


def test_a_pilot_one_shot_does_not_name_the_saga():
    """Mesuré sur le catalogue : « Romance Dawn » (one-shot pilote, 1996) nommait la saga One
    Piece. Le nom vient de la première œuvre PRINCIPALE (série TV ou manga) quand il y en a une."""
    works = {
        1: Work(id=1, kind="manga", start_year=1996, rank=4000, format="ONE_SHOT"),
        2: Work(id=2, kind="manga", start_year=1997, rank=10, format="MANGA"),
        3: Work(id=3, kind="anime", start_year=1999, rank=5, format="TV"),
    }
    groups = build_groups(works, [(2, 1, "PARENT"), (2, 3, "ADAPTATION")], SAGA_RELATIONS)
    assert {m.saga_id for m in groups.values()} == {2}


def test_without_a_main_work_the_first_release_names_the_saga():
    """Que des films : pas d'œuvre principale, on revient à la première sortie."""
    works = {
        1: Work(id=1, kind="anime", start_year=2001, format="Movie"),
        2: Work(id=2, kind="anime", start_year=2003, format="Movie"),
    }
    assert {m.saga_id for m in build_groups(works, [(1, 2, "SEQUEL")]).values()} == {1}


def test_a_prequel_made_later_comes_after_in_release_order():
    """Mesuré sur le catalogue : les films Kizumonogatari (2016, préquelle) passaient avant
    Bakemonogatari (2009, N° 5). Une préquelle tournée après suppose d'avoir vu l'original :
    l'ordre de la série est celui de SORTIE ; les liens SEQUEL départagent une même année."""
    works = _works((1, "anime", 2009), (2, "anime", 2012), (3, "anime", 2016), (4, "anime", 2016))
    edges = [(1, 2, "SEQUEL"), (1, 3, "PREQUEL"), (3, 4, "SEQUEL"), (4, 1, "SEQUEL")]
    groups = build_groups(works, edges)
    assert [groups[i].series_order for i in (1, 2, 3, 4)] == [1, 2, 3, 4]
    assert {m.series_id for m in groups.values()} == {1}
