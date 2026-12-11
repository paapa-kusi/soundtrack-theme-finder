# INST: instrumental same-work evaluation set (curation round 2, lane D3)

**62 member recordings in 22 families (2-4 recordings each, one musical work per family), plus 9 single distractors** that share genre and instrumentation with the families but belong to no family. All real recordings, all instrumental, all from Wikimedia Commons file pages whose licence text was fetched on 2026-12-11.

Why this set exists: Covers80 is pop covers; the product works on instrumental game/film-style music. INST gives a bigger in-domain evaluation set of *the same work played by different performers/arrangers on different instruments*. Labels are family-level (same work); passage spans are **not** annotated. It was assembled by a curation lane that did not look at any retrieval score.

## What is and is not claimed

- Family label = same musical work (or the same theme, for the Ode to Joy family), verified from titles, catalogue numbers and file descriptions on the source pages. Nobody listened to the files: instrumentation is taken from the source descriptions, and every label is **single-reviewed** (title/description-level), not audio-verified.
- No synthetic MIDI renders were used. Mutopia/MIDI/sequenced/MuseScore-rendered files, Kevin MacLeod sample-library renders and anything whose "performer" is a program were excluded. Two items are mechanical instruments, kept because they are real recordings of a physical instrument: a Polyphon disc music box (`danube_polyphon_musicbox`) and a carillon (`ode_carillon_nps`). One includes a software backing track under a live saxophone (`green_grandgagnage_sax`, Band-in-a-Box accompaniment).
- Same performer in different families is intentional and realistic (Vitores sax, Laucke guitar, Jason Han piano, Patrizia Prati, USAF Strolling Strings, Latsos duo, De Bra accordions). Inside one family every member is a different performer.

## Where the audio is (not in git)

`~/Projects/soundtrack-theme-finder-bench/instrumental/`: `<track_id>.wav` (22.05 kHz mono 16-bit PCM, first 240 s) and `orig/<track_id>.<ext>` (untouched download). SHA-256 of the WAV, its raw PCM and the original are pinned in `manifest.jsonl`.

```
ffmpeg -v error -nostdin -y -i orig/<track_id>.<ext> -t 240 -ac 1 -ar 22050 -c:a pcm_s16le <track_id>.wav   # ffmpeg 8.1.1
```
The 240 s cap is a recorded transformation (each manifest row says whether it cut anything; `original_duration_s` is the full length).

## Files

- `manifest.jsonl`: one row per track; same schema as `data/soundtrack/manifest.jsonl` plus `family`, `role` (`member`|`distractor`) and `original_duration_s`. `group` repeats `family` (`distractor` for distractors). `midi_*` are null.
- `families.json`: `{family: [track_id, ...]}` for members only. Distractors are the rows with `role: distractor`.
- Rights are recorded separately per row: `composition_rights` (all compositions are public domain by composer death date or tradition), `arrangement_rights`, `recording_rights`. `license_name` is the licence of the **recording**. Many Commons pages stack two tags (recording licence + a public-domain tag for the composition); the API reports only the last one, so the licence was read from the page text and `license_quote` is the sentence quoted from the page.
- Allowed licences only: CC0, CC-BY, CC-BY-SA, public domain. Public-domain recordings are US-government (USAF/Navy/Marine/Army bands, NPS), recordings released to the public domain by their own author/Musopen, or pre-1923 acoustic-era discs.

## Families

