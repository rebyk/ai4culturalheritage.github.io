#!/usr/bin/env python3
"""Collecte automatique de nouvelles entrées pour l'état de l'art.

Interroge des sources ouvertes (arXiv, OpenAlex, Semantic Scholar, Hugging Face,
Zenodo), garde ce qui relève de l'IA appliquée au patrimoine culturel, écarte ce
qui est déjà dans data/*.yml (y compris les entrées « rejected »), classe chaque
résultat avec le vocabulaire contrôlé, puis ajoute les nouvelles entrées en
« to_review » à la fin des fichiers data/*.yml.

Les requêtes, le filtre de pertinence et les règles de classification sont dans
scripts/collect_config.yml.

Usage :
  python scripts/collect.py                    # 8 derniers jours, toutes sources
  python scripts/collect.py --days 30 --dry-run
  python scripts/collect.py --sources arxiv,zenodo --report /tmp/rapport.md

Clés facultatives (variables d'environnement) : OPENALEX_API_KEY, S2_API_KEY.
Sans elles, les deux API fonctionnent avec des quotas plus bas.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
FILES = {
    "article": "articles.yml",
    "method": "methods.yml",
    "dataset": "datasets.yml",
    "benchmark": "benchmarks.yml",
    "project": "projects.yml",
}
USER_AGENT = "ai4culturalheritage-collector/1.0 (+https://github.com/rebyk/ai4culturalheritage.github.io)"
ARXIV_ID = re.compile(r"^\d{4}\.\d{4,5}$")
FIELD_ORDER = [
    "id", "kind", "title", "year", "authors", "affiliation", "venue", "summary", "tasks",
    "heritage_types", "modalities", "links", "license", "dataset", "method",
    "added", "source", "status", "notes",
]


# --------------------------------------------------------------------------- HTTP

def http_get(url: str, headers: dict | None = None, pause: float = 1.0, tries: int = 4) -> bytes:
    """GET avec reprise sur 429 et 5xx. Fait une pause après chaque appel."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read()
            time.sleep(pause)
            return body
        except urllib.error.HTTPError as err:
            if err.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                wait = int(err.headers.get("Retry-After") or 0) or 5 * 2 ** attempt
                time.sleep(min(wait, 60))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < tries - 1:
                time.sleep(5 * 2 ** attempt)
                continue
            raise
    raise RuntimeError("unreachable")


def get_json(url: str, **kw):
    return json.loads(http_get(url, **kw).decode("utf-8"))


# ------------------------------------------------------------------ Texte et mots-clés

def compile_keywords(words: list[str]) -> re.Pattern:
    """Mots courts (≤ 4 car.) : mot entier, pluriel en s toléré. Sinon : début de mot."""
    parts = []
    for w in words:
        w = w.lower().strip()
        esc = re.escape(w)
        parts.append(rf"\b{esc}s?\b" if len(w) <= 4 else rf"\b{esc}")
    return re.compile("|".join(parts))


def clean_text(text: str | None) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def short_summary(text: str, limit: int = 400) -> str:
    """Deux premières phrases du résumé d'origine, tronquées à `limit` caractères."""
    sentences = re.split(r"(?<=[.!?])\s+", clean_text(text))
    out = " ".join(sentences[:2]).strip()
    if len(out) > limit:
        out = out[: limit - 1].rsplit(" ", 1)[0] + "…"
    return out


def norm_title(title: str) -> str:
    t = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def slugify(title: str, year: int, words: int = 6) -> str:
    stop = {"a", "an", "the", "of", "for", "and", "in", "on", "to", "with", "from", "by", "using", "via", "towards"}
    tokens = [w for w in norm_title(title).split() if w not in stop][:words]
    return "-".join(tokens + [str(year)]) or f"entry-{year}"


def norm_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi.strip(), flags=re.I)
    return doi if doi.startswith("10.") else None


