"""Recherche dans la documentation (RAG de l'assistant, ADR 018) : découpage et classement BM25."""

from app.services import doc_index

DOCS = {
    "docs/decisions/017-api.md": (
        "# ADR 017 — API officielle MyAnimeList\n\n"
        "## Contexte\nJikan n'accepte plus aucune connexion depuis la phase 6.\n\n"
        "## Décision\nL'API officielle MyAnimeList remplace Jikan : mêmes identifiants.\n"
    ),
    "docs/decisions/004-drop.md": (
        "# ADR 004 — Modèle de drop\n\n"
        "Le risque de drop est prédit par une régression logistique.\n\n"
        "## Seuil\nLe seuil est choisi sur la validation.\n"
    ),
    "README.md": "Intro sans titre.\n\n## Démarrage\nmake setup puis make up.\n",
}


def _index():
    return doc_index.DocIndex.from_texts(DOCS)


def test_markdown_is_split_by_headings_with_their_path():
    chunks = doc_index.split_markdown(
        "docs/x.md", "# Titre\nA\n\n## Sous-titre\nB\n### Plus bas\nC\n"
    )
    assert [(c.heading, c.text.strip()) for c in chunks] == [
        ("Titre", "A"),
        ("Titre › Sous-titre", "B"),
        ("Titre › Sous-titre › Plus bas", "C"),
    ]
    assert all(c.path == "docs/x.md" for c in chunks)


def test_sibling_headings_stay_siblings_even_when_a_level_is_skipped():
    """Revue : des titres « ## A » puis « ## B » sans « # » au-dessus devenaient « A › B »."""
    chunks = doc_index.split_markdown("d.md", "## A\na\n## B\nb\n")
    assert [c.heading for c in chunks] == ["A", "B"]
    chunks = doc_index.split_markdown("d.md", "# T\nt\n### A\na\n### B\nb\n")
    assert [c.heading for c in chunks] == ["T", "T › A", "T › B"]


def test_text_before_the_first_heading_is_kept():
    chunks = doc_index.split_markdown("README.md", DOCS["README.md"])
    assert chunks[0].heading == "README.md" and "Intro" in chunks[0].text


def test_search_ranks_the_relevant_passage_first():
    hits = _index().search("Pourquoi avoir remplacé Jikan ?", k=2)
    assert hits[0].path == "docs/decisions/017-api.md"


def test_accents_and_case_do_not_matter():
    """« modele » sans accent retrouve « Modèle » : une question tapée vite n'a pas d'accents."""
    hits = _index().search("comment le modele predit le risque de drop", k=1)
    assert hits[0].path == "docs/decisions/004-drop.md"


def test_stopwords_alone_find_nothing():
    assert _index().search("le la les de du", k=3) == []


def test_unknown_words_find_nothing():
    assert _index().search("pizza margherita", k=3) == []


def test_load_reads_markdown_files_from_a_directory(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("# A\nalpha bravo\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# R\ncharlie\n", encoding="utf-8")
    index = doc_index.DocIndex.load(tmp_path, ["README.md", "docs"])
    assert {c.path for c in index.chunks} == {"README.md", "docs/a.md"}
    assert index.search("alpha", k=1)[0].path == "docs/a.md"
