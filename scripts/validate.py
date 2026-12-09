#!/usr/bin/env python3
"""Valide data/*.yml contre schema/entry.schema.json et schema/vocabulary.yml.

Vérifie aussi que les ids sont uniques, que « kind » correspond au fichier,
et que les références « related » pointent vers des ids existants.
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

    for e in errors:
        print(f"ERREUR {e}")
    print(f"{len(entries)} entrées lues, {len(errors)} erreur(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
