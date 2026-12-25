# Changelog

All notable changes to Kuulotin are documented in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions are named after the day of
development (`v.DDMMYYYY`), as shown under the page title. Release notes for users of the web
page are in `doc/whats_new.md`.

## [v.25122026] - 2026-12-25

### Added
- A live session of text only that has ended can listen on in the same job.
  `POST /job/<id>/continue` is accepted for a job with `no_audio` whose listening is over
  (`can_continue()`, given to the page as `can_continue`): a finished or failed result, or
  one whose translation waits or runs; otherwise 409, as for an archived result, a missing
  sound device or a summary in the making. `Pipeline.continue_live()` puts the job back to
  its first step: it adds `{"t0", "ended"}` to the new list `live_parts`, keeps the live step
  in `live_before`, drops the top-level fields `llm_*` and `summary*` with their files, sets
  `source.limit_s` to the new field `source.asked_s` (the length asked for at the start) and
  adds the time since the end to `held_s`. For a job that runs, the route sets `continue_s`
  and stops the job; `Pipeline.run()` then calls `continue_live()` and returns true, and the
  worker runs the job again at once. `LiveSession` has `offset`, added to the times of new
  lines and of gaps, and `pause`, written to the first new line as `pause` (seconds) and to
  the part as `pause_s` and `at`. The length of the session, the time of the live step and
  the transcript files cover all parts. Stopped while it waits for its turn, the job is put
  back as it was. `POST /job/<id>/stop-recording` with `discard=1` answers 409 for a job with
  `live_parts`. The result page has the button `#continueBtn` (`#continueForm`), a rule above
  the first line of each part (`.seg.cont`) and the row *Continued* in the details.

### Changed
- A live session of text only that breaks off has its length (`audio_seconds`) set to the
  end of its last line, so that a part it is continued with begins after it. The transcript
  files of a live session are written by the new `Pipeline._live_text()`.

## [v.20122026] - 2026-12-20

### Added
- The lines of a transcript can be translated when it is translated again. The form of
  `/?from=<id>&only=translation` has the tick box `lines_translate` and the list `lines_model`
  (`#linesField`), offered when the result has lines and its method has a `live_model`, and
  hidden when the translation is wanted in the language that is spoken. `POST /start` then
  stores `lines_translate`, `lines_model` and the method's `live_hint` in the settings and
  gives the job a step `lines` between `whisper` and `llm`. `Pipeline._do_lines()` translates
  the lines in requests of `LINES_AT_ONCE` (8) lines with `live.translation_prompt()`, which
  has a new argument `received` for the wording of a finished transcript, and writes them to
  the field `en` of the segments and to `live_en.txt`. When the model of the lines is another
  than that of the translation, `restart_cmd` is run before and after the step. A failure of
  the step leaves the job to go on to its translation; three failed requests in a row end the
  step early. The result page shows the step with its progress (`asked` of `total`), the
  view options of `#liveTools`, a row in the details and the download *Lines in <language>
  .txt* (`/job/<id>/download/live_en`, named `…_lines_<target>.txt`).
- The language of the translation can be changed on a running recording or live session.
  `POST /job/<id>/target` (`target=<code>`) is accepted while the job records or a live
  session listens, for a job with `llm_on` and a language among the method's `targets`
  (otherwise 409 or 400), and rewrites `target`, `target_name`, `llm_prompt`, `llm_headings`
  and `llm_title` through the new `target_settings()`, which `POST /start` uses as well. A
  live session with live translation stores `live_target` and `live_target_name` at its
  start; the live lines, their `lang` attribute, the text of the step, the row in the
  details and the download *Live <language> .txt* (`…_live_<live_target>.txt`) follow these
  and not `target`. The result page has the list `#targetSel` in `#targetLbl`, shown for a
  method with more than one language.

## [v.18122026] - 2026-12-18

### Changed
- The methods stand in groups. `core/profiles.py` has `GROUPS` (`ssb` Amateur SSB, `am` AM
  broadcast, `utility` Utility), every method a setting `group`, and `grouped()` returns the
  methods under their headings; a group that `GROUPS` does not list stops the program at
  start. The start page draws one `.method-group` per group, with a heading
  `.method-group-lbl` and a grid `.method-grid`, inside `#methods`; the search hides a group
  with no method left and also looks through the name of the group. `/methods` shows the
  same headings (`.group-head`). `any_am` belongs to `am`, `any_ssb` to `utility`.

### Added
- Method `de_ssb` (German amateur SSB): the Whisper settings of `fi_ssb` with German words to
  expect, the patterns of `de_am` for the lines Whisper invents in German, and a translation
  into English or Finnish whose prompt describes the conventions of the traffic (*kommen*,
  *verstanden*, signal reports, 73 and 55, Q codes, *DOK*, `/P` and `/M`) and both spelling
  alphabets for call signs. `live_hint` for live translation. It stands third among the
  amateur methods, after `fi_ssb`.
- The translation after a live session can be kept for later. `POST /job/<id>/later` is also
  accepted while a live session listens, and the tick box of the recording card then reads
  *Translate later*. With `later` set, `run()` ends the job after the session: status `done`,
  the step `llm` left waiting and the new field `llm_later` set. `POST /job/<id>/transcribe`
  queues such a job again and `run()` then skips the finished steps and makes the translation;
  the job keeps its `started`, and the time it stood kept and waited is added to `held_s` and
  left out of its work time. Stopped while it waits, it is as before. The result page shows
  `#laterCard` with *Translate now*, the list of results the chip *not translated*.
- Result page: a button *+1 min* (`data-minutes="1"`) among the buttons of `#extendBox` that
  move the end of a running recording or live session.
