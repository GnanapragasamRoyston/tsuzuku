"""Construit les 6 pages du tableau de bord dans un .pbix (phase 13, ADR 016).

Usage : python3 powerbi/build_report.py powerbi/tsuzuku.pbix

Power BI Desktop enregistre le rapport au format PBIR : un fichier JSON par page et par visuel
(Report/definition/pages/<page>/visuals/<visuel>/visual.json) à l'intérieur du .pbix, qui est une
archive zip. Ce script remplace toutes les pages par celles décrites ici et laisse le reste
intact : le modèle (tables, relations, mesures de measures.dax), le thème et les identifiants.
Le rapport devient du code : relu, versionné, reconstruit à l'identique.

Power BI doit être FERMÉ pendant l'exécution (il réécrirait le fichier à l'enregistrement).
Les mesures utilisées ici doivent exister dans le modèle (powerbi/measures.dax).
"""

import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

PAGES_DIR = "Report/definition/pages/"
VISUAL_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
    "visualContainer/2.13.0/schema.json"
)
PAGE_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json"
PAGES_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
    "pagesMetadata/1.1.0/schema.json"
)
WIDTH, HEIGHT, MARGIN = 1920, 1080, 40
INK, MUTED = "#ECEAE4", "#A6A4A0"  # couleurs du thème (theme.json, DESIGN.md)
CORAL, BLUE, GREY = "#FF6B57", "#7DB4F0", "#6E7182"  # signal, bon signe, neutre (DESIGN § 1.1)
# Anime affiché à l'ouverture de la page 2 : populaire, épisode critique (3) et point de
# non-retour (11) bien séparés (bi.anime_drop en production, 2026-12-04).
DEFAULT_ANIME = "Toradora!"


# --- Petites briques du format PBIR ----------------------------------------------------------
def uid(key: str) -> str:
    """Identifiant stable (20 caractères hexadécimaux, comme Power BI) : reconstruire le rapport
    donne les mêmes noms, donc des différences lisibles."""
    return hashlib.sha256(key.encode()).hexdigest()[:20]


def lit(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


def text_lit(text: str) -> dict:
    # Littéral texte du langage de requête de Power BI : entre apostrophes, apostrophe doublée.
    return lit("'" + text.replace("'", "''") + "'")


def col(table: str, column: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}}


