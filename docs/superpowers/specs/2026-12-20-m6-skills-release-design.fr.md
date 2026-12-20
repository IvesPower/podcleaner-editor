# M6 : skills et publication, conception

**Français** · [English](2026-12-20-m6-skills-release-design.md)

20 déc. 2026 · Julien et Claude · Cahier des charges : [`docs/spec.fr.md`](../../spec.fr.md) · Feuille de route : [`2026-11-05-roadmap.fr.md`](../plans/2026-11-05-roadmap.fr.md)

## Pourquoi

M5 est fusionné : l'outil sait pré-monter un épisode. M6 en fait une **1.0.0 dont Julien se sert pour les vrais épisodes de Pizza Ananar, et que d'autres podcasteurs peuvent installer**. Le partage se fait tout de suite, pas plus tard (choix de Julien, 20 déc. 2026).

Le déroulé de Julien :

1. Julien et Franck enregistrent dans Logic Pro.
2. Julien exporte l'audio brut dans un dossier d'épisodes (chez lui : `~/Documents/Pizza ananar/episodes`).
3. Il demande à Claude, dans Claude Code, de pré-monter l'épisode.
4. Il ouvre le résultat dans Logic Pro, vérifie avec les marqueurs, termine et valide le montage.

Après le pré-montage, Julien n'attend rien de plus de Claude que de savoir où sont les fichiers et ce qui l'attend dans Logic.

## Ce qu'on a appris des vrais exports

- Jusqu'ici, les épisodes sont exportés en **un seul WAV stéréo** (*Die Hard 2*, *The Night Before*). Seul l'enregistrement de test `samples/pedit` a une piste par personne et une piste film.
- À l'avenir, l'idéal est **une piste par micro**, mais un **WAV stéréo seul** reste possible.
- **La piste film peut manquer** : tant que podcleaner-clips n'est pas utilisé pendant l'enregistrement (probablement encore début 2027), il n'y aura que les voix. Or `pedit run` exige aujourd'hui `--film`.
- **Plus d'export en plusieurs parties** : le découpage *part 1* / *part 2* venait de la limite de 2 h d'Auphonic, qui n'est plus utilisé.

## Buts, non-buts, anti-buts

**Buts**

1. `pedit run` fonctionne sans piste film (voix seules, séparées ou mélangées).
2. Un skill **`pre-edit`** pré-monte un épisode à partir d'une phrase (« pré-monte l'épisode d'hier »), installable par n'importe qui sous forme de plugin Claude Code tiré de ce dépôt.
3. Un développeur qui clone le dépôt et l'ouvre dans Claude Code retrouve les règles, les hooks, les plugins, les MCP et les skills du projet, avec un guide pour s'en servir.
4. Deux skills de développement : **`test-rapide`** et **`compat-windows`**.
5. README, journal des versions, notes de version et version `1.0.0` à jour ; tag `v1.0.0` une fois les vérifications de Julien faites.

**Non-buts**

- Les skills « relecture du rapport » et « épisode difficile » du cahier des charges : Julien n'en veut pas, le skill `pre-edit` termine par un court résumé et c'est tout.
- Le skill « comparaison Auphonic » : Auphonic n'est plus utilisé. Le test lent qui compare à la paire brut / Auphonic existante reste.
- Recoller des exports en plusieurs parties.
- Retrouver dans le film une réplique citée à l'oral et en faire un extrait avec podcleaner-clips : devient le jalon **M7** (deux dépôts, recherche dans tout le film), conçu à part après la 1.0.0.
- Les réglages du son par Claude (reportés depuis M5) : toujours après l'écoute de Julien, hors M6.

**Anti-buts** (ce qui serait un échec même si ça marche)

- Un skill qui décide à la place de l'outil : `pre-edit` ne modifie ni la configuration, ni l'audio, ni les fichiers de l'utilisateur ; il appelle `pedit` et rapporte.
- Un outil qui ne marche plus sans Claude Code : la CLI reste complète et documentée seule.
- Une 1.0.0 publiée avec un son ou des marqueurs non vérifiés dans Logic Pro.
- Un dépôt qui casse pour un développeur sans `graphify` ou sans les plugins : les hooks restent non bloquants, le guide dit quoi installer.