- Result page: `#headTime` in the heading of the page shows the clock of a running recording
  or live session, time run of the length set and the time left, from `job.capture`. It is
  hidden when nothing is being recorded.
- Result page: a row `#sumTools` in the summary card, shown when the card has text, with the
  lists `#sumColour` and `#sumSize`. They set `data-c` and `data-s` on `#summaryText`, with
  the colours and sizes of the translation card, and are kept in the browser as
  `rt_sum_colour` and `rt_sum_size`. The card spans the page already and has no wide view.

## [v.17122026] - 2026-12-17

### Added
- A recording can be kept without transcribing it. `POST /job/<id>/later` (`on=1` or `0`)
  sets `later` on a job that is recording; the tick box `#laterBox` of the recording card
  sends it. When such a recording ends, `recording_done()` gives the job the new status
  `recorded` and does not put it in the queue. `POST /job/<id>/transcribe` puts a `recorded`
  job in the queue with its own method and settings; the time it stood kept is stored as
  `held_s` and left out of the waiting time and the whole time. The result page shows the
  card `#laterCard` with *Transcribe now*; the list of results shows the chip *Recorded*.
  A `recorded` job can be played (`/job/<id>/audio` serves the recording itself until the
  prepared audio exists), run again and deleted; it cannot be archived or summarised.
- Result page, during a live session: a row `#liveTools` in the transcript card with two tick
  boxes. *Wide view* (`#liveWide`) puts the class `wide` on `#resultGrid`: one column, the
  translation card (`#englishCard`) out of the layout, a taller scrolling area and larger
  letters for `.seg-x` and `.seg-en`. *Colours* (`#liveColours`) sets `data-cx` and `data-ce`
  on `#segs` from the lists `#liveCx` and `#liveCe` (blue, green, amber, orange, pink, violet,
  cyan; CSS variables `--ln-*`, with their own values in the light theme), which colour the
  transcript lines and the live translation lines. The choices are kept in the browser as
  `rt_live_wide`, `rt_live_colours`, `rt_live_cx` and `rt_live_ce`. `liveView()` applies
  `rt_live_wide` only while the session runs. When the session ends the class `wide` is
  removed; on the result of a live session the row stays with *Wide view* alone, which then
  holds for the open page only and is not stored; ticked there, it shows the note
  `#liveWideNote` that the translation card is hidden. *Colours* and its lists stay on the
  result of a live session, in the two cards as well, and are applied as stored.
- Result page: a row `#trTools` in the translation card (`#englishCard`), shown when the card
  has text. *Wide view* (`#trWide`) puts the class `wide-tr` on `#resultGrid`: one column, the
  transcript card (`#transcriptCard`) out of the layout; it holds for the open page and is not
  stored, and it and the wide view of the transcript switch each other off. The lists
  `#trColour` and `#trSize` set `data-c` (the colours of `--ln-*`) and `data-s` (`l` 16 px,
  `xl` 18 px, `xxl` 21 px) on `#english`, and are kept in the browser as `rt_tr_colour` and
  `rt_tr_size`.

### Changed
- A job stopped by the user is named as such. A job with `stopped` set gets the chip
  *Stopped* (`.chip.stopped`) in the list of results and on its page in place of *Failed*,
  and its interrupted step reads *Stopped* (`.step.stopped`). The pipeline sets the new field
  `llm_stopped` when the translation or tidying was stopped; that step then reads *Stopped*
  and the list says *translation stopped* in place of *no translation*. Results stored
  before this are recognised by their warning text. The stored `status` values are unchanged.
- Result page, during a live session: the button `#followBtn` (*Newest line ↓*) is shown for
  the whole session and not only while the list is scrolled back. A click scrolls `#segs` to
  its end and moves the page (`.page`) so that the lower edge of the transcript card is 10 px
  above the lower edge of the window. While the list does not follow, the button has the
  class `paused`. The wide list is `100vh - 200px` high, which leaves the heading of the card
  in view under the search bar.
- Start page: the method cards (`.method`) show the name alone, without the icon; the summary
  is hidden unless the grid has the class `full`. The chosen method's summary is written into `#methodAbout`
  under the grid, and each card carries it as its `title`. The button `#methodMore`
  (*Descriptions*) switches `full` and remembers it in the browser as `rt_methods_full`.
  *Translate again*, which shows one card, keeps the description on it.

## [v.16122026] - 2026-12-16

### Changed
- Monitoring no longer ends when the start page is left. `GET /api/status`, which every page
  asks every three seconds, calls `Capture.heard()`: with monitoring on and a reading that
  plays, the session is kept for `MONITOR_KEEP_S` (90 s) from each request, longer than the
  minute a browser lets a hidden tab wait between requests. A reading is not started this way,
  and without monitoring it ends after `IDLE_S` as before. The answer carries `monitor`
  (`input`, `output`), which the left pane shows as *Monitoring*.

## [v.15122026] - 2026-12-15

### Added
- The station list. `core/schedules.py` reads the EiBi schedule of the season (`sked-Xzz.csv`)
  and the code tables of its `README.TXT`, judges each entry against the clock in UTC (`state`:
  `on`, `maybe`, `off`, `out`; times over midnight, EiBi's day forms, dates of a part season,
  winter-only and summer-only entries), and searches by frequency, words and language. A
  language is also found by the names in `ALSO` (by ISO 639-3): `chinese` for Mandarin,
  Cantonese, Hakka and Min Nan, `uyghur`, `hausa`, `persian`.
