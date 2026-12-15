# What's new in Kuulotin

Release notes for users of the web page, newest first. Each version is one day of development
(v.DDMMYYYY). The technical history is in CHANGELOG.md. The newest heading gives the version
shown under the page title.

## v.15122026 — The station of a result is told to the language model

- **Station and the language model** — The name in the *Station* field is now given to the language model together with the context: for the translation, for summaries and *Translate all*, and for the translation of a live session. It helps where the transcript garbles the station's own name. A station noted or changed later on the page of the result is used the next time, by *Translate again* and by a new summary. A station the context already names is not repeated. The frequency stays a note for the list of results.

## v.14122026 — Turkish broadcasts

- **Turkish AM broadcast** — A new broadcast method. It produces a Turkish transcript and a translation into English or Finnish as running text, one paragraph per news item. Turkish has one word for he, she and it; the translation is told not to guess which is meant where the text does not show it.

## v.13122026 — Archiving and deleting several results at once, Hungarian broadcasts, and a search of the methods that looks at the language of the traffic

- **Archive several results at once** — Every finished result in the list of *Results* has a tick box, and the box in the heading ticks all on the page; Shift with a click ticks a run of rows. The line above the list says how many are ticked and how much audio they hold, and *Archive the ticked* archives them together after one question. A result that is still being worked on is left as it is, and a line at the top then says what was archived and how much space it freed.
- **Delete several archived results at once** — The *Archive* has the same tick boxes. *Delete the ticked* removes the ticked archived results with their texts after one question, and cannot be undone. A result of which a summary is being made is left as it is.
- **Hungarian AM broadcast** — A new broadcast method. It produces a Hungarian transcript and a translation into English or Finnish as running text, one paragraph per news item. Hungarian says the family name first; the translation writes the names of Hungarians with the given name first.
- **Searching for English or Finnish** — The search of the methods no longer counts the languages a method can translate into. *English* now shows the four methods for English traffic, and *Finnish* the Finnish one, where both used to show nearly every card because the descriptions end with "a translation into English or Finnish".

## v.11122026 — Kuulotin on GitHub, an update script, two additions for utility traffic, and a search of the methods

- **Updating with one command** — Kuulotin is now published on GitHub (github.com/oh2gax/Kuulotin), and an installation made with `git clone` is brought up to date with `bash update.sh`. The script shows what is new, says whether Kuulotin is in the middle of a job, asks, and then fetches the new version; `--rollback` returns to the one before. Settings and results are left alone. After an update Kuulotin is stopped and started again by hand.
- **Installation from the beginning** — The README now lists what a machine needs and gives the steps for whisper.cpp, llama.cpp, their models and Kuulotin itself.
- **Licence** — Kuulotin is free software under the GNU General Public License, version 3. The *About* tab names the licence and links to the source.
- **A Whisper model trained on air traffic control** — *English HF aviation* offers the published model large-v3-atco2 with a tick box on the start page once its file is in the models folder. It is used only when ticked, so the same recording can be run with and without it; *Run again* keeps the other settings. The model learnt from VHF traffic at airports, and whether it helps on HF is for the comparison to show. The README gives the commands that make its file.
- **Russian utility SSB** — A new method for utility traffic in Russian on SSB: aircraft and ground stations, ships, military nets, and weather broadcasts for aircraft (VOLMET). It has the settings of the amateur SSB methods and a translation into English or Finnish that knows the words of procedure (*приём* is over, *понял* is roger), writes call signs and code words in Latin letters by their sound without translating them, keeps groups of digits as they are, and gives flight levels, positions and weather values as figures with their units. It can also translate line by line during live transcription. Such traffic is for your own listening and its content is not to be published.
- **Search of the methods** — The card *Method* of the start page has a search field. It shows only the methods that hold every word typed, in their name, their description or the country of their language: *Russia* leaves the three Russian methods, *russia ssb* two, *Iran* the Farsi one. A line under the cards says how many are shown and which method is chosen if it is not among them. Enter chooses the method when one is left, and Esc clears the search.

