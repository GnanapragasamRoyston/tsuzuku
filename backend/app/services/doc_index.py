"""Recherche dans la documentation du projet pour l'assistant (RAG, ADR 018).

Les fichiers Markdown (README, SPEC, ADR, LEARNING…) sont découpés par titre en passages au
démarrage de l'API, puis classés par BM25 pour une question. Recherche lexicale plutôt que
vectorielle : le corpus est petit, et l'API n'a aucun modèle d'embedding en ligne (en ajouter un
demanderait PyTorch, ≈ 1 Go et un démarrage à froid plus lent). Rappel mesuré sur un jeu de
questions (reports/assistant_eval.json).
"""

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

# Mots trop fréquents pour départager des passages (français, plus quelques mots de question).
STOPWORDS = frozenset(
    """
a au aux avec ce ces cet cette comment dans de des du elle en est et etre il ils je la le les
leur lui mais me meme mes moi mon ne nos notre nous on ou par pas pour pourquoi qu que quel
quelle quels qui sa se ses son sont sur ta te tes toi ton tu un une vos votre vous y c d l n s t
j m quoi quand ca cela fait faire peut plus tres aussi donc alors si sans entre
""".split()
)
_WORD = re.compile(r"[a-z0-9]+")
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
K1, B = 1.5, 0.75
# Réglages choisis sur config/assistant_eval.yaml (2026-12-06) : radical de 6 lettres et titre
# compté deux fois, rappel@3 de 0,72 à 0,89 (mesure sur les mêmes questions : un peu optimiste).
STEM = 6
HEADING_WEIGHT = 2


def normalize(text: str) -> list[str]:
    """Minuscules, accents retirés, mots vides et lettres isolées écartés, puis radical : les
    6 premières lettres (« déployée » et « déploiement » → « deploy »). Une question tapée vite,
    sans accents ni la même forme du mot, retrouve le texte de la doc."""
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return [w[:STEM] for w in _WORD.findall(plain) if w not in STOPWORDS and len(w) >= 2]


@dataclass(frozen=True)
class Chunk:
    path: str
    heading: str
    text: str


@dataclass(frozen=True)
class Hit:
    path: str
    heading: str
    text: str
    score: float


def split_markdown(path: str, text: str) -> list[Chunk]:
    """Un passage par section ; son titre complet (« Titre › Sous-titre ») le situe. Le texte
    avant le premier titre garde le nom du fichier comme titre."""
    chunks: list[Chunk] = []
    stack: list[str] = []
    lines: list[str] = []
    in_code = False

    def flush() -> None:
        body = "\n".join(lines).strip()
        if body:
            label = " › ".join(s for s in stack if s)
            chunks.append(Chunk(path, label or path, body + "\n"))
        lines.clear()

    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code  # un « # » dans un bloc de code n'est pas un titre
        match = None if in_code else _HEADING.match(line)
        if match:
            flush()
            # Pile indexée par niveau (case vide pour un niveau sauté) : « ## A » puis « ## B »
            # restent frères ; les cases vides sont ignorées seulement dans le libellé.
            level = len(match.group(1))
            stack[:] = [*stack[: level - 1], *[""] * (level - 1 - len(stack)), match.group(2)]
        else:
            lines.append(line)
    flush()
    return chunks


class DocIndex:
    def __init__(self, chunks: list[Chunk]) -> None:
        self.chunks = chunks
        # Le titre compte double dans les mots du passage : il résume souvent la section.
        self._terms = [Counter(normalize(f"{c.heading}\n" * HEADING_WEIGHT + c.text))
                       for c in chunks]  # fmt: skip
        self._lengths = [sum(t.values()) for t in self._terms]
        self._avg = (sum(self._lengths) / len(self._lengths)) if chunks else 0.0
        df = Counter(w for t in self._terms for w in t)
        n = len(chunks)
        self._idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()}

    @classmethod
    def from_texts(cls, texts: dict[str, str]) -> "DocIndex":
        return cls([c for path, text in sorted(texts.items()) for c in split_markdown(path, text)])

    @classmethod
    def load(cls, root: Path, sources: list[str]) -> "DocIndex":
        """`sources` : fichiers ou dossiers (parcourus récursivement), relatifs à `root`."""
        texts: dict[str, str] = {}
        for source in sources:
            target = root / source
            files = sorted(target.rglob("*.md")) if target.is_dir() else [target]
            for f in files:
                if f.is_file():
                    texts[f.relative_to(root).as_posix()] = f.read_text(encoding="utf-8")
        return cls.from_texts(texts)

    def search(self, query: str, k: int) -> list[Hit]:
        words = set(normalize(query))
        scored = []
        for i, terms in enumerate(self._terms):
            score = 0.0
            for w in words:
                tf = terms.get(w)
                if tf:
                    norm = K1 * (1 - B + B * self._lengths[i] / (self._avg or 1))
                    score += self._idf[w] * tf * (K1 + 1) / (tf + norm)
            if score > 0:
                scored.append((score, i))
        scored.sort(key=lambda s: (-s[0], s[1]))
        return [Hit(self.chunks[i].path, self.chunks[i].heading, self.chunks[i].text, s)
                for s, i in scored[:k]]  # fmt: skip