- Page `GET /stations` with the menu link *Stations*: the search, *On air now* (ticked unless
  the address has `on=0`; the form sends `on=0` before the box's `on=1`), and the state of
  the copy. `POST /stations/update` asks the server at once. `GET /api/stations?f=<frequency>`
  gives the entries near a frequency for the start page. `order` on `/stations` sorts the
  whole result before it is cut to the rows shown: `khz`, `utc` (start time) or `name`
  (station), each with `-` at its end for the reverse. The headings of the three columns turn
  through rising, falling and the order the search began with, which is the nearest first
  after a frequency was asked for and the lowest frequency first otherwise.
- Start page: a list under the frequency field (`#skedBox`) of what the schedule has within
  2 kHz. A pick fills *Station* and *Context* and chooses the method; `/?pick=<n>` opens the
  start page from *Use* on the Stations page. `StationList.suggest` chooses the method from the
  language and the frequency: a broadcast method of the language, else `any_am` with the
  language set; in the aeronautical bands `en_volmet`, `en_hf_air`, `ru_util` or `any_ssb`.
- The programme of a running recording or live session. `GET /api/stations/now?f=&station=`
  gives what is on the air on a frequency (`ends_in`, `until`) and the two entries that begin
  there next (`starts_in`), from `StationList.programme`, `remaining` and `next_start`. The
  result page shows it in the recording card (`#recSked`) with the difference to the end set
  for the recording, asks again every minute and when frequency or station are changed, and
  shows nothing for a frequency the list does not have. The start page's note after a pick
  says until when an entry is on the air.
- The copy lives in `<data_dir>/schedules` (`eibi.csv`, `eibi_readme.txt`, `eibi.json`). A check
  is due when the copy is `update_days` old or a new season has begun; the request carries
  `If-Modified-Since`, falls back to the previous season when the new file is not there yet,
  and a failed check changes nothing in the copy and is not repeated for six hours.
- `config.ini`: section `[schedules]` with `update`, `update_days` and `eibi_url`.

### Changed
- The station of a result (job field `station`) is given to the language model before the
  context. `radio.told_context(job)` writes `Station: <name>. <context>` into the `{context}`
  of the method's prompt, of the first reading for names and terms, of summaries and of
  *Translate all*, and into the line about the recording of a live translation. The field is
  read when a request is written, so a station set later with `POST /job/<id>/log` is used by
  the next request. It is left out when the context contains the name already. The frequency
  is not passed on. The hint under the two fields on the start page says so.

## [v.14122026] - 2026-12-14

### Added
- Method `tr_am` (*Turkish AM broadcast*): the settings of the other European broadcast
  methods (`-l tr`, `large-v3-turbo`, the broadcast filter, `-mc 0`, Silero 6.2.0 at 0.35),
  `drop_patterns` for the lines Whisper invents in Turkish pauses, and a translation prompt
  that does not guess he or she where Turkish leaves it open. `FIND_WORDS` has `tr`.

## [v.13122026] - 2026-12-13

### Added
- Archiving several results at once. The list of results has a column of tick boxes for the
  results that can be archived (`can_archive`: finished, no summary under way), a box in the
  heading for the whole page, Shift-click for a run of rows, and a bar above the table
  (`#pickForm`) with the number ticked, the size of their audio and the buttons *Archive the
  ticked* and *Untick all*. `POST /jobs/archive` takes the ids as repeated `id` fields (at most
  100) and `back`, archives each as `POST /job/<id>/archive` does, leaves out those that are
  busy, and redirects to the list with `archived`, `left` and `freed` in the address, which the
  list shows as one line.
- Deleting several archived results at once: the same tick boxes and bar on the Archive page,
  with the button *Delete the ticked* (`#pickForm` with `data-does="delete"`). `POST
  /archive/delete` takes the ids as `POST /jobs/archive` does and deletes each as `POST
  /job/<id>/delete` does. It passes over any id that is not an archived result, so it cannot
  delete a recording, leaves out a result that is being summarised, and redirects with
  `deleted` and `left`.
- Method `hu_am` (*Hungarian AM broadcast*): the settings of the other European broadcast
  methods (`-l hu`, `large-v3-turbo`, the broadcast filter, `-mc 0`, Silero 6.2.0 at 0.35),
  `drop_patterns` for the lines Whisper invents in Hungarian pauses, and a translation prompt
  that turns Hungarian names to given name first. `FIND_WORDS` has `hu`.

### Fixed
- Search of the methods: `find_text()` leaves the languages of `profiles.TARGETS` out of a
  method's search text where the summary names them as the language of the output (`in`,
  `into` or `to` before *English*, *Finnish* or *English or Finnish*; pattern `INTO_TARGET`).
  *English* and *Finnish* each found 28 of the 29 methods; they now find 4 and 1.

## [v.11122026] - 2026-12-11

### Added
- `update.sh`: brings a `git clone` installation up to date with GitHub. It fetches, lists the
  new commits and changed files, refuses if a changed file is also modified or untracked
  locally, syntax-checks the incoming `*.py`, `templates/*.html`, `*.sh` and `tools/zh-radio`
  from git before touching the working tree, and then fast-forwards (`git merge --ff-only`).
  It reports from `/api/status` whether Kuulotin is running and what it is doing, and does not
  stop or start it. Options `-y`/`--yes`, `--rollback` (back to the commit recorded in
  `.git/kuulotin_previous_commit`, with `git reset --keep`) and `-h`/`--help`. With a `venv/`
  folder it uses that Python and runs `pip install -r requirements.txt` when the file changed.
- `LICENSE`: GNU General Public License v3. The README has a *License* section, the *About*
  tab a row *Licence* with a link to the repository, and `kuulotin.py` a copyright line.
- README: *Requirements* as a table of the programs and models with their sizes;
  *Installation* in five steps (system packages, graphics card, whisper.cpp and its models,
  llama.cpp with its models and `llama-server` as a user service in router mode, Kuulotin by
  `git clone`); *Updating*, with the way from a copied folder to a clone. Two screenshots from
  the user guide (`doc/src/guide_img/k_done.jpg`, `k_start.jpg`) near the top.

