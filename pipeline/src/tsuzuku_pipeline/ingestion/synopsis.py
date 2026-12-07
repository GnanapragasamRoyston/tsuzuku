"""Synopsis tronqués du dataset 2020 (ADR 020).

Le CSV Kaggle (anime_with_synopsis.csv) a perdu les premières lettres d'un tiers des synopsis
(« h the promise… » pour « With the promise… » ; mesure : reports/exploration_2026-12-07.json).
La fiche est relue par son mal_id dans l'API officielle MyAnimeList, la source du dataset.
Calcul pur, testé sans réseau.
"""

from tsuzuku_pipeline.ingestion.records import clean_text

# Lettres perdues au plus : au-delà, ce n'est plus « le même texte tronqué ».
MAX_LOST_CHARS = 12
# Longueur du début comparé (assez pour qu'une coïncidence soit impossible).
_HEAD = 60

# Résultats notés dans catalog.synopsis_fetch.outcome. Les deux premiers ont modifié le synopsis :
# un nouveau chargement du CSV ne doit pas les défaire (db.loader).
RESTORED, REPLACED, UNUSABLE, MISSING = "restored", "replaced", "unusable", "missing"


def _flat(text: str) -> str:
    return " ".join(text.split())


def looks_truncated(text: str | None) -> bool:
    """Un synopsis qui commence par une minuscule a perdu son début (aucun ne commence ainsi
    dans une fiche MyAnimeList complète)."""
    return bool(text) and text[0].isalpha() and text[0].islower()


def repair(truncated: str, full: str | None) -> tuple[str | None, str]:
    """(nouveau synopsis ou None, résultat) à partir de la fiche MyAnimeList actuelle.

    - restored : même texte, il manquait quelques lettres au début ;
    - replaced : texte réécrit chez MAL depuis 2020 (même œuvre, appel par mal_id) : la
      version actuelle, complète, vaut mieux que la tronquée ; compté à part ;
    - unusable : réponse vide ou elle-même tronquée, on garde l'ancien texte.
    """
    # Même nettoyage que les synopsis de l'ingestion quotidienne (mal_client.media_record).
    text = clean_text(full) or ""
    if not text or looks_truncated(text):
        return None, UNUSABLE
    position = _flat(text).find(_flat(truncated)[:_HEAD])
    return text, RESTORED if 0 < position <= MAX_LOST_CHARS else REPLACED
