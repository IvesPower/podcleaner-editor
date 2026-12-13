# M5 : la couche Claude, conception

**Français** · [English](2026-12-13-m5-claude-layer-design.md)

13 déc. 2026 · Julien et Claude · Cahier des charges : [`docs/spec.fr.md`](../../spec.fr.md) · Feuille de route : [`2026-11-05-roadmap.fr.md`](../plans/2026-11-05-roadmap.fr.md)

## Pourquoi

Monter un épisode de 1 h 45, c'est d'abord le réécouter en entier pour trouver ce qu'il faut corriger ou retirer. Julien veut que Claude fasse ce repérage : **Claude lit la transcription et pose des marqueurs dans le fichier de montage et dans Logic Pro, aux endroits à corriger ou à retirer, avec la raison**. Julien garde la main : il écoute chaque marqueur et décide.

Les autres usages prévus par le cahier des charges restent dans le jalon (choix de Julien, 13 déc. 2026) :

1. juger si un « euh » peut être coupé sans casser la phrase ;
2. écarter des chevauchements les relances (« oui », « mmh ») et les rires ;
3. reconnaître les consignes vocales mal formulées ou mal transcrites ;
4. **repérer ce qu'il faudrait corriger ou retirer** (le cœur du jalon) ;
5. choisir les réglages du son à partir des mesures de chaque piste.

## Ce que Julien coupe : l'épisode *The Night Before*

Julien a monté à la main *The Night Before* (brut : un WAV stéréo des deux voix, 1 h 46 min 13 s ; montage : 1 h 45 min 03 s, générique et 16 extraits du film ajoutés). Les deux versions ont été transcrites (mlx-whisper large-v3-turbo, ~8 min chacune, ~23 500 mots) puis comparées mot à mot. Environ 85 s ont été retirées. Ce qui part :

| Sorte de coupe | Exemples dans le brut |
| --- | --- |
| Consigne de coupe dite en passant, sans « dis Claude » | « non on va l'effacer ça » (~8 min, ~19 s retirées autour), « ah bah fallait pas le dire ça, tu le couperas » (1 h 45) |
| Erreur puis correction | « Pour moi Sex Friends c'est le film avec Vince Vaughn et Jennifer Aniston. Ah non c'est La Rupture ça pardon. Ah non c'est Ashton Kutcher. Une chance sur deux. » (~32 min, ~30 s retirées) |
| Relances et petites approbations | « ouais ouais et », « oui bah oui », « ouais ok bah », « oh oui oui clairement » |
| Réplique du film redite ou entendue dans les micros, là où l'extrait est inséré | « félicitations vous allez passer la meilleure soirée de votre vie… », « Un juif a encore crucifié le Messie ! » |
| Information à ne pas donner | « on arrive bientôt à la fin de la saison, il nous reste un épisode » |
| Faux départs et bouts de phrase | « parce que… Alors, », « et du coup elle lui dit casse-toi » |
| Petites digressions | une partie de l'aparté sur les mises à jour de la Switch 2 |

Le format de l'émission compte aussi : chaque épisode commence par une phrase de trois affirmations, puis vient le générique (`music/generique pizza ananar_1.wav`, posé à la main).

## Buts, non-buts, anti-buts

**Buts**

- Des marqueurs `Suggestion` aux endroits à corriger ou retirer, avec la raison dans le fichier de montage, guidés par les coupes réelles de Julien.
- Un marqueur `Theme song` à la fin de la phrase d'ouverture.
- Des « euh » coupés ou gardés selon le sens, des chevauchements sans les relances, des consignes vocales reconnues malgré leur formulation.
- Chaque avis de Claude écrit dans le fichier de montage, avec le nombre d'appels, le temps et les jetons consommés.
- Une commande `pedit learn` qui transforme chaque épisode monté en exemples.

**Non-buts**

- Claude ne coupe rien de lui-même pour les suggestions : il pose des marqueurs.
- Claude n'écoute pas l'audio : il lit la transcription et les mesures.
- Pas d'insertion automatique du générique ni des extraits du film.
- Pas de clé d'API, pas de SDK `anthropic`.

**Anti-buts** (ce qui ferait échouer le jalon même s'il « marche »)

- Des dizaines de suggestions sans intérêt par épisode : Julien arrêterait de les lire. Il n'y a pas de nombre idéal (ça dépend de l'épisode) : c'est la justesse qui compte.
- Un passage sans Claude qui se comporte autrement qu'aujourd'hui.
- Un avis de Claude qui autorise une coupe que le signal interdit (autre parole, film).
- Des centaines d'appels qui prennent une demi-heure ou vident l'abonnement.

