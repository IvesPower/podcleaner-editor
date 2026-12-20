# M6 : skills et publication, plan

**Français** · [English](2026-12-20-m6-skills-release.md)

> **Pour les agents :** SKILL REQUIS : superpowers:subagent-driven-development (conseillé) ou superpowers:executing-plans pour exécuter ce plan tâche par tâche. Les étapes sont des cases à cocher (`- [ ]`).

**But :** faire de podcleaner-editor une 1.0.0 qui marche sur des enregistrements sans film, pré-monte un épisode depuis un skill Claude Code installable en plugin, et fournit aux contributeurs un environnement Claude Code complet.

**Architecture :** la piste film devient facultative de bout en bout (`Episode.film: Track | None`) ; chaque étape de la chaîne saute le travail sur le film quand il vaut `None`. Le dépôt devient sa propre marketplace Claude Code, avec un plugin (racine `./`) et un skill, `skills/pre-edit`, qui ne fait que piloter la CLI `pedit`. Les skills de développement vivent dans `.claude/skills/`, avec des scripts autonomes qui affichent PASS/FAIL.

**Outils :** Python 3.11, Typer, numpy, soundfile, ffmpeg, pytest ; plugins Claude Code (`.claude-plugin/marketplace.json`, `plugin.json`, `SKILL.md`).

**Conception :** [`docs/superpowers/specs/2026-12-20-m6-skills-release-design.fr.md`](../specs/2026-12-20-m6-skills-release-design.fr.md)

## Contraintes communes

- Python `>=3.11,<3.12` ; chemins par `pathlib`, fichiers texte en `encoding="utf-8"` ; doit marcher sur macOS et Windows.
- Code, commentaires, sorties de la CLI, erreurs, texte des skills : en anglais. Doc : chaque modification d'un `*.md` a son jumeau `*.fr.md` dans la même PR.
- Tests rapides : ni modèle, ni réseau, ni vraie CLI `claude` ; audio généré dans `tmp_path` ; ffmpeg permis.
- Erreurs : `EditorError`, affichée `Error: …` sur stderr, code de sortie 2, jamais de trace Python.
- Le skill ne modifie jamais la configuration, l'audio ni les fichiers de l'utilisateur ; il demande avant de lancer un passage ; passage complet par défaut, `--dry-run` seulement sur demande.
- Branches `feat/…`, `docs/…`, `chore/…` ; commits `type(portée): English / français` terminés par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` ; PR selon `.github/pull_request_template.md`.
- Le résultat attendu des tests lents sur `samples/pedit` (avec film) ne change pas.

## Points à surveiller en revue

1. **WAV stéréo sans film, l'entrée réelle la plus probable début 2027** : `pedit run --voice ep.wav` (sans `--film`) doit analyser, monter et niveler sans passer par le code du film. Test dans la tâche 3 : `test_run_without_film_mixed_layout`.
2. **Un passage sans film dont les blancs sont jugés sur les seules voix** : un trou de 2 s où les deux voix se taisent devient un blanc à raccourcir. Test dans la tâche 2 : `test_silences_without_film`.
3. **Pistes de durées différentes sans film** : le contrôle de durée compare toujours les voix entre elles. Test dans la tâche 1 : `test_voices_only_length_mismatch`.
4. **Un `episodes_dir` qui n'existe plus ou qui est un fichier** : la lecture de la configuration ne donne une `EditorError` claire que sur un mauvais type, pas sur un dossier absent (c'est le skill qui signale un dossier absent). Test dans la tâche 4 : `test_episodes_dir_may_be_missing`.
5. **Versions qui divergent** : `plugin.json` et `pyproject.toml` ne concordent plus après un changement de version. Test dans la tâche 5 : `test_plugin_version_matches_package`.

---

## PR 1 : `feat/optional-film`, la piste film devient facultative

### Tâche 1 : `Episode` et `pedit run` sans `--film`

**Fichiers :**
- Modifier : `src/podcleaner_editor/episode.py`
- Modifier : `src/podcleaner_editor/cli.py:121` (l'option `--film`)
- Modifier : `src/podcleaner_editor/wizard.py:59-60,124` (description des formes et l'indice « Next: »)
- Tests : `tests/test_episode.py`, `tests/test_cli.py`, `tests/test_wizard.py`

**Interfaces :**
- Produit : `Episode.film: Track | None` ; `Episode.has_film -> bool` ; `Episode.tracks` = les voix, puis le film s'il existe ; `load_episode(voices: Sequence[Path], film: Path | None, name: str, settings: Settings) -> Episode`.

- [ ] **Étape 1 : écrire les tests qui échouent**, dans `tests/test_episode.py` :

```python
def test_voices_only_episode(make_wav, tmp_path):
    v = make_wav(tmp_path / "v.wav", seconds=3, channels=2)
    ep = load_episode([v], None, "Ep", SETTINGS)
    assert ep.film is None and not ep.has_film
    assert [t.label for t in ep.tracks] == ["Julien + Franck"]
    assert ep.layout == "mixed"

