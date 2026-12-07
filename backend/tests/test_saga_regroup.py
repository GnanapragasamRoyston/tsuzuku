"""Recos : une œuvre par saga, en commençant par le début de la série (ADR 019). Logique pure."""

from app.services.saga_service import Membership, regroup

# Saga 100 : série 1 → 2 → 3 (une série de 3 saisons) et le film 4 (autre série).
MEMBERSHIP = {
    1: Membership(saga_id=100, series_id=1, series_order=1),
    2: Membership(saga_id=100, series_id=1, series_order=2),
    3: Membership(saga_id=100, series_id=1, series_order=3),
    4: Membership(saga_id=100, series_id=4, series_order=1),
}
# (series_order, media_id) des vraies saisons de chaque série, dans l'ordre.
CHAINS = {1: [(1, 1), (2, 2), (3, 3)], 4: [(1, 4)]}


def _run(candidates, known=(), k=10):
    return regroup(candidates, MEMBERSHIP, CHAINS, set(known), k)


def test_a_sequel_becomes_the_first_season_not_seen():
    assert _run([3, 9]) == [(3, 1), (9, None)]  # S3 → S1 (rien vu), 9 sans saga : inchangé
    assert _run([3], known=[1]) == [(3, 2)]  # S1 vue → S2
    assert _run([3], known=[1, 2]) == [(3, None)]  # S1 et S2 vues : S3 est la bonne


def test_one_card_per_saga_the_best_ranked_one():
    assert _run([2, 4, 9, 1]) == [(2, 1), (9, None)]  # 4 et 1 : même saga que la 1re carte


def test_the_requested_number_is_kept():
    assert _run([9, 3, 8, 7], k=2) == [(9, None), (3, 1)]


def test_a_special_never_replaces_a_sequel_but_is_replaced_by_the_first_season():
    """Un spécial (récap, clip) n'est pas une saison : il ne remplace jamais une suite (vu en
    prod : « SAO: Extra Edition » proposé « à voir d'abord » avant SAO II). Recommandé lui-même,
    il cède la carte à la première saison non vue qui le précède, sinon il reste."""
    chains = {1: [(1, 1), (3, 3)]}  # l'œuvre 2 est un spécial, retiré de la chaîne
    assert regroup([3], MEMBERSHIP, chains, {1}, 10) == [(3, None)]
    assert regroup([2], MEMBERSHIP, chains, set(), 10) == [(2, 1)]
    assert regroup([2], MEMBERSHIP, chains, {1}, 10) == [(2, None)]