| family | work | members |
|---|---|---|
| `gymnopedie_1` | Satie, Gymnopedie No. 1 | `gym1_laucke_guitar` (classical guitar (arrangement of the piano original)); `gym1_baiocchi_piano` (solo piano (Steinway B)); `gym1_vitores_sax` (alto saxophone and piano); `gym1_alciatore_musopen` (not stated on the page (probably piano; not auditioned)) |
| `air_g_string` | Bach, Air from Orchestral Suite No. 3 (BWV 1068) | `air_airforce_strings` (string orchestra); `air_vitores_sax` (alto saxophone and piano); `air_belov_1920` (violin and piano (1920 cylinder transfer)) |
| `pachelbel_canon` | Pachelbel, Canon in D | `canon_strolling_strings` (string ensemble); `canon_aitua_guitar` (guitar) |
| `moonlight_mvt1` | Beethoven, Piano Sonata No. 14 "Moonlight", 1st movement | `moon1_paquet_piano` (solo piano (Chavanne 2006)); `moon1_pitman_musopen` (solo piano); `moon1_jfarjona_piano` (piano (not confirmed as live vs sequenced)) |
| `ode_to_joy` | Beethoven, Ode to Joy theme (Symphony No. 9, finale) | `ode_airforce_rockies` (concert band); `ode_navy_anthem_europe` (band); `ode_carillon_nps` (carillon) |
| `greensleeves` | Greensleeves | `green_leckschat_piano` (solo piano); `green_grandgagnage_sax` (tenor saxophone over Band-in-a-Box accompaniment); `green_mitchell_williams` (acoustic duo (instrumental per Free Music Archive release; not auditioned)); `green_ruiz_lowriot_remix` (electronic remix with saxophone solo) |
| `clair_de_lune` | Debussy, Clair de lune | `clair_goedhart_piano` (solo piano); `clair_han_piano` (solo piano (student/teacher classroom recording)); `clair_wright_brass` (brass ensemble) |
| `fur_elise` | Beethoven, Fur Elise (WoO 59) | `elise_bautista_piano` (solo piano); `elise_han_piano` (solo piano); `elise_zhang_piano` (solo piano); `elise_gao_piano` (piano (self-made 2006; not confirmed live)) |
| `toccata_dm` | Bach, Toccata and Fugue in D minor (BWV 565) | `toccata_schenk_organ` (pipe organ); `toccata_illinois_brass` (brass band) |
| `wtc1_prelude_c` | Bach, WTC I Prelude in C major (BWV 846) | `prelude_ishizaka_piano` (solo piano); `prelude_schroeter_harpsichord` (harpsichord); `prelude_han_piano` (solo piano (classroom recording)) |
| `stars_stripes` | Sousa, The Stars and Stripes Forever | `sousa_marine_band` (concert band); `sousa_airforce_orchestra` (symphony orchestra); `sousa_band_1909` (band (acoustic cylinder transfer)); `sousa_latsos_piano4h` (piano four hands) |
| `spring_allegro` | Vivaldi, Spring (RV 269), 1st movement | `spring_harrison_wsu` (solo violin and chamber orchestra (live)); `spring_modena_musopen` (chamber orchestra); `spring_debra_accordions` (accordion orchestra (multitrack)) |
| `kleine_nacht_1` | Mozart, Eine kleine Nachtmusik (K. 525), 1st movement | `kleine_advent_chamber` (chamber orchestra); `kleine_musopen_k525` (string orchestra) |
| `gnossienne_1` | Satie, Gnossienne No. 1 | `gnoss1_lapianista` (solo piano); `gnoss1_patterson` (solo piano) |
| `arabesque_2` | Debussy, Deuxieme Arabesque | `arab2_prati_piano` (solo piano); `arab2_han_piano` (solo piano) |
| `nocturne_op9_2` | Chopin, Nocturne in E-flat, Op. 9 No. 2 | `noct92_membeth_piano` (grand piano); `noct92_prati_piano` (solo piano); `noct92_elman_violin` (violin and piano (transcription, acoustic-era 78 rpm disc)) |
| `blue_danube` | J. Strauss II, An der schoenen blauen Donau (Blue Danube) | `danube_marine_band` (wind ensemble); `danube_europeanarchive` (orchestra); `danube_polyphon_musicbox` (mechanical music box); `danube_han_piano` (solo piano) |
| `hungarian_dance_5` | Brahms, Hungarian Dance No. 5 | `hd5_han_piano` (solo piano); `hd5_duo_piano4h` (piano four hands) |
| `william_tell` | Rossini, William Tell Overture | `tell_marine_band` (wind ensemble); `tell_sodero_1914` (band (acoustic transfer)); `tell_edison_orchestra` (orchestra (acoustic transfer)) |
| `maple_leaf_rag` | Joplin, Maple Leaf Rag | `maple_marine_1906` (band (acoustic transfer)); `maple_strolling_strings` (string ensemble) |
| `gymnopedie_3` | Satie, Gymnopedie No. 3 | `gym3_laucke_guitar` (classical guitar); `gym3_vitores_sax_strings` (soprano saxophone and strings) |
| `entertainer` | Joplin, The Entertainer | `entertainer_roll_1902` (piano roll); `entertainer_ie_casio` (electronic keyboard) |

## Distractors