def arxiv_from_doi(doi: str | None) -> str | None:
    m = re.match(r"10\.48550/arxiv\.(\d{4}\.\d{4,5})", doi or "", re.I)
    return m.group(1) if m else None


def parse_date(value: str | None) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value[:10])
    except ValueError:
        return None


def candidate(kind, title, date, source, *, authors=None, venue=None, abstract="",
              links=None, license=None, extra=None, tags=None, affiliation=None) -> dict | None:
    title = clean_text(title)
    if not title or date is None:
        return None
    links = {k: v for k, v in (links or {}).items() if v}
    if links.get("arxiv") and not ARXIV_ID.match(links["arxiv"]):
        links.pop("arxiv")
    if not links:
        return None
    return {
        "kind": kind, "title": title, "year": date.year, "date": date, "source": source,
        "authors": [a for a in (authors or []) if a], "venue": venue, "abstract": clean_text(abstract),
        "links": links, "license": license, "extra": extra or {}, "tags": tags or [],
        "affiliation": clean_text(affiliation) or None,
    }


# ------------------------------------------------------------------------- Sources

def arxiv_search(query: str, since: dt.date, cfg: dict) -> list[dict]:
    terms = " AND ".join(f"all:{w}" for w in query.split())
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode({
        "search_query": terms, "sortBy": "submittedDate", "sortOrder": "descending",
        "max_results": cfg["per_query"],
    })
    ns = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    root = ET.fromstring(http_get(url, pause=3.0))
    out = []
    for e in root.findall("a:entry", ns):
        date = parse_date(e.findtext("a:published", "", ns))
        if date is None or date < since:
            continue
        arxiv_id = re.sub(r"v\d+$", "", e.findtext("a:id", "", ns).rsplit("/abs/", 1)[-1])
        out.append(candidate(
            "article", e.findtext("a:title", "", ns), date, "arxiv",
            authors=[a.findtext("a:name", "", ns) for a in e.findall("a:author", ns)],
            venue="arXiv", abstract=e.findtext("a:summary", "", ns),
            links={"arxiv": arxiv_id, "doi": norm_doi(e.findtext("arxiv:doi", "", ns))},
        ))
    return out


def openalex_search(query: str, since: dt.date, cfg: dict) -> list[dict]:
    params = {
        "search": query,
        "filter": f"from_publication_date:{since.isoformat()},type:article|preprint",
        "sort": "publication_date:desc",
        "per_page": cfg["per_query"],
        "select": "doi,title,publication_date,authorships,primary_location,abstract_inverted_index",
    }
    if os.environ.get("OPENALEX_API_KEY"):
        params["api_key"] = os.environ["OPENALEX_API_KEY"]
    data = get_json("https://api.openalex.org/works?" + urllib.parse.urlencode(params), pause=0.5)
    out = []
    for w in data.get("results", []):
        inv = w.get("abstract_inverted_index") or {}
        words = sorted((pos, word) for word, positions in inv.items() for pos in positions)
        loc = w.get("primary_location") or {}
        doi = norm_doi(w.get("doi"))
        landing = loc.get("landing_page_url") or ""
        out.append(candidate(
            "article", w.get("title"), parse_date(w.get("publication_date")), "openalex",
            authors=[(a.get("author") or {}).get("display_name") for a in w.get("authorships", [])],
            affiliation=first_affiliation(w.get("authorships")),
            venue=((loc.get("source") or {}).get("display_name")),
            abstract=" ".join(word for _, word in words),
            links={"doi": doi, "arxiv": arxiv_from_doi(doi),
                   "paper": landing if landing.startswith("http") else None},
        ))
    return out


def first_affiliation(authorships: list | None) -> str | None:
    """Affiliation principale du premier auteur d'une notice OpenAlex."""
    if not authorships:
        return None
    first = authorships[0] or {}
    institutions = [i.get("display_name") for i in first.get("institutions") or [] if i.get("display_name")]
    if institutions:
        return institutions[0]
    raw = [r for r in first.get("raw_affiliation_strings") or [] if r]
    return raw[0] if raw else None


