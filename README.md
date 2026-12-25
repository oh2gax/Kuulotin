# Kuulotin

Speech-to-text for radio recordings on a home machine: a small web page in front of
[whisper.cpp](https://github.com/ggml-org/whisper.cpp) and
[llama.cpp](https://github.com/ggml-org/llama.cpp). Upload a recording, record one from a sound
device of the machine, or let the page transcribe that device live; choose a method, and read the
transcript and, where the method has one, the English translation. Everything runs locally.

![A finished result: the steps, the player with the search field, the Chinese transcript and its English translation side by side](doc/src/guide_img/k_done.jpg)

*A finished result: a shortwave news broadcast in Chinese, with the transcript and the English
translation side by side. A click on a time plays the recording from that line.*

The repository also holds the study behind it: how a Dell OptiPlex 9020 with a 6 GB graphics card
was set up for local language models and speech recognition, and what was measured
(`doc/OptiPlex_LLM_Whisper_Study_Log.pdf`).

How to use the page is described in the user guide, `doc/Kuulotin_User_Guide.pdf`. Both documents
can also be opened from the page itself, under *Guides*.

<p align="center">
  <img src="doc/src/guide_img/k_start.jpg" width="640" alt="The start page: where the recording comes from, the methods, and the details">
</p>

*The start page: where the recording comes from, the method, and the details of the job.*

## Methods

| Method | Whisper | Detection | Language model |
|---|---|---|---|
| English amateur SSB | large-v3-turbo, `-mc 64` | Silero 6.2.0, threshold 0.30, 20 s limit | written out with call signs in letters, in English or as a Finnish translation |
| Finnish amateur SSB | large-v3-turbo, `-mc 64` | Silero 6.2.0, threshold 0.30, 20 s limit | English translation on request |
| German amateur SSB | large-v3-turbo, `-mc 64` | Silero 6.2.0, threshold 0.30, 20 s limit | translation into English or Finnish |
| Italian amateur SSB | large-v3-turbo, `-mc 64` | Silero 6.2.0, threshold 0.30, 20 s limit | translation into English or Finnish |
| Russian amateur SSB | large-v3-turbo, `-mc 64` | Silero 6.2.0, threshold 0.30, 20 s limit | translation into English or Finnish |
| Swedish amateur SSB | large-v3-turbo, `-mc 64` | Silero 6.2.0, threshold 0.30, 20 s limit | translation into English or Finnish |
| Arabic AM broadcast | large-v3, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Cantonese AM broadcast | large-v3, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | corrections, then translation into English or Finnish |
| Chinese AM broadcast | large-v3, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | corrections, then translation into English or Finnish |
| Czech AM broadcast | large-v3-turbo, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| English AM broadcast | large-v3-turbo, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | The text written out in paragraphs in English, or a Finnish translation |
| Farsi AM broadcast | large-v3, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| French AM broadcast | large-v3-turbo, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| German AM broadcast | large-v3-turbo, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Hungarian AM broadcast | large-v3-turbo, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Japanese AM broadcast | large-v3, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Korean AM broadcast | large-v3, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Mongolian AM broadcast | large-v3, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Romanian AM broadcast | large-v3-turbo, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Russian AM broadcast | large-v3-turbo, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Somali AM broadcast | large-v3, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Spanish AM broadcast | large-v3-turbo, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Tamil AM broadcast | large-v3, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Turkish AM broadcast | large-v3-turbo, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Ukrainian AM broadcast | large-v3-turbo, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Urdu AM broadcast | large-v3, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish |
| Uyghur AM broadcast | small-uyghur if installed, else large-v3; `-l uz`, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish, from the transcript in Uyghur script |
| Any language AM broadcast | large-v3, `-l auto`, `-mc 0` | Silero 6.2.0, threshold 0.35, 20 s limit | translation into English or Finnish from the language Whisper detected |
| Any language SSB | large-v3, `-l auto`, `-mc 64` | Silero 6.2.0, threshold 0.30, 20 s limit | translation into English or Finnish from the language Whisper detected |
| English HF aviation | large-v3-turbo, `-mc 64` | Silero 6.2.0, threshold 0.30, 20 s limit | each transmission written out plainly, in English or Finnish |
| English VOLMET (HF) | large-v3-turbo, `-mc 0` | Silero 6.2.0, threshold 0.30, 20 s limit | the reports tidied, one line per airport, in English or Finnish |
| Russian utility SSB | large-v3-turbo, `-mc 64` | Silero 6.2.0, threshold 0.30, 20 s limit | translation into English or Finnish that knows the procedure words, call signs, aviation and weather terms |

The Finnish and Chinese settings come from the study log. The Russian, Swedish, Italian, German and
English amateur methods start from the Finnish settings, the Russian, Ukrainian, Romanian, Czech,
Hungarian, Turkish, French, German, Arabic, Farsi, Urdu, Somali, Tamil, Mongolian, Uyghur, Japanese, Korean and English broadcast methods from the
Chinese ones, and the two aviation methods from the amateur ones. The translations of
the amateur methods are told the customs of the traffic (the word for "over", signal
reports, 73, Q codes) and the spelling alphabet of the language, so that a spelled call sign is
written as a call sign. The English amateur method is for contacts on any HF band, LSB or USB:
it knows the standard spelling words and the common other ones (America, Germany, Kilowatt),
and writes the talk out in English with the speakers' own words, or translates it into Finnish.
In the two aviation methods the language model does not translate: it
tidies English that is spoken digit by digit into figures, and is told to write only what is in
the transcript. The traffic of aircraft is not meant for the public; these methods are for one's
own listening. A Whisper model trained on air traffic control (several are published; they need
converting with `models/convert-h5-to-ggml.py` of whisper.cpp) shows up under *Settings of the
method* once its `ggml-<name>.bin` is in the models folder.

Whisper has no Uyghur among its languages. *Uyghur AM broadcast* works in one of two ways.
With a Whisper model trained for Uyghur in the models folder as `ggml-small-uyghur.bin`, the
method uses it: the transcript is Uyghur in its Latin spelling, and Kuulotin turns it into
Uyghur script before the language model reads it, because nearly all written Uyghur is in
that script. Without such a model the method asks Whisper for Uzbek, the nearest language it
knows; the transcript is then rough, and the language model is told to read the words by
their sound and to leave gaps where it cannot. The section *A Whisper model trained for
Uyghur* below says how the model is made ready.

*Any language AM broadcast* is for a station whose language the listener does not know. Whisper
is asked for the language (`-l auto`): it chooses among its 100 languages from 30 seconds of
speech. A recording of 80 seconds or more is asked at up to five places spread over it (one
run of `whisper-cli -dl` over five pieces of 40 s), the places vote, and the transcript is
made in the language they agree on; a shorter one is judged from its beginning. Kuulotin reads
the choices and their probabilities from Whisper's log, names the language on the result page
with the votes, and tells it to the language model that translates. Below a probability of
0.5, or without a majority, the page warns. The language can also be chosen from the list under *Settings of the method*, which
makes every language of Whisper usable without a method of its own. In a live session each
piece is detected on its own until two pieces agree; from then on Whisper is told the language.
*Any language SSB* does the same for utility traffic on SSB (aviation, ships, military and
others) with the settings of the amateur methods; its translation keeps call signs, code words
and groups of letters or numbers as they are.
*Russian utility SSB* is for the same kinds of traffic when the language is known to be
Russian: aircraft and ground stations, ships, military nets and weather broadcasts for
aircraft. Its translation knows the words of procedure, writes call signs and code words in
Latin letters by their sound without translating them, and gives weather values as figures
with their units.

A recording comes in one of three ways:

- **Upload a file.**
- **Record from a sound device**: Kuulotin records from an input of the machine it runs on, such
  as the Line-In of a USB sound card fed by cable from a radio or another computer, and
  transcribes when the recording has ended. With *Transcribe later* ticked, the recording is
  kept as it is and transcribed when you ask for it.
- **Live transcription**: the same input, but the text is written while the audio comes in, a few
  seconds behind. The audio is cut into pieces at pauses (15 seconds at the latest) and each piece
  goes to `whisper-server`, which keeps the model loaded. The session is recorded as well, and
  the translation is made when it ends. With *Text only* ticked nothing of the audio is stored,
  for a long session that is only to be followed. As an experiment, a small language model can
  translate line by line during the session, beside Whisper on the graphics card.

The steps for every recording:

1. **ffmpeg** makes it 16 kHz mono, with the method's audio filter.
2. **whisper.cpp** writes the transcript, with voice activity detection in front.
3. **llama-server** (optional) lists corrections and translates. A long transcript is translated
   in parts; so that the parts agree, the model first reads the whole transcript for its names
   and recurring terms, and every part is given that list and the corrections of the parts before
   it. A part ends near the place its size gives, at a pause in the speech or at the end of a
   sentence; where the transcript shows neither, the model is asked where a sentence begins.

Methods live in `core/profiles.py`. To add one, copy an entry, give it a new `id` and change its
settings. It shows up on the start page after a restart. The pages list the methods in the order
of that file: amateur SSB, AM broadcast, then any language and utility traffic, by name within
each group. On the start page each method is a card with its name; what the chosen one is for
stands under the cards, and *Descriptions* writes it onto every card. The card *Method* has a search field: it shows the methods that
hold every word typed, in their name, their description or the name of the country of their
language. The languages a method translates into are not counted, so *English* finds the
methods for English traffic.

## What the page offers

- Recording from a sound device, with a level meter, a set length (five minutes by default), and
  buttons to end it early, make it longer or shorter, or throw it away.
- Live transcription from the same device: the lines appear as they are spoken, and the recording
  of the session can be run again through a method in one piece for a more accurate text.
  *Wide view* gives the transcript the whole width and larger letters, and *Colours* tells the
  lines of the transcript and of the live translation apart. The page returns to its two cards
  when the session ends; the wide view can be chosen again on the result, and the colours stay.
  With *Translate later* ticked, the whole text is translated when you ask for it and not at
  the end of the session. The language of that translation can be changed while the session
  or a recording runs; the live lines keep the language they were started in.
  A session of text only that has ended can listen on in the same result (*Continue
  listening*): the new lines follow the earlier ones, with the pause marked.
- The transcript appears line by line while Whisper works, then the translation.
  The translation can be read over the whole width of the page, in a colour and in larger
  letters.
- Every line starts with its time; a click plays the recording from there.
- For Chinese: the original and the English side by side, the model's corrections below, and
  lines Whisper is known to invent removed before the translation.
- Every result is kept with its settings and the Whisper command as it was run. *Run again* takes
  the same recording through another method or other settings. *Translate again* keeps the
  transcript and repeats only the translation, with another model, language or settings; with
  a tick it also puts a translation under every line of the transcript, for reading the two
  languages line by line.
- Frequency and station as optional notes of a result, on the start page or added later; the
  list of results sorts and searches by them, and the language model is told the station
  together with the context.
- A station list, on the page *Stations* and under the frequency field of the start page: who
  is scheduled on a frequency, in which language and when, from the EiBi shortwave schedule.
  An entry fills in the station and a line of context and chooses the method for its language.
- A watch on the graphics card: temperature and power every five seconds while Kuulotin runs,
  as graphs on the page *Graphics card* and as a record in every result.
- An archive for results whose audio is no longer needed, and a status page for disk space,
  models and versions.
- *What's new* and *Guides* (the documents in `doc/`).

## Requirements

Kuulotin is only the page. The work is done by programs it starts or talks to, so these have to
be on the machine first:

| What | Used for | Needed |
|---|---|---|
| Linux with Python 3 and Flask | Kuulotin itself | always |
| `ffmpeg` | converting and filtering the audio | always |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp), built: `whisper-cli` and `whisper-server` | speech to text; `whisper-server` for live transcription | always |
| The Whisper models `large-v3` (about 3.1 GB) and `large-v3-turbo` (about 1.6 GB), and the voice detection model `silero-v6.2.0` | each method names one of the two models | always |
| [llama.cpp](https://github.com/ggml-org/llama.cpp): `llama-server` on port 8080 | corrections, translations and summaries | for everything except the plain transcript |
| The language models `unsloth/gemma-4-26B-A4B-it-GGUF:Q4_K_XL` (about 17 GB) and `unsloth/gemma-4-E4B-it-GGUF:Q4_K_M` (about 5 GB) | the larger one for translations and summaries, the smaller one for the translation during live transcription | as above |
| `alsa-utils` (`arecord`, `amixer`, `aplay`) | recording from a sound device, live transcription, the monitor | for those only |
| `nvidia-smi` | the page *Graphics card* | optional |
| `git` | installing and updating from GitHub | |
| An internet connection, now and then | fetching the station list from `www.eibispace.de` | optional |

**The machine.** A graphics card that whisper.cpp and llama.cpp can use is what makes the waiting
short; without one both programs run on the processor, far more slowly. A card with 6 GB of memory
holds either Whisper model. The larger language model does not fit on such a card: llama.cpp keeps
the rest of it in main memory, which then has to be clearly larger than the 17 GB file (24 GB is
enough). The models take about 27 GB of disk space together; recordings come on top of that.

## Installation

The commands are for Ubuntu and Debian. A machine that already has whisper.cpp, llama.cpp and
their models needs only steps 1 and 5.

### 1 — System packages

```bash
sudo apt update
sudo apt install -y git build-essential cmake libssl-dev ffmpeg python3 python3-flask alsa-utils
```

### 2 — The graphics card

The two builds below use Vulkan, which works with the cards of all makers:

```bash
sudo apt install -y libvulkan-dev glslc vulkan-tools spirv-headers
vulkaninfo --summary            # should list the graphics card
```

An NVIDIA card needs its driver first: `sudo ubuntu-drivers install`, then `nvidia-smi` should
show the card. Both projects can also be built for CUDA and other back ends, or for the processor
alone; their own instructions describe how. Kuulotin works with any of them.

### 3 — whisper.cpp and its models

```bash
git clone https://github.com/ggml-org/whisper.cpp ~/whisper.cpp
cd ~/whisper.cpp
cmake -B build -DGGML_VULKAN=1
cmake --build build -j --config Release

bash ./models/download-ggml-model.sh large-v3
bash ./models/download-ggml-model.sh large-v3-turbo
bash ./models/download-vad-model.sh silero-v6.2.0

./build/bin/whisper-cli -m models/ggml-large-v3-turbo.bin -f samples/jfk.wav     # a first test
```

Kuulotin expects the folder `~/whisper.cpp`; another place is given as `whisper_dir` in
`config.ini`.

### 4 — llama.cpp, its models and the server

```bash
git clone https://github.com/ggml-org/llama.cpp ~/llama.cpp
cd ~/llama.cpp
cmake -B build -DGGML_VULKAN=ON
cmake --build build --config Release -j"$(nproc)"
```

Each of the next two commands downloads a model and then opens a chat with it; leave the chat
with Ctrl+C. The file of the larger model carries the prefix `UD-` in its name. The server lists
the model without it, and that is the name Kuulotin asks for.

```bash
~/llama.cpp/build/bin/llama-cli -hf unsloth/gemma-4-26B-A4B-it-GGUF:UD-Q4_K_XL -c 8192 --no-mmproj
~/llama.cpp/build/bin/llama-cli -hf unsloth/gemma-4-E4B-it-GGUF:Q4_K_M -c 8192 --no-mmproj
```

Kuulotin names the model in every request, so `llama-server` runs without a fixed model and
loads the one that is asked for. Two files set that up as a service of the user. The first,
`~/.config/llama-server/models.ini`, gives every model a context of 8192 tokens, the size for
which Kuulotin cuts long texts into parts:

```ini
version = 1

[*]
ctx-size = 8192
```

The second is the service, `~/.config/systemd/user/llama-server.service`:

```ini
[Unit]
Description=llama.cpp server

[Service]
ExecStart=%h/llama.cpp/build/bin/llama-server --host 127.0.0.1 --port 8080 --models-max 1 -np 1 -ctk q8_0 -ctv q8_0 --reasoning on --no-mmproj --models-preset %h/.config/llama-server/models.ini
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
```

`--models-max 1` keeps one model in memory at a time, `-np 1` gives the whole context to one
request, and `--no-mmproj` leaves out the image part of a model, which Kuulotin does not use.
With `--host 0.0.0.0` in place of `127.0.0.1` the chat page of llama.cpp can be opened from the
home network as well. The study log explains every option.

```bash
mkdir -p ~/.config/llama-server ~/.config/systemd/user     # before creating the two files
systemctl --user daemon-reload
systemctl --user enable --now llama-server
sudo loginctl enable-linger $USER                          # the service starts with the machine
curl -s http://127.0.0.1:8080/v1/models | grep -o '"id":"[^"]*"'      # should list both models
```

Kuulotin restarts this service before every transcription, so that no language model holds the
graphics card while Whisper works. The command is `restart_cmd` in `config.ini`; change it there
if the server is started in another way, or leave it empty.

### 5 — Kuulotin

```bash
git clone https://github.com/oh2gax/Kuulotin.git ~/kuulotin
cd ~/kuulotin
python3 kuulotin.py
```

Then open `http://<address of the machine>:8090` in a browser on the home network. Stop the
program with Ctrl+C. It runs as long as the terminal stays open.

The page *Status* shows what Kuulotin found on the machine: the Whisper models and language
models, the versions of the programs and the state of llama-server. A fault it can recognise is
named at the top of that page, which makes it the place to check a new installation.

Where the system has no package `python3-flask`, a virtual environment in the folder does the
same: `python3 -m venv venv`, `venv/bin/pip install -r requirements.txt`, and start with
`venv/bin/python kuulotin.py`.

To record from a sound device, the user has to be in the group `audio`; see *Recording from a
sound device* below.

## Updating

`update.sh`, in the folder of Kuulotin, brings an installation made with `git clone` up to date
with GitHub:

```bash
bash ~/kuulotin/update.sh
```

It shows the new commits and the changed files, says whether Kuulotin is running and whether it
is in the middle of something, and asks `Update to <hash>? [y/N]`. After `y` it brings the files
to GitHub's version. It does not stop or start Kuulotin: stop it with Ctrl+C in its terminal,
start it again with `python3 kuulotin.py`, and reload the page in the browser with Ctrl+F5.
Until then the program runs the version it was started with.

| Option | What it does |
|---|---|
| `-y`, `--yes` | Update without asking |
| `--rollback` | Return to the version that was in the folder before the last update |
| `-h`, `--help` | Show the options |

**Nothing of yours is overwritten.** `config.ini` is not in git, and the recordings and results
are in the data folder (`~/kuulotin_data`), outside the folder of the program. The script only
moves forward along GitHub's history. If a file that GitHub changes has also been edited on the
machine, it stops, names the file and changes nothing. Before anything is changed, the new
Python files, page templates and shell scripts are checked for syntax errors; if one fails,
the update is refused. With a `venv` folder present, packages are installed when
`requirements.txt` has changed.

A restart ends a transcription, translation or recording that is under way, so update when
Kuulotin is idle. The script says what Kuulotin is doing before it asks.

Run the script as `bash update.sh` and do not make it executable with `chmod +x`: git would
count the changed file mode as an edit made on the machine and refuse a later update of
`update.sh` itself.

**A folder that was copied, not cloned.** `update.sh` stops with *"is not a git checkout"* in a
folder that was made by copying the files to the machine. Put a clone in its place and carry
the settings over; the results are in the data folder and stay where they are:

```bash
cd ~
mv kuulotin kuulotin_copied
git clone https://github.com/oh2gax/Kuulotin.git kuulotin
cp -p kuulotin_copied/config.ini kuulotin/ 2>/dev/null     # the settings, if there were any
```

Start Kuulotin from the new folder, check that the results are there, and delete
`kuulotin_copied`.

## A Whisper model trained for Uyghur

Several Whisper models trained for Uyghur are published on Hugging Face. They come in the form
of the Transformers library and have to be converted to the form of whisper.cpp once. For
`osman/whisper-small-ug`, which was trained through Whisper's Uzbek setting, the setting of
the method:

```bash
sudo apt install -y python3-venv git
python3 -m venv ~/convert-venv
~/convert-venv/bin/pip install --upgrade pip
~/convert-venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
~/convert-venv/bin/pip install transformers numpy huggingface_hub

git clone --depth 1 https://github.com/openai/whisper ~/whisper-openai
~/convert-venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('osman/whisper-small-ug', local_dir='$HOME/whisper-small-ug', allow_patterns=['*.json','*.txt','*.safetensors'])"

cd ~/whisper.cpp
~/convert-venv/bin/python models/convert-h5-to-ggml.py ~/whisper-small-ug ~/whisper-openai /tmp
mv /tmp/ggml-model.bin models/ggml-small-uyghur.bin
```

The result is about 470 MB. Kuulotin finds it without a restart. A model of this kind writes
no punctuation and long lines: it gives one line for each stretch of speech, so a line can be
played from its beginning only.

## A Whisper model trained on air traffic control

*English HF aviation* uses the turbo model. Whisper models trained further on air traffic control
are published, and the method offers one of them, `jlvdoorn/whisper-large-v3-atco2-asr`, with a
tick box on the start page when its file is in the models folder. It is never used unasked: the
model learnt its phraseology from VHF traffic at airports, and whether it hears HF traffic better
is found by running the same recording both ways. For a fair comparison run it with plain
`large-v3` as well, chosen under *Settings of the method*; the trained model is a `large-v3`.

The model comes in the form of the Transformers library and is converted once, with the tools of
the Uyghur section above (`~/convert-venv` and `~/whisper-openai`; make them as described there
if they are not on the machine). Its repository lacks the file `added_tokens.json`, which the
conversion script opens, so that file is taken from the model it was trained from:

```bash
~/convert-venv/bin/python -c "
from huggingface_hub import snapshot_download, hf_hub_download
d = '$HOME/whisper-large-v3-atco2'
snapshot_download('jlvdoorn/whisper-large-v3-atco2-asr', local_dir=d, allow_patterns=['*.json', '*.safetensors'])
hf_hub_download('openai/whisper-large-v3', 'added_tokens.json', local_dir=d)
"

systemctl --user restart llama-server      # frees main memory, which the conversion needs
cd ~/whisper.cpp
~/convert-venv/bin/python models/convert-h5-to-ggml.py ~/whisper-large-v3-atco2 ~/whisper-openai models
mv models/ggml-model.bin models/ggml-large-v3-atco2.bin

./build/bin/whisper-cli -m models/ggml-large-v3-atco2.bin -f samples/jfk.wav      # a first test
rm -rf ~/whisper-large-v3-atco2            # the download, about 3.2 GB, is no longer needed
```

The result is about 3 GB. Kuulotin finds it without a restart: reload the start page, choose
*English HF aviation* and tick *Use the Whisper model trained on air traffic control*. *Run again*
on a result opens the start page with the settings of that run, so the same recording is run the
other way by changing the tick. The page of each result names the Whisper model that made it.

## Settings

Optional. `cp config.ini.example config.ini` and change what differs: the port, the call sign
shown under the title, the folder of whisper.cpp, where results are kept, the address of
llama-server, the longest recording from a sound device, the port and the piece length of live
transcription, the interval of the watch on the graphics card, and whether and how often a newer
station list is looked for.

## The station list

The page *Stations* and the list under the frequency field of the start page search the
[EiBi shortwave schedules](http://www.eibispace.de/) compiled by Eike Bierwirth, who makes them
free to use, also within other software. Thank you, Eike. The schedule says what is planned, not
what is on the air: the only certain identification is the one heard on the radio.

Kuulotin keeps one copy of the current season's list in `<data_dir>/schedules` and works from
that copy alone. When Kuulotin starts, and then once an hour, it looks at the age of the copy.
Only when the copy is seven days old is the server asked, and the request says which file is
here already, so an unchanged list is not sent again. Without a connection the copy is used as
it is, and *Check for a new list* on the page asks at once when there is one. In `config.ini`,
`[schedules] update = no` leaves the asking to that button, and `update_days` sets the age.

## Recording from a sound device

Kuulotin lists the inputs that `arecord -l` reports. Which socket of a sound card is recorded
(Mic or Line) and its gain are set under the device list of the start page; Kuulotin does it
with `amixer`. It remembers both per device (`<data_dir>/mixer.json`) and sets them again if
they have changed: when it starts, when the start page is opened and before a recording. A
sound card forgets its input when the machine restarts or the device is plugged in again, unless
the system saved it. The sidebar line *sound input* shows the device used last and turns red if
it is missing or set differently. `restore_input = no` under `[audio]` leaves the input alone.

*Monitor: play this input to* under the level meter makes the input audible on the machine
itself: while Kuulotin reads the input (level meter, recording, live session) it writes the
same audio to `aplay` on the output chosen, about half a second late. Once it plays, any open
page of Kuulotin keeps the input being read, so the monitoring goes on from page to page and
ends a minute and a half after the last page is closed. On a card whose mixer
can pass the input to the output, the list also offers that direct path, which has no delay.
The setting is kept in `<data_dir>/monitor.json`.

The same by hand, for a card named `Audio`:

```bash
amixer -c Audio                                   # what the card offers and how it is set
amixer -c Audio sset 'PCM Capture Source' 'Line'
amixer -c Audio sset 'Line' capture 96 cap        # gain; cap switches recording on
sudo alsactl store                                # keep it over a restart
```

The user that runs Kuulotin must be allowed to use sound devices. Linux grants that to whoever is
logged in at the machine's own screen and to the group `audio`; over SSH only the group counts:

```bash
sudo usermod -aG audio $USER      # then log out and in again
```

Control names differ from card to card. Aim for peaks between −12 and −3 dB on the meter of the
start page; at 0 dB the signal is cut off.

## What to know

- **One job at a time.** The graphics card holds one large model, so a second upload waits for
  the first to finish. A recording from a sound device does not wait and does not block: it needs
  no graphics card. One device is recorded at a time. A live session does need the graphics card,
  for its whole length: it waits its turn, and uploads wait until it has ended.
- **Live text is a first reading.** Whisper cannot see across the cuts between pieces. *Run again*
  on the result transcribes the whole recording at once.
- **llama-server is restarted before every transcription**, to free the graphics card for Whisper.
  A chat that is open in the llama.cpp web page at that moment is cut off.
- **No login.** The page is open to everyone on the home network. Do not make the port reachable
  from the internet.
- **Results are kept** in `~/kuulotin_data/jobs`, one folder per recording.
- **Archive.** Audio takes nearly all of the space of a result. *Archive*, on the Results page
  or on the page of a result, deletes the audio and keeps the transcript, the translation and
  the summary; the result moves to the page *Archive*, where it can still be searched, read
  and summarised. It cannot be played or run again, and archiving cannot be undone. Several
  results are archived at once by ticking them in the list and pressing *Archive the ticked*.
  The Archive has the same tick boxes, for deleting several archived results with their texts.
- **Status.** The page *Status* shows the free disk space and what takes it, every Whisper
  model and language model with its size, the versions of the programs and of the graphics
  card driver, the state of llama-server, and the memory of the machine. Faults it can
  recognise are named at the top. *Copy as text* gives the whole page as plain text.
- **Search.** The list of results has a search field for the transcripts, translations and
  summaries of all results. Every word typed must occur in a result; `"north korea"` keeps
  words together, `*` stands for any letters and `?` for one (`korea*`, `wom?n`). The list
  then shows the results found, with the places where the words occur. The page of a result
  has the same search for its own texts, with the places marked and buttons to step through
  them.
- **A summary on request.** A finished job has a card *Summary*: choose a length (one line per
  item, or about 50, 150, 350, 700 or 1500 words) and English or Finnish, and the language model writes a
  summary of the translation, or of the transcript if there is none. It is never made by
  itself, and it changes nothing else in the job. A text too long for one request is read in
  parts first; the two longest lengths are instead written section by section, and are never
  asked longer than half of the text. *Translate all*, in place of a length, gives the whole
  text in the other language instead of a summary: a result translated into English can be
  had in Finnish as well, paragraph for paragraph.
- **Stopping.** A job that waits or runs has a *Stop* button on its page. Stopped during the
  translation, the transcript is kept; stopped earlier, the recording is kept and *Run again*
  starts anew.
- **A translation is the work of a language model.** Check numbers, names and corrected words
  against the transcript.
- **Listening and publishing.** Listening to radio traffic is allowed, but content that is not
  meant for the public, such as air traffic control, ship or military traffic, is not to be
  published. Recordings and
  transcripts are kept out of this repository.

## Files

```
kuulotin.py            the web program (pages and addresses)
core/profiles.py       the methods
core/pipeline.py       the three steps
core/capture.py        sound devices: the list, the level, the recording
core/live.py           live transcription: the cutter, whisper-server, the session
core/gpuwatch.py       the graphics card: temperature and power, recorded with nvidia-smi
core/jobs.py           the queue, the result folders and archiving
core/sysinfo.py        the Status page: disks, models, versions, the machine
core/search.py         the search in the texts of the results
core/radio.py          frequency and station of a result: reading, writing, finding in a file name
core/schedules.py      the station list: EiBi's schedule, what is on the air, the search, the weekly check
core/languages.py      the languages of Whisper and their names
core/uyghur.py         Uyghur from its Latin spelling to its Arabic script, for the language model
core/config.py         settings and their defaults
core/changelog.py      reads doc/whats_new.md for the What's new window
core/guides.py         lists the PDFs of doc/ for the Guides window, with version and date from their sources
templates/, static/    the pages
doc/                   the user guide and the study log (PDF), whats_new.md, guides.json
doc/src/               their LaTeX sources; guide_img/ holds the screenshots of the user guide
tools/zh-radio         the same Chinese method as a command-line script
update.sh              updates an installation from GitHub
config.ini.example     the settings and their defaults; copy to config.ini to change any
requirements.txt       the Python packages (Flask)
CHANGELOG.md           the technical history
LICENSE                GNU GPL v3
```

## License

Copyright © 2026 Otso Laakso (OH2GAX)

This project is licensed under the **GNU General Public License v3.0**. You are free to use, study, modify and distribute this software under the terms of the GPLv3. Any derivative work must also be distributed under the same license.

See the [LICENSE](LICENSE) file for the full license text, or visit [https://www.gnu.org/licenses/gpl-3.0.html](https://www.gnu.org/licenses/gpl-3.0.html).

Kuulotin uses the open-source library Flask, which retains its own license. The station list is the work of EiBi (Eike Bierwirth) and is fetched from his site; it is not part of this repository. whisper.cpp, llama.cpp and ffmpeg are separate programs that Kuulotin runs or talks to; they, and the speech and language models, stay under the terms of their own projects and publishers.

### Credit and commercial use

Kuulotin is free software: you may use it — also commercially — under the terms of the GPLv3. If you build on it, for example as the base of a product, a service, a publication or a research project, a mention of the original project and its author is much appreciated, for example in the documentation, the "About" page or the credits:

> Based on Kuulotin by Otso Laakso (OH2GAX) — https://github.com/oh2gax/Kuulotin

A short note to the author (a GitHub issue is fine) is also welcome — it is always nice to hear where the work is being used.

When you distribute the software or a work based on it, the GPLv3 itself requires, in short (the [LICENSE](LICENSE) text is what counts):

- keeping the copyright notice above and the license notices intact;
- marking your changes, with a date;
- releasing the whole work under the GPLv3 and giving its recipients the source code — so a closed-source (proprietary) product cannot include this code.

If you are interested in other licensing terms, please contact the author via GitHub.