| track_id | work | performer / instrumentation | why it is a hard distractor |
|---|---|---|---|
| `dist_arab1_prati_piano` | Claude Debussy - Première Arabesque - Patrizia Prati | Patrizia Prati (live) / solo piano | same pianist (Patrizia Prati) and composer as `arab2_prati_piano`, Premiere Arabesque (a different piece) |
| `dist_hall_mountain_king` | Musopen - In the Hall Of The Mountain King | Musopen Symphony Orchestra (Czech National SO) / symphony orchestra | Grieg orchestral, same Musopen orchestra and licence style as orchestral members |
| `dist_morning_mood` | Musopen - Morning | Musopen Symphony Orchestra (Czech National SO) / symphony orchestra | Grieg orchestral, same orchestra as the other Peer Gynt distractor |
| `dist_chopin_op55_2` | Chopin - Nocturne-op-55-no-2 | unknown (CC0) / solo piano | Chopin nocturne, same genre/instrument as `nocturne_op9_2` (a different nocturne) |
| `dist_gnossienne_2` | Gnossienne 2 (Satie) | La Pianista / solo piano | Satie solo piano, same pianist (La Pianista) as `gnoss1_lapianista`, different piece |
| `dist_schubert_avemaria_debra` | Schubert's Ave Maria, D.839 (accordion orchestra) - Paul De Bra | Paul De Bra / accordion orchestra (multitrack) | same accordion orchestra and arranger as `spring_debra_accordions` |
| `dist_hungarian_dance_4_strings` | Hungarian Dance No. 4 - Strolling Strings - United States Air Force Band | USAF Band, Strolling Strings / string ensemble | same USAF Strolling Strings ensemble as `canon_strolling_strings` and `maple_strolling_strings` |
| `dist_gymnopedie_2_laucke` | Satie Gymnopedie No 2 performed by Michael Laucke | Michael Laucke / classical guitar | same guitarist and same Satie cycle as `gym1_laucke_guitar`/`gym3_laucke_guitar`, different piece (adversarial: Gymnopedie 2 is a sibling piece, not the same work) |
| `dist_latsos_hd17` | The LATSOS play Hungarian Dance N. 17 in F sharp minor | The Latsos Piano Duo / piano four hands | same four-hand piano duo as `sousa_latsos_piano4h`, Brahms Hungarian Dance No. 17 (not No. 5) |

## Labels and rights I doubt (read before scoring)

- **`william_tell` (window overlap, label itself is right):** `tell_marine_band` (662 s; the 240 s cap ends before Ranz des Vaches at 5:14 and the finale at 7:30) and `tell_sodero_1914` (second half of the overture only) share almost no music inside their stored windows. Drop one of them or score on full-length audio if you do not want false misses.
- **`blue_danube` (window overlap):** `danube_marine_band` is 549 s and `danube_han_piano` is a 439 s set of piano variations; the 240 s windows cover different parts of the waltz cycle. `danube_polyphon_musicbox` is only 36 s.
- **`ode_to_joy`:** the label is the theme, not a single arrangement. `ode_navy_anthem_europe` is the Anthem of Europe (Karajan arrangement of the theme) and `ode_airforce_rockies` is the hymn setting 'Joyful, Joyful We Adore Thee' built on the same melody. `ode_carillon_nps` is a carillon arrangement.
- **`greensleeves`:** `green_ruiz_lowriot_remix` is an electronic remix by Low Riot with a sax solo (remix rights taken from the file page only); `green_grandgagnage_sax` has a Band-in-a-Box backing track; `green_mitchell_williams` is described as an instrumental release on Free Music Archive but I did not audition it.
- **`entertainer`:** `entertainer_ie_casio` is an electronic-keyboard live performance (page says Casio WK-3300). `entertainer_roll_1902` is a piano-roll recording (CC0 performance tag). Two members only.
- **Not confirmed live vs. sequenced:** `moon1_jfarjona_piano` (CC-BY 2.5, 'self-made') and `elise_gao_piano` (CC0, 'self-made 2006'). Both pages call them recordings; I could not audition them. Remove them first if you want a stricter set.
- **Weak public-domain basis:** `air_belov_1920` carries only the generic life+70 tag on Commons; the real basis is a 1920 US acoustic recording (public domain in the US). `tell_edison_orchestra`, `tell_sodero_1914` and `noct92_elman_violin` are old discs (US public domain by age; the Elman one is a 78 rpm transfer from i78s.org).
- **Short items:** `danube_polyphon_musicbox` 36 s, `hd5_duo_piano4h` 43 s, `gnoss1_lapianista`/`dist_gnossienne_2` ~1-3.5 min. They are real but short.
- **`dist_gymnopedie_2_laucke` is an adversarial distractor:** Gymnopedie 2 is a sibling of 1 and 3 in the same cycle and the same guitarist. If you think that is too close to call, drop it from the distractor pool.
- **Instrumentation is from page descriptions, not from listening.** Nothing was auditioned; vocals were ruled out only by titles/descriptions.

## Excluded candidates (and why)