## v.09122026 — English broadcasts written out in paragraphs

- **English broadcasts as running text** — *English AM broadcast* used to give the transcript as Whisper writes it, line by line, with a Finnish translation on request. It now offers *Write out in paragraphs, in* English or Finnish, and it is on by default. In English the language model joins the pieces into sentences, puts in the punctuation, starts a new paragraph for each news item and corrects a plainly misheard word, keeping the speakers' own words; in Finnish it translates, in paragraphs as well. An older English result gets the same text with the button *Tidy the text* at its top. That button is now named after what it will do: *Translate again* or *Tidy again* where a result has such a text, *Translate* or *Tidy the text* where it has none yet.

## v.07122026 — Translate again, frequency and station, and cleaner cuts in long transcripts

- **Translate again** — A finished result has a new button, *Translate again*. It gives the transcript as it is to the language model once more, with another model, another language or other settings, and the outcome is a new result beside the old one. The audio is not transcribed again, so only the time of the translation is spent, and two translations of exactly the same transcript can be compared. It also works for archived results and for sessions kept as text only. The new result has no audio of its own; it links to the result it came from.
- **Frequency and station** — A result can carry the frequency and the station it was heard on. Both are optional: they can be given on the start page, or filled in and changed later on the page of the result. The list of results shows them, sorts by frequency and finds them in the search, and station names used before are offered while typing. A frequency in the name of an uploaded file, as receivers write it, is read from there.
- **Where a long transcript is cut** — A long transcript is translated in parts, and a part used to end wherever its size said, which could be in the middle of a sentence. The size now only decides about where. The part ends at a pause in the speech if there is one near, such as the silence between two news items; otherwise after a line that closes a sentence; and where the transcript shows neither, the language model is asked with which line a new sentence begins. A part never grows by more than a tenth through this. The details of a result say how each cut was chosen.
- **Names kept as they sound** — Before a long transcript is translated, the language model lists its names and terms for all parts. A reading it marks as a guess is no longer passed on: the card *Names and terms from the first reading* shows such lines apart from the others. The model is also told to spell a name it does not know by its sound and not to suggest who might be meant. If the first reading gives no usable list, the card shows what the model answered, and the answer can be downloaded as *First reading .txt*. *Chinese AM broadcast* has a rule for names in the translation itself: a name is corrected only to one that sounds alike; a name the model knows is written in its usual form, a name with a meaning is translated, and only what is left is written in pinyin.

## v.06122026 — Archive, Status, and German, Mongolian, Urdu and Uyghur

- **Translate all** — The *Summary* card can also give the whole text in another language. Choose *Translate all* in place of a length, and the language: the language model then translates the translation, or the transcript if there is none, paragraph for paragraph and without shortening. It serves a result that was translated into English and is wanted in Finnish as well. The text takes the place of a summary on the card, can be copied, searched and downloaded, and the card says how many words it has beside those of its source.
- **German AM broadcast** — A method for broadcasts in German, with the turbo model as for the other European languages. The lines Whisper is known to add to German audio in pauses, such as subtitle credits from television, are removed.
- **Mongolian AM broadcast** — A method for broadcasts in Mongolian. The transcript is in Cyrillic letters whichever country the broadcast comes from. Whisper knows Mongolian less well than the large languages, so the larger Whisper model is used and the language model is told to mark what it cannot read instead of guessing.
- **Urdu AM broadcast** — A method for broadcasts in Urdu, with the larger Whisper model. The translation writes names in their usual romanised spelling and turns lakh and crore into ordinary figures.
- **Uyghur AM broadcast** — A method for broadcasts in Uyghur. Whisper itself has no Uyghur. With a Whisper model trained for Uyghur in the models folder, as `ggml-small-uyghur.bin`, the method uses it: the transcript is Uyghur in its Latin spelling, and the language model is given it in Uyghur script, the script nearly all written Uyghur is in. The page shows the Latin transcript, and the text in Uyghur script can be downloaded. Without such a model Whisper is asked for Uzbek, the nearest language it knows, and the transcript is rough. The README says how the trained model is made ready.
- **Archive** — A finished result can be archived to save disk space. Its audio is deleted; its transcript, translation and summary stay, and a summary can still be made. The button *Archive* is on the *Results* page and on the page of a result, and tells how much space it frees before it acts. Archived results are listed on the new page *Archive* in the menu, with the same search, order and pages as the results. They cannot be played or run again, and archiving cannot be undone.
- **Status page** — The new page *Status* in the menu shows what the installation consists of and how it is doing: free disk space and what the results, the Whisper models and the language models take of it; every model with its size and the methods that name it; the versions of Kuulotin, whisper.cpp, llama.cpp, ffmpeg and the graphics card driver; the state of llama-server; the memory and the graphics card of the machine. What looks wrong is said at the top in words, for instance a driver that was updated under the running system, or a model that a method names and the machine does not have. *Copy as text* puts the whole page on the clipboard, for a note or for asking help.
- **Disk space in the side panel** — The side panel shows the free disk space where the results are kept, and how many results are archived. The figure turns amber when little space is left.

