# Deep Learning for Cultural Heritage

Welcome to **Deep Learning for Cultural Heritage**, a platform dedicated to exploring how cutting-edge computer vision techniques can be applied to cultural heritage preservation and analysis. This project showcases:

- **Key Definitions and Glossary**: Understand fundamental concepts like object detection, segmentation, and OCR.
- **State-of-the-Art Papers**: Explore research and breakthroughs in the field.
- **Tutorials**: Learn through hands-on guides and code notebooks.
- **Resources**: Access curated datasets, tools, and repositories.

## Features

- **Interactive and Informative Website**: A clean and responsive design built with HTML and CSS.
- **Comprehensive Content**: Includes glossaries, tutorials, and research reviews.
- **Open Source**: Contributions are welcome!

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/<username>/<repository-name>.git
   ```
2. Navigate to the project directory:
   ```bash
   cd <repository-name>
   ```
3. Open `index.html` in your browser or deploy using GitHub Pages.

## Folder Structure

```
.
├── index.html                 # Page du site (statique pour l'instant)
├── styles.css                 # Feuille de style (pas encore chargée par index.html)
├── data/                      # Base de l'état de l'art, une liste YAML par type
│   ├── articles.yml
│   ├── methods.yml
│   ├── datasets.yml
│   ├── benchmarks.yml
│   └── projects.yml
├── schema/
│   ├── entry.schema.json      # Schéma JSON commun à toutes les entrées
│   └── vocabulary.yml         # Valeurs autorisées : tâches, types de patrimoine, modalités…
├── scripts/
│   ├── validate.py            # Vérifie data/ contre le schéma et le vocabulaire
│   ├── collect.py             # Collecte automatique des nouveautés (sources ouvertes)
│   ├── collect_config.yml     # Requêtes, filtre de pertinence et règles de classement
│   └── requirements.txt
├── tests/                     # Tests hors ligne de la collecte
└── .github/workflows/
    ├── validate-data.yml      # Validation + tests à chaque push ou PR touchant data/ ou scripts/
    └── collect.yml            # Collecte hebdomadaire qui ouvre une PR à relire
```

## Données de l'état de l'art

Chaque entrée (article, méthode, dataset, benchmark ou projet) suit le même schéma :
`id`, `kind`, `title`, `year`, `tasks`, `heritage_types`, `links`, `added`, `source`, `status`,
plus des champs optionnels (`authors`, `venue`, `summary`, `modalities`, `related`…) et un bloc
propre à son type (`dataset`, `benchmark`, `method` ou `project`).

- `status: to_review` marque une entrée ajoutée automatiquement ou à compléter ; `validated` une entrée vérifiée.
- `related` relie les entrées entre elles (un article, son dataset et le benchmark associé).
- Pour ajouter une tâche ou un type de patrimoine, l'ajouter d'abord à `schema/vocabulary.yml`.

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

## Contributing

We welcome contributions! If you have tutorials, resources, or insights to share, feel free to:

1. Fork the repository.
2. Create a new branch:
   ```bash
   git checkout -b feature-new-content
   ```
3. Commit your changes:
   ```bash
   git commit -m "Add new tutorial on [topic]"
   ```
4. Push to the branch:
   ```bash
   git push origin feature-new-content
   ```
5. Submit a pull request.

## License

This project is licensed under the [MIT License](LICENSE).

## Contact

For questions or suggestions, please don't.

---

Thank you for visiting **Deep Learning for Cultural Heritage**! Together, let's preserve and explore the world's cultural treasures.