- Kevin MacLeod renders (Gymnopedie, Canon, Hall of the Mountain King, Toccata, Jesu, Habanera, Sugar Plum): sample-library renders, not independent performances.
- MIDI/sequenced/synth: `Beethoven Moonlight 1st movement.ogg` (piano-midi.de, 'created in MIDI'), Mutopia-derived files (`Ode to Joy.ogg`, Pachelbel for 3 violins), `Pachelbel's Canon.ogg`/`Canon and Gigue in D` (synthesizers), Omega13a MuseScore Vivaldi, Maple Leaf Rag by Pracchia-78 (synthesizer), Joplin 1916 roll converted to MIDI, `Satie Gymnopedie No. 3 for piano solo 01.wav` (unknown author, no rights statement), Teknopazzo Gymnopedies (provenance not stated).
- Rights uncertain: Musopen PD-CH files (public domain in Switzerland only), Wiki Naxos sample files, Reiner/Chicago SO RCA 1958 overture (IMSLP CC claim on a commercial recording), Fulda Symphonic Orchestra Brahms (EEF OAL-1 licence), the Myuu piano Hall of the Mountain King (already excluded in round 1), Giazotto Albinoni Adagio (composition may still be protected).
- Recording-rights unclear on the page, dropped after download: `toccata_moira_organ` (modern personal recording tagged only with a composer life+70 tag), `ode_1923_78rpm` (YouTube-sourced transfer), `hd5_nikisch_welte` (modern recording of a roll, generic tag), `maple_gulbransen_pianola` (YouTube-sourced pianola recording with only a PDM tag).
- Dropped for size/throttling, not rights: seven long WAV piano files by one performer (eldüendesüarez) and the Frank Levy Chopin FLAC (60 MB); Wikimedia upload servers returned HTTP 429 after ~150 MB bursts.
- `arabesque_1` (Premiere Arabesque) fell to a single member once the large WAV files were dropped, so its remaining recording is kept as a distractor.


## Credits and licences

Attribution strings are per row in `manifest.jsonl` (`attribution_text`). CC-BY-SA material stays CC-BY-SA if redistributed; nothing here is NC/ND.

