# Contribuer

**Français** · [English](CONTRIBUTING.md)

## Fonctionnement

- `main` est protégée : personne n'y pousse directement, et le force-push et la suppression sont bloqués.
- Toute modification passe par une pull request. Une PR n'est fusionnée qu'après l'approbation du mainteneur (voir [CODEOWNERS](.github/CODEOWNERS)).
- Travaille sur une branche nommée d'après son type : `feat/silence-detection`, `fix/track-loading`, `docs/readme`.

## Messages de commit

Les commits suivent [Conventional Commits](https://www.conventionalcommits.org/fr/), écrits **en anglais puis en français**, pour que tout le monde puisse lire l'historique :

```
<type>(<portée optionnelle>): <English summary> / <résumé en français>
```

Un corps facultatif contient un paragraphe en anglais, une ligne vide, puis le même paragraphe en français.

Types : `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`. Un changement incompatible ajoute `!` après le type (`feat!: …`) ou un pied de page `BREAKING CHANGE:`.

Exemples :

```
feat(silences): shorten long silences to 0.4 s / raccourcir les longs blancs à 0,4 s
fix(cli): exit with code 2 when ffmpeg is missing / sortir avec le code 2 quand ffmpeg manque
docs: translate the roadmap / traduire la feuille de route
```

## Titre et description de pull request

- Le **titre** suit le même format qu'un titre de commit : `type: English / français`.
- La **description** est écrite entièrement en anglais d'abord, puis entièrement en français, séparées par `---`.
- Chaque langue commence par un **TL;DR** : 1 à 3 phrases simples qui disent ce que change la PR et pourquoi, compréhensibles sans lire le code.

Le [modèle de PR](.github/pull_request_template.md) se remplit tout seul à l'ouverture d'une PR.

## Code

Tout ce qui est dans le code est en anglais : identifiants, commentaires, docstrings, messages d'assertion, commentaires des fichiers de configuration. Les sorties du programme sont aussi en anglais : messages, erreurs, aide de la CLI, logs, fichier de montage et clés de la configuration.

Le code tourne sur macOS et Windows : utilise `pathlib`, jamais de chemin en dur, et écris les fichiers texte avec `encoding="utf-8"`.

## Documentation

La documentation existe en anglais et en français. Les fichiers anglais n'ont pas de suffixe (`README.md`), les fichiers français finissent par `.fr.md` (`README.fr.md`). Si tu modifies l'un, mets l'autre à jour dans la même PR, ou indique dans la PR que la traduction est à faire. Le cahier des charges a été écrit en français : [`docs/spec.fr.md`](docs/spec.fr.md) fait foi, [`docs/spec.md`](docs/spec.md) en est la traduction.

## Développer avec Claude Code

Le dépôt est prêt pour [Claude Code](https://claude.com/claude-code) : ouvre le dossier, accepte la demande de confiance, et Claude Code lit les règles du projet dans `CLAUDE.md` (anglais ; `CLAUDE.fr.md` est sa version française) et les réglages partagés de `.claude/settings.json`.

**Plugins.** `.claude/settings.json` liste les plugins avec lesquels le projet se développe, et leurs marketplaces. Claude Code les propose une fois le dossier accepté ; installe-les une fois pour ce projet :

```bash
claude plugin install superpowers@superpowers-marketplace --scope project
claude plugin install feature-dev@claude-plugins-official --scope project
claude plugin install python-development@claude-code-workflows --scope project
claude plugin install skill-creator@claude-plugins-official --scope project
```

**Serveurs MCP.** `.mcp.json` déclare GitHub (il lit la variable d'environnement `GITHUB_PERSONAL_ACCESS_TOKEN`), Context7 (documentation à jour des bibliothèques) et Hugging Face (modèles audio). Sans le jeton, seul le serveur GitHub ne se connecte pas.

**Hooks.** Après chaque modification d'un fichier `.py`, `.claude/hooks/python_checks.py` lance Ruff et les tests rapides et montre à Claude ce qui a échoué. Les hooks graphify (plus bas) orientent Claude vers le graphe du code. Sans `uv` ou sans `graphify`, le hook affiche une erreur qui ne bloque pas ; Claude Code marche normalement.

**Skills.**

- `pre-edit` (`plugins/podcleaner-editor/skills/pre-edit/`) : le skill que les utilisateurs reçoivent avec le plugin. Pour essayer la version de ta copie, lance Claude Code avec `claude --plugin-dir plugins/podcleaner-editor` (puis `/reload-plugins` après une modification).
- `test-rapide` (`.claude/skills/`) : la vraie CLI sur des épisodes générés, dans chaque forme, et sur `samples/pedit` si tu l'as. À lancer avant une PR qui touche la chaîne, le montage, le son ou la CLI.
- `compat-windows` (`.claude/skills/`) : analyse du code, ffmpeg, le test de bout en bout dans un dossier accentué, la CI Windows. À lancer avant chaque version.

**Comment se construit un jalon.** Une conception dans `docs/superpowers/specs/` (anglais et français), puis un plan dans `docs/superpowers/plans/` (anglais et français), puis les tâches une à une, chaque test écrit et vu en échec avant le code, une PR par partie du plan. Le plugin Superpowers porte cette façon de faire (brainstorming, writing-plans, executing-plans).

### graphify

Le dépôt contient une configuration [graphify](https://github.com/Graphify-Labs/graphify) pour Claude Code : un graphe de connaissances du code que Claude interroge au lieu de relire les fichiers, ce qui réduit le contexte de chaque session. Le code est analysé en local avec tree-sitter ; rien n'est envoyé sur le réseau.

```bash
uv tool install graphifyy    # une fois par machine (le paquet s'écrit avec deux y)
graphify update .            # construire ou rafraîchir le graphe dans graphify-out/ (non versionné)
graphify hook install        # facultatif : reconstruire le graphe après chaque commit et changement de branche
```

Les hooks Claude Code de `.claude/settings.json` appellent `graphify` : s'il n'est pas installé, Claude Code affiche une erreur de hook non bloquante et fonctionne normalement.

## Avant d'ouvrir une PR

```bash
uv run ruff check
uv run ruff format --check
uv run pytest
```

Tout doit passer sur macOS et Windows ; la CI vérifie les deux. Tout nouveau comportement arrive avec ses tests, écrits avant le code.