- Method key `whisper_offer` (`model`, `about`, `label`, `hint`): a Whisper model that the
  start page offers with a tick box (`#offerField`, `#offerOn`) when its file is in the models
  folder. The box sets the list *Whisper model* under *Settings of the method* and follows it;
  the model is never chosen by itself. The Methods page has a row *Offered as well* that says
  whether the file is installed, and the Status page counts the method for the model.
- Method `en_hf_air` offers `large-v3-atco2` (`jlvdoorn/whisper-large-v3-atco2-asr`, converted
  to `ggml-large-v3-atco2.bin`). README section *A Whisper model trained on air traffic
  control* with the conversion, including `added_tokens.json` from `openai/whisper-large-v3`,
  which the model's repository lacks.
- Method `ru_util` (*Russian utility SSB*): `-l ru`, `large-v3-turbo`, `-mc 64`, Silero 6.2.0 at
  0.30 with a 20 s limit, plain conversion; a list of words to expect of 57 Whisper tokens, short
  enough to be used whole with a look-back of 64; translation into English or Finnish with rules
  for procedure words, call signs and code words (Latin letters by sound, never translated),
  spelling names, digits, aviation, weather reports and ships; a hint for the live translation.
- Search of the methods on the start page (`#methodFind`, note `#methodFindNote`): hides the
  cards whose text (`find` of the method: name, summary and `FIND_WORDS` of its language, lower
  case) lacks any of the words typed. Enter chooses the method when one card is left and never
  submits the form; Esc clears. Not shown when a transcript is translated again.

### Changed
- `.gitignore`: `venv/` and `.venv/`.
- *About* tab: the row *Software* gives the name and version only.

## [v.09122026] - 2026-12-09

### Changed
- Method `en_am`: the language model step is *Write out in paragraphs, in* with the targets
  `en` and `fi`, on by default (`default_on`). With `en` the answer is the broadcast itself
  as running text in paragraphs, under the card title *Written out in paragraphs* (`title`);
  with `fi` it is a translation in paragraphs, no longer one line per line of the transcript.
  The heading of the answer is `## {target} text`.
- The button that gives a transcript to the language model once more is named after what it
  will do (`again_label()`, job field `again_label`): *Translate again* or *Tidy again* for
  a result that has such a text, *Translate* or *Tidy the text* for one that has none. The
  start page it opens uses the same name for its button.
- The start page takes the language of an earlier result only if that result used the
  language model; otherwise it offers the language used last.

## [v.07122026] - 2026-12-07

### Added
- *Translate again*: `/?from=<id>&only=translation` opens the start page for a finished result
  that has a transcript, and `POST /start` with `only=translation` makes a new job from it.
  The new job copies the transcript, its segments and removed lines, and the settings that
  made them (`TRANSCRIPT_SETTINGS`); its steps `audio` and `whisper` are marked `reused` and
  are not run. It records where it came from in `translate_of` (`id`, `created`, `title`),
  has no audio of its own and keeps the method of its origin. Archived results and sessions
  kept as text only can be translated again.
- Frequency and station of a result, both optional: job fields `frequency_khz` and `station`,
  form fields `frequency` and `station` on the start page, and `POST /job/<id>/log` to set,
  change or clear them at any time. New module `core/radio.py`: `parse_frequency()` reads
  "12045", "3699,5" and "7.1 MHz"; `frequency_from_name()` reads the frequency that
  receivers write into the name of a recording and is used when the field is left empty.
  The lists of results and of the archive have a column *kHz*, `?order=freq` sorts by it,
  and the search has the kind `station`.
- `JobStore.amend()` changes fields of a job in any state and stores it.

### Changed
- The parts of a long transcript no longer end by size alone. `size_cuts()` gives the number
  of parts and the places as before; `choose_cuts()` then moves each cut by at most 15 % of
  a part backwards or 10 % forwards (`CUT_BACK`, `CUT_AHEAD`): to the line before which the
  longest silence of at least one second lies (`PAUSE_MIN_S`), else to the nearest line that
  follows the end of a sentence, else to the line the language model names when asked with
  `CUT_PROMPT`, which is done only with *Keep the parts of a long transcript in step*. No
  part exceeds 1.1 times the method's `part_tokens` through this (`CUT_GROWTH`); a cut that
  finds nothing better stays where it was. Silences are read from Whisper's segment times
  by `line_pauses()`: the gap before a line, plus the time by which the line lasts longer
  than its text needs at the recording's own speed of speech.
- The job records the cuts in `llm_cuts`, a list of `{line, how, moved, pause}` with `how`
  one of `pause`, `sentence`, `model` and `size`; the details of the result page count them.
- The first reading (`TERMS_PROMPT`) tells the model that what is meant must sound like what
  is written, and to give an unknown name by its sound without saying who might be meant.
  `read_terms()` leaves out a line whose reading is marked as a guess (a question mark, or a
  word such as *likely* or *or similar*, in English or Finnish); such lines are kept in
  `llm_terms_dropped`, counted in `llm_terms_note` and shown apart in the card *Names and
  terms from the first reading*. The notes of each part say that a listed name which does
  not sound like the transcript is a wrong guess.
- `read_terms()` reads a line of the list whichever sign stands between its two sides: an
  arrow, `=`, a colon or a dash.
- The answer of the first reading is kept as `first_reading.txt` in the folder of the job
  (download kind `terms`, button *First reading .txt*; job field `llm_terms_file`). When no
  line of it can be used, its first 3 000 characters are stored in `llm_terms_answer` and
  shown in the card in place of the list.