def openalex_affiliation(links: dict) -> str | None:
    """Cherche dans OpenAlex l'affiliation du premier auteur d'une publication (par DOI ou arXiv)."""
    doi = links.get("doi") or (f"10.48550/arxiv.{links['arxiv']}" if links.get("arxiv") else None)
    if not doi:
        return None
    params = {"select": "authorships"}
    if os.environ.get("OPENALEX_API_KEY"):
        params["api_key"] = os.environ["OPENALEX_API_KEY"]
    url = (f"https://api.openalex.org/works/doi:{urllib.parse.quote(doi.lower(), safe='/.')}?"
           + urllib.parse.urlencode(params))
    try:
        work = get_json(url, pause=0.2)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:  # publication inconnue d'OpenAlex
            return None
        raise
    return first_affiliation(work.get("authorships"))


def semantic_scholar_search(query: str, since: dt.date, cfg: dict) -> list[dict]:
    params = {
        "query": query, "limit": cfg["per_query"],
        "publicationDateOrYear": f"{since.isoformat()}:",
        "fields": "title,abstract,authors,venue,externalIds,url,publicationDate,year",
    }
    headers = {"x-api-key": os.environ["S2_API_KEY"]} if os.environ.get("S2_API_KEY") else None
    data = get_json("https://api.semanticscholar.org/graph/v1/paper/search?" + urllib.parse.urlencode(params),
                    headers=headers, pause=1.5 if headers else 3.5)
    out = []
    for p in data.get("data") or []:
        ext = p.get("externalIds") or {}
        date = parse_date(p.get("publicationDate")) or (dt.date(p["year"], 1, 1) if p.get("year") else None)
        if date is None or date < since:
            continue
        out.append(candidate(
            "article", p.get("title"), date, "semantic-scholar",
            authors=[a.get("name") for a in p.get("authors") or []],
            venue=p.get("venue") or None, abstract=p.get("abstract") or "",
            links={"doi": norm_doi(ext.get("DOI")), "arxiv": ext.get("ArXiv"), "paper": p.get("url")},
        ))
    return out


def hf_papers_search(query: str, since: dt.date, cfg: dict) -> list[dict]:
    data = get_json("https://huggingface.co/api/papers/search?" + urllib.parse.urlencode({"q": query}), pause=1.0)
    out = []
    for item in (data or [])[: cfg["per_query"]]:
        p = item.get("paper", item)
        date = parse_date(p.get("publishedAt"))
        if date is None or date < since:
            continue
        out.append(candidate(
            "article", p.get("title"), date, "hugging-face",
            authors=[a.get("name") for a in p.get("authors") or []],
            venue="arXiv", abstract=p.get("summary") or "",
            links={"arxiv": p.get("id"), "paper": f"https://huggingface.co/papers/{p.get('id')}"},
        ))
    return out


def _hf_license(info: dict) -> str | None:
    lic = (info.get("cardData") or {}).get("license")
    if isinstance(lic, list):
        lic = lic[0] if lic else None
    if not lic:
        lic = next((t.split(":", 1)[1] for t in info.get("tags", []) if t.startswith("license:")), None)
    return lic


