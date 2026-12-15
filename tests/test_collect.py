"""Tests hors ligne de scripts/collect.py : les API sont simulées par des réponses figées.

Lancer : python -m pytest tests/
"""
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import collect  # noqa: E402
import validate  # noqa: E402

TODAY = dt.date.today()
RECENT = (TODAY - dt.timedelta(days=2)).isoformat()
OLD = (TODAY - dt.timedelta(days=400)).isoformat()

ARXIV_XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2612.01234v2</id>
    <published>{RECENT}T10:00:00Z</published>
    <title>A Transformer for Handwritten Text Recognition
      in Medieval Manuscripts</title>
    <summary>We present a deep learning model for handwritten text recognition of medieval
      manuscripts. It reaches state-of-the-art results. A third sentence.</summary>
    <author><name>Ada Lovelace</name></author>
    <arxiv:doi>10.1234/example.1</arxiv:doi>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2612.09999v1</id>
    <published>{RECENT}T10:00:00Z</published>
    <title>Deep learning for galaxy morphology</title>
    <summary>A neural network classifies galaxies.</summary>
    <author><name>Someone</name></author>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2101.07396v1</id>
    <published>{RECENT}T10:00:00Z</published>
    <title>ArtEmis: Affective Language for Visual Art</title>
    <summary>Deep learning on artwork paintings and emotion.</summary>
  </entry>