- Method `zh_am`: the prompt has a rule for names. A name is corrected only to one that
  sounds the same or nearly the same. A name the model knows is written in its usual form,
  a name with a meaning is translated, and only a name that is neither is written in pinyin
  without tone marks. No name is replaced by another because it would fit the subject.
- `CUT_PROMPT` says that words which introduce a speaker or a report belong to what follows.

## [v.06122026] - 2026-12-06

### Added
- *Translate all*: `POST /job/<id>/summary` takes `summary_length=full`. The text a summary
  would be made from is translated in full into `summary_language`, in parts of about 1500
  tokens (`FULL_PART_TOKENS`), a paragraph too long for a part being cut at the ends of
  sentences. A part answered in another language is asked once more. The result is stored
  like a summary, with `length` `full` and the fields `source_words`, `paragraphs`,
  `source_paragraphs` and `note`, and its download is named `<name>_<language>_in_full.txt`.
  The same language as that of the text answers 400.
- Method `de_am`, *German AM broadcast*: Whisper large-v3-turbo with the broadcast settings
  and a translation into English or Finnish. Subtitle credits, broadcaster copyright lines
  and a thanks for watching, which Whisper adds to German audio in pauses, are removed.
- Methods `mn_am`, *Mongolian AM broadcast*, and `ur_am`, *Urdu AM broadcast*: Whisper
  large-v3 with the broadcast settings and a translation into English or Finnish. The
  Mongolian method also removes the lines Whisper borrows from Russian in pauses.
- Method `ug_am`, *Uyghur AM broadcast*: the language `uz` (Uzbek), because Whisper has no
  Uyghur, with the broadcast settings. The Whisper model is `small-uyghur` when
  `ggml-small-uyghur.bin` is in the models folder, a Whisper model trained for Uyghur, and
  large-v3 otherwise. The prompt of the translation describes both kinds of transcript and
  tells the model to leave gaps instead of guessing.
- A method can prefer Whisper models that are not part of whisper.cpp: the profile key
  `whisper_prefer` lists names, and the first whose file is installed is the method's model
  on the start page. The Status page counts such a model as named by the method and does not
  report it as missing.
- A method can have its transcript converted before the language model reads it: the key
  `script` of its `llm` entry. `ug-arab` turns Uyghur in its Latin spelling into Uyghur
  (Arabic) script with the new `core/uyghur.py`; a transcript that is not in that spelling
  is left as it is. The page keeps Whisper's transcript. The converted text is stored as
  `transcript_for_model.txt`, the job gets the field `llm_script`, and
  `GET /job/<id>/download/script` returns the file.
- Archive: `POST /job/<id>/archive` deletes the audio files of a finished job (the recording as
  it came and `audio_16k.wav`) and keeps everything else. The job gets the field `archived`
  (`at`, `freed` in bytes, `files`, `input_file`), and its `input_file` is emptied, so it can
  be neither played nor run again; a summary can still be made. The job is marked before its
  audio is deleted. A job that is recording, waiting, running or being summarised answers 409.
  `JobStore.archive()`, `audio_files()` and `audio_bytes()` are new in `core/jobs.py`.
- Page `GET /archive`: the archived jobs, with the search, order and paging of `/jobs`
  (`?q=`, `in=`, `order=`, `per=`, `page=`) and the columns *Archived* and *Freed*. The menu
  has the entry *Archive*; the Results page and the page of a result have the button
  *Archive*, which names the size of the audio before it acts.
- Page `GET /status`, and the same as plain text at `GET /status.txt`: disks with the folders
  of Kuulotin on them; the space of the results by kind (recordings, copies for Whisper,
  texts) and the largest results; the Whisper models and language models with size and the
  number of methods naming them; versions of Kuulotin, Python, Flask, whisper.cpp, llama.cpp,
  ffmpeg, arecord, the graphics card driver and the operating system; the llama-server service
  as systemd reports it; processor, memory, graphics card, load and kernel command line. The
  new `core/sysinfo.py` gathers it, only by reading. Answers are kept for 15 seconds, versions
  for 10 minutes; `?fresh=1` asks everything anew.
- The Status page names faults in words: nvidia-smi reporting a driver/library version
  mismatch, a card that does not answer, a build of llama.cpp that sees no graphics card,
  llama-server not answering, whisper-cli or ffmpeg missing, models named by a method and not
  present, less than 10 GiB of free disk space, audio left in the folder of an archived job.
- Language model files are looked for in `$LLAMA_CACHE`, `$HF_HUB_CACHE`, `$HF_HOME/hub`,
  `~/.cache/huggingface/hub`, `~/.cache/llama.cpp` and in the folders of the paths that
  llama-server reports in router mode. Secrets on the command line of the service
  (`--api-key`, `--hf-token`) are shown as `***`.
- `GET /api/status` returns `archived` (number of archived jobs) and `disk` (`free`, `total`,
  `text`, `low`); the side panel shows both. `GET /api/job/<id>` returns `audio_bytes` for a
  finished job that is not archived.

### Changed
- The cleanup after a summary job (the stop mark of the job) runs in every case.
- `/jobs` and the counts of the side panel leave archived jobs out.
- After a delete or an archive, the page goes back to the list it was asked from, Results or
  Archive.

## [v.03122026] - 2026-12-03

### Added
- The end of a running recording or live session can be moved: `POST /job/<id>/recording-time`
  with `minutes` (negative for earlier) changes its limit and returns the new one. The limit
  stays within `max_record_min` and at least five seconds after what is recorded already.
  The recording card has the buttons *−5 min*, *−1 min*, *+5 min* and *+10 min* for it.

### Fixed
- The *Copy* button of the translation card was shown before there was a translation and
  copied the placeholder line.