def test_voices_only_length_mismatch(make_wav, tmp_path):
    a = make_wav(tmp_path / "a.wav", seconds=3)
    b = make_wav(tmp_path / "b.wav", seconds=10)
    with pytest.raises(EditorError, match="same length"):
        load_episode([a, b], None, "Ep", SETTINGS)
```

Et dans `tests/test_cli.py`, `test_run_without_film_is_accepted` : `run --voice v.wav --out <tmp>/Ep --dry-run` (pipeline remplacé par une fonction qui renvoie `[]`) sort avec le code 0, et `load_episode` reçoit `film=None`. Utiliser les fixtures existantes (`make_wav` dans `tests/conftest.py`).

- [ ] **Étape 2 : les lancer et les voir échouer**

Commande : `uv run pytest tests/test_episode.py tests/test_cli.py -k "film or voices_only" -v`
Attendu : ÉCHEC (`load_episode` appelle `Path(None)` ; Typer signale `--film` manquant).

- [ ] **Étape 3 : implémenter**
  - `episode.py` : `film: Track | None = None` ; propriété `has_film` ; `tracks` n'ajoute le film que s'il existe ; `load_episode` ne construit la piste film que si `film is not None`. Mettre à jour la docstring du module (« and the film track, when there is one »).
  - `cli.py` : `film: Annotated[Path | None, typer.Option("--film", help="Film track (WAV), if the episode has one.")] = None`.
  - `wizard.py` : les lignes des formes deviennent `"separate: one WAV file per voice (plus the film track, if any)"` et `"mixed:    one stereo WAV with both voices (plus the film track, if any)"` ; l'indice devient `f"\nNext: {prog_name()} run {voices} [--film <film.wav>] --name <episode> --dry-run"`. Mettre à jour les assertions correspondantes de `tests/test_wizard.py`.

- [ ] **Étape 4 : lancer les tests**

Commande : `uv run pytest tests/test_episode.py tests/test_cli.py tests/test_wizard.py -v`
Attendu : SUCCÈS.

- [ ] **Étape 5 : commit** `feat(episode): make the film track optional / rendre la piste film facultative`

### Tâche 2 : l'analyse sans piste film

**Fichiers :**
- Modifier : `src/podcleaner_editor/pipeline.py:192-283` (`analyze`)
- Modifier : `src/podcleaner_editor/report/markdown.py` (section Report)
- Tests : `tests/test_pipeline.py`, `tests/test_markdown.py`

**Interfaces :**
- Utilise : `Episode.film`, `Episode.has_film` (tâche 1).
- Produit : `analyze()` marche sur un épisode sans film : pas de décodage du film, `clips = []`, aucun événement `FILM_CLIP`, `find_silence_cuts(activities, …)` sans l'activité du film. `render_edit_file` écrit la ligne `- Film track: none (no film clips searched).` dans la section Report quand `result.episode.film is None`.

- [ ] **Étape 1 : écrire les tests qui échouent**, dans `tests/test_pipeline.py`, avec `_voice`, `_fake_vad` et `_analyze` :

```python
def test_analyze_without_film(tmp_path):
    v = _voice(tmp_path / "v.wav", 10, spans=[(1, 4), (7, 9)], channels=2)
    ep = load_episode([v], None, "Ep", SETTINGS)
    result = _analyze(ep, _NoWords(), _fake_vad({10: [I(1, 4), I(7, 9)]}))
    assert not [e for e in result.events if e.type == EventType.FILM_CLIP]

