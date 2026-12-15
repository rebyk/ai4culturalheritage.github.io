#!/usr/bin/env python3
"""Génère les pages du site Quarto à partir de data/*.yml.

À lancer avant `quarto render` ou `quarto preview` (et après chaque
modification de data/). Produit, sans rien toucher d'autre :
  - etat-de-l-art/<type>/<id>.qmd : une fiche par entrée (sauf « rejected ») ;
  - _generated/glossaire.md       : le corps de la page Glossaire ;
  - _generated/chiffres.md        : les chiffres clés de l'accueil.
Ces fichiers sont ignorés par git : ne pas les modifier à la main.
"""
import re
import shutil
import unicodedata
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "etat-de-l-art"
GENERATED = ROOT / "_generated"

# fichier de données -> (kind, dossier des fiches, libellé singulier, libellé pluriel)
KINDS = [
    ("articles.yml", "article", "articles", "Article", "Articles"),
    ("methods.yml", "method", "methodes", "Méthode", "Méthodes"),
    ("datasets.yml", "dataset", "datasets", "Jeu de données", "Jeux de données"),
    ("benchmarks.yml", "benchmark", "benchmarks", "Benchmark", "Benchmarks"),
    ("projects.yml", "project", "projets", "Projet", "Projets"),
]
STATUS_LABELS = {"validated": "Validé", "to_review": "À relire"}
LINK_LABELS = {
    "paper": "Article",
    "arxiv": "arXiv",
    "doi": "DOI",
    "code": "Code",
    "data": "Données",
    "website": "Site web",
}


def md(text) -> str:
    """Échappe le texte pour qu'il s'affiche tel quel en Markdown (une ligne)."""
    text = " ".join(str(text).split())
    return re.sub(r"([\\`*_\[\]<>|#{}])", r"\\\1", text)


def link_url(key: str, value: str) -> str:
    if key == "arxiv":
        return f"https://arxiv.org/abs/{value}"
    if key == "doi":
        return f"https://doi.org/{value}"
    return value


def load_yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


def load_entries():
    entries = []
    for filename, kind, folder, singular, plural in KINDS:
        for item in load_yaml(DATA / filename):
            if item.get("status") == "rejected":
                continue
            item["_folder"], item["_label"] = folder, singular
            entries.append(item)
    return entries


def vocab_labels(glossary):
    """{(champ, valeur): (libellé, id du terme)} à partir des clés « vocab » du glossaire."""
    labels = {}
    for term in glossary:
        for ref in term.get("vocab", []):
            field, _, value = ref.partition(":")
            labels[(field, value)] = (term["term"], term["id"])
    return labels


def write_entry(item, by_id, labels):
    folder = item["_folder"]

    def label(field, value):
        return labels.get((field, value), (value, None))

    def terms(field):
        cells = []
        for value in item.get(field, []):
            text, anchor = label(field, value)
            cells.append(f"[{md(text)}](../../glossaire.qmd#{anchor})" if anchor else md(text))
        return ", ".join(cells)

    meta = {
        "title": item["title"],
        "annee": item["year"],
        "ajoute": str(item["added"]),
        "type-entree": item["_label"],
        "statut": STATUS_LABELS.get(item["status"], item["status"]),
        "categories": [label("tasks", v)[0] for v in item.get("tasks", [])]
        + [label("heritage_types", v)[0] for v in item.get("heritage_types", [])],
    }
    if item.get("summary"):
        meta["description"] = " ".join(item["summary"].split())
    authors = [a for a in item.get("authors", []) if a != "et al."]
    if authors:
        meta["author"] = ", ".join(item["authors"])
    # colonnes « Premier auteur » et « Affiliation » des tableaux (tiret si inconnu)
    meta["premier-auteur"] = authors[0] if authors else "–"
    meta["affiliation"] = item.get("affiliation") or "–"
    # la fiche est générée : « Voir la source » pointerait vers un fichier absent
    meta["repo-actions"] = False

    rows = [("Type", md(item["_label"])), ("Année", str(item["year"]))]
    if item.get("venue"):
        rows.append(("Publication", md(item["venue"])))
    if item.get("affiliation"):
        rows.append(("Affiliation", md(item["affiliation"])))
    rows.append(("Tâches", terms("tasks")))
    rows.append(("Patrimoine", terms("heritage_types")))
    if item.get("modalities"):
        rows.append(("Modalités", terms("modalities")))
    if item.get("languages"):
        rows.append(("Langues", md(", ".join(item["languages"]))))
    if item.get("license"):
        rows.append(("Licence", md(item["license"])))

    details = item.get(item["kind"], {}) or {}
    if details.get("size"):
        rows.append(("Taille", md(details["size"])))
    if details.get("annotations"):
        rows.append(("Annotations", md(", ".join(details["annotations"]))))
    if details.get("institutions"):
        rows.append(("Institutions", md(", ".join(details["institutions"]))))
    if details.get("period"):
        rows.append(("Période", md(details["period"])))
    if details.get("funding"):
        rows.append(("Financement", md(details["funding"])))
    if details.get("architecture"):
        rows.append(("Architecture", md(details["architecture"])))
    if details.get("base_model"):
        rows.append(("Modèle de base", md(details["base_model"])))
    if details.get("trained_on"):
        rows.append(("Entraîné sur", md(", ".join(details["trained_on"]))))
    if details.get("metrics"):
        rows.append(("Métriques", md(", ".join(details["metrics"]))))

    body = []
    if item["status"] == "to_review":
        body += [
            '::: {.callout-warning appearance="simple"}',
            "Cette fiche a été ajoutée automatiquement ou reste à compléter : "
            "ses informations n'ont pas encore été vérifiées.",
            ":::",
            "",
        ]
    body += ["| | |", "|---|---|"] + [f"| {k} | {v} |" for k, v in rows] + [""]

    links = item.get("links", {})
    if links or details.get("leaderboard"):
        body += ["## Liens", ""]
        for key, value in links.items():
            shown = f"{LINK_LABELS.get(key, key)} {value}" if key in ("arxiv", "doi") else LINK_LABELS.get(key, key)
            body.append(f"- [{md(shown)}]({link_url(key, value)})")
        if details.get("leaderboard"):
            body.append(f"- [Classement]({details['leaderboard']})")
        body.append("")

    if details.get("results"):
        body += ["## Résultats", "", "| Méthode | Métrique | Score | Référence |", "|---|---|---|---|"]
        for r in details["results"]:
            body.append(f"| {md(r['method'])} | {md(r['metric'])} | {r['value']} | {md(r.get('reference', ''))} |")
        body.append("")

    related = [by_id[r] for r in item.get("related", []) if r in by_id]
    if related:
        body += ["## Voir aussi", ""]
        for other in related:
            body.append(f"- [{md(other['title'])}](../{other['_folder']}/{other['id']}.qmd) ({md(other['_label'].lower())})")
        body.append("")

    target = OUT / folder / f"{item['id']}.qmd"
    target.parent.mkdir(parents=True, exist_ok=True)
    front = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, width=1000)
    target.write_text(f"---\n{front}---\n\n" + "\n".join(body), encoding="utf-8")