## [v.02122026] - 2026-12-02

### Added
- Method `yue_am`, *Cantonese AM broadcast*: Whisper large-v3 with the language `yue`, the
  settings of `zh_am`, and a prompt for corrections and translation that knows written
  Cantonese.
- Search in the texts of the results: `GET /jobs?q=<words>&in=all|translation|transcript|summary`
  lists the jobs whose texts hold every word, with up to three places per text and the time of
  the transcript line. A word matches as a whole word and without regard to case; `"..."`
  matches a phrase, `*` any letters and `?` one letter. Scripts written without spaces match
  anywhere. The query is turned into bounded regular expressions in the new `core/search.py`.
- Search on the page of one result: a field beside the player marks the places in the
  transcript, translation, summary and corrections and steps through them. The rules of
  `core/search.py` are repeated in `static/js/app.js`, because the page writes its texts in
  the browser. `GET /job/<id>?q=<words>` fills the field in; the links of a search on the
  Results page carry it.
- Method `es_am`, *Spanish AM broadcast*: Whisper large-v3-turbo with the broadcast settings
  and a translation in paragraphs.
- Check of the language of a translation: `languages.strayed()` judges each part of the answer
  by its commonest small words (Finnish, English, Swedish, German, Estonian). A part in
  another language than the target is asked once more with `LANGUAGE_AGAIN` before the
  transcript. The job fields `llm_language` (still wrong, shown as a warning) and
  `llm_language_note` (asked again) record it.
- Summary lengths `detailed` (about 700 words) and `extensive` (about 1500 words). The words
  asked for are limited to half of the text. If text and summary exceed
  `SUMMARY_BUDGET_TOKENS` together, the text is cut into sections of
  `SUMMARY_SECTION_TOKENS` and the summary is written section by section. The stored summary
  has the new fields `words`, `asked_words` and `sections`.
- The translation card shows the number of words and characters of a complete translation.
  The transcript card shows its words beside lines and characters, except for scripts
  written without spaces between words.
- The transcript card names the Whisper model of the job, as the translation card names
  the language model.

### Changed
- The methods in `core/profiles.py` are ordered by group (amateur SSB, AM broadcast, any
  language and utility) and by name within a group; the start page, the *Methods* page and
  the README follow that order. `profiles.DEFAULT` (`fi_ssb`) names the method chosen when
  the start page opens, which was the first of the list before.
- The table of results has the columns *Started*, *Method*, *Recording* in this order.
  `GET /jobs?order=old` lists the oldest first; the heading *Started* is a link that switches
  the order and keeps the search. The start time of a row links to the result, as its name
  does.
- The list of results is paged: `GET /jobs?per=10|20|50|100&page=N`, 20 on a page unless
  chosen otherwise. The choice is kept in the cookie `results_per`. Deleting a result
  returns to the page of the list it was on.
- On a narrow screen the table of results scrolls sideways instead of being cut off.
- The buttons in the headings of the transcript, translation and summary cards are kept in
  the top right corner (`.card-tools`); the heading texts wrap beside them (`.card-head`).

### Fixed
- Asking for a summary or stopping one reloaded the result page, which put it back at its
  top. The two forms are now sent with `fetch` and the page stays where it is; if the server
  refuses, the form is sent the plain way so that its message is shown.
- The *Guides* window showed the dates written in `doc/guides.json`, which were not kept up
  with the documents. An entry of the manifest can now name the LaTeX source of its PDF
  (`"source": "src/<name>.tex"`); `core/guides.py` reads `\docversion` and `\docdate` from it,
  and `/api/guides` returns `version` beside `date`. The user guide defines both macros, as
  the study log did.

## [v.01122026] - 2026-12-01

### Added
- Method `cs_am` (Czech AM broadcast): the settings of `ru_am` with language `cs` and its own
  patterns for invented lines.
- Method `fa_am` (Farsi AM broadcast): the settings of `ar_am` (`large-v3`) with language `fa`
  and a translation as running text in paragraphs. Dates in the Iranian calendar are kept as
  said.
- Method `so_am` (Somali AM broadcast): `large-v3` with language `so`. The translation prompt
  expects a weak transcript and asks for unreadable passages to be named, not translated.
- Method `ta_am` (Tamil AM broadcast): `large-v3` with language `ta` and a translation as
  running text in paragraphs.
- *Copy* buttons on the transcript, translation and summary cards. They use the Clipboard API
  in a secure context and fall back to `document.execCommand('copy')` when the page is served
  over plain HTTP from another machine.

### Changed
- A job whose summary is waiting or being written is shown as *Summarising* (or as waiting)
  on its page, in the sidebar and in the list of results; `/api/status` reports the step
  `summary` and counts a waiting summary among the waiting jobs.
- Transcripts in Arabic script, Korean and the Indian, South-East Asian and Ethiopic scripts
  are shown in a larger font size.
- `estimate_tokens()` counts Indian, South-East Asian, Georgian and Ethiopic letters as 0.8
  token and Greek, Armenian and Hebrew letters as 0.5, so that transcripts in those scripts
  are split into parts of the intended size.

## [v.30112026] - 2026-11-30

### Added
- **Summary on request.** `POST /job/<id>/summary` (`summary_length`: `points`, `short`,
  `medium`, `long`; `summary_language`: `en`, `fi`) queues a finished job for a summary of its
  translation, or of its transcript if it has none. Texts above 4500 tokens are summarised in
  parts first. The result is stored in the job as `summary` and as `summary.txt` (download
  kind `summary`); the job's status, timings and other results are not changed.