def test_silences_without_film(tmp_path):
    # Two separate voices, both quiet between 4 s and 7 s: one silence cut, judged on voices only.
    ...
    assert [(c.start, c.end) for c in result.silence_cuts.cuts]  # one cut inside (4, 7)
```

Écrire `test_silences_without_film` avec deux fichiers `_voice` de 10 s, dans le style de `test_analyze_with_fake_vad` : la coupe tombe dans `(4, 7)` et laisse `settings.silence_target_s`. Si `_voice` n'a pas d'argument `channels`, l'ajouter (1 par défaut). Dans `tests/test_markdown.py`, `test_report_says_no_film_track` vérifie la ligne exacte ci-dessus.

- [ ] **Étape 2 : les lancer et les voir échouer**

Commande : `uv run pytest tests/test_pipeline.py tests/test_markdown.py -k "without_film or no_film" -v`
Attendu : ÉCHEC (`AttributeError: 'NoneType' object has no attribute 'info'`).

- [ ] **Étape 3 : implémenter** dans `analyze` : décoder le film et calculer `film_on`/`clips` seulement si `episode.has_film`, sinon `film_on = []`, `clips = []` ; passer `[*activities, *([film_on] if episode.has_film else [])]` à `find_silence_cuts`. Ajouter la ligne du rapport dans `report/markdown.py`.

- [ ] **Étape 4 : lancer les tests rapides**

Commande : `uv run pytest -v`
Attendu : SUCCÈS (les tests existants ne changent pas).

- [ ] **Étape 5 : commit** `feat(pipeline): analyse an episode without a film track / analyser un épisode sans piste film`

### Tâche 3 : montage et son studio sans piste film

**Fichiers :**
- Modifier : `src/podcleaner_editor/pipeline.py:425-560` (`_render`, `_level`, `_render_with_sound`)
- Modifier : `src/podcleaner_editor/report/markdown.py:33,154` (`SoundInfo.film_gain_db`, ligne du son)
- Tests : `tests/test_pipeline.py`, `tests/test_markdown.py`

**Interfaces :**
- Utilise : tâches 1 et 2.
- Produit : `SoundInfo.film_gain_db: float | None` (`None` = pas de film) ; `_level(...) -> tuple[list[Path], Path | None]` ; aucun `<nom>.film.wav` écrit sans film. La ligne du son affiche `film —` au lieu de `film +x.x dB` quand `film_gain_db is None`.

- [ ] **Étape 1 : écrire les tests qui échouent**, dans `tests/test_pipeline.py`, sur le modèle de `test_run_writes_every_output` et `_sound_run` :
  - `test_run_without_film_writes_no_film_track` : voix séparées, pas de film, son désactivé ; la liste écrite contient les deux voix, `mix.wav` et `markers.mid`, et aucun `*.film.wav` ; le mixage a la durée d'une voix.
  - `test_run_without_film_mixed_layout` : un fichier de voix stéréo, pas de film, son **activé** avec `IdentityDenoiser` ; le passage réussit, le mixage est à `-16 ± 1` LUFS (`measure([mix]).lufs`) et `≤ -1.0` dBTP, et la ligne du son du fichier de montage contient `film —`.
  - Dans `tests/test_markdown.py`, `test_sound_line_without_film`.

- [ ] **Étape 2 : les lancer et les voir échouer**

Commande : `uv run pytest tests/test_pipeline.py tests/test_markdown.py -k "without_film" -v`
Attendu : ÉCHEC.

- [ ] **Étape 3 : implémenter**
  - `_render` : n'ajouter le `RenderTrack` du film que si `episode.has_film`.
  - `_level` : renvoyer `(voices, None)` sans film ; `_render_with_sound` : pas d'octets du film dans `extra`, `fg = None`, mesurer `[*voices]` / `[*limited]` sans le film, `film_gain_db=fg` ; les lignes écrites et les mesures « avant » suivent `episode.tracks` (déjà sans film).
  - `report/markdown.py` : type `float | None` et le texte `film —`.

- [ ] **Étape 4 : lancer tous les tests rapides, puis les tests lents de la chaîne**

Commande : `uv run pytest -v` puis `uv run pytest -m slow tests/test_pipeline.py -v`
Attendu : SUCCÈS ; les tests lents trouvent toujours 3 chevauchements, 1 extrait de film, 3 marqueurs, 6 « euh » et 5 blancs sur `samples/pedit` (sautés si les fichiers manquent).

- [ ] **Étape 5 : commit** `feat(sound): render and level an episode without a film track / monter et niveler un épisode sans piste film`

- [ ] **Étape 6 : doc et PR.** README (en + fr) : `--film` facultatif dans « Lancer », l'exemple sans film ; CHANGELOG `[Non publié]`, une ligne « Ajouts » (en + fr) ; cahier des charges (en + fr) : les deux formes « plus la piste film, s'il y en a une ». Lancer `graphify update .`, ouvrir la PR 1.

---

## PR 2 : `feat/pre-edit-skill`, dossier des épisodes, plugin et skill

### Tâche 4 : `[paths] episodes_dir`

**Fichiers :**
- Modifier : `src/podcleaner_editor/config.py` (champ, table des clés vers la ligne 99, `_convert`, modèle commenté)
- Modifier : `src/podcleaner_editor/wizard.py` (une question de plus après le dossier de sortie)
- Tests : `tests/test_config.py`, `tests/test_wizard.py`

**Interfaces :**
- Produit : `Settings.episodes_dir: Path | None = None`, clé TOML `[paths] episodes_dir`, description `"Folder where the raw recordings are exported (used by the pre-edit skill)."` ; affichée par `pedit config`.

- [ ] **Étape 1 : écrire les tests qui échouent** : `test_episodes_dir_is_read` (`~/x` développé en `Path`), `test_episodes_dir_must_be_a_path` (`episodes_dir = 3` → `EditorError` qui nomme la clé), `test_episodes_dir_may_be_missing` (un dossier qui n'existe pas se lit sans erreur), et dans `test_wizard.py` la question `"Folder where you export the raw recordings (Enter to skip)"`, dont la réponse vide laisse la clé en commentaire.
- [ ] **Étape 2 : lancer** `uv run pytest tests/test_config.py tests/test_wizard.py -k episodes -v`, attendu ÉCHEC.
- [ ] **Étape 3 : implémenter** comme `output_dir` (`_convert` partage la branche des chemins de dossier), mais l'assistant ne propose pas de créer le dossier et accepte une réponse vide.
- [ ] **Étape 4 : lancer** `uv run pytest -v`, attendu SUCCÈS.
- [ ] **Étape 5 : commit** `feat(config): add the episodes folder / ajouter le dossier des épisodes`

### Tâche 5 : le dépôt comme marketplace de plugins

**Fichiers :**
- Créer : `.claude-plugin/marketplace.json`, `.claude-plugin/plugin.json`
- Modifier : `.claude/settings.json` (marketplace locale et plugin activé)
- Tests : `tests/test_plugin_manifest.py`

**Interfaces :**
- Produit : marketplace `podcleaner-editor`, plugin `podcleaner-editor`, source du plugin `./` ; commandes d'installation `claude plugin marketplace add IvesPower/podcleaner-editor` puis `claude plugin install podcleaner-editor@podcleaner-editor`.

- [ ] **Étape 1 : lire le format actuel** de `marketplace.json` et `plugin.json` dans la doc de Claude Code (Context7 `/websites/code_claude`, « plugin marketplace reference » et « plugin manifest ») ; noter les champs obligatoires.
- [ ] **Étape 2 : écrire les tests qui échouent**, dans `tests/test_plugin_manifest.py` :

```python
def test_marketplace_lists_the_plugin():
    m = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    assert m["name"] == "podcleaner-editor"
    assert [p["name"] for p in m["plugins"]] == ["podcleaner-editor"]