def hf_hub_search(kind: str, query: str, since: dt.date, cfg: dict) -> list[dict]:
    endpoint = "datasets" if kind == "dataset" else "models"
    params = {"search": query, "sort": "createdAt", "direction": -1, "limit": cfg["per_query"], "full": "true"}
    data = get_json(f"https://huggingface.co/api/{endpoint}?" + urllib.parse.urlencode(params), pause=1.0)
    out = []
    for info in data or []:
        date = parse_date(info.get("createdAt"))
        if date is None or date < since:
            continue
        repo = info.get("id", "")
        url = f"https://huggingface.co/{'datasets/' if kind == 'dataset' else ''}{repo}"
        card = info.get("cardData") or {}
        pretty = (card.get("pretty_name") or repo.split("/")[-1].replace("_", " ").replace("-", " "))
        extra = {}
        base = card.get("base_model")
        if kind == "method":
            extra = {"method": {"base_model": base if isinstance(base, str) else (base or [None])[0]}}
        out.append(candidate(
            kind, pretty, date, "hugging-face",
            authors=[repo.split("/")[0]] if "/" in repo else [],
            venue="Hugging Face Hub", abstract=info.get("description") or "",
            links={"data" if kind == "dataset" else "code": url, "website": url},
            license=_hf_license(info), extra=extra,
            tags=[repo, info.get("pipeline_tag") or ""] + [t for t in info.get("tags", []) if ":" not in t],
        ))
    return out


def zenodo_search(query: str, since: dt.date, cfg: dict) -> list[dict]:
    params = {"q": query, "type": "dataset", "sort": "mostrecent", "size": cfg["per_query"]}
    data = get_json("https://zenodo.org/api/records?" + urllib.parse.urlencode(params), pause=1.0)
    out = []
    for r in (data.get("hits") or {}).get("hits", []):
        md = r.get("metadata") or {}
        created = parse_date(r.get("created"))
        if created is None or created < since:
            continue
        date = parse_date(md.get("publication_date")) or created
        out.append(candidate(
            "dataset", md.get("title"), date, "zenodo",
            authors=[c.get("name") for c in md.get("creators") or []],
            affiliation=((md.get("creators") or [{}])[0] or {}).get("affiliation"),
            venue="Zenodo", abstract=md.get("description") or "",
            links={"doi": norm_doi(r.get("doi") or md.get("doi")),
                   "data": (r.get("links") or {}).get("self_html") or (r.get("links") or {}).get("html")},
            license=(md.get("license") or {}).get("id"),
            tags=md.get("keywords") or [],
        ))
    return out


SOURCES = {
    "arxiv": [("queries", arxiv_search)],
    "openalex": [("queries", openalex_search)],
    "semantic-scholar": [("queries", semantic_scholar_search)],
    "hugging-face": [
        ("queries", hf_papers_search),
        ("hf_search", lambda q, s, c: hf_hub_search("dataset", q, s, c)),
        ("hf_search", lambda q, s, c: hf_hub_search("method", q, s, c)),
    ],
    "zenodo": [("queries", zenodo_search)],
}


# ------------------------------------------------------------- Existant et doublons

def keys_of(links: dict, title: str) -> set[str]:
    keys = {f"title:{norm_title(title)}"}
    if links.get("doi"):
        keys.add(f"doi:{links['doi'].lower()}")
    if links.get("arxiv"):
        keys.add(f"arxiv:{links['arxiv']}")
    for k in ("data", "code", "website"):
        if links.get(k):
            keys.add(f"url:{links[k].rstrip('/').lower()}")
    return keys


def load_existing() -> tuple[set[str], set[str]]:
    keys, ids = set(), set()
    for name in FILES.values():
        path = DATA / name
        for item in (yaml.safe_load(path.read_text(encoding="utf-8")) or []) if path.exists() else []:
            ids.add(item.get("id"))
            keys |= keys_of(item.get("links") or {}, item.get("title", ""))
    return keys, ids


def merge_batch(cands: list[dict]) -> list[dict]:
    """Fusionne les doublons d'une même collecte (même DOI, id arXiv, URL ou titre)."""
    merged: list[dict] = []
    index: dict[str, dict] = {}
    for c in cands:
        ks = keys_of(c["links"], c["title"])
        hit = next((index[k] for k in ks if k in index), None)
        if hit is None:
            merged.append(c)
            hit = c
        else:
            for k, v in c["links"].items():
                hit["links"].setdefault(k, v)
            if len(c["abstract"]) > len(hit["abstract"]):
                hit["abstract"] = c["abstract"]
            if not hit.get("affiliation"):
                hit["affiliation"] = c.get("affiliation")
            if not hit.get("venue") or hit["venue"] == "arXiv":
                hit["venue"] = c.get("venue") or hit.get("venue")
            hit.setdefault("also", []).append(c["source"])
        for k in keys_of(hit["links"], hit["title"]):
            index[k] = hit
    return merged