## Contraintes

- Règles existantes : Claude par le compte intégré uniquement, macOS et Windows, Python 3.11, code et sorties en anglais, doc en `*.md` / `*.fr.md` mises à jour ensemble.
- Un skill ne tourne que dans Claude Code ; la CLI s'installe à part (`uv tool install git+https://github.com/IvesPower/podcleaner-editor`).
- Un plugin Claude Code se partage par un fichier `.claude-plugin/marketplace.json` dans un dépôt git ; l'utilisateur l'ajoute avec `claude plugin marketplace add IvesPower/podcleaner-editor` puis `claude plugin install …` (vérifié dans la doc de Claude Code le 20 déc. 2026).
- `enabledPlugins` dans `.claude/settings.json` n'installe pas un plugin tiré de GitHub : chaque développeur lance une fois `claude plugin install … --scope project`. Un plugin listé par une marketplace locale avec un chemin relatif, lui, n'a pas besoin d'installation.
- Un épisode traité dure environ 2 h 10 et le traitement prend longtemps : le skill doit le lancer sans bloquer la conversation et sans le relancer pour rien.

## Approches envisagées

Pour partager le skill :

1. **Plugin Claude Code dans ce dépôt** (retenue par Julien). La CLI s'installe avec `uv tool install`, le skill avec la marketplace du dépôt ; les mises à jour arrivent par Claude Code ; si `pedit` manque, le skill donne la commande d'installation.
2. **Un dossier `skills/` à copier dans `~/.claude/skills/`** : le plus simple, mais sans mise à jour, chacun garde sa vieille copie.
3. **Plugin qui lance la CLI sans installation** (`uvx --from git+… pedit`) : une seule étape, mais le premier lancement télécharge torch au milieu d'un montage, et la version du skill peut ne pas correspondre à celle de la CLI.

## Conception

### 1. Piste film facultative

- `--film` devient facultatif dans `pedit run`. `Episode.film` devient `Track | None` ; `tracks` ne contient alors que les voix.
- Sans film : pas de recherche d'extraits de film (aucun événement `Film clip`), pas de gain de film dans le son, pas de fichier `<nom>.film.wav`, et les règles qui dépendent du film (blancs « toutes les pistes se taisent », « euh » pendant un extrait de film) ne regardent que les voix.
- Le fichier de montage le dit dans son rapport (« No film track »). Le mixage est la somme des seules voix.
- `pedit init` et la configuration ne changent pas : la présence du film se lit sur la ligne de commande.

### 2. Le plugin et le skill `pre-edit`

**Emballage**

- `.claude-plugin/marketplace.json` à la racine du dépôt : une marketplace `podcleaner-editor` qui liste un plugin `podcleaner-editor` dont la source est la racine du dépôt (`./`).
- `.claude-plugin/plugin.json` : nom, description, version alignée sur `pyproject.toml`.
- `skills/pre-edit/SKILL.md` (et ses éventuels scripts) à la racine, comme le prévoit le cahier des charges.
- Pour les développeurs du dépôt, `.claude/settings.json` déclare la même marketplace en source locale et active le plugin : ils essaient le skill de leur propre version, sans installation.

**Ce que fait le skill**

1. Vérifie que `pedit` est installé. Dans le dépôt lui-même, il utilise `uv run pedit`. Sinon `pedit` sur le `PATH`. S'il manque, il affiche la commande `uv tool install` et s'arrête.
2. Trouve les fichiers de l'épisode :
   - ceux que l'utilisateur nomme, ou le dossier qu'il nomme ;
   - sinon le **dossier d'épisodes** de la configuration (nouvelle clé `[paths] episodes_dir`, demandée par `pedit init`, facultative), dont il prend les WAV les plus récents.
   - Il attribue les fichiers d'après leur nom (prénoms des voix de la configuration, « film ») et leur nombre de canaux. Un WAV stéréo seul donne la forme `mixed`.