def test_plugin_version_matches_package():
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert plugin["version"] == project["project"]["version"]

def test_repository_enables_its_own_plugin():
    s = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
    assert s["enabledPlugins"]["podcleaner-editor@podcleaner-editor"] is True
    assert s["extraKnownMarketplaces"]["podcleaner-editor"]["source"]["source"] == "directory"
```

- [ ] **Étape 3 : lancer** `uv run pytest tests/test_plugin_manifest.py -v`, attendu ÉCHEC.
- [ ] **Étape 4 : écrire les fichiers** d'après la doc lue à l'étape 1 ; `plugin.json` en version `0.1.0` (la version actuelle du paquet), description `"Pre-edit a podcast episode with podcleaner-editor from Claude Code."`, licence MIT, URL du dépôt ; `.claude/settings.json` reçoit `"podcleaner-editor": {"source": {"source": "directory", "path": "./"}}` (noms exacts des clés selon la doc) et le plugin activé.
- [ ] **Étape 5 : lancer** `uv run pytest tests/test_plugin_manifest.py -v`, attendu SUCCÈS ; puis, dans un dossier jetable, `claude plugin marketplace add <chemin du dépôt>` et `claude plugin install podcleaner-editor@podcleaner-editor` réussissent (vérification à la main, noter la sortie dans la PR).
- [ ] **Étape 6 : commit** `feat(plugin): publish the repository as a Claude Code plugin / publier le dépôt comme plugin Claude Code`

### Tâche 6 : le skill `pre-edit`

**Fichiers :**
- Créer : `skills/pre-edit/SKILL.md`
- Tests : `tests/test_plugin_manifest.py` (vérifications du skill)

**Interfaces :**
- Utilise : les options de `pedit run` (`--voice`, `--film`, `--out`, `--name`, `--dry-run`), la sortie de `pedit config` (`episodes_dir`, `speakers`, `output_dir`), tâches 4 et 5.

- [ ] **Étape 1 : écrire les tests qui échouent** : `test_skill_frontmatter` (en-tête YAML avec `name: pre-edit` et une `description` de moins de 1024 caractères qui contient `pre-edit` et `pré-monte`), `test_skill_uses_only_real_options` (chaque `--option` de `SKILL.md` est une option de `run`, lue depuis `app` par `typer.main.get_command(app).commands["run"].params`).
- [ ] **Étape 2 : les lancer**, attendu ÉCHEC (pas de fichier).
- [ ] **Étape 3 : écrire `SKILL.md`** selon les conventions de `superpowers:writing-skills` / skill-creator. Contenu obligatoire, dans cet ordre :
  1. **Quand s'en servir** : l'utilisateur demande de pré-monter, monter ou traiter un épisode enregistré.
  2. **Trouver la CLI** : dans une copie de ce dépôt (un `pyproject.toml` avec `name = "podcleaner-editor"`), `uv run pedit` ; sinon `pedit` sur le `PATH` ; sinon afficher `uv tool install git+https://github.com/IvesPower/podcleaner-editor` et s'arrêter.
  3. **Lire les réglages** avec `pedit config` (`episodes_dir`, `speakers`, `output_dir`).
  4. **Trouver les fichiers** : ceux ou le dossier que l'utilisateur a nommés, sinon les WAV les plus récents d'`episodes_dir` (s'il n'est pas réglé et qu'aucun fichier n'est nommé : demander). Attribuer d'après le nom (prénoms des voix, `film`) et le nombre de canaux (`ffprobe`) ; un WAV stéréo seul = mélangé. Demander en cas de doute.
  5. **Confirmer** : montrer la commande exacte (fichiers, forme, voix, film ou non, dossier de sortie, essai ou non) et attendre un oui. Passage complet sauf si l'utilisateur a demandé un essai.
  6. **Lancer** en tâche de fond ; ne pas relancer tant qu'il tourne ; une relance réutilise les caches.
  7. **Résumer** en quelques lignes : dossier de sortie et fichiers écrits, nombre de marqueurs par type (lu dans les Timecodes du fichier de montage), état de Claude, chaque ligne `⚠`, et les étapes d'import dans Logic Pro reprises du README.
  8. **Sur `Error: …`** : la citer et dire quoi corriger ; ne jamais modifier la configuration ni aucun fichier.