# --------------------------------------------------------------------- Classement

class Classifier:
    def __init__(self, cfg: dict):
        rel = cfg["relevance"]
        self.heritage = compile_keywords(rel["heritage"])
        self.ai = compile_keywords(rel["ai"])
        self.groups = {
            g: {value: compile_keywords(words) for value, words in cfg[g].items()}
            for g in ("tasks", "heritage_types", "modalities")
        }
        self.hints = {h: compile_keywords(words) for h, words in cfg["hints"].items()}

    def classify(self, c: dict) -> dict | None:
        text = " ".join([c["title"], c["abstract"], " ".join(c["tags"])]).lower()
        if not self.heritage.search(text):
            return None
        # Ce qui vient du Hub Hugging Face relève de l'apprentissage automatique par nature.
        if c["source"] != "hugging-face" or c["kind"] == "article":
            if not self.ai.search(text):
                return None
        found = {g: [v for v, rx in rules.items() if rx.search(text)] for g, rules in self.groups.items()}
        if not found["tasks"] or not found["heritage_types"]:
            return None
        title = c["title"].lower()
        hints = [h for h, rx in self.hints.items() if rx.search(title)] if c["kind"] == "article" else []
        return {**found, "hints": hints}


def to_entry(c: dict, cls: dict, entry_id: str, today: dt.date) -> dict:
    authors = c["authors"][:10] + (["et al."] if len(c["authors"]) > 10 else [])
    notes = [f"Ajouté automatiquement depuis {c['source']}"
             + (f" (aussi trouvé via {', '.join(sorted(set(c['also'])))})" if c.get("also") else "")
             + "." + (" Résumé = début du résumé d'origine, à reformuler." if c["abstract"] else "")
             + " Vérifier le classement."]
    if "dataset" in cls["hints"]:
        notes.append("Semble présenter un dataset : créer l'entrée dans datasets.yml et la relier.")
    if "benchmark" in cls["hints"]:
        notes.append("Semble présenter un benchmark : créer l'entrée dans benchmarks.yml et la relier.")
    entry = {
        "id": entry_id, "kind": c["kind"], "title": c["title"], "year": c["year"],
        "authors": authors or None, "affiliation": c.get("affiliation") if authors else None,
        "venue": c.get("venue") or None,
        "summary": short_summary(c["abstract"]) or None,
        "tasks": cls["tasks"], "heritage_types": cls["heritage_types"],
        "modalities": cls["modalities"] or None, "links": c["links"],
        "license": c.get("license") or None, "added": today, "source": c["source"],
        "status": "to_review", "notes": " ".join(notes),
    }
    for key, value in c["extra"].items():
        value = {k: v for k, v in (value or {}).items() if v}
        if value:
            entry[key] = value
    return {k: entry[k] for k in FIELD_ORDER if entry.get(k) is not None}


# ------------------------------------------------------------------------ Écriture

class EntryDumper(yaml.SafeDumper):
    pass


def _repr_list(dumper, data):
    flow = all(isinstance(x, (str, int, float)) for x in data) and len(data) <= 12
    return dumper.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=flow)


EntryDumper.add_representer(list, _repr_list)


def dump_entry(entry: dict) -> str:
    return yaml.dump([entry], Dumper=EntryDumper, sort_keys=False, allow_unicode=True,
                     width=100, default_flow_style=False)