</feed>"""

OPENALEX = {"results": [
    {   # même article que l'entrée arXiv (par le DOI) : doit être fusionné
        "doi": "https://doi.org/10.1234/example.1", "title": "A Transformer for Handwritten Text Recognition in Medieval Manuscripts",
        "publication_date": RECENT, "authorships": [{"author": {"display_name": "Ada Lovelace"},
                                                    "institutions": [{"display_name": "University of London"}]}],
        "primary_location": {"landing_page_url": "https://journal.example/paper1", "source": {"display_name": "Journal of Digital Humanities"}},
        "abstract_inverted_index": {"Deep": [0], "learning": [1], "for": [2], "manuscripts.": [3]},
    },
    {
        "doi": "https://doi.org/10.5555/pc.2", "title": "Point cloud segmentation of heritage buildings with neural networks",
        "publication_date": RECENT, "authorships": [],
        "primary_location": {"landing_page_url": None, "source": None},
        "abstract_inverted_index": {"We": [0], "segment": [1], "historic": [2], "building": [3], "point": [4], "clouds.": [5]},
    },
]}

S2 = {"data": [{
    "title": "A benchmark for OCR on historical newspapers", "abstract": "We release a dataset and benchmark for OCR of historical newspaper archives with transformers.",
    "authors": [{"name": f"Author {i}"} for i in range(12)], "venue": "ICDAR",
    "externalIds": {"ArXiv": "2612.05555"}, "url": "https://www.semanticscholar.org/paper/x",
    "publicationDate": RECENT, "year": TODAY.year,
}, {
    "title": "Old paper on museum deep learning", "abstract": "museum deep learning classification",
    "authors": [], "externalIds": {"DOI": "10.1/old"}, "url": "https://s2/old", "publicationDate": OLD, "year": 2020,
}]}

HF_PAPERS = [{"paper": {"id": "2612.01234", "title": "A Transformer for Handwritten Text Recognition in Medieval Manuscripts",
                        "summary": "x", "authors": [{"name": "Ada Lovelace"}], "publishedAt": RECENT + "T00:00:00.000Z"}}]
HF_DATASETS = [{"id": "someorg/museum-objects-captions", "createdAt": RECENT + "T00:00:00.000Z",
                "description": "Captions for museum objects images.", "tags": ["license:cc-by-4.0", "image-to-text"],
                "cardData": {"license": "cc-by-4.0"}}]
HF_MODELS = [{"id": "someorg/htr-medieval-manuscript", "createdAt": RECENT + "T00:00:00.000Z", "pipeline_tag": "image-to-text",
              "tags": ["htr"], "cardData": {"base_model": "microsoft/trocr-base-handwritten"}}]
ZENODO = {"hits": {"hits": [{
    "doi": "10.5281/zenodo.123", "created": RECENT + "T00:00:00+00:00", "links": {"self_html": "https://zenodo.org/records/123"},
    "metadata": {"title": "Ground truth for HTR of archival records", "publication_date": RECENT,
                 "description": "<p>Training data for handwritten text recognition of <b>archive</b> registers.</p>",
                 "creators": [{"name": "Doe, Jane"}], "license": {"id": "cc-by-4.0"}},
}]}}


# Notice OpenAlex d'une publication cherchée par DOI (complément d'affiliation).
WORK = {"authorships": [{"author": {"display_name": "X"}, "institutions": [],
                         "raw_affiliation_strings": ["Stanford University, CA, USA"]}]}


def fake_http_get(url, headers=None, pause=1.0, tries=4):
    if "arxiv.org" in url:
        return ARXIV_XML.encode()
    table = [("/works/doi:", WORK), ("openalex", OPENALEX), ("semanticscholar", S2), ("papers/search", HF_PAPERS),
             ("api/datasets", HF_DATASETS), ("api/models", HF_MODELS), ("zenodo", ZENODO)]
    for marker, payload in table:
        if marker in url:
            return json.dumps(payload).encode()
    raise AssertionError(url)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for d in ("data", "schema", "scripts"):
        shutil.copytree(ROOT / d, tmp_path / d)
    # Les tests partent d'entrées sans affiliation, quel que soit l'état de data/.
    for f in (tmp_path / "data").glob("*.yml"):
        lines = f.read_text(encoding="utf-8").split("\n")
        f.write_text("\n".join(ln for ln in lines if not ln.startswith("  affiliation:")), encoding="utf-8")
    monkeypatch.setattr(collect, "DATA", tmp_path / "data")
    monkeypatch.setattr(collect, "ROOT", tmp_path)
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    monkeypatch.setattr(collect, "http_get", fake_http_get)
    cfg = yaml.safe_load((tmp_path / "scripts/collect_config.yml").read_text())
    cfg["queries"], cfg["hf_search"] = ["q"], ["q"]
    (tmp_path / "scripts/collect_config.yml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
    return tmp_path


def run(repo, monkeypatch, *extra):
    monkeypatch.setattr(sys, "argv", ["collect.py", "--config", str(repo / "scripts/collect_config.yml"),
                                      "--report", str(repo / "report.md"), *extra])
    return collect.main()


def all_entries(repo):
    out = {}
    for name in collect.FILES.values():
        for e in yaml.safe_load((repo / "data" / name).read_text()) or []:
            out[e["id"]] = e
    return out


def test_collecte_complete(repo, monkeypatch):
    before = set(all_entries(repo))
    assert run(repo, monkeypatch) == 0
    entries = all_entries(repo)
    new = {k: v for k, v in entries.items() if k not in before}
    titles = {e["title"] for e in new.values()}

    # Fusion arXiv + OpenAlex + HF papers en une seule entrée.
    htr = [e for e in new.values() if e["title"].startswith("A Transformer for Handwritten")]
    assert len(htr) == 1
    assert htr[0]["links"]["arxiv"] == "2612.01234" and htr[0]["links"]["doi"] == "10.1234/example.1"
    assert "ocr-htr" in htr[0]["tasks"] and "manuscripts" in htr[0]["heritage_types"]
    assert htr[0]["status"] == "to_review" and htr[0]["source"] == "arxiv"

    # Hors sujet, déjà présent (ArtEmis) et trop ancien : écartés.
    assert "Deep learning for galaxy morphology" not in titles
    assert not any(t.startswith("ArtEmis") for t in titles)
    assert "Old paper on museum deep learning" not in titles

    # Indice benchmark/dataset, auteurs tronqués.
    bench = next(e for e in new.values() if e["title"].startswith("A benchmark for OCR"))
    assert "benchmarks.yml" in bench["notes"] and bench["authors"][-1] == "et al."

    # Affiliation du premier auteur : reprise d'OpenAlex à la fusion, et complétée
    # après coup pour l'entrée existante ArtEmis (recherche par DOI arXiv).
    assert htr[0]["affiliation"] == "University of London"
    assert entries["artemis-2021"]["affiliation"] == "Stanford University, CA, USA"
    assert "# Articles scientifiques" in (repo / "data/articles.yml").read_text()  # commentaires conservés
    assert "Affiliation du premier auteur complétée" in (repo / "report.md").read_text()

    kinds = {e["kind"] for e in new.values()}
    assert {"article", "dataset", "method"} <= kinds
    assert validate.main() == 0
    assert "nouvelle(s) entrée(s)" in (repo / "report.md").read_text()


def test_deuxieme_passage_n_ajoute_rien(repo, monkeypatch):
    run(repo, monkeypatch)
    count = len(all_entries(repo))
    run(repo, monkeypatch)
    assert len(all_entries(repo)) == count
    assert "Aucune nouvelle entrée" in (repo / "report.md").read_text()


def test_source_en_panne(repo, monkeypatch):
    def broken(url, **kw):
        if "zenodo" in url:
            raise OSError("panne")
        return fake_http_get(url)
    monkeypatch.setattr(collect, "http_get", broken)
    assert run(repo, monkeypatch) == 0
    assert "zenodo" in (repo / "report.md").read_text().split("Erreurs de source")[1]


def test_dry_run_n_ecrit_rien(repo, monkeypatch):
    before = (repo / "data/articles.yml").read_text()
    run(repo, monkeypatch, "--dry-run")
    assert (repo / "data/articles.yml").read_text() == before


def test_mots_courts_en_mot_entier():
    rx = collect.compile_keywords(["ner", "archaeolog"])
    assert rx.search("ner models") and not rx.search("nerf rendering")
    assert rx.search("archaeological sites")