- [ ] **Étape 4 : lancer** `uv run pytest tests/test_plugin_manifest.py -v`, attendu SUCCÈS. Puis essayer le skill dans Claude Code sur `samples/pedit` (essai, puis passage complet) : noter dans la PR qu'il a demandé avant de lancer et que son résumé correspond au fichier de montage.
- [ ] **Étape 5 : commit** `feat(skills): add the pre-edit skill / ajouter le skill de pré-montage`
- [ ] **Étape 6 : doc et PR.** README (en + fr) : « Installer » en deux temps (CLI, puis plugin), section « Pré-monter depuis Claude Code », `episodes_dir` dans « Configurer » ; CHANGELOG (en + fr). `graphify update .`, ouvrir la PR 2.

---

## PR 3 : `chore/dev-harness`, skills de développement et environnement des contributeurs

### Tâche 7 : le skill `compat-windows`

**Fichiers :**
- Créer : `.claude/skills/compat-windows/SKILL.md`, `.claude/skills/compat-windows/scripts/check_windows_compat.py`
- Tests : `tests/test_compat_script.py`

**Interfaces :**
- Produit : `check_windows_compat.py <dossier>…` affiche `fichier:ligne: message` pour chaque problème et sort avec le code 1 s'il y en a ; `find_problems(path: Path) -> list[tuple[int, str]]` pour les tests.

