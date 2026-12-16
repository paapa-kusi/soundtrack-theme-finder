# Soundtrack Theme Finder — Curated Demo Library

> Sections below describe the first 12 tracks in detail; the 12 added tracks are tabulated under "Second set". The audio files themselves are not in git.

A 24-track library (8 theme families + lookalikes) of real, openly licensed game soundtrack recordings from [OpenGameArt.org](https://opengameart.org/) curated for cross-arrangement leitmotif retrieval and hard-lookalike abstention.

- **9 theme-sharing tracks** across **4 independent leitmotif families** (spanning full orchestra, solo piano, lush synthwave, 16-bit SNES JRPG, electronic RPG, and 8-bit chiptune; featuring tempo changes from `0.79x` to `1.12x` and a `+7` semitone transposition).
- **3 hard lookalike non-matches** written and/or arranged by the **same composers and orchestral arrangers** in matching instrumentation and mood, with distinct melodies.
- **Licenses verified on 2026-12-11** by fetching every source page directly and quoting its exact license line in [`manifest.jsonl`](./manifest.jsonl). Only **CC-BY 3.0**, **CC-BY-SA 3.0**, and **CC-BY-SA 4.0** are used (no NC, no ND, no unknown rights).

## Audio Location & Format

Audio files are stored **outside Git** at `~/Projects/soundtrack-theme-finder-bench/library/`:
- Each track is stored as **22.05 kHz, mono, 16-bit signed PCM WAV** (`<track_id>.wav`), converted with `ffmpeg 8.1.1`:
  ```bash
  ffmpeg -v error -nostdin -y -i <original_file> -ac 1 -ar 22050 -c:a pcm_s16le <track_id>.wav
  ```
- Each original downloaded file (`<track_id>.{ogg,mp3,flac}`) and the two publisher-supplied MIDI scores (`little_town_snes.mid`, `little_town_orch.mid`) are kept alongside the WAVs.
- SHA-256 hashes for both the converted WAV (file + raw PCM) and the original download are pinned in [`manifest.jsonl`](./manifest.jsonl).

## Credits & Licensing Table

| `track_id` | Title | Creator(s) | Group | Role | License (Elected) | Source Page | Attribution Text |
|---|---|---|---|---|---|---|---|
| `little_town_snes` | Little Town | Bart Kelsey (`bart`) | `little_town` | `anchor` | [CC-BY-SA 3.0](http://creativecommons.org/licenses/by-sa/3.0/) | [OGA](https://opengameart.org/content/little-town) | Little Town by Bart Kelsey (bart), CC-BY-SA 3.0, https://opengameart.org/content/little-town. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |
| `little_town_orch` | The Adventure Begins | Bart Kelsey (`bart`) | `little_town` | `variant` | [CC-BY 3.0](http://creativecommons.org/licenses/by/3.0/) | [OGA](https://opengameart.org/content/adventure-begins) | The Adventure Begins by Bart Kelsey (bart), CC-BY 3.0, https://opengameart.org/content/adventure-begins. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |
| `little_town_8bit` | The Adventure Begins 8-bit Remix | Bart Kelsey (`bart`) | `little_town` | `variant` | [CC-BY 3.0](http://creativecommons.org/licenses/by/3.0/) | [OGA](https://opengameart.org/content/the-adventure-begins-8-bit-remix) | The Adventure Begins 8-bit Remix by Bart Kelsey (bart), CC-BY 3.0, https://opengameart.org/content/the-adventure-begins-8-bit-remix. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |
| `airship_orch` | Airship song (orchestral remix) | Bart Kelsey (comp.); remaxim (arr./rec.) | `airship` | `anchor` | [CC-BY-SA 3.0](http://creativecommons.org/licenses/by-sa/3.0/) | [OGA](https://opengameart.org/content/airship-song-orchestral-remix) | Airship song (orchestral remix) by remaxim, based on Airship song by Bart Kelsey (bart), CC-BY-SA 3.0, https://opengameart.org/content/airship-song-orchestral-remix. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |
| `airship_8bit` | Through Pixelated Clouds (8-bit airship remix) | Bart Kelsey (`bart`) | `airship` | `variant` | [CC-BY 3.0](http://creativecommons.org/licenses/by/3.0/) | [OGA](https://opengameart.org/content/through-pixelated-clouds-8-bit-airship-remix) | Through Pixelated Clouds (8-bit airship remix) by Bart Kelsey (bart), http://opengameart.org, CC-BY 3.0, https://opengameart.org/content/through-pixelated-clouds-8-bit-airship-remix. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |
| `angel_eyes_piano` | Angel Eyes (Piano Version) | Kim Lightyear (`KLY`) | `angel_eyes` | `anchor` | [CC-BY-SA 4.0](http://creativecommons.org/licenses/by-sa/4.0/) | [OGA](https://opengameart.org/content/angel-eyes-piano-version) | Angel Eyes (Piano Version) by Kim Lightyear (KLY), CC-BY-SA 4.0, https://opengameart.org/content/angel-eyes-piano-version. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |
| `angel_eyes_synth` | Angel Eyes (Vision II) | Kim Lightyear (`KLY`) | `angel_eyes` | `variant` | [CC-BY-SA 4.0](http://creativecommons.org/licenses/by-sa/4.0/) | [OGA](https://opengameart.org/content/angel-eyes-vision-ii) | Angel Eyes (Vision II) by Kim Lightyear (KLY), CC-BY-SA 4.0, https://opengameart.org/content/angel-eyes-vision-ii. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |
| `better_world_orig` | OpenGameArt.org Theme (A Better World) | Trevor Lentz | `better_world` | `anchor` | [CC-BY-SA 3.0](http://creativecommons.org/licenses/by-sa/3.0/) | [OGA](https://opengameart.org/content/opengameartorg-theme-a-better-world) | OpenGameArt.org Theme (A Better World) by Trevor Lentz, CC-BY-SA 3.0, https://opengameart.org/content/opengameartorg-theme-a-better-world. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |
| `better_world_orch` | A Better World (Orchestral) | Trevor Lentz | `better_world` | `variant` | [CC-BY-SA 3.0](http://creativecommons.org/licenses/by-sa/3.0/) | [OGA](https://opengameart.org/content/a-better-world-orchestral) | A Better World (Orchestral) by Trevor Lentz, CC-BY-SA 3.0, https://opengameart.org/content/a-better-world-orchestral. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |
| `hold_the_line_orch` | Hold the Line (orchestral remix) | Bart Kelsey (comp.); remaxim (arr./rec.) | `lookalike_orch_jrpg` | `lookalike` | [CC-BY-SA 3.0](http://creativecommons.org/licenses/by-sa/3.0/) | [OGA](https://opengameart.org/content/hold-the-line-orchestral-remix) | Hold the Line (orchestral remix) by remaxim, based on Hold the Line (boss theme) by Bart Kelsey (bart), CC-BY-SA 3.0, https://opengameart.org/content/hold-the-line-orchestral-remix. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |
| `broken_kingdom_piano` | Broken Kingdom (Piano Version) | Kim Lightyear (`KLY`) | `lookalike_piano` | `lookalike` | [CC-BY 3.0](http://creativecommons.org/licenses/by/3.0/) | [OGA](https://opengameart.org/content/broken-kingdom-piano-version) | Broken Kingdom (Piano Version) by Kim Lightyear (KLY), CC-BY 3.0, https://opengameart.org/content/broken-kingdom-piano-version. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |
| `going_home` | Going Home | Trevor Lentz | `lookalike_rpg` | `lookalike` | [CC-BY-SA 3.0](http://creativecommons.org/licenses/by-sa/3.0/) | [OGA](https://opengameart.org/content/going-home) | Going Home by Trevor Lentz, CC-BY-SA 3.0, https://opengameart.org/content/going-home. Modified: decoded and downmixed to 22.05 kHz mono 16-bit PCM WAV. |

> **ShareAlike & Attribution Notes**
> - Several OpenGameArt submissions are multi-licensed (e.g., `GPL 2.0 / GPL 3.0 / CC-BY-SA 3.0`); the exact license string quoted from each page is recorded in `license_quote` in [`manifest.jsonl`](./manifest.jsonl), and an accepted Creative Commons license (`CC-BY` or `CC-BY-SA`) is elected for each track.
> - Per Bart Kelsey's attribution instruction on `through-pixelated-clouds-8-bit-airship-remix`, credits include a link to `http://opengameart.org`.
> - `little_town_orch` notes Garritan Personal Orchestra sample instrumentation (standard commercial sample library permitting royalty-free distribution of rendered audio); `better_world_orch` notes free FL Studio FLEX plugin packs.


### Second set: 12 further tracks (hymn, adaptive JRPG, Fall of Arcana, Old Tower Inn families + 2 lookalikes)

Added after the first 12; licence lines were re-read from each source page when the manifest was written. Spans for these are single-reviewed and machine-assisted (creator-disclosed arrangement relationship plus chroma alignment), not score-derived.

| `track_id` | Title | Creator(s) | Group | Role | License | Source page |
|---|---|---|---|---|---|---|
| `fb_hymn_town` | Town Indoor Hymn (Frostbite, medieval calm) | tridentkeep | `fam_hymn` | `member` | [CC-BY 3.0](https://creativecommons.org/licenses/by/3.0/) | [OGA](https://opengameart.org/content/frostbite-medieval-soundtrack) |
| `gt_hymn_epic` | Hymn Epic (G&T RPG, orchestral battle) | Juhani Junkala | `fam_hymn` | `member` | [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [OGA](https://opengameart.org/content/gt-rpg-soundtrack) |
| `gt_hymn_caves` | Hymn Mysterious Caves (G&T RPG, slow exploration) | Juhani Junkala | `fam_hymn` | `member` | [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [OGA](https://opengameart.org/content/gt-rpg-soundtrack) |
| `hymn_16bit` | Original Hymn (16-Bit Retro Original) | Bobjt | `fam_hymn` | `member` | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | [OGA](https://opengameart.org/content/original-hymn) |
| `adaptive_explore` | Adaptive JRPG Demo: Exploration (Part 1) | Juhani Junkala | `fam_adaptive_jrpg` | `member` | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | [OGA](https://opengameart.org/content/interactive-jrpg-music-in-fmod-studio) |
| `adaptive_battle` | Adaptive JRPG Demo: Battle (Part 2) | Juhani Junkala | `fam_adaptive_jrpg` | `member` | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | [OGA](https://opengameart.org/content/interactive-jrpg-music-in-fmod-studio) |
| `arcana_orig` | The Fall of Arcana (Original Orchestral) | Matthew Pablo | `fam_fall_of_arcana` | `member` | [CC-BY 3.0](https://creativecommons.org/licenses/by/3.0/) | [OGA](https://opengameart.org/content/the-fall-of-arcana-epic-game-theme-music) |
| `arcana_nev` | The Fall of Arcana (New Era Synth Version) | Matthew Pablo | `fam_fall_of_arcana` | `member` | [CC-BY 3.0](https://creativecommons.org/licenses/by/3.0/) | [OGA](https://opengameart.org/content/the-fall-of-arcana-new-era-version) |
| `old_tower_med` | The Old Tower Inn (Medieval Acoustic) | RandomMind | `fam_old_tower_inn` | `member` | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | [OGA](https://opengameart.org/content/medieval-the-old-tower-inn) |
| `old_tower_chip` | The Old Tower Inn (8-Bit Chiptune) | RandomMind | `fam_old_tower_inn` | `member` | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | [OGA](https://opengameart.org/content/chiptune-medieval-the-old-tower-inn) |
| `gt_battle_crystal` | Battle - Crystal World (G&T RPG, battle) | Juhani Junkala | `fam_nonmatch_gt_battle_crystal` | `lookalike` | [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [OGA](https://opengameart.org/content/gt-rpg-soundtrack) |
| `gt_sumia_harbor` | Sumia Harbor (G&T RPG, calm town) | Juhani Junkala | `fam_nonmatch_gt_sumia_harbor` | `lookalike` | [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [OGA](https://opengameart.org/content/gt-rpg-soundtrack) |

Full attribution strings and hashes: `manifest.jsonl` (`attribution_text`, `sha256`). The WAVs are 22.05 kHz mono conversions of the originals (modified); CC-BY-SA tracks keep their share-alike licence.

## Theme Families & Expected Pairs (`pairs.jsonl`)

1. **`little_town`** (3 tracks — *Strong evidence, MIDI-backed on 2 of 3 tracks*):
   - 16-bit SNES JRPG (`little_town_snes`, 117.09 BPM) ↔ Full Orchestral (`little_town_orch`, 122.00 BPM, 2-bar intro) ↔ 8-bit Chiptune (`little_town_8bit`, ~131 BPM).
   - Both `little_town_snes.mid` and `little_town_orch.mid` contain the identical 16-note leitmotif pitch-class sequence `[C,G,G,F,F,E,D,C,D,A,E,D,C,B,C,B]`, providing exact score-derived 8-bar spans (`0.00–16.40s` in SNES Trumpet; `3.93–19.67s` in Orchestral Violins and `51.15–66.89s` in Orchestral Oboe). Spans in `little_town_8bit` (no MIDI) are `single-reviewed, machine-assisted`.
2. **`airship`** (2 tracks — *Moderate lineage link + strong acoustic/transposed match*):
   - Full Orchestral Remix (`airship_orch`, by `remaxim` based on Bart K.'s `Airship song`) ↔ 8-bit Chiptune Remix (`airship_8bit` / *Through Pixelated Clouds (8-bit airship remix)* by `bart`), transposed **+7 semitones (perfect fifth)** and ~6% faster (`r ≈ 0.944`).
   - Spans are `single-reviewed, machine-assisted` (no MIDI published).
3. **`angel_eyes`** (2 tracks — *Strong explicit composer lineage*):
   - Calm Solo Retro Piano (`angel_eyes_piano`) ↔ Lush Synthwave (`angel_eyes_synth` / *Angel Eyes (Vision II)*), ~1.26x faster (`r ≈ 0.794`), both by Kim Lightyear (`KLY`), explicitly cross-referenced in the Vision II description.
   - Spans are `single-reviewed, machine-assisted` (no MIDI published).
4. **`better_world`** (2 tracks — *Strong explicit composer lineage + documented BPM slowdown*):
   - Chiptune/Electronic RPG (`better_world_orig`, 140 BPM) ↔ Full Orchestral (`better_world_orch`, slowed to 125 BPM, `r = 1.120`), both by Trevor Lentz, with explicit link and slowdown note on the orchestral page.
   - 8-bar spans derived from the 140/125 BPM grids and verified via chroma/DTW (`single-reviewed, machine-assisted`).

## Hard Lookalike Non-Matches

- **`hold_the_line_orch`**: Same composer (`bart`) and same orchestral arranger (`remaxim`) as `airship_orch` (and same JRPG orchestral genre as `little_town_orch`), different boss melody.
- **`broken_kingdom_piano`**: Same composer (`KLY` / Kim Lightyear) and same solo melancholic piano timbre as `angel_eyes_piano`, different melody.
- **`going_home`**: Same composer (`Trevor Lentz`) and same heroic RPG orchestral/fantasy style as `better_world_orch`, different melody.

## Excluded Candidates (Rights or Quality Reasons)

- **Dizzy Crow — *Desert calmness and fighting (orchestral)*** (OGA, CC0): Excluded due to third-party composition copyright risk (author description cites an "unfinished fangame of a popular adventure movie series" using an "adventurer's theme").
- **Myuu — *In the Hall of the Mountain King (Piano Version)*** (Wikimedia Commons): Excluded because it lacked a verified standard CC0/CC-BY/CC-BY-SA license (informal YouTube attribution wording only).
- **Musopen Symphony — *In the Hall of the Mountain King*** (Wikimedia Commons): Excluded because `musopen.org` could not be fetched directly via `curl` to verify the primary license page, and Wikimedia Commons tagged the recording `PD-author` rather than CC0/CC-BY/CC-BY-SA.
- **nene — *Boss Battle #7 (Metal)*** (OGA, CC0): Excluded as a lookalike because the author noted it reuses an old melody ("With old melodies! Well not all of them but at least one part").
- **nene — *Boss Battle #2 [Symphonic Metal]* & *Boss Battle 10 [Metal]*** (OGA, CC0): Heavy distorted metal guitar textures smeared pitch-class chroma (`rigid_sim ≈ 0.59–0.65`), and the *Boss Battle #2* metal pack had mislabeled split intro/loop files; omitted in favor of cleaner cross-arrangement orchestral/piano/synth/chiptune families.
- **KLY — *Broken Kingdom* (original)**: OGA entry returned HTTP 403; only the verified CC-BY 3.0 *Broken Kingdom (Piano Version)* was used (as a hard lookalike for *Angel Eyes (Piano Version)*).
