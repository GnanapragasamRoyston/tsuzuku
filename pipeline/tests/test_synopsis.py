"""Synopsis tronqués du dataset 2020 (ADR 020) : détection et réparation. Logique pure.

Le CSV Kaggle a perdu le début d'un tiers des synopsis (« h the promise… » pour « With the
promise… »). La fiche complète vient de l'API officielle MyAnimeList, la source du dataset.
"""

from tsuzuku_pipeline.ingestion.synopsis import looks_truncated, repair

FULL = "With the promise of granting any wish, the omnipotent Holy Grail triggered three wars."


def test_a_synopsis_starting_in_lowercase_is_truncated():
    assert looks_truncated("h the promise of granting any wish")
    assert looks_truncated("fter a mysterious inferno")
    assert not looks_truncated(FULL)
    assert not looks_truncated('"Bang." A gunshot rings out.')
    assert not looks_truncated("") and not looks_truncated(None)


def test_the_same_text_with_its_first_letters_is_restored():
    assert repair("h the promise of granting any wish, the omnipotent", FULL) == (FULL, "restored")
    assert repair("h the  promise of\ngranting", f"  {FULL}\n") == (FULL, "restored")


def test_a_text_rewritten_on_myanimelist_since_2020_replaces_the_cut_one():
    """L'appel se fait par mal_id : c'est la fiche de la même œuvre, réécrite depuis 2020 (vu
    sur Death Note, Naruto…). Mieux que la version tronquée, mais compté à part."""
    assert repair("h the promise of granting any wish", "A new synopsis.") == (
        "A new synopsis.",
        "replaced",
    )
    # Le texte tronqué au milieu d'un autre paragraphe : réécrit aussi, pas « restauré ».
    far = "Intro paragraph that is very long and unrelated to the cut. " + FULL
    assert repair("h the promise of granting any wish", far) == (far, "replaced")


def test_the_answer_is_cleaned_like_every_other_synopsis():
    raw = FULL.replace("Holy Grail", "<i>Holy Grail</i>") + "\n\n[Written by MAL Rewrite]"
    assert repair("h the promise of granting any wish", raw) == (FULL, "restored")


def test_an_empty_or_truncated_answer_is_unusable():
    assert repair("h the promise", None) == (None, "unusable")
    assert repair("h the promise", "   ") == (None, "unusable")
    assert repair("h the promise", "h the promise of granting any wish") == (None, "unusable")