## v.03122026 — Change the length of a running recording

- **Longer or shorter while recording** — The end of a running recording or live session can be moved: the buttons *+5 min* and *+10 min* beside *Stop* give it more time, up to the longest recording allowed, and *−1 min* and *−5 min* let it end sooner, for instance when the programme turns to music.

## v.02122026 — Search, longer summaries, Cantonese and Spanish

- **Cantonese AM broadcast** — A method for broadcasts in Cantonese, which is a spoken language of its own and comes out badly through the Chinese (Mandarin) method. It works as the Chinese method does: a Cantonese transcript, then corrections and a translation into English or Finnish.
- **Spanish AM broadcast** — A method for broadcasts in Spanish, from Spain or Latin America: a Spanish transcript, then a translation into English or Finnish.
- **Translation in the right language** — A language model asked for Finnish can answer in another language, such as Swedish. Each part of a translation is now checked as it arrives; a part in the wrong language is asked once more, and if it stays wrong the result page says so.
- **Search in the results** — The *Results* page has a search field for the transcripts, translations and summaries of all results. Type one or more words: the list shows the results that hold all of them, with the places where they occur. Quotation marks keep words together (`"north korea"`), `*` stands for any letters and `?` for one (`korea*` also finds Korean; `wom?n` finds woman and women). The search can be limited to translations, transcripts or summaries. A word or figure set directly against Chinese characters is found as a word.
- **Search in a result** — The page of a result has a search field beside the player. It marks every place where the words stand in the transcript, the translation, the summary and the corrections, counts them, and steps through them with *Enter* and *Shift+Enter* or the arrow buttons. The rules are those of the search in the results, and a result opened from that search comes with its words already marked.
- **Results by start time** — The list of results begins with the column *Started*, followed by the method and the recording. A click on the heading *Started* turns the list to the oldest first, and another click back to the newest; a search keeps the order. The start time opens the result, as the name of the recording does.
- **Results in pages** — The list of results shows 10, 20, 50 or 100 results on a page, chosen under the list and remembered by the browser. Page numbers appear beside it when there are more, and a search is paged the same way.
- **Methods in a new order** — The start page and the *Methods* page list the methods in three groups, each by name: amateur SSB, AM broadcast, then the methods for any language and for utility traffic. Finnish amateur SSB is still the one chosen when the page opens.
- **Longer summaries** — The *Summary* card has two more lengths: *Detailed*, about 700 words, and *Extensive*, about 1500 words. They are meant for long texts. A summary is never asked longer than half of its text, and for a long text it is written section by section, in the order of the text. The card shows how many words a summary has.
- **Length of the texts** — When a translation is complete, the heading of its card shows its length in words and characters. The heading of the transcript shows its words too, beside lines and characters, for languages written with spaces between words. It also names the Whisper model that made the transcript.
- **Buttons in the corner** — *Copy* and *Show in full* stand in the top right corner of the transcript, translation and summary cards.
- **Summary keeps its place** — Asking for a summary, or stopping one, no longer moves the result page back to its top: the page stays at the *Summary* card while the summary is written.
- **Version and date in Guides** — The *Guides* window shows the version and date of each document as the document itself states them.