def append_entries(kind: str, entries: list[dict]) -> None:
    path = DATA / FILES[kind]
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    lines = [ln for ln in text.rstrip("\n").split("\n") if ln.strip() != "[]"]
    text = "\n".join(lines).rstrip("\n") + "\n"
    for e in entries:
        text += "\n" + dump_entry(e)
    path.write_text(text, encoding="utf-8")


def insert_field(kind: str, entry_id: str, key: str, value: str) -> bool:
    """Ajoute « key: value » à une entrée existante, juste après sa ligne « year »,
    sans réécrire le reste du fichier (commentaires et mise en forme conservés)."""
    path = DATA / FILES[kind]
    lines = path.read_text(encoding="utf-8").split("\n")
    try:
        start = lines.index(f"- id: {entry_id}")
    except ValueError:
        return False
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("- "):
            break
        if lines[i].startswith("  year:"):
            lines.insert(i + 1, f"  {key}: {json.dumps(value, ensure_ascii=False)}")
            path.write_text("\n".join(lines), encoding="utf-8")
            return True
    return False


def fill_affiliations(new: dict[str, list[dict]], limit: int, dry_run: bool) -> tuple[int, list[str]]:
    """Complète via OpenAlex l'affiliation du premier auteur, pour les nouvelles entrées
    puis pour les entrées existantes qui n'en ont pas encore (au plus « limit » requêtes)."""
    todo = [(kind, e, True) for kind, entries in new.items() for e in entries]
    for kind, name in FILES.items():
        path = DATA / name
        for e in (yaml.safe_load(path.read_text(encoding="utf-8")) or []) if path.exists() else []:
            if e.get("status") != "rejected":
                todo.append((kind, e, False))
    filled, errors, asked = 0, [], 0
    for kind, e, is_new in todo:
        links = e.get("links") or {}
        if e.get("affiliation") or not e.get("authors") or not (links.get("doi") or links.get("arxiv")):
            continue
        if asked >= limit:
            break
        asked += 1
        try:
            aff = openalex_affiliation(links)
        except Exception as exc:  # on n'insiste pas : une prochaine collecte réessaiera
            errors.append(f"openalex (affiliation de {e['id']}) : {type(exc).__name__}: {exc}")
            if len(errors) >= 2:
                break
            continue
        if not aff:
            continue
        if is_new:
            e["affiliation"] = aff
            filled += 1
        elif dry_run or insert_field(kind, e["id"], "affiliation", aff):
            filled += 1
    return filled, errors