| track_id | title | performer | family | licence (recording) | source page |
|---|---|---|---|---|---|
| `gym1_laucke_guitar` | Satie Gymnopedie No 1 performed by Michael Laucke | Michael Laucke | `gymnopedie_1` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Satie_Gymnopedie_No_1_performed_by_Michael_Laucke.flac) |
| `gym1_baiocchi_piano` | Satie Gymnopèdie n.1 DariaBaiocchi | Daria Baiocchi | `gymnopedie_1` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Satie_Gymnop%C3%A8die_n.1_DariaBaiocchi.wav) |
| `gym1_vitores_sax` | Erik Satie -Gymnopedie No.1 - Arr for alto saxophone and piano - David | David Hernando Vitores (arr./perf.) | `gymnopedie_1` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Erik_Satie_-Gymnopedie_No.1_-_Arr_for_alto_saxophone_and_piano_-_David_Hernando_Vitores.ogg) |
| `gym1_alciatore_musopen` | Erik Satie - gymnopedies - la 1 ere. lent et douloureux | Robin Alciatore (Musopen) | `gymnopedie_1` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Erik_Satie_-_gymnopedies_-_la_1_ere._lent_et_douloureux.ogg) |
| `air_airforce_strings` | Air - Air Force Strings - United States Air Force Band | USAF Band, Air Force Strings | `air_g_string` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Air_-_Air_Force_Strings_-_United_States_Air_Force_Band.mp3) |
| `air_vitores_sax` | Johann Sebastian Bach - Aria de la Suite n°3 (Air On The G-String) - A | David Hernando Vitores (arr./perf.) | `air_g_string` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Johann_Sebastian_Bach_-_Aria_de_la_Suite_n%C2%B03_%28Air_On_The_G-String%29_-_Arr_for_alto_saxophone_and_piano_-_David_Hernando_Vitores.ogg) |
| `air_belov_1920` | Air (Bach) | Joel Belov (violin), Robert Gayler (piano), 1920 acoust | `air_g_string` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Air_%28Bach%29.ogg) |
| `canon_strolling_strings` | Canon (2004) - Strolling Strings - United States Air Force Band | USAF Band, Strolling Strings (arr. Frank Hudson) | `pachelbel_canon` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Canon_%282004%29_-_Strolling_Strings_-_United_States_Air_Force_Band.mp3) |
| `canon_aitua_guitar` | Pachelbel - Canon in D major, P. 37 (Guitar) | Aitua | `pachelbel_canon` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Pachelbel_-_Canon_in_D_major%2C_P._37_%28Guitar%29.ogg) |
| `moon1_paquet_piano` | Beethoven Sonate n14 1er mvt | Dorian Paquet (Herisson grognon) | `moonlight_mvt1` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Beethoven_Sonate_n14_1er_mvt.wav) |
| `moon1_pitman_musopen` | Ludwig van Beethoven - sonata no. 14 in c sharp minor 'moonlight', op. | Paul Pitman (Musopen) | `moonlight_mvt1` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Ludwig_van_Beethoven_-_sonata_no._14_in_c_sharp_minor_%27moonlight%27%2C_op._27_no._2_-_i._adagio_sostenuto.ogg) |
| `moon1_jfarjona_piano` | Moonlight | Jfarjona (self-made) | `moonlight_mvt1` | CC-BY 2.5 | [Commons](https://commons.wikimedia.org/wiki/File:Moonlight.ogg) |
| `ode_airforce_rockies` | Ode to Joy - Concert Band - United States Air Force Band of the Rockie | USAF Band of the Rockies, Concert Band | `ode_to_joy` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Ode_to_Joy_-_Concert_Band_-_United_States_Air_Force_Band_of_the_Rockies.mp3) |
| `ode_navy_anthem_europe` | Anthem of Europe (US Navy instrumental long version) | US Navy Band (Anthem of Europe arrangement) | `ode_to_joy` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Anthem_of_Europe_%28US_Navy_instrumental_long_version%29.ogg) |
| `ode_carillon_nps` | Ode to Joy on the Netherlands Carillon | Lisa Lonie, arr. Frank DellaPenna | `ode_to_joy` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Ode_to_Joy_on_the_Netherlands_Carillon.ogg) |
| `green_leckschat_piano` | Greensleeves for solo piano | anonymous pianist, recorded by Dieter Leckschat | `greensleeves` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Greensleeves_for_solo_piano.wav) |
| `green_grandgagnage_sax` | Greensleeves-by Julien Grandgagnage-tenorsax | Julien Grandgagnage | `greensleeves` | CC-BY-SA 3.0 | [Commons](https://commons.wikimedia.org/wiki/File:Greensleeves-by_Julien_Grandgagnage-tenorsax.oga) |
| `green_mitchell_williams` | Howie Mitchell Charlotte Williams - 01 - Greensleeves | Howie Mitchell & Charlotte Williams | `greensleeves` | CC-BY 3.0 US | [Commons](https://commons.wikimedia.org/wiki/File:Howie_Mitchell_Charlotte_Williams_-_01_-_Greensleeves.ogg) |
| `green_ruiz_lowriot_remix` | Greensleeves Remix by LowRiot Sax by Felipe RuizBRX11 | Low Riot (remix) with sax by Felipe Ruiz | `greensleeves` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Greensleeves_Remix_by_LowRiot_Sax_by_Felipe_RuizBRX11.wav) |
| `clair_goedhart_piano` | Clair de lune (Claude Debussy) Suite bergamasque | Laurens Goedhart | `clair_de_lune` | CC-BY 3.0 | [Commons](https://commons.wikimedia.org/wiki/File:Clair_de_lune_%28Claude_Debussy%29_Suite_bergamasque.ogg) |
| `clair_han_piano` | Moonlight - Clair de Lune (As the rememberance of Sir Debussy | Jason M. C. Han | `clair_de_lune` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Moonlight_-_Clair_de_Lune_%28As_the_rememberance_of_Sir_Debussy.ogg) |
| `clair_wright_brass` | Clair de Lune - Wright Brass - United States Air Force Band of Flight | USAF Band of Flight, Wright Brass | `clair_de_lune` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Clair_de_Lune_-_Wright_Brass_-_United_States_Air_Force_Band_of_Flight.mp3) |
| `elise_bautista_piano` | Daniel Bautista - Beethoven - Para Elisa | Daniel Bautista | `fur_elise` | CC-BY-SA 3.0 | [Commons](https://commons.wikimedia.org/wiki/File:Daniel_Bautista_-_Beethoven_-_Para_Elisa.ogg) |
| `elise_han_piano` | For Elise (Für Elise) Beethoven JMC Han | Jason M. C. Han | `fur_elise` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:For_Elise_%28F%C3%BCr_Elise%29_Beethoven_JMC_Han.ogg) |
| `elise_zhang_piano` | Für Elise -Student Performance Zhe,Zhang | Zhe Zhang (student) | `fur_elise` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:F%C3%BCr_Elise_-Student_Performance_Zhe%2CZhang.ogg) |
| `elise_gao_piano` | FurElise | V Gao (Gaodifan) | `fur_elise` | CC0 1.0 | [Commons](https://commons.wikimedia.org/wiki/File:FurElise.ogg) |
| `toccata_schenk_organ` | Bach, Toccata und Fuge d-moll BWV 565, Norbert Schenk | Norbert Schenk | `toccata_dm` | CC-BY 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Bach%2C_Toccata_und_Fuge_d-moll_BWV_565%2C_Norbert_Schenk.mp3) |
| `toccata_illinois_brass` | Illinois Brass Band - 02 - Bach Toccata and Fugue in D Minor | Illinois Brass Band | `toccata_dm` | CC0 1.0 | [Commons](https://commons.wikimedia.org/wiki/File:Illinois_Brass_Band_-_02_-_Bach_Toccata_and_Fugue_in_D_Minor.ogg) |
| `prelude_ishizaka_piano` | Kimiko Ishizaka - Bach - Well-Tempered Clavier, Book 1 - 01 Prelude No | Kimiko Ishizaka | `wtc1_prelude_c` | CC0 1.0 | [Commons](https://commons.wikimedia.org/wiki/File:Kimiko_Ishizaka_-_Bach_-_Well-Tempered_Clavier%2C_Book_1_-_01_Prelude_No._1_in_C_major%2C_BWV_846.ogg) |
| `prelude_schroeter_harpsichord` | Bach C Major Prelude Equal | Robert Schroeter | `wtc1_prelude_c` | CC-BY-SA 3.0 | [Commons](https://commons.wikimedia.org/wiki/File:Bach_C_Major_Prelude_Equal.ogg) |
| `prelude_han_piano` | Prelude C major | Jason M. C. Han | `wtc1_prelude_c` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Prelude_C_major.ogg) |
| `sousa_marine_band` | USMC stars stripes forever | US Marine Band | `stars_stripes` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:USMC_stars_stripes_forever.ogg) |
| `sousa_airforce_orchestra` | The Stars and Stripes Forever (2017) - Symphony Orchestra - United Sta | USAF Band Symphony Orchestra | `stars_stripes` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:The_Stars_and_Stripes_Forever_%282017%29_-_Symphony_Orchestra_-_United_States_Air_Force_Band.mp3) |
| `sousa_band_1909` | Sousa's Band - Stars and Stripes Forever | Sousa's Band, Edison cylinder 1909 | `stars_stripes` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Sousa%27s_Band_-_Stars_and_Stripes_Forever.ogg) |
| `sousa_latsos_piano4h` | OGG The-Stars-and-Stripes-Forever-The-Latsos-Piano-Duo- | The Latsos Piano Duo (arr. Giorgi Latso) | `stars_stripes` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:OGG_The-Stars-and-Stripes-Forever-The-Latsos-Piano-Duo-.ogg) |
| `spring_harrison_wsu` | Vivaldi - Four Seasons 1 Spring mvt 1 Allegro - John Harrison violin | John Harrison, Wichita State Univ. Chamber Players | `spring_allegro` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Vivaldi_-_Four_Seasons_1_Spring_mvt_1_Allegro_-_John_Harrison_violin.oga) |
| `spring_modena_musopen` | The Modena Chamber Orchestra - Vivaldi's Spring, RV 269 - I. Allegro | The Modena Chamber Orchestra (Musopen) | `spring_allegro` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:The_Modena_Chamber_Orchestra_-_Vivaldi%27s_Spring%2C_RV_269_-_I._Allegro.ogg) |
| `spring_debra_accordions` | Paul De Bra - Vivaldi's Spring, RV 269 - I. Allegro (Accordion Orchest | Paul De Bra | `spring_allegro` | CC-BY 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Paul_De_Bra_-_Vivaldi%27s_Spring%2C_RV_269_-_I._Allegro_%28Accordion_Orchestra%29.ogg) |
| `kleine_advent_chamber` | Mozart - Eine kleine Nachtmusik - 1. Allegro | Advent Chamber Orchestra | `kleine_nacht_1` | CC-BY-SA 2.0 | [Commons](https://commons.wikimedia.org/wiki/File:Mozart_-_Eine_kleine_Nachtmusik_-_1._Allegro.ogg) |
| `kleine_musopen_k525` | Mozart K525 Serenade in G Major 1 - Allegro | Musopen (performer listed as European Archive) | `kleine_nacht_1` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Mozart_K525_Serenade_in_G_Major_1_-_Allegro.ogg) |
| `gnoss1_lapianista` | Satie - Gnossienne 1 | La Pianista | `gnossienne_1` | CC-BY-SA 3.0 | [Commons](https://commons.wikimedia.org/wiki/File:Satie_-_Gnossienne_1.ogg) |
| `gnoss1_patterson` | Jaan Patterson - 05 - Gnossiennes No1 ric Alfred Leslie Satie | Jaan Patterson | `gnossienne_1` | CC0 1.0 | [Commons](https://commons.wikimedia.org/wiki/File:Jaan_Patterson_-_05_-_Gnossiennes_No1_ric_Alfred_Leslie_Satie.ogg) |
| `arab2_prati_piano` | Claude Debussy - Deuxième Arabesque - Patrizia Prati | Patrizia Prati (live) | `arabesque_2` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Claude_Debussy_-_Deuxi%C3%A8me_Arabesque_-_Patrizia_Prati.ogg) |
| `arab2_han_piano` | Claude Debussy - 2nd Arabesque (JMC, Han) | Jason M. C. Han | `arabesque_2` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Claude_Debussy_-_2nd_Arabesque_%28JMC%2C_Han%29.oga) |
| `dist_arab1_prati_piano` | Claude Debussy - Première Arabesque - Patrizia Prati | Patrizia Prati (live) | `distractor` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Claude_Debussy_-_Premi%C3%A8re_Arabesque_-_Patrizia_Prati.ogg) |
| `noct92_membeth_piano` | Chopin.Nocturne.Es-Dur.opus.9.2 | Membeth | `nocturne_op9_2` | CC0 1.0 | [Commons](https://commons.wikimedia.org/wiki/File:Chopin.Nocturne.Es-Dur.opus.9.2.ogg) |
| `noct92_prati_piano` | Fryderyk Chopin - Nocturne op. 9 n.2 Es-dur - Patrizia Prati | Patrizia Prati (live) | `nocturne_op9_2` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Fryderyk_Chopin_-_Nocturne_op._9_n.2_Es-dur_-_Patrizia_Prati.ogg) |
| `noct92_elman_violin` | Mischa Elman - Nocturne in E flat major, Op 9 No 2 | Mischa Elman and Percy B. Kahn (Victor 74052 78 rpm) | `nocturne_op9_2` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Mischa_Elman_-_Nocturne_in_E_flat_major%2C_Op_9_No_2.mp3) |
| `danube_marine_band` | "An der schönen, blauen Donau" performed by the U.S. Marine Band | US Marine Band | `blue_danube` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:%22An_der_sch%C3%B6nen%2C_blauen_Donau%22_performed_by_the_U.S._Marine_Band.mp3) |
| `danube_europeanarchive` | Strauss, An der schönen blauen Donau | European Archive (Musopen) | `blue_danube` | CC0 1.0 | [Commons](https://commons.wikimedia.org/wiki/File:Strauss%2C_An_der_sch%C3%B6nen_blauen_Donau.ogg) |
| `danube_polyphon_musicbox` | Polyphon - Donau-Walzer (Johann Strauss) | Polyphon disc music box (c. 1890) | `blue_danube` | CC0 1.0 | [Commons](https://commons.wikimedia.org/wiki/File:Polyphon_-_Donau-Walzer_%28Johann_Strauss%29.ogg) |
| `danube_han_piano` | Blue Danube (Exercise and variations-collections in piano) JMC, Han | Jason M. C. Han | `blue_danube` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Blue_Danube_%28Exercise_and_variations-collections_in_piano%29_JMC%2C_Han.ogg) |
| `hd5_han_piano` | Hungarian Dances - No. 5 in F Sharp Minor (Collections in piano) JMC,H | Jason M. C. Han | `hungarian_dance_5` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Hungarian_Dances_-_No._5_in_F_Sharp_Minor_%28Collections_in_piano%29_JMC%2CHan.ogg) |
| `hd5_duo_piano4h` | Ungarischer Tanz Nr. 5 in fis-Moll, Klavier zu 4 Händen | Le Xuan and Leyla Hadzihalilovic | `hungarian_dance_5` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Ungarischer_Tanz_Nr._5_in_fis-Moll%2C_Klavier_zu_4_H%C3%A4nden.oga) |
| `tell_marine_band` | Gioachino Rossini, William Tell Overture (military band version, 2000) | US Marine Band (transcr. Wenzel Sedlak) | `william_tell` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Gioachino_Rossini%2C_William_Tell_Overture_%28military_band_version%2C_2000%29.ogg) |
| `tell_sodero_1914` | William Tell2 | Sodero's Band (Edison, 1914), second half only | `william_tell` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:William_Tell2.ogg) |
| `tell_edison_orchestra` | William Tell Overture - Edison | Edison orchestra (NPS Edison National Historic Site) | `william_tell` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:William_Tell_Overture_-_Edison.ogg) |
| `maple_marine_1906` | 1906 - Scott Joplin's Maple Leaf Rag (1899) played by the United State | US Marine Band, 1906 | `maple_leaf_rag` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:1906_-_Scott_Joplin%27s_Maple_Leaf_Rag_%281899%29_played_by_the_United_States_Marine_Band.ogg) |
| `maple_strolling_strings` | Maple Leaf Rag - Strolling Strings - United States Air Force Band | USAF Band, Strolling Strings | `maple_leaf_rag` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Maple_Leaf_Rag_-_Strolling_Strings_-_United_States_Air_Force_Band.mp3) |
| `gym3_laucke_guitar` | Satie Gymnopedie No 3 performed by Michael Laucke | Michael Laucke | `gymnopedie_3` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Satie_Gymnopedie_No_3_performed_by_Michael_Laucke.flac) |
| `gym3_vitores_sax_strings` | Erik Satie - Gymnopedie No.3 - Arr for soprano saxophone and strings - | David Hernando Vitores (arr./perf.) | `gymnopedie_3` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Erik_Satie_-_Gymnopedie_No.3_-_Arr_for_soprano_saxophone_and_strings_-_David_Hernando_Vitores.ogg) |
| `entertainer_roll_1902` | Scott Joplin - 04 - The Entertainer 1902 piano roll | piano roll (Free Music Archive, Frog Legs Ragtime Era F | `entertainer` | CC0 1.0 | [Commons](https://commons.wikimedia.org/wiki/File:Scott_Joplin_-_04_-_The_Entertainer_1902_piano_roll.mp3) |
| `entertainer_ie_casio` | The Entertainer - Scott Joplin | User:IE (live, Casio WK-3300) | `entertainer` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:The_Entertainer_-_Scott_Joplin.ogg) |
| `dist_hall_mountain_king` | Musopen - In the Hall Of The Mountain King | Musopen Symphony Orchestra (Czech National SO) | `distractor` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Musopen_-_In_the_Hall_Of_The_Mountain_King.ogg) |
| `dist_morning_mood` | Musopen - Morning | Musopen Symphony Orchestra (Czech National SO) | `distractor` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Musopen_-_Morning.ogg) |
| `dist_chopin_op55_2` | Chopin - Nocturne-op-55-no-2 | unknown (CC0) | `distractor` | CC0 1.0 | [Commons](https://commons.wikimedia.org/wiki/File:Chopin_-_Nocturne-op-55-no-2.ogg) |
| `dist_gnossienne_2` | Gnossienne 2 (Satie) | La Pianista | `distractor` | CC-BY-SA 3.0 | [Commons](https://commons.wikimedia.org/wiki/File:Gnossienne_2_%28Satie%29.ogg) |
| `dist_schubert_avemaria_debra` | Schubert's Ave Maria, D.839 (accordion orchestra) - Paul De Bra | Paul De Bra | `distractor` | CC-BY 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Schubert%27s_Ave_Maria%2C_D.839_%28accordion_orchestra%29_-_Paul_De_Bra.ogg) |
| `dist_hungarian_dance_4_strings` | Hungarian Dance No. 4 - Strolling Strings - United States Air Force Ba | USAF Band, Strolling Strings | `distractor` | Public domain | [Commons](https://commons.wikimedia.org/wiki/File:Hungarian_Dance_No._4_-_Strolling_Strings_-_United_States_Air_Force_Band.mp3) |
| `dist_gymnopedie_2_laucke` | Satie Gymnopedie No 2 performed by Michael Laucke | Michael Laucke | `distractor` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:Satie_Gymnopedie_No_2_performed_by_Michael_Laucke.flac) |
| `dist_latsos_hd17` | The LATSOS play Hungarian Dance N. 17 in F sharp minor | The Latsos Piano Duo | `distractor` | CC-BY-SA 4.0 | [Commons](https://commons.wikimedia.org/wiki/File:The_LATSOS_play_Hungarian_Dance_N._17_in_F_sharp_minor.ogg) |

## Pruned before any scoring (lead, 2026-12-11)
Removed `elise_gao_piano` and `moon1_jfarjona_piano` (described only as self-made; may not be live performances) and `tell_sodero_1914` (second half of the overture only; its 240 s window barely overlaps the other member). Decided from the curator's notes, before any audio from this set was scored. Remaining doubts (William Tell and Blue Danube window overlap, Ode to Joy as a theme, shared performers) are kept as they are and listed above.