def sort_key(text: str) -> str:
    """Clé de tri alphabétique sans accents ni ligatures (« Œuvres » avec les O)."""
    text = text.casefold().replace("œ", "oe").replace("æ", "ae")
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def write_glossary(glossary):
    terms = sorted(glossary, key=lambda t: sort_key(t["term"]))
    by_id = {t["id"]: t for t in glossary}
    lines, letter = [], None
    for term in terms:
        first = sort_key(term["term"])[0].upper()
        first = first if first.isalpha() else "0-9"
        if first != letter:
            letter = first
            lines += [f"## {letter} {{#lettre-{letter.lower()}}}", ""]
        title = md(term["term"])
        lines += [f"### {title} {{#{term['id']}}}", ""]
        if term.get("en"):
            lines += [f"*En anglais : {md(term['en'])}*", ""]
        lines += [" ".join(term["definition"].split()), ""]
        see = [f"[{md(by_id[r]['term'])}](#{r})" for r in term.get("see_also", []) if r in by_id]
        if see:
            lines += ["Voir aussi : " + ", ".join(see) + ".", ""]
        for key, value in (term.get("links") or {}).items():
            url = f"https://www.wikidata.org/wiki/{value}" if key == "wikidata" else value
            lines += [f"[{'Wikidata' if key == 'wikidata' else 'Site web'}]({url})", ""]
    (GENERATED / "glossaire.md").write_text("\n".join(lines), encoding="utf-8")


def write_figures(entries):
    counts = Counter(e["_folder"] for e in entries)
    to_review = sum(e["status"] == "to_review" for e in entries)
    cells = []
    for _, _, folder, singular, plural in KINDS:
        n = counts.get(folder, 0)
        cells.append(f"[**{n}** {(plural if n > 1 else singular).lower()}](etat-de-l-art/{folder}.qmd)")
    text = " · ".join(cells) + "\n\n"
    text += f"{len(entries)} fiches au total, dont {to_review} encore à relire.\n"
    (GENERATED / "chiffres.md").write_text(text, encoding="utf-8")


def main():
    entries = load_entries()
    glossary = load_yaml(DATA / "glossary.yml")
    labels = vocab_labels(glossary)
    by_id = {e["id"]: e for e in entries}

    for _, _, folder, _, _ in KINDS:
        shutil.rmtree(OUT / folder, ignore_errors=True)
    shutil.rmtree(GENERATED, ignore_errors=True)
    GENERATED.mkdir()

    for item in entries:
        write_entry(item, by_id, labels)
    write_glossary(glossary)
    write_figures(entries)
    print(f"build_site : {len(entries)} fiches, {len(glossary)} termes de glossaire.")


if __name__ == "__main__":
    main()