# --------------------------------------------------------------------- Principal

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=8, help="Fenêtre de recherche en jours (défaut 8).")
    ap.add_argument("--sources", default=",".join(SOURCES), help="Sources séparées par des virgules.")
    ap.add_argument("--config", default=str(ROOT / "scripts/collect_config.yml"))
    ap.add_argument("--dry-run", action="store_true", help="Affiche sans écrire dans data/.")
    ap.add_argument("--report", help="Écrit un compte rendu Markdown (corps de la PR).")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    today = dt.date.today()
    since = today - dt.timedelta(days=args.days)
    wanted = [s.strip() for s in args.sources.split(",") if s.strip()]
    unknown = set(wanted) - set(SOURCES)
    if unknown:
        ap.error(f"source(s) inconnue(s) : {', '.join(sorted(unknown))}")

    stats: dict[str, dict] = {}
    errors: list[str] = []
    raw: list[dict] = []
    for source in wanted:
        stats[source] = {"résultats": 0}
        failures = 0
        for query_key, fetch in SOURCES[source]:
            for q in cfg[query_key]:
                if failures >= 2:  # source saturée ou en panne : on n'insiste pas
                    errors.append(f"{source} « {q} » : non interrogée après deux échecs consécutifs")
                    continue
                try:
                    got = [c for c in fetch(q, since, cfg) if c]
                    failures = 0
                except Exception as exc:  # une source en panne ne bloque pas les autres
                    failures += 1
                    errors.append(f"{source} « {q} » : {type(exc).__name__}: {exc}")
                    continue
                stats[source]["résultats"] += len(got)
                raw.extend(got)

    existing_keys, ids = load_existing()
    classifier = Classifier(cfg)
    per_source: dict[str, int] = {}
    new: dict[str, list[dict]] = {k: [] for k in FILES}
    skipped = {"déjà présents": 0, "hors sujet": 0, "plafond atteint": 0}
    for c in merge_batch(raw):
        if keys_of(c["links"], c["title"]) & existing_keys:
            skipped["déjà présents"] += 1
            continue
        cls = classifier.classify(c)
        if cls is None:
            skipped["hors sujet"] += 1
            continue
        if per_source.get(c["source"], 0) >= cfg["max_new_per_source"]:
            skipped["plafond atteint"] += 1
            continue
        per_source[c["source"]] = per_source.get(c["source"], 0) + 1
        base = slugify(c["title"], c["year"])
        entry_id, n = base, 2
        while entry_id in ids:
            entry_id, n = f"{base}-{n}", n + 1
        ids.add(entry_id)
        existing_keys |= keys_of(c["links"], c["title"])
        new[c["kind"]].append(to_entry(c, cls, entry_id, today))

    filled, aff_errors = 0, []
    if "openalex" in wanted:
        filled, aff_errors = fill_affiliations(new, cfg.get("max_affiliation_lookups", 60), args.dry_run)
        errors += aff_errors
        for kind, entries in new.items():
            new[kind] = [{k: e[k] for k in FIELD_ORDER if e.get(k) is not None} for e in entries]

    total = sum(len(v) for v in new.values())
    lines = [f"Collecte du {today.isoformat()} (publications depuis le {since.isoformat()}).", ""]
    lines += [f"**{total} nouvelle(s) entrée(s)** en `to_review` : "
              + ", ".join(f"{len(v)} dans `data/{FILES[k]}`" for k, v in new.items() if v) if total
              else "**Aucune nouvelle entrée.**", ""]
    lines += ["| Source | Résultats bruts | Ajoutées |", "|---|---|---|"]
    lines += [f"| {s} | {st['résultats']} | {per_source.get(s, 0)} |" for s, st in stats.items()]
    lines += ["", "Écartés : " + ", ".join(f"{v} {k}" for k, v in skipped.items()) + "."]
    if filled:
        lines += ["", f"Affiliation du premier auteur complétée via OpenAlex pour {filled} entrée(s)."]
    if total:
        lines += ["", "### Entrées ajoutées", ""]
        for kind, entries in new.items():
            for e in entries:
                link = e["links"].get("paper") or e["links"].get("data") or e["links"].get("website") or (
                    f"https://arxiv.org/abs/{e['links']['arxiv']}" if e["links"].get("arxiv")
                    else f"https://doi.org/{e['links']['doi']}" if e["links"].get("doi") else "")
                lines.append(f"- `{e['id']}` ({kind}) [{e['title']}]({link}) : "
                             f"{', '.join(e['tasks'])} / {', '.join(e['heritage_types'])}")
    if errors:
        lines += ["", "### Erreurs de source", ""] + [f"- {e}" for e in errors]
    lines += ["", "Pour relire : passer chaque entrée en `validated` (après correction) ou `rejected`. "
              "Les entrées `rejected` restent dans les fichiers pour ne pas être reproposées."]
    report = "\n".join(lines) + "\n"

    if args.dry_run:
        for kind, entries in new.items():
            for e in entries:
                print(dump_entry(e))
    else:
        for kind, entries in new.items():
            if entries:
                append_entries(kind, entries)
    if args.report:
        Path(args.report).write_text(report, encoding="utf-8")
    print(report)
    # Échec seulement si toutes les sources ont échoué.
    return 1 if errors and not raw else 0


if __name__ == "__main__":
    sys.exit(main())