- [ ] **Étape 1 : écrire les tests qui échouent** (charger le script avec `importlib.util.spec_from_file_location`) : un fichier avec `open(p)` → un problème `"text file opened without encoding="` ; `open(p, "rb")` et `read_text(encoding="utf-8")` → aucun ; `subprocess.run(..., shell=True)` → `"shell=True"` ; une chaîne littérale `"/Users/x"` ou `"C:\\x"` → `"hard-coded path"`.
- [ ] **Étape 2 : lancer** `uv run pytest tests/test_compat_script.py -v`, attendu ÉCHEC.
- [ ] **Étape 3 : implémenter** avec `ast` (appels à `open`, `Path.open`, `read_text`, `write_text` sans `encoding` et pas en mode binaire ; mot-clé `shell=True` ; constantes texte qui correspondent à `^(/Users/|/home/|[A-Za-z]:\\)`).
- [ ] **Étape 4 : lancer** les tests, attendu SUCCÈS ; lancer le script sur `src` et corriger ce qu'il trouve (chaque correction dans ce commit).
- [ ] **Étape 5 : écrire `SKILL.md`** sur le modèle du `compat-windows` de podcleaner-clips : 1. analyser `src` ; 2. `require_ffmpeg()` ; 3. `test-rapide` dans un dossier nommé `Été à l'écran` ; 4. dernier passage de la CI Windows sur `main` (`gh run list --branch main --workflow CI --limit 3`). Description : à lancer avant chaque version ou tag, quand on demande si ça marche sous Windows, après un changement sur les fichiers, les chemins, les sous-processus ou la CLI.
- [ ] **Étape 6 : commit** `chore(skills): add the Windows compatibility check / ajouter la vérification de compatibilité Windows`

### Tâche 8 : le skill `test-rapide`

**Fichiers :**
- Créer : `.claude/skills/test-rapide/SKILL.md`, `.claude/skills/test-rapide/scripts/smoke_test.py`

**Interfaces :**
- Produit : `smoke_test.py [--recording DIR] [--folder-name NAME]`, une ligne `PASS`/`FAIL` par vérification, code de sortie 1 au moindre échec, tout dans un dossier temporaire supprimé à la fin.