3. **Montre ce qu'il va lancer et attend un oui** : fichiers, forme, voix, film ou non, dossier de sortie, et si c'est un `--dry-run`. Un passage dure longtemps, mieux vaut ne pas se tromper de fichier. Il demande si l'attribution est ambiguë (deux WAV sans prénom reconnaissable, plusieurs épisodes récents).
4. Lance `pedit run` en tâche de fond et ne le relance pas tant qu'il tourne. Les caches (`words.json`, `claude.json`) évitent de tout refaire si on relance.
5. À la fin, **un court résumé**, rien de plus :
   - le dossier de sortie et les fichiers écrits ;
   - le nombre de marqueurs par type (`Requested cut`, `Suggestion`…) ;
   - l'état de Claude (utilisé, non connecté, arrêté) ;
   - les avertissements `⚠` du terminal ;
   - la façon d'importer les marqueurs dans Logic Pro.
6. Sur une erreur `Error: …`, il la répète telle quelle et dit quoi corriger. Il ne modifie jamais la configuration lui-même.

### 3. L'environnement de développement pour Claude Code

Le dépôt a déjà `CLAUDE.md`, `.claude/settings.json` (hook Ruff et pytest, hooks graphify, plugins Superpowers, feature-dev, python-development et skill-creator avec leurs marketplaces), `.mcp.json` (GitHub, Context7, Hugging Face) et le skill graphify. M6 ajoute :

- **`CLAUDE.md` en anglais** (le fichier que Claude Code lit) et **`CLAUDE.fr.md`** en français. La règle « ce fichier est en français uniquement » est remplacée par la règle commune `*.md` / `*.fr.md`.
- **Des règles qui n'étaient que dans la configuration de Julien** passent dans `CLAUDE.md` : ne jamais mettre d'enregistrement réel dans git (`samples/` reste hors du dépôt), ce que les tests rapides ont le droit d'utiliser, la façon de travailler par jalon (conception, puis plan en fr + en, tests d'abord, PR).
- **Un guide « Develop with Claude Code / Développer avec Claude Code »** dans `CONTRIBUTING.md` / `CONTRIBUTING.fr.md` :
  - les commandes pour installer les plugins (`--scope project`) ;
  - les MCP et leur jeton (GitHub) ;
  - ce que font les hooks ;
  - les skills du projet ;
  - ce qui se passe sans `graphify` ou sans `uv`.
- Le skill `pre-edit` activé dans le dépôt (voir 2).

### 4. Les skills de développement

Dans `.claude/skills/`, sur le modèle de podcleaner-clips (un `SKILL.md` qui dit quand s'en servir, et un script qui affiche une ligne `PASS` / `FAIL` par vérification et sort avec le code 1 si l'une échoue) :

- **`test-rapide`**
  - Génère dans un dossier temporaire un court épisode (voix en salves de sons avec des blancs, film en son continu : `tests/data/` n'a pas d'extraits de parole), dans les formes : pistes séparées avec film, pistes séparées sans film, voix mélangées.
  - Lance la vraie CLI, Claude désactivé, en `--dry-run` puis en passage complet.
  - Vérifie :
    - les fichiers attendus existent, avec la même durée ;
    - le mixage est à -16 ± 1 LUFS et ≤ -1 dBTP ;
    - le fichier MIDI des marqueurs est lisible ;
    - les sections du fichier de montage sont présentes ;
    - une relance relit les caches.
  - Le cahier des charges parlait d'un extrait réel de 10 min. Un épisode généré évite de dépendre de fichiers hors du dépôt ; un extrait réel reste possible en argument.
- **`compat-windows`**
  - Cherche dans `src/` les chemins en dur, les `open()` sans `encoding="utf-8"` et les appels à ffmpeg qui supposent un shell Unix.
  - Vérifie la présence de ffmpeg.
  - Rappelle que la CI Windows doit être verte. À lancer avant chaque version.

### 5. Documentation et version

- **README** (fr + en) :
  - installation en deux temps (CLI, puis plugin) ;
  - le skill `pre-edit` ;
  - `--film` facultatif ;
  - import dans Logic Pro selon le résultat de l'essai de Julien ;
  - « Ce qu'il fera » devient « Ce qu'il fait ».
