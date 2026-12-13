# M5 : la couche Claude, plan de mise en œuvre

**Français** · [English](2026-12-13-m5-claude-layer.md)

> **Pour les agents :** SOUS-SKILL REQUIS : utiliser superpowers:subagent-driven-development (conseillé) ou superpowers:executing-plans pour mettre en œuvre ce plan tâche par tâche. Les étapes utilisent des cases à cocher (`- [ ]`) pour le suivi.

**Objectif :** quand Claude Code est connecté, `pedit run` (avec ou sans `--dry-run`) demande l'avis de Claude sur les « euh », les chevauchements, les consignes vocales douteuses, et lui fait repérer ce qu'il faudrait corriger ou retirer (marqueurs `Suggestion` et `Theme song`). `pedit learn` transforme un épisode monté en exemples de coupes.

**Architecture :**
- `claude_cli.py` gagne `ClaudeClient` : un appel `claude -p` par question, réponse JSON imposée, compte des appels, du temps et des jetons, cache des réponses, arrêt après la première erreur.
- Le nouveau paquet `advice/` a un module par sorte de question : `fillers.py`, `overlaps.py`, `markers.py`, `suggestions.py`, avec `sentences.py` (la transcription en phrases), `examples.py` (exemples de coupes et alignement brut / montage), `report.py` (le journal des avis) et `stage.py` (l'étape qui les enchaîne).
- `analyze()` appelle `advise()` après les règles et avant le calcul des coupes. Sans client, rien ne change.

**Outils :** ceux du M4 ; rien de nouveau (`difflib`, `hashlib` de la bibliothèque standard, `rapidfuzz` déjà là).

**Spec :** [conception du M5](../specs/2026-12-13-m5-claude-layer-design.fr.md) · [`docs/spec.fr.md`](../../spec.fr.md) (fait foi)

**Hors de ce plan :** la partie 5 de la conception (réglages du son par Claude). Elle aura sa propre courte conception et son propre plan après l'écoute de M4.

## Contraintes globales

- Les contraintes du M1 au M4 restent valables (plateformes, `pathlib`, UTF-8, anglais dans le code et les sorties, commits et docs dans les deux langues, tests rapides sans modèle ni réseau, ffmpeg permis).
- Jamais de clé d'API ni de SDK `anthropic`. La CLI est lancée par `claude_cli.run_cli` (dossier temporaire, sans `ANTHROPIC_API_KEY`) avec exactement : `-p --output-format json --model <model> --system-prompt <system> --json-schema <schema> --tools "" --no-session-persistence --setting-sources "" --strict-mcp-config`, le texte sur l'entrée standard.
- Tout fonctionne sans Claude : `[claude] enabled = false`, CLI absente ou non connectée, ou erreur → les règles d'aujourd'hui, et le rapport dit pourquoi. Après la première erreur, plus aucun appel dans le passage.
- Un avis de Claude ne débloque jamais une coupe que le signal interdit, et une suggestion ne coupe jamais l'audio.
- Consignes à Claude en anglais ; la transcription envoyée reste en français.
- Les tests rapides remplacent la CLI par un faux exécutant (`Runner`) ; aucun test n'appelle le vrai Claude.
- Les exemples de coupes ne vont jamais dans le dépôt : `platformdirs.user_data_dir("podcleaner-editor")/cut_examples.jsonl`.
- Marqueurs nommés par leur seul type : `Suggestion`, `Theme song`.
- Valeurs fixées par ce plan : délai par appel 300 s ; tranches des suggestions 900 s, recouvrement 60 s ; au plus 60 exemples et 30 000 caractères d'exemples par appel, les plus récents d'abord ; une phrase se termine sur `.`, `?`, `!`, `…` ou une pause ≥ 0,7 s, et dure au plus 30 s ; un passage retiré devient un exemple à partir de 3 mots ou 1 s ; score de la règle large des consignes : 60.

## Points à surveiller en revue

1. **Claude répond n'importe quoi** : numéros de phrase ou d'élément inexistants, à l'envers, en double, réponse vide ou sans le champ attendu. Chaque élément invalide est ignoré, le reste est gardé, le passage ne plante pas. Tests aux tâches 3, 4, 5 et 7.
2. **Claude échoue au milieu** (délai dépassé à la 5e tranche sur 8, CLI qui se déconnecte) : les réponses déjà reçues restent, plus aucun appel ensuite, et `### Claude's opinions` dit quelles tranches manquent et pourquoi. Tests aux tâches 1 et 7.
3. **Deuxième passage sur le même épisode** : aucun appel à Claude (tout vient du cache) et le même fichier de montage, à la date près. Un cache illisible repart de zéro sans erreur. Test à la tâche 1.
4. **Épisode sans paroles, sans « euh », sans chevauchement ou sans exemples** : aucun appel inutile (pas de question vide), pas de plantage. Tests aux tâches 3, 4, 5, 7 et 8.
5. **`pedit learn` relancé sur le même épisode**, ou avec un montage qui ne vient pas du brut : pas de doublon (les exemples de l'épisode sont remplacés) ; si presque rien ne s'aligne, une erreur claire plutôt que des centaines de faux exemples. Tests à la tâche 6.

---

### Tâche 1 : le client Claude, son cache et le journal des avis

**Fichiers :** `src/podcleaner_editor/claude_cli.py`, `src/podcleaner_editor/advice/__init__.py`, `src/podcleaner_editor/advice/report.py`, `tests/test_claude_cli.py`, `tests/test_advice_report.py`

**Interfaces :**
- `advice/report.py` :
  - `Opinion(kind: str, start: float, end: float, track: str, answer: str, reason: str)` (gelée) ; `kind` vaut `"hesitation"`, `"overlap"`, `"marker"`, `"suggestion"` ou `"theme"`.
  - `Usage(calls: int = 0, cached: int = 0, seconds: float = 0.0, input_tokens: int = 0, output_tokens: int = 0)` (gelée), avec `__add__`.
  - `ClaudeReport(status: str, usage: dict[str, Usage], opinions: tuple[Opinion, ...], missing: tuple[str, ...])` (gelée) ; `missing` liste ce qui n'a pas eu de réponse (ex. `"suggestions, slice 5 of 8"`).
- `claude_cli.py` :
  - `ClaudeClient(cli: str | None, model: str, *, cache_path: Path | None = None, runner: Runner = run_cli, timeout_s: float = 300.0)`.
  - `ClaudeClient.from_settings(settings: Settings, cache_path: Path | None) -> ClaudeClient` : `None` comme `cli` et un `status` qui dit pourquoi quand `claude_enabled` est faux, la CLI absente ou non connectée (`cli_logged_in` faux ; `None` = on essaie).
  - `ClaudeClient.ask(kind: str, system: str, prompt: str, schema: dict) -> dict | None`.
  - `ClaudeClient.available: bool`, `ClaudeClient.status: str`, `ClaudeClient.usage: dict[str, Usage]`.

- [ ] Tests qui échouent dans `tests/test_claude_cli.py`, avec un faux exécutant qui renvoie la sortie JSON de la CLI :
  - `test_ask_reads_structured_output` : `{"structured_output": {"a": 1}, "usage": {"input_tokens": 10, "cache_read_input_tokens": 5, "output_tokens": 3}, "duration_ms": 1200}` → `{"a": 1}` ; `usage["x"] == Usage(calls=1, seconds=1.2, input_tokens=15, output_tokens=3)`.
  - `test_ask_falls_back_to_result_json` : sans `structured_output`, `"result": "{\"a\": 1}"` → `{"a": 1}`.
  - `test_ask_passes_the_exact_flags` : les arguments reçus sont `[cli, "-p", "--output-format", "json", "--model", model, "--system-prompt", system, "--json-schema", json.dumps(schema), "--tools", "", "--no-session-persistence", "--setting-sources", "", "--strict-mcp-config"]`, et le texte arrive sur l'entrée standard.
  - `test_first_error_stops_asking` : pour chaque cas (`is_error: true`, sortie illisible, `subprocess.TimeoutExpired`, `OSError`), `ask` rend `None`, `available` devient faux, `status` commence par `"Stopped after an error"` et cite la cause ; un deuxième `ask` n'appelle pas l'exécutant.
  - `test_answers_are_cached` : deux clients sur le même `cache_path` ; la même question au second n'appelle pas l'exécutant, rend la même réponse et compte `cached=1, calls=0`. Une autre question (autre modèle, autre texte) appelle l'exécutant.
  - `test_broken_cache_starts_afresh` : un cache qui n'est pas du JSON est ignoré puis réécrit.
  - `test_from_settings_status` : `claude_enabled=False` → `status == "Turned off ([claude] enabled = false)."` et aucun appel ; CLI absente → `"Claude Code is not installed."` ; non connectée → `"Claude Code is not logged in (run: claude auth login)."`.
- [ ] Mettre en œuvre. Clé du cache : `sha256` de `json.dumps([model, system, prompt, schema], sort_keys=True)` ; fichier `{"version": 1, "answers": {clé: réponse}}`, écrit sous nom temporaire puis renommé comme `words_cache.save_words`. Une réponse de la CLI qui n'est pas un `dict` est une erreur. Seules les réponses valides vont au cache.
- [ ] `test_usage_adds_up` dans `tests/test_advice_report.py`.
- [ ] `uv run pytest` et `uv run ruff check` passent ; commit `feat(claude): a Claude client with a cache and usage counts / un client Claude avec cache et compte de consommation`.

### Tâche 2 : la transcription en phrases

**Fichiers :** `src/podcleaner_editor/advice/sentences.py`, `tests/test_sentences.py`

**Interfaces :**
- `Sentence(number: int, track: str, start: float, end: float, text: str, first_word: int, last_word: int)` (gelée) ; `first_word`/`last_word` sont les index dans les mots de sa piste.
- `split_sentences(words: dict[str, list[Word]], *, pause_s: float = 0.7, max_s: float = 30.0) -> list[Sentence]` : les phrases de toutes les pistes, triées par début, numérotées à partir de 1.
- `render_numbered(sentences: Sequence[Sentence], *, speakers: bool, film: Sequence[Interval] = ()) -> str` : une ligne par phrase, `"[12] 03:21.4 Julien: texte"` (sans `Julien: ` si `speakers` est faux), suivie de ` (film clip playing)` quand la phrase chevauche un extrait.

- [ ] Tests qui échouent :
  - `test_splits_on_punctuation_and_pauses` : `"Bonjour." "Ça va ?"` → 2 phrases ; deux mots séparés de 0,8 s → 2 phrases ; de 0,5 s → 1.
  - `test_long_sentence_is_cut_at_max_s` : 40 mots sur 40 s sans ponctuation ni pause → 2 phrases, aucune de plus de 30 s.
  - `test_tracks_are_interleaved_and_numbered` : deux pistes → phrases triées par début, numéros 1, 2, 3… sans trou, `track` correct.
  - `test_render_numbered` : format exact ci-dessus, avec et sans prénom, avec la mention d'extrait.
  - `test_no_words` → `[]`.
- [ ] Mettre en œuvre ; tests et Ruff passent ; commit `feat(claude): split the transcript into numbered sentences / découper la transcription en phrases numérotées`.

### Tâche 3 : l'avis sur les « euh »

**Fichiers :** `src/podcleaner_editor/detect/fillers.py`, `src/podcleaner_editor/advice/fillers.py`, `src/podcleaner_editor/pipeline.py` (`markers_of`), `src/podcleaner_editor/report/markdown.py` (`_hesitations`), `tests/test_advice_fillers.py`, `tests/test_pipeline.py`, `tests/test_markdown.py`

**Interfaces :**
- `Filler` gagne `flagged: bool = True` : `False` pour un « euh » laissé dans l'audio par Claude, qui n'a ni marqueur ni ligne dans le tableau des signalés.
- `judge_fillers(fillers: Sequence[Filler], words: dict[str, list[Word]], client: ClaudeClient) -> tuple[list[Filler], list[Opinion]]`.

- [ ] Tests qui échouent :
  - `test_only_cut_fillers_are_sent` : trois « euh », dont un déjà signalé par la règle (`cut is None`) ; le texte envoyé ne contient que les deux coupés, numérotés 1 et 2, chacun avec sa phrase (`split_sentences`) et le « euh » entre crochets.
  - `test_keep_leaves_the_filler_in_the_audio` : réponse `{"items": [{"number": 1, "decision": "keep", "reason": "Breaks the rhythm"}, {"number": 2, "decision": "cut", "reason": "Isolated"}]}` → le premier a `cut=None`, `flagged=False`, `reason == "Kept by Claude: Breaks the rhythm"` ; le second reste coupé ; deux `Opinion(kind="hesitation", …)`.
  - `test_invalid_items_are_ignored` : numéro 7 inexistant, numéro en double, décision inconnue → ignorés ; les « euh » concernés gardent la décision de la règle.
  - `test_no_answer_keeps_the_rule` : `ask` rend `None` → mêmes `Filler`, aucune opinion.
  - `test_nothing_to_judge_asks_nothing` : aucun « euh » coupé → l'exécutant n'est pas appelé.
  - `test_unflagged_filler_has_no_marker` (`test_pipeline.py`) : `markers_of` ne pose pas de `Hesitation` pour `flagged=False`.
  - `test_kept_fillers_are_not_in_the_flagged_table` (`test_markdown.py`).
- [ ] Mettre en œuvre. Consigne : juger si couper le « euh » garde une phrase naturelle ; schéma `{"items": [{"number": int, "decision": "cut"|"keep", "reason": str}]}`. Un seul appel pour tous les « euh » de l'épisode, `kind="hesitations"`.
- [ ] Tests et Ruff passent ; commit `feat(claude): Claude judges the hesitations to cut / Claude juge les hésitations à couper`.

### Tâche 4 : le tri des chevauchements

**Fichiers :** `src/podcleaner_editor/advice/overlaps.py`, `tests/test_advice_overlaps.py`

**Interfaces :**
- `sort_overlaps(events: Sequence[Event], words: dict[str, list[Word]], client: ClaudeClient) -> tuple[list[Event], list[Opinion]]` : rend les événements sans les relances (les autres types intacts).

- [ ] Tests qui échouent :
  - `test_overlap_text` : pour chaque `Event` `OVERLAP`, le texte envoyé contient le numéro, la piste qui tente (`event.track`), ses mots pendant `[start, end]`, et la phrase de l'autre piste qui contient `start`.
  - `test_backchannel_is_removed` : réponse `{"items": [{"number": 1, "decision": "backchannel", "reason": "Just 'ouais'"}]}` → l'événement disparaît, une `Opinion(kind="overlap", answer="backchannel")` ; `attempt` → l'événement reste, avec une opinion.
  - `test_other_events_untouched`, `test_invalid_items_are_ignored`, `test_no_overlap_asks_nothing`, `test_no_answer_keeps_every_overlap`.
- [ ] Mettre en œuvre ; un appel, `kind="overlaps"` ; schéma `{"items": [{"number": int, "decision": "attempt"|"backchannel", "reason": str}]}`.
- [ ] Tests et Ruff passent ; commit `feat(claude): Claude sets backchannels aside from the overlaps / Claude écarte les relances des chevauchements`.

### Tâche 5 : les consignes vocales douteuses

**Fichiers :** `src/podcleaner_editor/config.py`, `src/podcleaner_editor/detect/markers.py`, `src/podcleaner_editor/advice/markers.py`, `tests/test_markers.py`, `tests/test_advice_markers.py`, `tests/test_config.py`

**Interfaces :**
- Réglage `marker_loose_score: float = 60.0`, TOML `[markers] loose_score`, commentaire `With Claude: a word this close to the trigger is shown to Claude as a possible instruction.`
- `MarkerCandidate(track: str, first: int, last: int)` (gelée) dans `detect/markers.py` : index des mots de la piste.
- `find_marker_candidates(words: list[Word], track: str, kept: Sequence[Marker], settings: Settings) -> list[MarkerCandidate]` : un mot dont `fuzz.ratio` au déclencheur est ≥ `marker_loose_score`, à n'importe quelle place dans la phrase, suivi dans `marker_max_s` d'un mot de `cut_words` ou `clip_words` ; la candidate va de ce mot (ou du « dis » qui le précède) au mot d'action, étendue jusqu'à la fin de phrase ou pause comme `_end`. Les passages déjà couverts par un marqueur de la règle stricte sont exclus.
- `review_candidates(candidates: Sequence[MarkerCandidate], words: dict[str, list[Word]], client: ClaudeClient) -> tuple[list[Event], list[Opinion]]`.

- [ ] Tests qui échouent :
  - `test_loose_rule_finds_what_the_strict_rule_misses` : « alors Claude on va couper ce passage » (appel pas en début de phrase) et « dis Clode, supprime ça » (score entre 60 et 80) sont des candidates ; « Claude Chabrol a tourné » sans mot d'action ne l'est pas ; une consigne déjà trouvée par `find_markers` ne l'est pas.
  - `test_candidate_becomes_a_marker` : réponse `{"items": [{"number": 1, "decision": "cut_request", "first_word": 2, "last_word": 6, "reason": "…"}]}` (mots numérotés dans le texte envoyé) → un `Event(CUT_REQUEST, start du mot 2, end du mot 6, track, "Claude: …", source="claude")` ; `clip_to_add` → `CLIP_TO_ADD` ; `none` → rien, une opinion.
  - `test_word_numbers_outside_the_candidate_are_ignored`, `test_no_candidate_asks_nothing`.
  - `test_loose_score_read_from_toml`, l'aller-retour du modèle tient.
- [ ] Mettre en œuvre ; un appel, `kind="markers"`. Les consignes de Claude ne sont jamais coupées de l'audio, même avec `cut_instructions = true`.
- [ ] Tests et Ruff passent ; commit `feat(claude): Claude recognizes badly worded spoken instructions / Claude reconnaît les consignes vocales mal formulées`.

### Tâche 6 : les exemples de coupes et `pedit learn`

**Fichiers :** `src/podcleaner_editor/advice/examples.py`, `src/podcleaner_editor/pipeline.py`, `src/podcleaner_editor/cli.py`, `tests/test_examples.py`, `tests/test_cli.py`

**Interfaces :**
- `CutExample(episode: str, fingerprint: str, text: str, before: str, after: str, duration_s: float, added_on: str)` (gelée) ; `before`/`after` : jusqu'à 15 mots de chaque côté.
- `fingerprint(path: Path) -> str` : `f"{path.name}:{taille}:{sha256 du premier Mio, 16 premiers caractères hex}"`.
- `removed_passages(raw: list[Word], edited: list[Word], episode: str, fingerprint: str, added_on: str) -> list[CutExample]` : `difflib.SequenceMatcher(None, a, b, autojunk=False)` sur les mots normalisés (`normalize`, mots vides retirés) ; un passage `delete`, ou un `replace` dont le côté brut a au moins 3 mots de plus, devient un exemple s'il fait ≥ 3 mots ou ≥ 1 s ; les ajouts du montage (`insert`) sont ignorés.
- `examples_path() -> Path` : `user_data_dir("podcleaner-editor") / "cut_examples.jsonl"`.
- `load_examples(path: Path, exclude: Collection[str] = ()) -> list[CutExample]` : les plus récents d'abord, sans ceux dont `fingerprint` est dans `exclude` ; lignes illisibles ignorées.
- `save_examples(path: Path, examples: Sequence[CutExample]) -> None` : remplace les exemples de même `fingerprint`, garde les autres, écriture sous nom temporaire puis renommage.
- `pipeline.learn(raw: Sequence[Path], edited: Path, name: str, settings: Settings, *, transcriber: Transcriber | None = None, progress=…) -> int` : transcrit chaque fichier entier (VAD puis passages, comme `analyze`, cache des mots dans `user_cache_dir("podcleaner-editor")/learn/`), mêle les mots des voix brutes par ordre de début, enregistre et rend le nombre d'exemples. `EditorError("The edit does not match the raw: only N% of its words were found in it.")` si moins de 50 % des mots du montage s'alignent.
- CLI : `pedit learn --raw <wav> [--raw <wav>] --edited <wav> [--name <nom>] [--config …]` ; nom par défaut : le nom du montage sans extension ; affiche `Learned N cut examples from <nom> (<chemin>).`

- [ ] Tests qui échouent :
  - `test_removed_passage_becomes_an_example` : brut « a b c d e f g h », montage « a b g h » → un exemple `text == "c d e f"`, `before == "a b"`, `after == "g h"`.
  - `test_small_differences_are_ignored` : un mot changé ou retiré seul → aucun exemple ; deux mots retirés qui durent 1,2 s → un exemple.
  - `test_insertions_are_ignored` : un générique ajouté au montage ne donne rien.
  - `test_examples_round_trip_and_replace` : enregistrer deux épisodes, puis le premier à nouveau avec un seul exemple → 1 + exemples du second ; `load_examples(exclude={fp1})` ne rend que le second ; une ligne cassée est ignorée.
  - `test_fingerprint_changes_with_content`.
  - `test_learn_rejects_an_unrelated_edit` (faux transcripteur, deux textes sans rapport) → `EditorError`.
  - `test_learn_command` (`test_cli.py`, faux transcripteur par `monkeypatch`) : code 0 et la ligne affichée.
- [ ] Mettre en œuvre ; tests et Ruff passent ; commit `feat(learn): learn cut examples from an edited episode / apprendre des exemples de coupes d'un épisode monté`.

### Tâche 7 : les suggestions de coupe et le générique

**Fichiers :** `src/podcleaner_editor/events.py`, `src/podcleaner_editor/advice/suggestions.py`, `tests/test_suggestions.py`

**Interfaces :**
- `EventType.THEME_SONG = "Theme song"`.
- `SUGGESTION_KINDS = ("spoken_cut_request", "mistake", "backchannel", "false_start", "spoiler", "off_topic", "repetition", "other")`.
- `slices(sentences: Sequence[Sentence], *, length_s: float = 900.0, overlap_s: float = 60.0) -> list[list[Sentence]]` : une phrase appartient à chaque tranche où elle commence ; tranche suivante à `length_s - overlap_s`.
- `examples_text(examples: Sequence[CutExample], *, max_count: int = 60, max_chars: int = 30_000) -> str`.
- `suggest_cuts(sentences: Sequence[Sentence], film: Sequence[Interval], examples: Sequence[CutExample], client: ClaudeClient, *, speakers: bool) -> tuple[list[Event], list[Opinion], list[str]]` : événements `SUGGESTION` et au plus un `THEME_SONG`, opinions, tranches manquantes.

- [ ] Tests qui échouent :
  - `test_slices_overlap` : phrases toutes les 10 s sur 30 min → 3 tranches, la 2e commence à 840 s, chaque phrase dans au moins une tranche.
  - `test_suggestion_event` : réponse `{"passages": [{"first": 3, "last": 5, "kind": "mistake", "confidence": "sure", "reason": "Wrong actor, corrected right after"}], "opening_end": 2}` sur la 1re tranche → un `Event(SUGGESTION, début de la phrase 3, fin de la phrase 5, track de la phrase 3, "Claude (mistake, sure): Wrong actor, corrected right after", source="claude")` et un `Event(THEME_SONG, fin de la phrase 2, fin de la phrase 2, …)`.
  - `test_opening_end_only_from_the_first_slice`.
  - `test_invalid_passages_are_ignored` : numéros hors de la tranche, `first > last`, sorte ou certitude inconnue → ignorés.
  - `test_passages_on_film_clips_are_dropped`.
  - `test_overlapping_slices_are_merged` : la même suggestion rendue par deux tranches voisines → un seul événement.
  - `test_failure_keeps_earlier_slices` : la 3e tranche échoue → les suggestions des 1re et 2e restent, `missing == ["suggestions, slice 3 of 3"]`, plus d'appel.
  - `test_examples_text_limits` : 100 exemples → au plus 60, et au plus 30 000 caractères, les plus récents d'abord ; aucun exemple → une phrase qui le dit.
  - `test_no_sentence_asks_nothing`.
- [ ] Mettre en œuvre. Consigne : le rôle (monteur du podcast), le format de l'émission (phrase d'ouverture à trois affirmations puis générique), les sortes de coupes de Julien avec un exemple de chaque (tableau de la conception), « ne signale que ce que Julien couperait probablement, pas tout ce qui se discute », puis les exemples et la tranche numérotée (`render_numbered`). Schéma : `{"passages": [{"first": int, "last": int, "kind": enum, "confidence": "sure"|"maybe", "reason": str}], "opening_end": int|null}`. `kind="suggestions"`.
- [ ] Tests et Ruff passent ; commit `feat(claude): Claude suggests what to fix or remove / Claude suggère ce qu'il faut corriger ou retirer`.

### Tâche 8 : l'étape dans la chaîne, le fichier de montage, la CLI

**Fichiers :** `src/podcleaner_editor/advice/stage.py`, `src/podcleaner_editor/pipeline.py`, `src/podcleaner_editor/report/markdown.py`, `tests/test_stage.py`, `tests/test_pipeline.py`, `tests/test_markdown.py`

**Interfaces :**
- `Advice(fillers: list[Filler], events: list[Event], report: ClaudeReport)` (gelée).
- `advise(episode: Episode, words: dict[str, list[Word]], fillers: list[Filler], events: list[Event], film: Sequence[Interval], examples: Sequence[CutExample], client: ClaudeClient, settings: Settings, progress=…) -> Advice` : enchaîne `judge_fillers`, `sort_overlaps` (`separate` seulement), `review_candidates`, `suggest_cuts` ; s'arrête de demander dès que `client.available` est faux ; construit le `ClaudeReport`.
- `analyze(…, client: ClaudeClient | None = None, examples: Sequence[CutExample] = ())` : sans `client`, ou sans transcription, aucun changement ; sinon `advise()` juste après `_outside_instructions`, avant le calcul de `speech_cuts`.
- `AnalysisResult` gagne `claude: ClaudeReport | None = None`.
- `run()` crée `ClaudeClient.from_settings(settings, out_dir / f"{episode.name}.claude.json")` et charge `load_examples(examples_path(), exclude={fingerprint(t.info.path) for t in episode.voices})`.

- [ ] Tests qui échouent :
  - `test_advise_runs_each_kind_once` : faux exécutant qui répond selon le `kind` ; quatre appels avec `separate`, trois avec `mixed` (pas de chevauchements).
  - `test_advise_stops_after_an_error` : la 1re question échoue → aucun autre appel, `report.status` le dit, tout reste comme la règle l'a décidé.
  - `test_analyze_without_client_is_unchanged` : même `AnalysisResult` qu'aujourd'hui sur l'audio de test généré.
  - `test_claude_events_reach_the_markers` (`test_pipeline.py`) : un `SUGGESTION` et un `THEME_SONG` donnent des marqueurs `Suggestion` et `Theme song` dans `markers_of`.
  - `test_run_excludes_the_episode_examples` : un exemple dont l'empreinte est celle d'une voix de l'épisode n'est pas dans le texte envoyé.
  - `test_second_run_asks_nothing` : deux `run(…, dry_run=True)` de suite → l'exécutant n'est appelé qu'au premier.
  - `test_claude_section` (`test_markdown.py`) : `### Claude's opinions` contient la ligne d'état, un tableau `| Question | Calls | From cache | Time | Input tokens | Output tokens |`, les parties manquantes, puis `| Original | Final | Track | Question | Opinion | Reason |` pour chaque opinion ; sans Claude, la ligne d'état seule (`None: processed without Claude.` reste quand `claude` est `None`).
- [ ] Mettre en œuvre ; tests rapides, `uv run pytest -m slow` (sans Claude : enregistrement de test inchangé) et Ruff passent ; commit `feat(claude): ask Claude during the analysis and report its opinions / demander l'avis de Claude pendant l'analyse et l'écrire dans le fichier de montage`.

### Tâche 9 : essai réel et documentation

**Fichiers :** `README.md`, `README.fr.md`, `CHANGELOG.md`, `CHANGELOG.fr.md`, `CLAUDE.md`, `docs/spec.md`, `docs/spec.fr.md`, `docs/superpowers/plans/2026-11-05-roadmap.md`, `docs/superpowers/plans/2026-11-05-roadmap.fr.md`

- [ ] Sur `samples/pedit`, avec Claude connecté : `uv run pedit run … --dry-run`. Les 3 chevauchements, 3 marqueurs et 6 « euh » attendus restent, ou chaque changement a sa raison dans `### Claude's opinions`. Relancer : aucun appel.
- [ ] Sur *The Night Before* (sans piste film : un WAV silencieux de même durée fait par ffmpeg, dans le dossier temporaire) : `uv run pedit learn --raw "<brut>" --edited "<montage>"` puis `uv run pedit run --voice "<brut>" --film <silence> --out <dossier temporaire> --dry-run`. Compter les coupes de Julien retrouvées et les suggestions sans coupe, relever les appels, le temps et les jetons, et donner la liste à Julien pour son avis.
- [ ] Documentation dans les deux langues : `pedit learn` et la section `### Claude's opinions` dans le README, le journal des versions, `CLAUDE.md` (commandes, décisions), la ligne M5 de la feuille de route (fait, avec les mesures de *The Night Before*) et la ligne « Suggestions de coupe » du cahier des charges (marqueurs, pas de coupe).
- [ ] `graphify update .` ; commit `docs(claude): document the Claude layer and pedit learn / documenter la couche Claude et pedit learn`.