## v.01122026 — Czech, Farsi, Somali and Tamil broadcasts

- **Czech, Farsi, Somali and Tamil AM broadcast** — Four new methods for broadcasts on shortwave or medium wave, each with a translation into English or Finnish. Farsi text is shown from right to left. Whisper is less accurate in Somali than in the larger languages, so the Somali translation marks what it could not read instead of guessing.
- **Copy buttons** — The transcript, the translation and the summary each have a *Copy* button that puts the text on the clipboard, without downloading a file.
- **Status of a summary** — While a summary is waiting or being written, the job shows *Summarising* instead of *Done* at the top of its page, in the menu and in the list of results.
- **Larger text for non-Latin scripts** — Transcripts in Arabic script, Korean, Tamil and other Indian and South-East Asian scripts are shown in a larger size, as Chinese and Japanese already were.

## v.30112026 — Summaries, input monitoring, five new methods

- **Summary on request** — A finished job has a *Summary* card. Choose a length (one line per item, or about 50, 150 or 350 words) and English or Finnish, and the language model summarises the translation, or the transcript if there is none. A summary is made only when you ask for one, and it can be downloaded with the other results.
- **Input monitoring** — *Monitor: play this input to* on the *Record* and *Live transcription* tabs plays the incoming audio on an output of the machine that runs Kuulotin, with its own volume control. It plays while Kuulotin reads the input, about half a second behind. Sound cards that can route their input to their own output offer a direct option without delay.
- **Russian, Ukrainian, Romanian and Korean AM broadcast** — Four new broadcast methods. Each produces a transcript and a translation into English or Finnish as running text, one paragraph per news item.
- **Any language SSB** — New method for utility traffic on SSB (aviation, maritime, military and other) in a language you do not know. The language is detected automatically, and the translation leaves call signs, code words and groups of letters or numbers unchanged. Such traffic is for your own listening; its content is not to be published.
- **More reliable language detection** — The any-language methods now sample a recording of 80 seconds or more at up to five places and take the majority, so music or an interval signal at the start no longer decides the language. The result page shows how the samples voted and warns when the result is uncertain. In a live session, *Detect the language again* restarts the detection.
- **Stop a job** — A job that waits or runs has a *Stop* button. Stopping during the translation keeps the transcript; stopping earlier keeps the recording for *Run again*.
- **Compact result page** — Long transcripts and translations scroll inside their cards, so the cards below stay within reach. *Show in full* restores the full height.
- **Fixed: start of a live session** — A live session could occasionally end at once with "No audio arrived". The input now stays open while Whisper loads, which also removes the short silence in monitoring at that moment.

## v.29112026 — Text-only live sessions, automatic language detection, English and Italian amateur traffic

- **Text-only live session** — *Text only: do not record the audio* on the *Live transcription* tab transcribes without storing any audio, which suits long monitoring sessions. The transcript, subtitles and translation are available as usual; playback of single lines and *Run again* need a recording and are not offered.
- **Any language AM broadcast** — New method for a broadcast in a language you do not know. Whisper detects the language among the 100 it supports; the result page names it with its probability and warns below 0.5. The language can also be chosen under *Settings of the method* (*Language spoken*), which makes every supported language usable without a method of its own.
- **English amateur SSB** — New method for amateur contacts in English on the HF bands. After the transcript, the language model writes the contact out with call signs in letters (*Oscar Hotel two Alfa Bravo Charlie* becomes OH2ABC), signal reports as 5-9 and frequencies, power and times as figures, either in English or as a Finnish translation. A call sign heard only in part is marked [?] and never completed.
- **Italian amateur SSB** — New method for amateur traffic in Italian, with a translation into English or Finnish that follows the conventions of the traffic and recognises both the international and the Italian spelling alphabet.
- **Fixed: start page in a low window** — Selecting a method near the bottom of the page no longer shifts the whole page upwards.
- **Fixed: recording length** — The *Length in minutes* field now steps in whole minutes.