- **Cahier des charges** (fr + en) : film facultatif, skills retenus et abandonnés, harnais de développement.
- **Feuille de route** (fr + en) : M6 avec ce plan, M7 ajouté (répliques citées à l'oral → extraits podcleaner-clips).
- **Journal des versions** : `[Non publié]` devient `[1.0.0] - <date>` ; `pyproject.toml` et `plugin.json` passent en `1.0.0` ; notes de version fr + en pour la release GitHub.
- **Le tag `v1.0.0` et la release GitHub sont faits par Julien**, après ses deux vérifications (ci-dessous).

## Décidé avec Julien

- L'outil est partagé dès la 1.0.0 (20 déc. 2026).
- Formes à couvrir : une piste par micro ou un WAV stéréo seul, avec ou sans film ; plus jamais en plusieurs parties.
- Un seul skill pour l'utilisateur, `pre-edit`, qui termine par un court résumé : pas de skill de relecture ni d'épisode difficile.
- Les répliques citées à l'oral et retrouvées par podcleaner-clips : hors M6, jalon M7.
- Partage par un plugin Claude Code dans ce dépôt (approche 1).
- Un environnement de développement complet pour Claude Code dans le dépôt.
- `CLAUDE.md` en anglais et en français.

## Mes choix (à corriger si besoin)

- Abandon du skill « comparaison Auphonic » (Auphonic n'est plus utilisé ; le test lent reste).
- `--film` facultatif fait partie de M6, puisque la 1.0.0 doit servir aux épisodes de début 2027.
- `CLAUDE.md` en anglais et `CLAUDE.fr.md` en français, plutôt que l'inverse : Claude Code ne lit que `CLAUDE.md`, et c'est la convention du reste de la doc.
- La nouvelle clé `[paths] episodes_dir`, facultative, pour que « pré-monte le dernier épisode » marche sans nommer de fichier.
- Le skill demande confirmation avant de lancer un passage, et lance par défaut un passage complet (l'audio monté est le but) ; `--dry-run` seulement si on le demande.
- Un test rapide vérifie que `plugin.json` et `pyproject.toml` ont la même version.
- Le plugin a pour source la racine du dépôt, et le skill vit dans `skills/` comme le prévoit le cahier des charges.
- `test-rapide` sur un épisode généré plutôt que sur un extrait réel de 10 min.

## Ce que seul Julien peut faire, avant le tag

1. **Écouter le son studio** sur un vrai épisode (passage complet) : filtres ffmpeg, deux passages de DeepFilterNet, réglages de la porte. Un réglage à changer passe par une PR de correction avant le tag.
2. **Essayer les marqueurs dans Logic Pro** : fichier MIDI et marqueurs du WAV du mixage. Le README garde la méthode qui marche ; si une seule marche, on se demande s'il faut garder l'autre.

## Laissé au plan

- Le détail du refactor « film facultatif » (une centaine de références à `film` dans le code et les tests), et l'ordre des PR.
- Le texte exact du skill `pre-edit`, de sa description (pour qu'il se déclenche sur « pré-monte », « monte l'épisode »…) et la façon dont il suit un passage en tâche de fond.
- Le format exact de `marketplace.json` et `plugin.json`, à reprendre de la doc de Claude Code au moment de l'écrire.
- La génération de l'épisode de `test-rapide` et les vérifications de `compat-windows`.

## Vérification

- Tests rapides : `pedit run` sans `--film`, dans les deux formes, en `--dry-run` et en passage complet (aucun `Film clip`, pas de `film.wav`, rapport « No film track ») ; lecture de `[paths] episodes_dir`.
- Les tests lents de `tests/test_pipeline.py` donnent toujours le résultat attendu sur `samples/pedit` avec le film.
- `test-rapide` et `compat-windows` passent.
- Le plugin s'installe depuis le dépôt (`claude plugin marketplace add`, `claude plugin install`) dans un dossier neuf, et `pre-edit` pré-monte `samples/pedit` puis un vrai épisode.
- Un clone neuf ouvert dans Claude Code propose les plugins, et les hooks tournent ou échouent sans bloquer.