def measure(table: str, name: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def total(table: str, column: str) -> dict:
    """Somme d'une colonne (Function 0 = Sum)."""
    return {"Aggregation": {"Expression": col(table, column), "Function": 0}}


def ref(field: dict) -> str:
    if "Aggregation" in field:
        inner = field["Aggregation"]["Expression"]["Column"]
        return f"Sum({inner['Expression']['SourceRef']['Entity']}.{inner['Property']})"
    kind = "Column" if "Column" in field else "Measure"
    return f"{field[kind]['Expression']['SourceRef']['Entity']}.{field[kind]['Property']}"


def label_filter(label: str) -> dict:
    """Filtre « anime_drop[label] = label », au format des requêtes Power BI."""
    return {
        "Version": 2,
        "From": [{"Name": "a", "Entity": "anime_drop", "Type": 0}],
        "Where": [
            {
                "Condition": {
                    "In": {
                        "Expressions": [
                            {
                                "Column": {
                                    "Expression": {"SourceRef": {"Source": "a"}},
                                    "Property": "label",
                                }
                            }
                        ],
                        "Values": [[{"Literal": {"Value": "'" + label.replace("'", "''") + "'"}}]],
                    }
                }
            }
        ],
    }


def projection(field) -> dict:
    """Un champ, ou (champ, nom affiché) pour remplacer « Somme de nb_accounts » et autres noms
    techniques dans les en-têtes, légendes et info-bulles."""
    field, display = field if isinstance(field, tuple) else (field, None)
    name = ref(field)
    native = name.split(".", 1)[-1].rstrip(")")
    out = {"field": field, "queryRef": name, "nativeQueryRef": native}
    if display:
        out["displayName"] = display
    return out


def no_totals() -> dict:
    """Tableau sans ligne de total : additionner des métriques ou des titres n'a pas de sens."""
    return {"total": [{"properties": {"totals": lit("false")}}]}


class Page:
    def __init__(self, key: str, title: str, subtitle: str):
        self.name = uid("page:" + key)
        self.title = title
        self.visuals: list[dict] = []
        self.filters: list[dict] = []
        self.textbox(
            f"{key}:titre",
            [(title, "bold", "24pt", INK), (subtitle, None, "12pt", MUTED)],
            MARGIN,
            24,
            WIDTH - 2 * MARGIN,
            100,
            transparent=True,
        )

    def _add(self, key: str, x, y, w, h, visual: dict) -> None:
        self.visuals.append(
            {
                "$schema": VISUAL_SCHEMA,
                "name": uid(f"{self.name}:{key}"),
                "position": {
                    "x": x,
                    "y": y,
                    "z": len(self.visuals) * 1000,
                    "width": w,
                    "height": h,
                    "tabOrder": len(self.visuals) * 1000,
                },
                "visual": visual,
            }
        )

    def textbox(self, key, lines, x, y, w, h, transparent=False) -> None:
        paragraphs = []
        for text, weight, size, color in lines:
            style = {"fontSize": size, "color": color}
            if weight:
                style["fontWeight"] = weight
            paragraphs.append({"textRuns": [{"value": text, "textStyle": style}]})
        visual = {
            "visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]},
            "drillFilterOtherVisuals": True,
        }
        if transparent:
            visual["visualContainerObjects"] = {
                "background": [{"properties": {"show": lit("false")}}]
            }
        self._add(key, x, y, w, h, visual)

    def chart(
        self,
        key,
        visual_type,
        roles: dict,
        x,
        y,
        w,
        h,
        title=None,
        objects=None,
        sort=None,
        vco=None,
    ) -> None:
        query = {
            "queryState": {
                role: {"projections": [projection(f) for f in fields]}
                for role, fields in roles.items()
            }
        }
        if sort:
            field, direction = sort
            query["sortDefinition"] = {
                "sort": [{"field": field, "direction": direction}],
                "isDefaultSort": False,
            }
        visual = {"visualType": visual_type, "query": query, "drillFilterOtherVisuals": True}
        if objects:
            visual["objects"] = objects
        containers = dict(vco or {})
        if title:
            containers["title"] = [{"properties": {"show": lit("true"), "text": text_lit(title)}}]
        if containers:
            visual["visualContainerObjects"] = containers
        self._add(key, x, y, w, h, visual)

    def card(self, key, field, x, y, w, h, title=None, text=False) -> None:
        """Carte : un chiffre. text=True : une phrase (petite police, sans étiquette)."""
        objects = None
        if text:
            objects = {
                "labels": [{"properties": {"fontSize": lit("14D")}}],
                "categoryLabels": [{"properties": {"show": lit("false")}}],
                "wordWrap": [{"properties": {"show": lit("true")}}],
            }
        self.chart(key, "card", {"Values": [field]}, x, y, w, h, title=title, objects=objects)

    def page_json(self) -> dict:
        page = {
            "$schema": PAGE_SCHEMA,
            "name": self.name,
            "displayName": self.title,
            "displayOption": "FitToPage",
            "height": HEIGHT,
            "width": WIDTH,
        }
        if self.filters:
            page["filterConfig"] = {"filters": self.filters}
        return page


def show_labels() -> dict:
    return {"labels": [{"properties": {"show": lit("true")}}]}


# --- Les 6 pages (GUIDE.md § 5) --------------------------------------------------------------
def build_pages() -> list[Page]:
    pages = []
    row = WIDTH - 2 * MARGIN

    # Page 1 · Vue d'ensemble
    p = Page(
        "vue-ensemble",
        "Vue d'ensemble",
        "Taux de drop = lâchés / (lâchés + terminés), recalculé à partir des comptes. "
        "Listes MyAnimeList, arrêtées en 2020.",
    )
    card_w = (row - 2 * 20) // 3
    for i, name in enumerate(["Taux de drop", "Animes", "Lâchés + terminés"]):
        p.card(
            f"carte-{i}", measure("anime_drop", name), MARGIN + i * (card_w + 20), 150, card_w, 160
        )
    half = (row - 20) // 2
    for i, (name, title) in enumerate(
        [
            ("Taux de drop (top 10)", "Les plus lâchés"),
            ("Taux de complétion (top 10)", "Les plus tenus"),
        ]
    ):
        value = measure("anime_drop", name)
        p.chart(
            f"classement-{i}",
            "clusteredBarChart",
            {"Category": [(col("anime_drop", "label"), "Anime")], "Y": [value]},
            MARGIN + i * (half + 20),
            330,
            half,
            640,
            title=title,
            objects=show_labels(),
            sort=(value, "Descending"),
        )
    p.textbox(
        "note",
        [
            (
                "Classés : animes sortis avant 2020, avec au moins 1 000 statuts lâché ou terminé "
                "dont 100 terminés. Les listes datent de 2020 : une série encore en diffusion ne "
                "pouvait pas être terminée (mesure « Classable »).",
                None,
                "11pt",
                MUTED,
            )
        ],
        MARGIN,
        985,
        row,
        60,
        transparent=True,
    )
    pages.append(p)

    # Page 2 · Courbes de drop
    p = Page(
        "courbes",
        "Courbes de drop",
        "Choisis un anime : à quel épisode les gens décrochent-ils ? "
        "L'épisode critique est celui qui concentre le plus de drops.",
    )
    p.chart(
        "choix-anime",
        "slicer",
        {"Values": [col("anime_drop", "label")]},
        MARGIN,
        150,
        520,
        890,
        title="Anime",
        objects={
            "data": [{"properties": {"mode": text_lit("Basic")}}],
            "header": [{"properties": {"show": lit("false")}}],  # le titre « Anime » suffit
            "selection": [
                {
                    "properties": {
                        "strictSingleSelect": lit("true"),
                        "selectAllCheckboxEnabled": lit("false"),
                    }
                }
            ],
            "general": [
                {
                    "properties": {
                        "selfFilterEnabled": lit("true"),
                        # Sélection à l'ouverture : un segment à choix unique prend sinon la
                        # première valeur de la liste, au hasard de l'ordre alphabétique.
                        "filter": {"filter": label_filter(DEFAULT_ANIME)},
                    }
                }
            ],
        },
    )
    left = MARGIN + 540
    width = WIDTH - MARGIN - left
    p.card("episode-critique", measure("anime_drop", "Épisode critique"), left, 150, 300, 150)
    p.card("non-retour", measure("anime_drop", "Point de non-retour"), left + 320, 150, 300, 150)
    p.card(
        "phrase",
        measure("anime_drop", "Phrase épisode critique"),
        left + 640,
        150,
        width - 640,
        150,
        text=True,
    )
    # Trois séries empilées (une seule non vide par épisode), chacune avec sa couleur et son nom
    # dans la légende : la couleur n'est jamais le seul signal (DESIGN.md § 1.2).
    series = [
        ("Drops : épisode critique", "Épisode critique", CORAL),
        ("Drops : point de non-retour", "Point de non-retour", BLUE),
        ("Drops : autres épisodes", "Autres épisodes", GREY),
    ]
    cumul = measure("drop_curve", "Part cumulée")
    colors = [
        {
            "properties": {"fill": {"solid": {"color": text_lit(color)}}},
            "selector": {"metadata": ref(measure("drop_curve", name))},
        }
        for name, _, color in series
    ]
    colors.append(
        {
            "properties": {"fill": {"solid": {"color": text_lit(INK)}}},
            "selector": {"metadata": ref(cumul)},
        }
    )
    p.chart(
        "courbe",
        "lineStackedColumnComboChart",
        {
            "Category": [(col("drop_curve", "episode"), "Épisode")],
            "Y": [(measure("drop_curve", name), label) for name, label, _ in series],
            "Y2": [(cumul, "Part cumulée")],
        },
        left,
        320,
        width,
        640,
        title="Part des drops à chaque épisode",
        objects={
            "categoryAxis": [{"properties": {"axisType": text_lit("Categorical")}}],
            "legend": [{"properties": {"show": lit("true")}}],
            "dataPoint": colors,
        },
        sort=(col("drop_curve", "episode"), "Ascending"),
    )
    p.textbox(
        "legende",
        [
            (
                "Hauteur d'une colonne : part des drops de l'anime tombés à cet épisode. "
                "Ligne claire : part cumulée. Épisode 0 = lâché avant de commencer.",
                None,
                "11pt",
                MUTED,
            )
        ],
        left,
        975,
        width,
        70,
        transparent=True,
    )
    pages.append(p)

    # Page 3 · Studios et genres
    p = Page(
        "studios-genres",
        "Studios et genres",
        "Isekai, Shounen ou autre : quels animes retiennent le mieux leur public ?",
    )
    third = (row - 2 * 20) // 3
    segment_rate = measure("segment_retention", "Taux de drop du segment")
    p.chart(
        "segments",
        "clusteredBarChart",
        {
            "Category": [(col("segment_retention", "segment"), "Segment")],
            "Y": [segment_rate],
            "Tooltips": [
                (total("segment_retention", "nb_anime"), "Animes"),
                measure("segment_retention", "Écart au taux global (points)"),
            ],
        },
        MARGIN,
        150,
        third,
        600,
        title="Isekai, Shounen, les autres",
        objects=show_labels(),
        sort=(segment_rate, "Descending"),
    )
    p.textbox(
        "note-segments",
        [
            (
                "Isekai = tag AniList, Shounen = genre MyAnimeList ; "
                "un anime peut être dans les deux. Animes avec données de drop uniquement.",
                None,
                "11pt",
                MUTED,
            ),
            (
                "Studios et genres : calcul Spark sur une population un peu plus large ; "
                "ne pas les comparer aux segments au dixième de point près.",
                None,
                "11pt",
                MUTED,
            ),
        ],
        MARGIN,
        770,
        third,
        200,
        transparent=True,
    )
    for i, (table, column, name, title) in enumerate(
        [
            (
                "retention_by_studio",
                "studio",
                "Taux de drop du studio (top 15)",
                "Les 15 studios les plus présents",
            ),
            ("retention_by_genre", "genre", "Taux de drop du genre", "Genres"),
        ]
    ):
        value = measure(table, name)
        p.chart(
            f"barres-{column}",
            "clusteredBarChart",
            {"Category": [(col(table, column), column.capitalize())], "Y": [value]},
            MARGIN + (i + 1) * (third + 20),
            150,
            third,
            890,
            title=title,
            objects=show_labels(),
            sort=(value, "Descending"),
        )
    pages.append(p)

    # Page 4 · Saison en cours (filtre de page : animes en cours de diffusion)
    p = Page(
        "saison",
        "Saison en cours",
        "Les animes de la saison, relevés chaque jour via l'API officielle MyAnimeList.",
    )
    p.card(
        "message", measure("daily_stats", "Message saison vide"), MARGIN, 150, row, 100, text=True
    )
    p.chart(
        "membres",
        "lineChart",
        {
            "Category": [(col("daily_stats", "snapshot_date"), "Jour")],
            "Y": [measure("daily_stats", "Membres")],
            "Series": [(col("daily_stats", "title"), "Anime")],
        },
        MARGIN,
        270,
        1100,
        770,
        title="Membres MyAnimeList, jour par jour",
    )
    p.chart(
        "tableau",
        "tableEx",
        {
            "Values": [
                (col("daily_stats", "title"), "Anime"),
                (measure("daily_stats", "Membres (dernier relevé)"), "Membres"),
                measure("daily_stats", "Membres gagnés sur 7 jours"),
                (measure("daily_stats", "Lâchés (MAL, dernier relevé)"), "Lâchés (MAL)"),
            ]
        },
        MARGIN + 1120,
        270,
        row - 1120,
        770,
        title="Au dernier relevé",
        objects=no_totals(),
    )
    p.filters.append(
        {
            "name": uid("filtre:in_season"),
            "field": col("daily_stats", "in_season"),
            "type": "Categorical",
            "filter": {
                "Version": 2,
                "From": [{"Name": "d", "Entity": "daily_stats", "Type": 0}],
                "Where": [
                    {
                        "Condition": {
                            "In": {
                                "Expressions": [
                                    {
                                        "Column": {
                                            "Expression": {"SourceRef": {"Source": "d"}},
                                            "Property": "in_season",
                                        }
                                    }
                                ],
                                "Values": [[{"Literal": {"Value": "true"}}]],
                            }
                        }
                    }
                ],
            },
            "howCreated": "User",
        }
    )
    pages.append(p)

    # Page 5 · Modèles
    p = Page(
        "modeles",
        "Modèles",
        "Qualité du modèle de risque de drop et des recommandations ALS, au dernier entraînement.",
    )
    names = [
        "ROC AUC (drop)",
        "PR AUC (drop)",
        "Prévalence (drop)",
        "NDCG@10 (ALS)",
        "Précision@10 (ALS)",
    ]
    card_w = (row - 4 * 20) // 5
    for i, name in enumerate(names):
        p.card(
            f"metrique-{i}",
            measure("model_metrics", name),
            MARGIN + i * (card_w + 20),
            150,
            card_w,
            160,
        )
    p.textbox(
        "prevalence",
        [
            (
                "La PR AUC se lit face à la prévalence (part des drops dans le jeu "
                "de test) : c'est le score d'un modèle qui répondrait au hasard.",
                None,
                "12pt",
                MUTED,
            )
        ],
        MARGIN,
        325,
        row,
        60,
        transparent=True,
    )
    p.chart(
        "tableau",
        "tableEx",
        {
            "Values": [
                (col("model_metrics", "model_name"), "Modèle"),
                (col("model_metrics", "metric"), "Métrique"),
                measure("model_metrics", "Valeur"),
            ]
        },
        MARGIN,
        400,
        900,
        640,
        title="Toutes les métriques (dernier entraînement)",
        objects=no_totals(),
    )
    p.chart(
        "historique",
        "lineChart",
        {
            "Category": [(col("model_metrics", "created_at"), "Entraînement")],
            "Y": [(measure("model_metrics", "ROC AUC (historique)"), "ROC AUC")],
        },
        MARGIN + 920,
        400,
        row - 920,
        640,
        title="ROC AUC du modèle de drop, entraînement après entraînement",
        # Points visibles : avec un seul entraînement, une ligne seule ne se verrait pas.
        objects={"lineStyles": [{"properties": {"showMarker": lit("true")}}], **show_labels()},
    )
    pages.append(p)

    # Page 6 · Activité Tsuzuku (agrégée, anonyme)
    p = Page(
        "activite",
        "Activité Tsuzuku",
        "Ce que font les membres de Tsuzuku, agrégé et anonyme : rien sous 5 comptes.",
    )
    p.card("message", measure("app_totals", "Message anonymat"), MARGIN, 150, row, 90, text=True)
    cards = [
        ("app_totals", "Comptes"),
        ("app_totals", "Comptes passés par l'onboarding"),
        ("app_status_counts", "Entrées (statuts affichés)"),
        ("app_status_counts", "Drops déclarés"),
    ]
    card_w = (row - 3 * 20) // 4
    for i, (table, name) in enumerate(cards):
        p.card(f"compteur-{i}", measure(table, name), MARGIN + i * (card_w + 20), 255, card_w, 130)
    third = (row - 2 * 20) // 3
    entries = measure("app_status_counts", "Entrées (statuts affichés)")
    top_added = measure("app_top_added", "Comptes qui l'ont ajouté (top 10)")
    for i, (key, vtype, roles, title, sort) in enumerate(
        [
            (
                "statuts",
                "clusteredBarChart",
                {"Category": [(col("app_status_counts", "status"), "Statut")], "Y": [entries]},
                "Entrées par statut",
                (entries, "Descending"),
            ),
            (
                "inscriptions",
                "clusteredColumnChart",
                {
                    "Category": [(col("app_signups_weekly", "week"), "Semaine")],
                    "Y": [(total("app_signups_weekly", "nb_signups"), "Inscriptions")],
                },
                "Inscriptions par semaine",
                (col("app_signups_weekly", "week"), "Ascending"),
            ),
            (
                "plus-ajoutes",
                "clusteredBarChart",
                {"Category": [(col("app_top_added", "title"), "Anime")], "Y": [top_added]},
                "Les plus ajoutés",
                (top_added, "Descending"),
            ),
        ]
    ):
        p.chart(
            key,
            vtype,
            roles,
            MARGIN + i * (third + 20),
            405,
            third,
            320,
            title=title,
            objects=show_labels(),
            sort=sort,
        )
    p.chart(
        "drops-declares",
        "tableEx",
        {
            "Values": [
                (col("app_declared_drops", "title"), "Anime"),
                (total("app_declared_drops", "nb_accounts"), "Comptes"),
                (total("app_declared_drops", "median_dropped_at"), "Épisode médian du drop"),
                (total("app_declared_drops", "critical_episode"), "Épisode critique MAL"),
                measure("app_declared_drops", "Écart au critique MAL (épisodes)"),
            ]
        },
        MARGIN,
        745,
        row,
        295,
        title="Où les membres lâchent, face à l'épisode critique MyAnimeList",
        objects=no_totals(),
    )
    pages.append(p)
    return pages


# --- Écriture dans le .pbix ------------------------------------------------------------------
def dump(obj: dict) -> bytes:
    return json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")


def report_files(pages: list[Page]) -> dict[str, bytes]:
    files = {
        PAGES_DIR + "pages.json": dump(
            {
                "$schema": PAGES_SCHEMA,
                "pageOrder": [p.name for p in pages],
                "activePageName": pages[0].name,
            }
        )
    }
    for p in pages:
        files[f"{PAGES_DIR}{p.name}/page.json"] = dump(p.page_json())
        for v in p.visuals:
            files[f"{PAGES_DIR}{p.name}/visuals/{v['name']}/visual.json"] = dump(v)
    return files


def write_pbix(path: Path, files: dict[str, bytes]) -> None:
    """Recopie l'archive telle quelle (même compression : le modèle DataModel n'est pas
    recompressé) en remplaçant seulement les pages du rapport.

    SecurityBindings est retiré : c'est une empreinte chiffrée du fichier, et Power BI déclare
    « endommagé » un .pbix modifié qui la garde (constaté le 2026-11-30). Sans elle, le fichier
    s'ouvre ; les identifiants de connexion restent dans le gestionnaire de Windows."""
    tmp = path.with_suffix(".tmp.pbix")
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w") as dst:
        for info in src.infolist():
            if info.filename.startswith(PAGES_DIR) or info.filename == "SecurityBindings":
                continue
            dst.writestr(info, src.read(info.filename), compress_type=info.compress_type)
        for name, data in files.items():
            dst.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
    shutil.move(tmp, path)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage : python3 powerbi/build_report.py powerbi/tsuzuku.pbix")
    path = Path(sys.argv[1])
    pages = build_pages()
    files = report_files(pages)
    write_pbix(path, files)
    print(f"{path} : {len(pages)} pages, {sum(len(p.visuals) for p in pages)} visuels")


if __name__ == "__main__":
    main()