## v.28112026 — Recording, live transcription, seven new methods, graphics card monitoring

- **Record from a sound device** — Kuulotin records from an input of the machine it runs on, for example the Line-In of a USB sound card fed by a receiver, for up to 120 minutes, and then transcribes the recording. A level meter shows both channels with the recommended range, and either channel can be recorded alone.
- **Input socket and gain** — The input socket (Mic or Line) and its gain are set on the start page. Kuulotin remembers them per device and restores them if they have changed, for example after a restart; the menu shows the current state on every page.
- **Live transcription** — Kuulotin transcribes while it listens, a few seconds behind the audio. The session is recorded as well, so every line can be played afterwards and *Run again* gives a more accurate transcript of the whole recording. If Whisper stops during a session, it is restarted and the result names any stretch that got no text.
- **Live translation (experimental)** — A small language model can translate each line during a live session. The full translation is still made when the session ends.
- **Seven new methods** — *Swedish amateur SSB*; *French*, *Arabic*, *Japanese* and *English AM broadcast*; *English VOLMET (HF)* and *English HF aviation*. The two aviation methods tidy instead of translating: one line per airport or per transmission, with spoken digits written as figures. Aviation traffic is for your own listening; its content is not to be published.
- **Translation into Finnish** — Methods that translate offer English or Finnish. A Finnish translation is made directly from the language spoken.
- **Amateur radio conventions** — Translations in the amateur methods understand the word for "over", signal reports, 73, Q codes and the spelling alphabet of the language, and write a spelled call sign as a call sign.
- **Consistent long translations** — Before a long transcript is translated in parts, the language model reads it once and lists its names and recurring terms. Every part receives that list, so the parts agree; the list is shown on the result page.
- **Chinese method** — The answer has a fixed form: corrections first, each marked CERTAIN or GUESS, then the translation in paragraphs. The model's thinking is limited to 1500 tokens per part, adjustable under *Settings of the method*.
- **Processing time** — Each result shows the total time of preparing, transcribing and translating, and its ratio to the length of the audio. The *Results* page has a matching column.
- **Graphics card page** — Temperature, power, fan and memory of the card are logged every five seconds and charted over 1, 6 or 24 hours, with jobs marked. Every result includes the card's figures for its own run, and a card that stops answering is flagged in the menu.
- **Results page** — Finished and failed results can be deleted from the list.
- **User guide** — *Guides* now includes *Kuulotin – User guide*.
- **Requirements** — Recording needs `arecord` and `amixer` from the package `alsa-utils`.
- **Fixed: incomplete translations** — A translation cut off by the model's context limit is retried, and the result page says so if it remains incomplete.
- **Fixed: Results page** — A job that failed before its audio could be read is now listed as failed.

## v.27112026 — First version

- **Upload and transcribe** — Upload a recording, choose a method and read the result. Three methods: *Finnish amateur SSB*, *Russian amateur SSB* with an English translation, and *Chinese AM broadcast* with corrections and an English translation side by side.
- **Result as it is written** — The transcript appears line by line while Whisper works, followed by the translation while the language model writes it.
- **Playback from any line** — Every line starts with its time; clicking it plays the recording from there.
- **Invented lines removed** — Lines that Whisper is known to add, such as subtitle credits, are removed before the translation and listed on the result page.
- **Long recordings** — A long transcript is translated in parts.
- **Results and Run again** — The *Results* page lists every recording. *Run again* takes the same recording through another method or other settings without a new upload.
- **Settings of the method** — The Whisper model, the speech detection and the language model can be changed for a single run. Each result records what was used, including the Whisper command.
- **Methods, What's new and Guides** — The *Methods* page describes each method; this window holds the release notes and the documents of the project.
