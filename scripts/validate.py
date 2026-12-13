#!/usr/bin/env python3
"""Valide data/*.yml contre schema/entry.schema.json et schema/vocabulary.yml.

Vérifie aussi que les ids sont uniques, que « kind » correspond au fichier,
et que les références « related » pointent vers des ids existants.
Valide enfin data/glossary.yml (schema/glossary.schema.json) : renvois
« see_also » existants, et un terme par valeur de tasks, heritage_types et
modalities, qui sert de libellé sur le site.
Usage : python scripts/validate.py   (code de sortie 1 en cas d'erreur)
"""
import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
FILES = {
    "articles.yml": "article",
    "methods.yml": "method",
    "datasets.yml": "dataset",
    "benchmarks.yml": "benchmark",
    "projects.yml": "project",
}
VOCAB_FIELDS = {
    "tasks": "tasks",
    "heritage_types": "heritage_types",
    "modalities": "modalities",
    "source": "sources",
    "status": "statuses",
}


GLOSSARY_VOCAB = ("tasks", "heritage_types", "modalities")


def check_glossary(vocab: dict) -> list[str]:
    path = ROOT / "data/glossary.yml"
    if not path.exists():
        return ["glossary.yml: fichier manquant"]
    schema = json.loads((ROOT / "schema/glossary.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    terms = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    if not isinstance(terms, list):
        return ["glossary.yml: le fichier doit contenir une liste"]

    errors, ids, labelled = [], set(), {}
    for i, term in enumerate(terms):
        where = f"glossary.yml[{i}] ({term.get('id', '?') if isinstance(term, dict) else '?'})"
        if not isinstance(term, dict):
            errors.append(f"{where}: l'entrée doit être un objet")
            continue
        for err in validator.iter_errors(term):
            loc = "/".join(str(p) for p in err.absolute_path) or "(racine)"
            errors.append(f"{where}: {loc}: {err.message}")
        if term.get("id") in ids:
            errors.append(f"{where}: id déjà utilisé")
        ids.add(term.get("id"))
        for ref in term.get("vocab", []):
            field, _, value = ref.partition(":")
            if field in vocab and value not in vocab[field]:
                errors.append(f"{where}: vocab: {value!r} absent de {field} dans schema/vocabulary.yml")
            if ref in labelled:
                errors.append(f"{where}: vocab: {ref!r} déjà libellé par {labelled[ref]!r}")
            labelled[ref] = term.get("id")
    for i, term in enumerate(terms):
        if isinstance(term, dict):
            for ref in term.get("see_also", []):
                if ref not in ids:
                    errors.append(f"glossary.yml[{i}] ({term.get('id')}): see_also: id inconnu {ref!r}")
    for field in GLOSSARY_VOCAB:
        for value in vocab[field]:
            if f"{field}:{value}" not in labelled:
                errors.append(f"glossary.yml: aucun terme pour {field}:{value} (ajouter « vocab: [{field}:{value}] » à un terme)")
    return errors


def main() -> int:
    schema = json.loads((ROOT / "schema/entry.schema.json").read_text(encoding="utf-8"))
    vocab = yaml.safe_load((ROOT / "schema/vocabulary.yml").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())

    errors, ids, entries = [], {}, []
    for name, kind in FILES.items():
        path = ROOT / "data" / name
        if not path.exists():
            errors.append(f"{name}: fichier manquant")
            continue
        items = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        if not isinstance(items, list):
            errors.append(f"{name}: le fichier doit contenir une liste")
            continue
        for i, item in enumerate(items):
            where = f"{name}[{i}] ({item.get('id', '?') if isinstance(item, dict) else '?'})"
            if not isinstance(item, dict):
                errors.append(f"{where}: l'entrée doit être un objet")
                continue
            item = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in item.items()}
            for err in validator.iter_errors(item):
                loc = "/".join(str(p) for p in err.absolute_path) or "(racine)"
                errors.append(f"{where}: {loc}: {err.message}")
            if item.get("kind") != kind:
                errors.append(f"{where}: kind={item.get('kind')!r} alors que {name} attend {kind!r}")
            for field, vocab_key in VOCAB_FIELDS.items():
                values = item.get(field, [])
                for v in values if isinstance(values, list) else [values]:
                    if v not in vocab[vocab_key]:
                        errors.append(f"{where}: {field}: {v!r} absent de schema/vocabulary.yml")
            if "id" in item:
                if item["id"] in ids:
                    errors.append(f"{where}: id déjà utilisé dans {ids[item['id']]}")
                ids[item["id"]] = name
            entries.append((where, item))

    for where, item in entries:
        for ref in item.get("related", []):
            if ref not in ids:
                errors.append(f"{where}: related: id inconnu {ref!r}")

    errors += check_glossary(vocab)

    for e in errors:
        print(f"ERREUR {e}")
    print(f"{len(entries)} entrées lues, {len(errors)} erreur(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
