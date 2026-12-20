# podcleaner-editor

**Français** · [English](README.md)

Un outil en ligne de commande qui fait le travail répétitif du montage d'un épisode de podcast, du fichier brut aux pistes prêtes à finaliser à la main dans Logic Pro. Il remplace Auphonic pour le son et prépare le travail manuel restant avec des timecodes.

> **État : en route vers la 1.0.0.** Le montage fonctionne (jalons 1 à 5 : blancs, chevauchements, extraits de film, transcription, hésitations, marqueurs vocaux, les pistes montées, le mixage et les marqueurs, le son studio, puis les avis de Claude et les suggestions de coupe) ; le jalon 6 ajoute les enregistrements sans film, le skill `pre-edit` pour Claude Code et l'environnement des contributeurs. Avant la 1.0.0, les réglages du son studio sont validés à l'oreille et les marqueurs dans Logic Pro. Voir la [feuille de route](docs/superpowers/plans/2026-11-05-roadmap.fr.md).

## Ce qu'il fait

- **Son studio** : réduction du bruit et de la réverb (DeepFilterNet 3, deux passages), puis passe-haut, EQ et compresseur sur chaque voix, et un seul gain commun pour que le mixage tombe à -16 LUFS et -1 dBTP.
- **Blancs** : raccourcit à environ 0,4 s tout silence de plus de 1 s où toutes les pistes se taisent, avec un fondu.
- **Hésitations** : retire les « euh » isolés qui ne cassent pas la phrase, signale les autres ; Claude peut garder celui dont la coupe casserait la phrase.
- **Paroles qui se chevauchent** : pose un timecode chaque fois qu'une personne tente de parler par-dessus l'autre sans prendre la parole ; Claude écarte les relances et les rires.
- **Marqueurs vocaux** : repère les consignes dites à voix haute à Claude, un appel en début de phrase, « dis Claude » ou « Claude » suivi d'une virgule ou d'une pause (pour qu'un prénom comme « Claude Chabrol » ne compte pas), puis un verbe d'action, comme « Dis Claude, on va couper ce passage-là » ou « Claude, ajoute un extrait ici », et pose un marqueur ; la consigne reste dans l'audio, à couper à la main (`[markers] cut_instructions = true` la coupe). Claude reconnaît aussi les consignes mal formulées ou mal transcrites.
- **Extraits de film** : repère chaque passage diffusé pendant l'enregistrement, grâce à l'activité sur la piste film (quand l'épisode en a une).
- **Suggestions de coupe** : Claude lit la transcription et pose un marqueur `Suggestion` là où il faudrait corriger ou retirer quelque chose (une coupe demandée en passant, une erreur puis sa correction, une relance, un faux départ, un spoiler, une digression, une réplique de film redite), avec sa confiance et la raison ; rien n'est coupé, tu écoutes et tu décides. Un marqueur `Theme song` se pose à la fin de la phrase d'ouverture.

Le mode `--dry-run` écrit le rapport et les timecodes sans toucher à l'audio.

## Deux formes d'enregistrement

| Forme | Tu fournis | À savoir |
| --- | --- | --- |
| Pistes séparées | un WAV par voix, plus le WAV de la piste film s'il y en a une | tout ce qui précède |
| Voix mélangées | un WAV stéréo avec les deux voix, plus le WAV de la piste film s'il y en a une | les chevauchements ne peuvent être ni repérés ni coupés, un « euh » n'est retiré que si personne d'autre ne parle en même temps, une seule chaîne de son pour les deux voix |

## Sorties

- Les pistes de voix, passées à la porte comme Strip Silence de Logic Pro (silence numérique là où la personne ne parle pas), et la piste film, toutes coupées aux mêmes endroits avec un fondu enchaîné à chaque raccord pour rester synchronisées, plus un mixage stéréo (une simple somme des pistes), le tout à un seul gain commun, le film d'abord amené au niveau des voix : -16 LUFS et -1 dBTP pour le mixage.
- Un fichier de montage Markdown par épisode : les timecodes (sur l'audio original et sur l'audio final) et un rapport (loudness avant et après, ce qui a été retiré, ce qui a été signalé).
- Des marqueurs dans un fichier MIDI et dans le WAV du mixage, pour Logic Pro et Cakewalk.

## Installer

```bash
brew install ffmpeg            # macOS (Windows : winget install ffmpeg)
uv tool install git+https://github.com/IvesPower/podcleaner-editor
```

`podcleaner-editor` et son alias court `pedit` sont la même commande. Le programme s'affiche en anglais. Dans un terminal, il commence par son titre en pixel art (`--no-banner` ou `PODCLEANER_EDITOR_NO_BANNER=1` pour le masquer).

Pour pré-monter depuis [Claude Code](https://claude.com/claude-code) en langage courant, ajoute aussi le plugin (facultatif, la CLI marche seule) :

```bash
claude plugin marketplace add IvesPower/podcleaner-editor
claude plugin install podcleaner-editor@podcleaner-editor
```

## Configurer

```bash
pedit init            # quelques questions, puis écrit ton fichier de configuration
pedit config          # affiche la configuration telle qu'elle est lue, défauts compris
pedit config --path   # seulement l'emplacement du fichier
```

`pedit init` demande le dossier des épisodes montés, le dossier où tu exportes les enregistrements bruts (facultatif, utilisé par le skill Claude Code), ta façon d'enregistrer (un fichier par voix, ou les deux voix sur un fichier stéréo), les prénoms des deux voix, et s'il faut utiliser Claude ; il vérifie que Claude Code est installé et connecté. Tes réponses actuelles sont proposées par défaut quand tu le relances. Tous les autres réglages sont dans le fichier, commentés. `pedit init --no-input` écrit le fichier commenté sans poser de questions.

## Lancer

Sans `--dry-run`, `run` écrit aussi l'audio monté ; avec `--dry-run`, il n'écrit que le fichier de montage. Un `--dry-run` après un passage complet laisse en place les fichiers audio précédents : ils peuvent ne plus correspondre au nouveau fichier de montage.

```bash
# Un fichier par voix
pedit run --voice julien.wav --voice franck.wav --film film.wav --out "Episode 42"

# Les deux voix sur un seul fichier stéréo
pedit run --voice voix.wav --film film.wav --out "Episode 42"

# Les voix seules, sans piste film
pedit run --voice voix.wav --out "Episode 42"

# Analyse seule : le fichier de montage, sans audio
pedit run --voice julien.wav --voice franck.wav --film film.wav --out "Episode 42" --dry-run
```

`--film` est facultatif : sans lui, aucun extrait de film n'est cherché, il n'y a ni gain du film ni fichier `.film.wav`, et le mixage est la somme des voix ; le fichier de montage indique « Film track: none ».

La commande écrit `Episode 42/Episode 42.edit.md` : les marqueurs vocaux, les extraits de film et les tentatives de parler par-dessus l'autre, avec leurs timecodes sur l'audio original et sur l'audio monté ; puis un rapport : les longs blancs et les « euh » qui seront retirés, les « euh » seulement signalés (avec leurs timecodes et les mots autour), et ce qui a été transcrit. `--name` donne le nom de l'épisode (par défaut, le nom du dossier `--out`). Avec un dossier de sortie réglé par `pedit init`, `--name "Episode 42"` suffit : les fichiers vont dans `<dossier de sortie>/Episode 42/`.

Seuls les passages où quelqu'un parle sont transcrits, avec Whisper (mlx-whisper sur Apple silicon, faster-whisper ailleurs). Le premier lancement télécharge le modèle Whisper, environ 1,6 Go, une seule fois. Les mots entendus sont gardés dans `Episode 42/Episode 42.words.json` : relancer sur les mêmes fichiers ne retranscrit pas.

La commande écrit aussi, dans le même dossier :

- `Episode 42.<voix>.wav` : une piste par voix (une seule pour les deux voix si elles arrivent mélangées), passée à la porte et coupée, au format des bruts ;
- `Episode 42.film.wav` : la piste film (s'il y en a une), coupée aux mêmes endroits, sans porte ;
- `Episode 42.mix.wav` : le mixage stéréo, avec les marqueurs inscrits dedans ;
- `Episode 42.markers.mid` : les marqueurs seuls, dans un fichier MIDI.

Chaque marqueur porte seulement son type : `Requested cut`, `Clip to add`, `Film clip`, `Overlap`, `Hesitation` pour un « euh » qui n'a pas pu être coupé, `Suggestion` et `Theme song` (de Claude). Les raisons sont dans le fichier de montage.

Un épisode de 2 h 10 pèse environ 2,3 Go par piste. Le traitement du son demande en plus des copies en float de chaque piste, en plus des sorties (environ 11 Go de plus pour un épisode de 2 h 10 en stéréo float, soit environ 22 Go libres en tout) ; le programme vérifie d'abord la place libre sur le disque, et une erreur ne laisse aucun fichier à moitié écrit.

### Importer dans Logic Pro

1. Glisser les pistes (`.<voix>.wav` et `.film.wav`) dans le projet, toutes au début : elles ont la même durée et restent synchronisées.
2. Les marqueurs : soit **Fichier > Importer > Fichier MIDI** avec `Episode 42.markers.mid`, soit **Importer les marqueurs depuis un fichier audio** sur le mixage. Lequel des deux tombe le mieux reste à confirmer dans Logic.

### Son studio

Chaque piste de voix passe deux fois par DeepFilterNet 3 (bruit et réverb courte ; `[sound] denoise_passes`, 2 par défaut, choisi à l'oreille), puis par des filtres ffmpeg (passe-haut, EQ, compresseur) ; le film n'est pas traité, seulement mis au niveau et limité : son propre gain l'amène au volume des voix, pour que ses extraits passent au niveau de la parole (aucun gain quand l'analyse n'a trouvé aucun extrait de film). Puis un limiteur sur chaque piste, et un autre lié entre elles pour que le mixage reste leur somme, permettent à un seul gain, commun à toutes les pistes et au mixage, d'amener le mixage à -16 LUFS sans dépasser -1 dBTP ; quand le pic réel l'arrête avant la cible, le fichier de montage le dit. Le premier lancement télécharge une fois le modèle DeepFilterNet. `--dry-run` ne fait aucun traitement du son.

La section `### Sound` du fichier de montage donne la chaîne, le gain du film, le gain commun, ce que le limiteur lié a baissé (passages, secondes, baisse la plus forte), et le volume et le pic réel de chaque fichier avant et après. La section `[sound]` de la configuration la règle : `enabled`, `denoise` (`false` garde les seuls filtres ffmpeg), `filters` (la chaîne de filtres ffmpeg, à régler à l'oreille), `target_lufs` (-16,0) et `true_peak_db` (-1,0).

## Pré-monter depuis Claude Code

Avec le plugin installé, demande à Claude Code en langage courant : « pré-monte le dernier épisode », « pre-edit yesterday's episode ». Le skill `pre-edit` trouve les fichiers WAV (ceux que tu nommes, sinon les plus récents du dossier des enregistrements bruts réglé par `pedit init`), déduit la forme d'enregistrement et s'il y a une piste film, te montre la commande `pedit run` et attend ton accord. Puis il la lance et résume en quelques lignes : les fichiers écrits, les marqueurs par type, l'état de Claude, les avertissements, et l'import dans Logic Pro. Il ne modifie jamais ta configuration ni tes fichiers.

## Claude, en option

Tout le traitement du signal tourne en local avec des outils open source (ffmpeg, DeepFilterNet, Silero VAD, Whisper). Si [Claude Code](https://claude.com/claude-code) est installé et connecté (`claude auth login`), l'outil demande à Claude, par ton abonnement Claude et jamais par une clé d'API, de trancher là où une règle fixe échoue. Claude lit la transcription horodatée, jamais l'audio, et chacun de ses avis est journalisé dans le fichier de montage. Sans Claude Code, des règles fixes s'appliquent.

Claude est interrogé tour à tour sur les « euh » que les règles couperaient, les chevauchements (pistes séparées seulement), les passages qui sont peut-être des consignes parlées, puis pour les suggestions de coupe (la transcription en tranches d'environ 15 minutes). La section `### Claude's opinions` du fichier de montage donne l'état (utilisé, non connecté, désactivé, arrêté après une erreur), les appels, le temps et les jetons par sorte de question, les tranches restées sans réponse si Claude s'est arrêté en route, et chaque avis avec son timecode et sa raison. Les réponses sont gardées dans `Episode 42/Episode 42.claude.json` : relancer ne redemande rien à Claude. `[claude] enabled = false` le désactive.

### Apprendre des épisodes montés

```bash
pedit learn --raw brut.wav --edited "Episode 41 monté.wav"
pedit learn --raw julien.wav --raw franck.wav --edited "Episode 41 monté.wav"
```

`pedit learn` transcrit un enregistrement brut et ton montage à la main, les compare mot à mot et garde chaque passage retiré (au moins 3 mots ou 1 s) comme exemple, avec les phrases autour. Les exemples vont dans `cut_examples.jsonl`, dans le dossier de données de l'utilisateur (hors du dépôt : ils contiennent les paroles des épisodes) ; réapprendre le même épisode remplace ses exemples. `run` montre ensuite à Claude tes exemples les plus récents pour que ses suggestions suivent ton goût, jamais ceux tirés du brut qu'il traite. `learn` ne demande rien à Claude.

## Prérequis

- macOS ou Windows
- Python 3.11 (DeepFilterNet ne gère pas encore 3.12), avec [uv](https://docs.astral.sh/uv/)
- [ffmpeg](https://ffmpeg.org/) dans le `PATH` (`brew install ffmpeg` sur macOS, `winget install ffmpeg` sur Windows)
- En entrée : fichiers WAV uniquement

## Documentation

| Document | English | Français |
| --- | --- | --- |
| Cahier des charges | [docs/spec.md](docs/spec.md) | [docs/spec.fr.md](docs/spec.fr.md) (fait foi) |
| Feuille de route | [roadmap](docs/superpowers/plans/2026-11-05-roadmap.md) | [feuille de route](docs/superpowers/plans/2026-11-05-roadmap.fr.md) |
| Plan du jalon 1 | [M1 plan](docs/superpowers/plans/2026-11-05-m1-foundations-analysis.md) | [plan M1](docs/superpowers/plans/2026-11-05-m1-foundations-analysis.fr.md) |
| Plan du jalon 2 | [M2 plan](docs/superpowers/plans/2026-11-22-m2-transcription-markers.md) | [plan M2](docs/superpowers/plans/2026-11-22-m2-transcription-markers.fr.md) |
| Plan du jalon 4 | [M4 plan](docs/superpowers/plans/2026-11-28-m4-studio-sound.md) | [plan M4](docs/superpowers/plans/2026-11-28-m4-studio-sound.fr.md) |
| Plan du jalon 5 | [M5 plan](docs/superpowers/plans/2026-12-13-m5-claude-layer.md) | [plan M5](docs/superpowers/plans/2026-12-13-m5-claude-layer.fr.md) |
| Journal des versions | [CHANGELOG.md](CHANGELOG.md) | [CHANGELOG.fr.md](CHANGELOG.fr.md) |

## Contribuer

Les pull requests sont les bienvenues. `main` est protégée et chaque PR est approuvée par le mainteneur. Les commits et les titres de PR suivent Conventional Commits, en anglais puis en français. Voir [CONTRIBUTING.fr.md](CONTRIBUTING.fr.md).

## Licence

[MIT](LICENSE)