- **Input monitoring.** While the input is read (level meter, recording, live session) the
  audio can be played to an output through `aplay`. Outputs are listed with `aplay -l`; the
  volume sets the playback control of the output's card. On cards with a playback switch for
  the input in use, a direct path without delay is offered. `GET`/`POST /api/capture/monitor`;
  the setting is kept in `<data_dir>/monitor.json`; new option `[audio] aplay`.
- **Language detection from several samples.** For methods with `language: "auto"`, a
  recording of 80 s or more is sampled at up to five places (40 s each) in one run of
  `whisper-cli -l auto -dl`. The language with the highest sum of probabilities is used for
  the transcript. `detected` gains `agree`, `of` and `samples`; the result page shows the vote
  and warns below an average probability of 0.5 or without a majority.
- **Detect the language again.** `POST /job/<id>/detect-again` clears the language a live
  session has settled on, so the next two agreeing pieces settle it anew.
- **Stopping a job.** `POST /job/<id>/stop` and a *Stop* button for a job that waits or runs.
  Whisper is ended at once; a request to the language model ends at its next token. A job
  stopped during the translation finishes with its transcript and a warning.
- Method `any_ssb` (Any language SSB): automatic language detection with the settings of the
  amateur SSB methods and `large-v3`. The translation keeps call signs, code words and groups
  of letters or numbers unchanged.
- Methods `ru_am`, `uk_am`, `ro_am` (Russian, Ukrainian, Romanian AM broadcast):
  `large-v3-turbo`, broadcast filter, `-mc 0`, Silero threshold 0.35, translation as running
  text in paragraphs. `uk_am` also removes Whisper's Russian invented lines and transliterates
  names from their Ukrainian form.
- Method `ko_am` (Korean AM broadcast): as `ja_am`, with `large-v3` and language `ko`.

### Changed
- The transcript and the answer of the language model are limited to 60 % of the window height
  and scroll inside their cards; *Show in full* removes the limit and the choice is remembered.
- The list for choosing the language manually is labelled *Language spoken*.

### Fixed
- A live session could attach to an input reader that was shutting down and end with *No audio
  arrived*. The decision to stop a reader is now made under the lock, and the input is held
  open (`Capture.hold()`, up to 300 s) from the start page until the session takes it over.
- The label of a tick box inside a form field is laid out in one row.

## [v.29112026] - 2026-11-29

### Added
- **Text-only live session.** Form field `live_text_only=1` transcribes without storing audio
  (`no_audio` in the job, step `audio` skipped). The result page offers no player and no
  *Run again*; `/job/<id>/audio` returns 404.
- **Automatic language detection.** A method's `language` may be `"auto"`: Whisper detects the
  language and Kuulotin reads the result and its probability from Whisper's log. The job
  stores it as `detected`, the result page names it and warns below 0.5, and `{language}` in a
  prompt stands for the detected name. The language can also be chosen from a list of the 100
  languages of whisper.cpp (form field `language`; `core/languages.py`). In a live session
  each piece is detected separately until two pieces agree. If the detected language equals
  the language of the translation, the translation is skipped.
- Method `any_am` (Any language AM broadcast): `language: "auto"` with the settings of the
  Arabic method and patterns for invented lines in several languages.
- Method `en_ssb` (English amateur SSB): the Whisper settings of `fi_ssb`. The language model
  writes the contact out in English or translates it into Finnish: spelled call signs become
  letters and digits (with `/P`, `/M`, `/MM`), reports become 5-9, and frequencies, power and
  times become figures. Partial call signs are not completed.
- Method `it_ssb` (Italian amateur SSB): the Whisper settings of `fi_ssb` with a translation
  into English or Finnish that knows the conventions of the traffic and both spelling
  alphabets.
- `llm.title` of a method may be a dictionary `{language code: title}`, for methods whose
  answer is a tidied text in one language and a translation in another.

### Changed
- Live translation is not offered when the language of the translation is the language spoken.
- A text-only session ends when the graphics card stops answering; a recorded session
  continues recording so that it can be transcribed later.

### Fixed
- Selecting a method card near the bottom of the start page scrolled the whole page and left
  its lower part empty.
- The *Length in minutes* field could step to values such as 10.1; it now accepts whole
  minutes only.

## [v.28112026] - 2026-11-28

### Added
- **Recording from a sound device** (`core/capture.py`). Inputs are listed with `arecord -l`
  and addressed by card name. One `arecord` process streams 48 kHz stereo; a reader thread
  measures the level and writes `recording.wav` (both channels, or one as mono). A recording
  ends at its length limit, on *Stop and transcribe*, or on *Discard*. A recording job is not
  in the queue, so other jobs run meanwhile. New options `[audio] arecord`, `max_record_min`.
- **Level meter** on the start page and on the page of a running recording: peak per channel
  with a three-second hold, the recommended range of −12 to −3 dB, and a verdict in words.
- **Input socket and gain.** `amixer` reads and sets the capture source and gain of a card
  (`GET`/`POST /api/capture/mixer`). Both are remembered per card in `<data_dir>/mixer.json`
  and restored when they differ; the sidebar shows the state of the device used last. New
  options `[audio] amixer`, `restore_input`.
- **Live transcription** (`core/live.py`). A third source, `source=live`: `whisper-server` is
  started with the method's model, the incoming audio is cut at pauses (at the latest after
  `[live] piece_max_s`, default 15 s), and each piece is transcribed as it ends. The session
  is recorded; `whisper.srt` and `transcript.txt` are written at its end and the translation
  follows. New options `[live] port`, `piece_max_s`.
- **Live translation (experimental).** A small model beside Whisper translates the lines of
  each piece (`live_translate`, `llm.live_model`, `llm.live_hint`); the result is stored per
  segment and as `live_en.txt`. The final translation is made after the session with the
  whole card available.
