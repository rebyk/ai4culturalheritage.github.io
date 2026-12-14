# IA et patrimoine culturel

Site d'état de l'art ouvert sur l'intelligence artificielle appliquée au patrimoine culturel :
fiches d'articles, méthodes, jeux de données, benchmarks et projets, glossaire, tutoriels et
notebooks Jupyter. Publié sur <https://rebyk.github.io/ai4culturalheritage.github.io/>.

Le site est construit avec [Quarto](https://quarto.org) à partir des données YAML de `data/`,
mises à jour chaque semaine par une collecte automatique relue avant fusion.

## Organisation

```
.
├── _quarto.yml                # Configuration du site (menus, thème, recherche)
├── index.qmd                  # Accueil : chiffres clés et derniers ajouts
├── etat-de-l-art/             # Pages de liste par type (les fiches y sont générées)
├── glossaire.qmd              # Page du glossaire (contenu généré depuis data/glossary.yml)
├── tutoriels/                 # Tutoriels rédigés en .qmd
├── notebooks/                 # Notebooks Jupyter, publiés avec leurs sorties
├── a-propos.qmd
├── styles.css
├── data/                      # Base de l'état de l'art, une liste YAML par type
│   ├── articles.yml, methods.yml, datasets.yml, benchmarks.yml, projects.yml
│   └── glossary.yml           # Glossaire ; libellés français du vocabulaire contrôlé
├── schema/
│   ├── entry.schema.json      # Schéma JSON commun à toutes les entrées
│   ├── glossary.schema.json   # Schéma des termes du glossaire
│   └── vocabulary.yml         # Valeurs autorisées : tâches, types de patrimoine, modalités…
├── scripts/
│   ├── validate.py            # Vérifie data/ contre les schémas et le vocabulaire
│   ├── build_site.py          # Génère les fiches, le glossaire et les chiffres pour Quarto
│   ├── collect.py             # Collecte automatique des nouveautés (sources ouvertes)
│   ├── collect_config.yml     # Requêtes, filtre de pertinence et règles de classement
│   └── requirements.txt
├── tests/                     # Tests hors ligne (collecte, génération du site)
└── .github/workflows/
    ├── validate-data.yml      # Validation + tests à chaque push ou PR touchant data/ ou scripts/
    ├── collect.yml            # Collecte hebdomadaire qui ouvre une PR à relire
    └── publish.yml            # Construction du site et publication sur GitHub Pages
```

## Le site

`scripts/build_site.py` lit `data/*.yml` et écrit, dans des fichiers ignorés par git :

- une fiche par entrée dans `etat-de-l-art/<type>/<id>.qmd` (les entrées `rejected` sont exclues,
  les entrées `to_review` portent un avertissement « À relire ») ;
- le corps du glossaire (`_generated/glossaire.md`) et les chiffres de l'accueil (`_generated/chiffres.md`).

Les pages de liste (`etat-de-l-art/*.qmd`, accueil) utilisent les *listings* de Quarto : tableaux
triables, filtre texte et catégories par tâche et type de patrimoine. Les catégories et les liens
du vocabulaire contrôlé affichent le terme français du glossaire (clé `vocab` de `glossary.yml`) ;
la validation exige un terme pour chaque valeur de `tasks`, `heritage_types` et `modalities`.

Voir le site en local (après avoir [installé Quarto](https://quarto.org/docs/get-started/)) :

```bash
pip install -r scripts/requirements.txt
python scripts/build_site.py   # à relancer après chaque modification de data/
quarto preview
```

**Notebooks** : ils ne sont pas exécutés pendant la construction du site ; Quarto affiche les
sorties enregistrées dans le `.ipynb`. Exécutez donc un notebook en local (ou dans Colab) et
enregistrez-le avec ses sorties avant de le committer. Ajoutez en tête une cellule *Raw* avec
`title` et `description` (front matter YAML) et le bouton « Ouvrir dans Colab ».

**Publication** : le workflow `publish.yml` construit le site à chaque push sur `main` (dont la
fusion des PR de collecte) et le publie sur GitHub Pages ; sur une PR, il vérifie seulement que le
site se construit. Prérequis : Settings > Pages > Build and deployment > Source = « GitHub Actions ».

## Données de l'état de l'art

Chaque entrée (article, méthode, dataset, benchmark ou projet) suit le même schéma :
`id`, `kind`, `title`, `year`, `tasks`, `heritage_types`, `links`, `added`, `source`, `status`,
plus des champs optionnels (`authors`, `venue`, `summary`, `modalities`, `related`…) et un bloc
propre à son type (`dataset`, `benchmark`, `method` ou `project`).

- `status: to_review` marque une entrée ajoutée automatiquement ou à compléter ; `validated` une entrée vérifiée.
- `related` relie les entrées entre elles (un article, son dataset et le benchmark associé).
- Pour ajouter une tâche ou un type de patrimoine, l'ajouter d'abord à `schema/vocabulary.yml`.

Le glossaire (`data/glossary.yml`) est validé lui aussi.

Valider localement :

```bash
pip install -r scripts/requirements.txt
python scripts/validate.py
```

## Collecte automatique

Chaque lundi, le workflow `collect.yml` lance `scripts/collect.py`, qui interroge arXiv, OpenAlex,
Semantic Scholar, Hugging Face (articles, datasets, modèles) et Zenodo (datasets) sur les 8 derniers
jours. Il garde les résultats qui parlent à la fois de patrimoine et d'IA, écarte ceux déjà présents
dans `data/` (par DOI, identifiant arXiv, URL ou titre), les classe avec le vocabulaire contrôlé,
puis les ajoute en `to_review`. Le workflow ouvre une PR sur la branche `collecte/auto` ; si la PR
précédente n'est pas encore fusionnée, les nouveautés s'y ajoutent.

Relire une PR de collecte : corriger chaque entrée puis la passer en `validated`, ou la passer en
`rejected`. Les entrées `rejected` restent dans les fichiers pour ne pas être reproposées.

- Lancer à la main : onglet Actions > « Collecte hebdomadaire » > Run workflow (fenêtre en jours réglable).
- En local : `python scripts/collect.py --days 30 --dry-run`.
- Régler les requêtes et le classement : `scripts/collect_config.yml`.
- Clés facultatives (secrets du dépôt) : `OPENALEX_API_KEY`, `S2_API_KEY`. Sans clé, Semantic Scholar
  refuse le plus souvent les appels venant de GitHub Actions (erreur 429).
- Prérequis : Settings > Actions > General > « Allow GitHub Actions to create and approve pull requests ».
- Papers with Code a fermé en juillet 2025 ; ses pages renvoient vers Hugging Face, déjà interrogé.

## Contribuer

Le tutoriel [Contribuer à la base](tutoriels/contribuer-a-la-base.qmd) explique comment ajouter une
fiche, relire une PR de collecte ou proposer un terme de glossaire. Toute modification passe par une
pull request, validée automatiquement.