## Contraintes

- Claude passe par la CLI Claude Code connectée (abonnement), lancée sans outils, sans session gardée, sans réglages ni MCP, depuis un dossier temporaire et sans `ANTHROPIC_API_KEY` (comme podcleaner-clips, sans son chemin d'API). Après une erreur, on arrête de solliciter Claude pour le reste du passage.
- Tout fonctionne sans Claude : chaque usage a un repli, la règle d'aujourd'hui.
- Fonctionne avec les deux formes d'enregistrement (`separate`, `mixed`) ; les chevauchements n'existent qu'avec `separate`.
- Tests rapides sans modèle ni réseau : la CLI est remplacée par un faux exécutant.
- macOS et Windows, chemins via `pathlib`, texte en `utf-8`.
- Code et sorties en anglais ; les consignes à Claude sont en anglais, la transcription envoyée reste en français.

## Approches envisagées

| Approche | Ce qu'elle fait | Pour | Contre |
| --- | --- | --- | --- |
| **A. Un appel par sorte de question, en lot** (choisie) | Tous les « euh » dans un appel, tous les chevauchements dans un autre, etc. ; les suggestions lisent l'épisode par tranches d'~15 min | Une dizaine à une vingtaine d'appels, quelques minutes ; chaque réponse se vérifie ; une erreur ne fait perdre qu'une sorte d'avis | Un découpage en tranches à gérer pour les suggestions |
| B. Un seul gros appel | Toute la transcription et toutes les questions d'un coup | Le moins d'appels | Réponse énorme et difficile à vérifier ; lecture moins attentive sur 1 h 45 ; une erreur fait tout perdre |
| C. Un appel par élément | Un appel par « euh », par chevauchement… (comme podcleaner-clips) | Le plus simple à écrire | Plusieurs centaines d'appels, 20 à 40 min par épisode, beaucoup d'abonnement |

Julien a choisi **A** le 13 déc. 2026.

## Conception

### Le client Claude

`claude_cli.py` garde `find_cli`, `cli_logged_in` et `run_cli`, et gagne un client (`ClaudeClient`) qui :

- pose une question : consigne système, texte, schéma JSON de la réponse → un `dict`, ou `None` ;
- lance `claude -p --output-format json --model <[claude] model> --system-prompt … --json-schema … --tools "" --no-session-persistence --setting-sources "" --strict-mcp-config`, le texte sur l'entrée standard, avec un délai maximal par appel ;
- lit `structured_output` (sinon `result` décodé en JSON) ;
- après la première erreur (CLI absente ou non connectée, délai dépassé, `is_error`, réponse illisible), cesse de solliciter Claude pour le reste du passage et garde un avertissement ;
- compte pour chaque sorte de question : appels, temps passé, jetons d'entrée et de sortie lus dans la réponse de la CLI (`usage`).

`[claude] enabled = false` coupe tout. `init` vérifie déjà la connexion (M1) : rien à ajouter.

### Où Claude intervient dans la chaîne

Une étape **Avis de Claude** s'ajoute à la fin de `analyze()`, après les règles et avant le calcul des coupes. Elle reçoit les mots de chaque piste, les événements, les « euh » et les mesures, et rend les mêmes objets, modifiés, plus le journal des avis. Elle tourne aussi avec `--dry-run`, qui sert justement à relire le rapport.

Les avis sont gardés dans un cache à côté de celui des mots, avec comme clé ce qui a été envoyé (le texte des questions, le modèle) : relancer `run` sur le même épisode ne redemande rien à Claude.

### 1. Les « euh »

- **Envoyé** : chaque « euh » que la règle couperait, avec sa phrase autour (sa piste, quelques mots avant et après, comme le contexte du rapport actuel, élargi à la phrase).
- **Demandé** : pour chacun, `cut` ou `keep`, et une raison courte.
- **Appliqué** : `keep` laisse le « euh » dans l'audio, sans marqueur dans Logic (il n'y a rien à vérifier) ; il figure seulement dans le journal des avis avec la raison de Claude. `cut` le laisse coupé. Claude ne voit pas les « euh » que le signal interdit de couper (autre parole, film, trop long) : il ne peut pas les débloquer.
- **Repli** : la règle actuelle.

### 2. Les chevauchements (pistes séparées)

- **Envoyé** : chaque tentative repérée, avec les mots de la personne qui tente de parler pendant la tentative et la phrase de celle qui garde la parole.
- **Demandé** : `attempt` (une vraie tentative de prendre la parole) ou `backchannel` (relance, approbation, rire), et une raison.
- **Appliqué** : une relance sort des timecodes et des marqueurs, mais reste dans le journal des avis, pour que Julien puisse vérifier.
- **Repli** : tous les chevauchements gardés, comme aujourd'hui.

