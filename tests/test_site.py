"""Tests de scripts/build_site.py et de la validation du glossaire.

Lancer : python -m pytest tests/
"""
import shutil
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_site  # noqa: E402
import validate  # noqa: E402


def make_site(tmp_path, monkeypatch):
    shutil.copytree(ROOT / "data", tmp_path / "data")
    shutil.copytree(ROOT / "schema", tmp_path / "schema")
    monkeypatch.setattr(build_site, "DATA", tmp_path / "data")
    monkeypatch.setattr(build_site, "OUT", tmp_path / "etat-de-l-art")
    monkeypatch.setattr(build_site, "GENERATED", tmp_path / "_generated")
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    return tmp_path


def read_front(path):
    text = path.read_text(encoding="utf-8")
    return yaml.safe_load(text.split("---\n")[1]), text


def test_fiches_glossaire_et_rejets(tmp_path, monkeypatch):
    site = make_site(tmp_path, monkeypatch)
    articles = yaml.safe_load((site / "data/articles.yml").read_text(encoding="utf-8"))
    articles.append({**articles[0], "id": "rejete", "title": "Hors sujet", "status": "rejected", "related": []})
    (site / "data/articles.yml").write_text(yaml.safe_dump(articles, allow_unicode=True), encoding="utf-8")
    (site / "etat-de-l-art/articles").mkdir(parents=True)
    (site / "etat-de-l-art/articles/ancienne.qmd").write_text("obsolète")

    build_site.main()

    fiches = {p.name for p in (site / "etat-de-l-art/articles").iterdir()}
    assert "artemis-2021.qmd" in fiches
    assert "rejete.qmd" not in fiches  # entrée rejetée exclue
    assert "ancienne.qmd" not in fiches  # anciennes fiches générées nettoyées
    meta, text = read_front(site / "etat-de-l-art/articles/artemis-2021.qmd")
    assert meta["annee"] == 2021 and meta["statut"] == "Validé"
    assert meta["premier-auteur"] == "Panos Achlioptas"
    assert "Légendage d'images" in meta["categories"]  # libellé tiré du glossaire
    assert "](../../glossaire.qmd#legendage)" in text
    assert "](https://arxiv.org/abs/2101.07396)" in text
    assert "](../datasets/artemis-dataset.qmd)" in text

    _, bench = read_front(site / "etat-de-l-art/benchmarks/imet-2019-challenge.qmd")
    assert "callout-warning" in bench  # entrée à relire signalée

    glossary = (site / "_generated/glossaire.md").read_text(encoding="utf-8")
    assert "### Œuvres d'art {#oeuvres-art}" in glossary
    assert glossary.index("## O {#lettre-o}") < glossary.index("Œuvres d'art")
    n_articles = len(fiches)
    chiffres = (site / "_generated/chiffres.md").read_text(encoding="utf-8")
    assert f"**{n_articles}** {'articles' if n_articles > 1 else 'article'}]" in chiffres


def test_markdown_echappe():
    assert build_site.md("a*b [c] |d|") == r"a\*b \[c\] \|d\|"


def test_glossaire_exige_un_terme_par_valeur(tmp_path, monkeypatch):
    site = make_site(tmp_path, monkeypatch)
    vocab = yaml.safe_load((site / "schema/vocabulary.yml").read_text(encoding="utf-8"))
    assert validate.check_glossary(vocab) == []

    vocab["tasks"].append("nouvelle-tache")
    errors = validate.check_glossary(vocab)
    assert any("tasks:nouvelle-tache" in e for e in errors)

    terms = yaml.safe_load((site / "data/glossary.yml").read_text(encoding="utf-8"))
    terms[0]["see_also"] = ["inexistant"]
    (site / "data/glossary.yml").write_text(yaml.safe_dump(terms, allow_unicode=True), encoding="utf-8")
    assert any("see_also: id inconnu 'inexistant'" in e for e in validate.check_glossary(vocab))