- [ ] **Étape 1 : écrire le script.** La conception parlait d'extraits de parole dans `tests/data/`, qui n'existe pas : on génère donc avec numpy des pistes de 30 s à 48 kHz. Les voix sont des salves de sons à des hauteurs différentes, séparées de blancs (dont un blanc de 3 s où toutes les pistes se taisent) ; le film est un son de 5 s. Trois épisodes : séparé avec film, séparé sans film, mélangé (stéréo) sans film. Avec `--recording DIR` (par défaut `samples/pedit` s'il existe), passer aussi cet enregistrement réel avec son film. La configuration est écrite dans le dossier temporaire avec `[claude] enabled = false` ; la CLI est lancée par `subprocess`, sous la forme `uv run pedit … --config <config temporaire>`.
- [ ] **Étape 2 : vérifications par épisode**, essai puis passage complet :
  - le fichier de montage existe et a ses sections `Timecodes` et `Report` ;
  - passage complet : chaque `.wav` attendu existe (pas de `film.wav` sans film), tous ont le même nombre d'échantillons (`soundfile.info`) ;
  - le mixage est à `-16 ± 1` LUFS et `≤ -1.0` dBTP (`podcleaner_editor.sound.loudness.measure`) ;
  - `markers.mid` se lit (`mido` ou le lecteur du projet) ;
  - le blanc généré a été raccourci (le fichier de montage liste un blanc) ;
  - le fichier de montage d'un second essai dit que les pistes ont été lues dans le cache des mots (Report, ligne de la transcription).
- [ ] **Étape 3 : le lancer** : `uv run python .claude/skills/test-rapide/scripts/smoke_test.py`, chaque ligne `PASS`. Aussi avec `--folder-name "Été à l'écran"`.
- [ ] **Étape 4 : écrire `SKILL.md`** (ce qu'il fait, comment lire un échec, quand s'en servir : « test rapide », smoke test, avant une PR qui touche la chaîne, le montage, le son ou la CLI).
- [ ] **Étape 5 : commit** `chore(skills): add the end-to-end smoke test / ajouter le test de bout en bout`

### Tâche 9 : `CLAUDE.md` en anglais et en français, guide des contributeurs

**Fichiers :**
- Créer : `CLAUDE.fr.md` (le `CLAUDE.md` actuel, en français)
- Modifier : `CLAUDE.md` (traduction anglaise), `CONTRIBUTING.md`, `CONTRIBUTING.fr.md`

- [ ] **Étape 1 : `CLAUDE.fr.md`** = le `CLAUDE.md` actuel, avec ces changements :
  - la règle « Ce fichier-ci est en français uniquement » est remplacée par « `CLAUDE.md` (anglais) et `CLAUDE.fr.md` (français) suivent la même règle : l'un change, l'autre aussi » ;
  - de nouvelles lignes dans « Règles du dépôt » :
    - ne jamais commiter un enregistrement réel (`samples/` est un lien local hors de git) ;
    - ce que les tests rapides ont le droit d'utiliser (déjà dans « Points de vigilance », le laisser là) ;
    - comment se construit un jalon : conception `docs/superpowers/specs/…-design.md` + `.fr.md`, plan dans `docs/superpowers/plans/` en anglais et en français, tests d'abord, une PR par partie ;
  - la liste des skills (`pre-edit`, `test-rapide`, `compat-windows`, graphify) ;
  - la liste des commandes à jour (`--film` facultatif, `episodes_dir`).
- [ ] **Étape 2 : `CLAUDE.md`** = traduction anglaise fidèle de `CLAUDE.fr.md`, avec en première ligne un lien vers la version française. Garder tels quels les mots français qui sont des paroles à reconnaître (« Claude », « couper », « euh »…).
- [ ] **Étape 3 : CONTRIBUTING (en + fr)** : nouvelle section « Develop with Claude Code / Développer avec Claude Code ». Elle couvre :
  - faire confiance au dossier, puis `claude plugin install superpowers@superpowers-marketplace --scope project` (et les trois autres listés dans `.claude/settings.json`) ;
  - les MCP de `.mcp.json` et la variable `GITHUB_PERSONAL_ACCESS_TOKEN` ;
  - les hooks (Ruff et tests rapides après chaque modification d'un `.py`, gardes graphify), qui échouent sans bloquer quand `uv` ou `graphify` manquent ;
  - les skills et quand s'en servir ;
  - la façon de construire un jalon.

  Garder la section graphify existante, déplacée en dessous.
- [ ] **Étape 4 : vérifier** : ouvrir une copie neuve de la branche dans Claude Code ; les plugins sont proposés, les hooks tournent ; le noter dans la PR.
- [ ] **Étape 5 : commit** `docs(contributing): Claude Code setup in English and French / environnement Claude Code en anglais et en français`
- [ ] **Étape 6 :** `graphify update .`, ouvrir la PR 3.

---

## PR 4 : `docs/m6-roadmap-spec`, cahier des charges, feuille de route, README

### Tâche 10 : aligner la doc

**Fichiers :** `docs/spec.md`, `docs/spec.fr.md`, `docs/superpowers/plans/2026-11-05-roadmap.md` + `.fr.md`, `README.md` + `README.fr.md`

- [ ] **Étape 1 : cahier des charges (en + fr)** : piste film facultative dans « Formes d'enregistrement » et « Sorties » ; « Architecture » : le dossier `skills/` ne contient que `pre-edit`, partagé en plugin ; « Outils pour développer le projet » : skills du projet `test-rapide` et `compat-windows`, comparaison Auphonic abandonnée (Auphonic n'est plus utilisé), l'environnement des contributeurs.
- [ ] **Étape 2 : feuille de route (en + fr)** : les lignes M6 et M7 ont été écrites avec ce plan ; les vérifier contre ce qui a été construit.
- [ ] **Étape 3 : README (en + fr)** : « Ce qu'il fera » → « Ce qu'il fait » ; vérifier chaque section contre le code (commandes, sorties, Claude, learn).
- [ ] **Étape 4 : commit** `docs: bring the spec, roadmap and README in line with M6 / aligner cahier des charges, feuille de route et README sur M6`, ouvrir la PR 4.

---

## Vérifications de Julien (avant la PR 5)

- [ ] Passage complet (skill `pre-edit`) sur un vrai épisode ; Julien écoute le son studio (filtres, deux passages de DeepFilterNet, porte). Un réglage à changer → sa propre PR `fix/…`.
- [ ] Dans Logic Pro : importer le fichier MIDI des marqueurs, puis les marqueurs du WAV du mixage ; noter lequel marche. La section « Importer dans Logic Pro » du README (en + fr) garde la méthode qui marche (dans la PR 5 ou dans sa propre PR).

## PR 5 : `chore/release-1.0.0`

### Tâche 11 : version 1.0.0

**Fichiers :** `pyproject.toml`, `.claude-plugin/plugin.json`, `CHANGELOG.md`, `CHANGELOG.fr.md`, `uv.lock`, feuille de route (en + fr)

- [ ] **Étape 1 :** version `1.0.0` dans `pyproject.toml` et `plugin.json` ; `uv lock` ; `uv run pytest tests/test_plugin_manifest.py -v` SUCCÈS.
- [ ] **Étape 2 :** CHANGELOG (en + fr) : `[Non publié]` → `[1.0.0] - <date>`, ajouter les liens de comparaison en bas ; un court paragraphe de résumé en tête de la section (ce que fait l'outil, l'enregistrement sans film, le plugin).
- [ ] **Étape 3 :** feuille de route : M6 « terminé ».
- [ ] **Étape 4 :** lancer `uv run pytest`, `uv run ruff check`, `uv run ruff format --check`, le skill `compat-windows` et `test-rapide` ; tout est vert.
- [ ] **Étape 5 :** commit `chore(release): 1.0.0 / version 1.0.0`, ouvrir la PR 5. Rédiger les notes de la release GitHub (en anglais puis en français, d'après la section du CHANGELOG) dans la description de la PR. **Julien pose le tag `v1.0.0` et publie la release après la fusion.**