### 3. Les consignes vocales

- **Envoyé** : les phrases qu'une règle plus large repère sans que la règle stricte les retienne. Ce sont les phrases où un mot ressemble au déclencheur sans atteindre `min_score`, ou dont l'appel n'est pas en début de phrase, ou dont le verbe d'action manque mais qui contiennent un mot de `cut_words`/`clip_words` dans les `max_s` qui suivent. Les seuils de cette règle large sont à régler sur les enregistrements de test.
- **Demandé** : `cut_request`, `clip_to_add` ou `none`, avec le mot de début et de fin de la consigne (numérotés dans le texte envoyé), et une raison.
- **Appliqué** : un marqueur `Requested cut` ou `Clip to add` (source `claude`), comme ceux de la règle ; la consigne reste dans l'audio (`cut_instructions = false`).
- **Repli** : seules les consignes de la règle stricte.

Les consignes de coupe dites en passant, sans appel à Claude (« on va l'effacer ça »), sont trouvées par les suggestions (partie 4), pas ici.

### 4. Les suggestions de coupe

- **Envoyé** : la transcription de l'épisode par tranches d'environ 15 min qui se chevauchent d'environ 1 min. Elle est découpée en phrases, chacune numérotée, avec son timecode de début et le prénom de qui parle (avec `mixed`, pas de prénom). Les passages d'extraits de film sont indiqués. La consigne décrit les sortes de coupes de Julien (tableau ci-dessus) et joint ses exemples (partie 6), les plus récents d'abord, dans une limite de taille.
- **Demandé** : une liste de passages, chacun avec la phrase de début et de fin (numéros), la sorte (`spoken_cut_request`, `mistake`, `backchannel`, `false_start`, `spoiler`, `off_topic`, `repetition`, `other`), une certitude (`sure` ou `maybe`) et une raison d'une phrase. Pas de nombre maximal : il dépend de l'épisode (Julien, 13 déc. 2026). La consigne demande seulement ce que Julien couperait probablement, pas tout ce qui se discute ; la certitude est écrite dans le fichier de montage pour qu'il commence par les plus sûres. Pour la première tranche, en plus : le numéro de la dernière phrase de l'ouverture (les trois affirmations), ou rien.
- **Vérifié** : numéros existants et dans l'ordre ; passages hors extraits de film ; doublons des zones de chevauchement fusionnés.
- **Appliqué** : un événement `Suggestion` (source `claude`) par passage, avec la sorte et la raison dans le fichier de montage, et un marqueur `Suggestion` dans le MIDI et le WAV du mixage, nommé par son seul type comme les autres. Rien n'est coupé. Le marqueur `Theme song` est posé à la fin de la phrase d'ouverture.
- **Repli** : aucune suggestion, et le rapport dit pourquoi. Si Claude échoue au milieu (par exemple à la 5e tranche sur 8), les suggestions des tranches déjà reçues sont gardées et le rapport dit quelles tranches manquent ; c'est vrai pour toute question découpée en plusieurs appels.

### 5. Les réglages du son

En dernier dans le plan, et **désactivé par défaut** (`[claude] sound = false`) tant que Julien n'a pas validé le son de M4 à l'oreille. Cette partie n'est qu'une esquisse : elle aura sa propre courte conception après l'écoute, parce que les filtres eux-mêmes peuvent changer. Deux points sont déjà fixés : elle tourne au moment du son (pas dans `analyze()`, donc pas avec `--dry-run`), là où les mesures pleine résolution existent ; et elle demande de remplacer la chaîne libre `[sound] filters` par des réglages structurés (gains des bandes, seuil du compresseur) et `denoise_passes` par une valeur par voix.

- **Envoyé** : les mesures de chaque piste de voix avant traitement (LUFS, true peak, bruit de fond, équilibre des bandes basses / médiums / aigus) et les réglages actuels.
- **Demandé** : pour chaque voix, le nombre de passages de DeepFilterNet (1 à 3) et un écart sur les gains des bandes de l'EQ de `[sound] filters` et sur le seuil du compresseur, avec une raison.
- **Vérifié** : chaque valeur ramenée dans une plage fixe (gains ±3 dB, seuil ±4 dB) ; une réponse hors plage est ramenée, pas refusée.
- **Appliqué** : une chaîne de filtres par voix ; la section `### Sound` dit les réglages retenus et pourquoi.
- **Repli** : les réglages de la configuration.

### 6. Apprendre des épisodes montés : `pedit learn`

```bash
pedit learn --raw <brut.wav> [--raw <voix 2.wav>] --edited <montage.wav>
```

- Transcrit le brut (chaque voix, ou le stéréo des deux) et le montage (un seul fichier), avec le même Whisper et le même cache que `run`.
- Aligne les deux suites de mots (mots normalisés, comparaison de séquences). Les passages ajoutés au montage (générique, extraits) sont ignorés. Un passage retiré devient un exemple s'il fait au moins 3 mots ou 1 s, pour écarter les petites différences de transcription.
- Chaque exemple garde : le texte retiré, la phrase avant et après, la durée, l'épisode (nom et empreinte du brut : nom de fichier, taille, empreinte du début du fichier) et la date.
- `run` n'envoie jamais à Claude les exemples tirés du brut qu'il est en train de traiter (même empreinte) : Claude ne voit pas les réponses, et le test à l'aveugle sur *The Night Before* marche tout seul.
- Écrit dans `platformdirs.user_data_dir("podcleaner-editor")/cut_examples.jsonl` (hors du dépôt) ; relancer sur le même épisode remplace ses exemples. Les exemples restent locaux : ils contiennent les paroles des épisodes.
- Ne demande rien à Claude.

### 7. Le fichier de montage

- Les événements de Claude ont `source = "claude"` ; la colonne de la raison le dit.
- La section `### Claude's opinions` du rapport, qui dit aujourd'hui « None: processed without Claude. », se remplit :
  - la ligne d'état (utilisé, non connecté, désactivé, arrêté après une erreur, et laquelle) ;
  - par sorte de question : appels, temps, jetons ;
  - le journal des avis : pour chaque « euh » jugé, chevauchement trié, consigne reconnue et suggestion, le timecode, l'avis et la raison.

## Décidé avec Julien

- Le but : repérer ce qu'il faut corriger ou retirer, et poser des marqueurs (13 déc. 2026).
- Les cinq usages restent dans le jalon (13 déc. 2026).
- Approche A : un appel par sorte de question, en lot (13 déc. 2026).
- Les exemples viennent de ses épisodes montés, transcrits et comparés au brut.
- Les réglages du son passent en dernier, après l'écoute de M4.
- Pas de nombre maximal de suggestions : il dépend de l'épisode (13 déc. 2026).

## Mes choix (à corriger si besoin)

- `pedit learn` est une commande à part, lancée une fois par épisode monté.
- Les exemples restent dans le dossier de données de l'utilisateur, hors du dépôt.
- Tranches d'environ 15 min avec ~1 min de recouvrement.
- Marqueurs `Suggestion` et `Theme song`, nommés par leur seul type comme les autres.
- Les avis sont gardés en cache : relancer ne redemande rien à Claude.
- L'étape tourne aussi avec `--dry-run`.
- Le modèle reste celui de `[claude] model` (`claude-sonnet-5-5`).
- `[claude] sound = false` par défaut.
- Un « euh » gardé par Claude n'a pas de marqueur dans Logic.
- Les réponses déjà reçues sont gardées quand Claude échoue au milieu d'une question en plusieurs appels.
- Les exemples d'un épisode sont reconnus à l'empreinte de son brut et jamais envoyés quand on traite ce même brut.

## Laissé au plan

- Les textes exacts des consignes à Claude et des schémas JSON.
- Le délai maximal par appel, la limite de taille des exemples envoyés, le choix des exemples quand il y en a trop.
- Les seuils de la règle large des consignes vocales.
- Le découpage de la transcription en phrases (ponctuation de Whisper, pauses).

## Vérification

- Tests rapides : un faux exécutant joue la CLI (réponse correcte, erreur, délai dépassé, JSON illisible, numéros hors limites) pour chaque usage, et vérifie le repli et l'arrêt après la première erreur.
- `pedit learn` testé sur de petits textes inventés (passages retirés, ajoutés, différences de transcription).
- À la main, sur *The Night Before* : lancer `run --dry-run` (ses propres exemples sont écartés d'office), puis comparer les suggestions aux vraies coupes de Julien. On compte les coupes retrouvées et les suggestions sans coupe, et Julien juge si la liste est utile. Il faudra un deuxième épisode monté pour tester avec des exemples.
- Sur l'enregistrement de test `samples/pedit` : les 3 chevauchements attendus restent ou sont expliqués dans le journal ; les 3 marqueurs et les 6 « euh » ne changent pas sans raison écrite.
- Mesurer sur *The Night Before* le nombre d'appels, le temps et les jetons, et les écrire dans la feuille de route.
