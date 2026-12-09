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
│   └── requirements.txt
└── .github/workflows/
    └── validate-data.yml      # Lance la validation à chaque push ou PR touchant data/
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