- **Graphics card monitoring** (`core/gpuwatch.py`). One `nvidia-smi` process samples
  temperature, power, fan, load and memory; samples are kept in memory for 24 hours and as
  daily CSV files for 14 days. Page `/gpu` with charts over 1, 6 or 24 hours and the jobs of
  that time; every job stores its own figures and `gpu.csv`. New options `[gpu] interval_s`,
  `nvidia_smi`.
- **Language of the translation.** `TARGETS` (`en`, `fi`) and `llm.targets` per method;
  `{target}` in prompts and headings; form field `target`. Download names follow the language.
- **First reading of a long transcript.** When a transcript is translated in more than one
  part and `llm_carry` is set, the model first reads the whole transcript and lists its names
  and recurring terms. Each part receives that list, the settled corrections of earlier parts
  and the last two lines of the previous part. The list is stored as `llm_terms`.
- **Answers that are not translations.** A method's `llm.title` names the card of the answer;
  the step is then called *Tidying the text*.
- **Total time of a job.** `job_timing()` reports processing, waiting and recording time and
  the ratio to the length of the audio; shown on the result page and in the list of results.
- Methods `en_volmet`, `en_hf_air` (English VOLMET and HF aviation): the language model tidies
  the transcript into one line per airport or per transmission, with spoken digits as figures.
- Methods `fr_am`, `ar_am`, `ja_am`, `en_am` (French, Arabic, Japanese, English AM broadcast)
  and `sv_ssb` (Swedish amateur SSB), each with patterns for the lines Whisper invents in that
  language. Right-to-left text is displayed with `dir="auto"`.
- `zh_am` translates into English or Finnish, directly from the Chinese.
- The translation prompts of `fi_ssb`, `ru_ssb` and `sv_ssb` describe the conventions of
  amateur traffic and the spelling alphabet of the language.
- `tidy_shown()` normalises arrows, bold marks and list marks in the text shown on the page;
  `llm.txt` keeps the answer as received.
- User guide `doc/Kuulotin_User_Guide.pdf` with its LaTeX source in `doc/src`.

### Changed
- The prompt of `zh_am` prescribes the form of the answer: `## Corrections`, one per line as
  *written -> meant (CERTAIN|GUESS)*, then `## {target} translation` as running text.
- Requests that allow thinking carry a reasoning budget (`llm.think_tokens`, 1500 for
  `zh_am`; form field `llm_think_tokens`).
- An empty device list explains whether no sound card was found or the user may not open the
  cards, and names the remedy (membership of the group `audio`).
- The reason shown for a Whisper crash is the line of `whisper.log` that names it; the result
  page links to the log.
- Live pieces are requested as `srt` without token timestamps.
- The *Results* page has a *Delete* button per finished or failed job.

### Fixed
- Pieces of a live session were lost without notice when the graphics card stopped answering.
  A failed piece is now retried once and recorded in `live_gaps`; a lost card switches the
  session to recording only and skips the translation.
- A crash of `whisper-server` ended a live session. The server is now restarted and the piece
  in work is sent once more.
- A translation cut off by the context limit was shown as complete. It is now retried without
  thinking and flagged as incomplete if it is still cut off.
- The live transcript ran off the bottom of the page; it now has its own scrolling area that
  follows the newest line.
- The *Results* page failed for a job that had stopped before its audio was read.
- `hidden` on elements inside the page header was overridden by a layout rule.

## [v.27112026] - 2026-11-27

### Added
- **First version.** A Flask application (`kuulotin.py`, port 8090) in front of whisper.cpp
  and llama.cpp. A recording is uploaded and a method is chosen; ffmpeg converts it to 16 kHz
  mono with the method's filter, `whisper-cli` transcribes it with voice activity detection,
  and llama-server optionally corrects and translates the transcript.
- **Methods** (`core/profiles.py`): `fi_ssb` (Finnish amateur SSB), `ru_ssb` (Russian amateur
  SSB) and `zh_am` (Chinese AM broadcast). A method is one dictionary; adding one needs no
  other change.
- **Job queue** (`core/jobs.py`): one worker and one job at a time, because the graphics card
  holds one large model. Each job is a folder under `<data_dir>/jobs` with the audio, the
  transcript, the subtitle file, the model's answer, the logs and `job.json`.
- **Pipeline** (`core/pipeline.py`): llama-server is restarted to free the graphics card
  before Whisper runs; Whisper's lines and the model's answer are shown as they are produced;
  a failed translation leaves the transcript as a finished result with a warning.
- **Translation in parts.** A long transcript is sent to the language model in parts of about
  `part_tokens` tokens; requests can be made without thinking, and a part that comes back
  empty from a thinking model is asked again without thinking.
- **Filter for invented lines.** `drop_patterns` of a method remove lines that Whisper adds in
  pauses; removed lines are stored in the job and shown on the result page.
- **Result page**: steps with their times, an audio player with playback from any line,
  downloads (`.txt`, `.srt`, translation), *Run again* and *Delete*.
- **Start page**: per-run settings for the Whisper model, the detection model and threshold,
  the Whisper prompt and the language model.
- **Sidebar**: the job in work, the queue, and whether whisper.cpp, llama-server and ffmpeg
  are available (`/api/status`).
- **What's new and Guides**: `doc/whats_new.md` provides the version label and the release
  notes; the documents in `doc/` are listed from `doc/guides.json`.
- **Settings**: optional `config.ini` (see `config.ini.example`) for host and port, the
  folder of whisper.cpp, the data folder, the address of llama-server and the upload limit.
- Study log `doc/OptiPlex_LLM_Whisper_Study_Log.pdf` with its LaTeX source, and the
  command-line script `tools/zh-radio` for Chinese broadcasts.
