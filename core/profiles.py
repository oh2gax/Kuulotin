"""The transcription methods.

Each method is one dictionary. To add a method, copy one, give it a new "id"
and change the settings; it then shows up on the start page by itself.

The pages list the methods under the headings of GROUPS, and within a group in the
order of this file: amateur SSB by name, AM broadcast by name with "any language" last,
then utility traffic. DEFAULT is the method chosen when the start page opens.

Settings of a method
  group               the heading the method stands under on the pages: a key of GROUPS
  language            language spoken, as Whisper names it (fi, zh, en ...), or "auto": Whisper
                      detects it, and {language} in the prompt of the language model stands
                      for the name of the language found
  whisper_model       file models/ggml-<name>.bin in the whisper.cpp folder
  whisper_prefer      models used in its place when their file is there (optional)
  whisper_offer       a model the start page offers with a tick box when its file is there;
                      it is never used unasked (optional): model, about, label, hint
  audio_filter        ffmpeg filter chain used when the audio is made 16 kHz mono
                      ("" = plain conversion)
  max_context         whisper -mc: tokens of its own earlier text Whisper may look at
  vad_*               voice activity detection (whisper -vm, -vt, -vmsd, -vsd, -vp)
  prompt              whisper --prompt: words to expect ("" = none)
  drop_patterns       regular expressions; transcript lines matching one are
                      removed (lines Whisper is known to invent)
  llm                 optional step with the language model; None = no such step
                      thinking     let the model reason before it answers (slower; the
                                   reasoning counts against the model's context)
                      think_tokens the longest reasoning per request, in tokens (0 = no
                                   limit). Needs a llama-server that knows the request
                                   field reasoning_budget_tokens; older ones ignore it.
                      part_tokens  long transcripts are given to the model in parts of
                                   about this many tokens
                      targets      languages the translation can be made into (see TARGETS);
                                   the first is the default. In "prompt" and "headings" the
                                   text {target} stands for the name of the chosen language.
                      title        what the card of the answer is called when the answer is not a
                                   translation. A dictionary {language code: title} gives a title
                                   for those languages only: the others get "<language> translation".
                      live_model   the small model for live translation; it is not offered when
                                   the chosen language is the one spoken
                      live_hint    a sentence about the traffic, for live translation
"""

GEMMA = "unsloth/gemma-4-26B-A4B-it-GGUF:Q4_K_XL"
# For live translation: a small model that fits on the graphics card beside Whisper.
SMALL = "unsloth/gemma-4-E4B-it-GGUF:Q4_K_M"
# Languages a translation can be made into: code -> name as used in the request to the model.
TARGETS = {"en": "English", "fi": "Finnish"}
# The headings the methods stand under on the start page and the Methods page, in this order.
GROUPS = [("ssb", "Amateur SSB"), ("am", "AM broadcast"), ("utility", "Utility")]

PROFILES = [
    # ── Amateur SSB, by language ───────────────────────────
    {
        "id": "en_ssb",
        "group": "ssb",
        "icon": "\U0001F30D",
        "name": "English amateur SSB",
        "summary": "Amateur contacts in English on any HF band, LSB or USB. English transcript, "
                   "then written out with call signs in letters, in English or Finnish.",
        "tested": "The settings of the Finnish method, with English words to expect and a "
                  "language-model step that knows the customs and the spelling alphabets of "
                  "amateur traffic.",
        "language": "en",
        "transcript_title": "English transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "",
        "max_context": 64,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.30,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "Amateur radio contact on the HF bands. CQ, QRZ, call signs spelled with Alfa, "
                  "Bravo, Charlie, Delta, Kilo, Oscar. You are five nine, QSB, QRM, QTH, the rig, "
                  "the antenna is a dipole, one hundred watts, 73, over.",
        "context_label": "Context",
        "context_hint": "Frequency, receiver, date and time, and what the talk is about if you "
                        "know it. Kept with the result, and given to the language model.",
        "context_placeholder": "14250 kHz USB, KiwiSDR recording, 29 November 2026 afternoon",
        "context_default": "Amateur radio traffic in English on the HF bands.",
        # Lines Whisper is known to add to English audio, mostly in pauses.
        "drop_patterns": [
            r'[Tt]hank(s| you) for watching',
            r'Amara\.org',
            r'[Ss]ubtitles by',
        ],
        "llm": {
            "label": "Write out with call signs, in",
            # In English the answer is the same talk tidied; in another language it is a translation.
            "title": {"en": "Written out, with call signs"},
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is amateur radio traffic in spoken English. 'Over' ends a transmission; 'roger' and "
                          "'QSL' mean 'received'; 'five nine' is the signal report 5-9; keep 73 as 73 and Q codes as "
                          "Q codes. Call signs are spelled with words for letters (Alfa, Bravo, Charlie … also "
                          "America, Germany, Kilowatt …) and digits: write such a run as a call sign, for example "
                          "G4ABC. Keep other names and numbers as they are."),
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} text"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of amateur radio "
                "traffic in English on the HF bands. The speakers come from many countries, so the "
                "English has many accents. Fading and interference cut words, and some words are "
                "misheard.\n\n"
                "Write it out in {target}, one line per line of the transcript. If {target} is "
                "English, keep the speakers' own words and change only what the rules below ask "
                "for. If it is another language, translate into natural {target} and follow the "
                "same rules. Mark unclear parts with [?]. Do not add anything that is not in the "
                "text.\n\n"
                "Radio conventions in this traffic:\n"
                "- Call signs are spelled with a word for each letter. The standard words are Alfa, "
                "Bravo, Charlie, Delta, Echo, Foxtrot, Golf, Hotel, India, Juliett, Kilo, Lima, Mike, "
                "November, Oscar, Papa, Quebec, Romeo, Sierra, Tango, Uniform, Victor, Whiskey, X-ray, "
                "Yankee, Zulu. Many operators use other words: America, Boston, Canada, Denmark, "
                "England, Florida, Germany, Honolulu, Italy, Japan, Kilowatt, London, Mexico, Norway, "
                "Ocean, Ontario, Pacific, Queen, Radio, Santiago, Sugar, Tokyo, United, Victoria, "
                "Washington, Yokohama, Zanzibar. Digits can be said as 'zero' or 'oh', 'tree', 'fife', "
                "'niner'. When a run of such words and digits forms a call sign, write the call sign in "
                "letters and digits: 'Oscar Hotel two Alfa Bravo Charlie' is OH2ABC, 'Golf four America "
                "Boston Canada' is G4ABC. If you are not sure that it is a call sign, keep the words as "
                "they are. Never complete a call sign that was heard only in part: write the part and [?].\n"
                "- Additions to a call sign: 'portable' or 'stroke P' is /P, 'mobile' is /M, 'maritime "
                "mobile' is /MM, and 'stroke' or 'slash' followed by a prefix is that prefix, as in "
                "OH2ABC/SM7. 'QRP' after a call sign is /QRP.\n"
                "- A signal report is two digits such as 'five nine' or 'five and nine' (also 59): write "
                "it as 5-9; 'five nine plus twenty' is 5-9 +20 dB. In a contest a number follows the "
                "report: 'five nine zero four two' is 5-9 042.\n"
                "- Keep the words of the traffic as they are: CQ, DX, QRZ, over, go ahead, break, roger, "
                "stand by, 73, 88, and the Q codes (QTH, QSO, QSL, QRM, QRN, QSB, QSY, QRT, QRP). Do not "
                "explain them.\n"
                "- Write frequencies, power and times as figures: 'fourteen two fifty' is 14.250 MHz, "
                "'one hundred watts' is 100 W, 'one eight three zero UTC' is 1830 UTC.\n"
                "- Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} text'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "fi_ssb",
        "group": "ssb",
        "icon": "\U0001F399️",
        "name": "Finnish amateur SSB",
        "summary": "Amateur traffic on 80 m, such as 3699 kHz LSB. Fast turbo model; "
                   "settings that keep weak, fading speakers.",
        "tested": "Study log 12.6-12.8: Silero 6.2.0 with a 20 s segment limit kept a weak "
                  "speaker that 5.1.2 lost. Plain conversion, no audio filter.",
        "language": "fi",
        "transcript_title": "Finnish transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "",
        "max_context": 64,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.30,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "Radioamatööriliikennettä 80 metrin bandilla. OH-kutsutunnukset, "
                  "kuittaan, kuuluvuus, vaihto, 73.",
        "context_label": "Context",
        "context_hint": "Frequency, receiver, date and time, and what the talk is about if you "
                        "know it. Kept with the result, and given to the language model when a "
                        "translation is asked for.",
        "context_placeholder": "3699 kHz LSB, KiwiSDR recording, 27 November 2026 evening",
        "context_default": "Finnish amateur radio traffic on the 80 m band.",
        "drop_patterns": [],
        "llm": {
            "label": "Also translate to English",
            "live_model": SMALL,
            "live_hint": ("It is amateur radio traffic in spoken Finnish. 'Kuuntelen' at the end of a transmission "
                          "means 'over'; 'kuittaan' means 'received'; 'viisi yhdeksän' is the signal report 5-9; keep "
                          "73 as 73 and Q codes as Q codes. Call signs are spelled with names for letters (Aarne, "
                          "Bertta, Celsius, Daavid, Eemeli … or Alfa, Bravo, Charlie …) and digits: write such a run "
                          "as a call sign, for example OH2ABC. Keep other names and numbers as they are."),
            "default_on": False,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["English translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of Finnish "
                "amateur radio traffic. It is spoken, colloquial Finnish and some words are "
                "misheard. Translate it into English. Keep one line per line of the "
                "transcript. Mark unclear parts with [?]. Do not add anything that is not "
                "in the text.\n\n"
                "Radio conventions in this traffic:\n"
                "- 'kuuntelen' at the end of a transmission means 'over' (listening); 'kuittaan' means "
                "'received' (roger).\n"
                "- A signal report is two digits such as 'viisi yhdeksän' (5 9, also 59): write it as 5-9.\n"
                "- '73' is the customary 'best regards'; keep it as 73. Write Q codes (QTH, QSO, QSL, QRZ, "
                "QRM, QSB) as Q codes.\n"
                "- Call signs are spelled with names, one for each letter: Aarne, Bertta, Celsius, Daavid, "
                "Eemeli, Faarao, Gideon, Heikki, Iivari, Jussi, Kalle, Lauri, Matti, Niilo, Otto, Paavo, Kuu, "
                "Risto, Sakari, Tyyne, Urho, Vihtori, Wiski, Äksä, Yrjö, Tseta, or with the international "
                "words Alfa, Bravo, Charlie and so on. Digits can be said as 'ykkönen, kakkonen, kolmonen, "
                "nelonen, viitonen, kuutonen, seiska, kasi, ysi, nolla'. When a run of such names and digits "
                "forms a call sign, write the call sign in letters and digits (for example 'Otto Heikki "
                "kakkonen Aarne Bertta Celsius' is OH2ABC) instead of translating the names. If you are not "
                "sure that it is a call sign, keep the names as they are.\n\n"
                "Use exactly this heading on its own line: '## English translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "de_ssb",
        "group": "ssb",
        "icon": "\U0001F3A7",
        "name": "German amateur SSB",
        "summary": "Amateur traffic in German on 80 m or 40 m. German transcript with the turbo "
                   "model, then a translation into English or Finnish.",
        "tested": "The settings of the Finnish method, with German words to expect and a "
                  "translation that knows the customs of amateur traffic.",
        "language": "de",
        "transcript_title": "German transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "",
        "max_context": 64,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.30,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "Amateurfunkverkehr auf 80 Meter. CQ, allgemeiner Anruf, Rufzeichen, Rapport "
                  "fünf neun, verstanden, bitte kommen, QTH, QRZ, 73.",
        "context_label": "Context for the translation",
        "context_hint": "Frequency, receiver, date and time, and what the talk is about if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "German amateur radio traffic on 80 m LSB, 18 December 2026 evening",
        "context_default": "German amateur radio traffic on the HF bands.",
        # Lines Whisper is known to add to German audio, mostly in pauses.
        "drop_patterns": [
            r"Untertitel(ung)?\s+(der|des|von|im Auftrag|aus)\b",
            r"Amara\.org",
            r"Copyright\s+(WDR|ZDF|SWR|NDR|ARD|BR)\b",
            r"(Vielen )?Dank fürs Zuschauen",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is amateur radio traffic in spoken German. 'Kommen' or 'bitte kommen' at the end of a "
                          "transmission means 'over'; 'verstanden' means 'received'; 'fünf neun' is the signal report "
                          "5-9; keep 73 and 55 as they are and Q codes as Q codes. Call signs are spelled with words "
                          "for letters (Alfa, Bravo, Charlie … or Anton, Berta, Cäsar …) and digits, with 'zwo' for "
                          "two: write such a run as a call sign, for example DL2ABC. Keep other names and numbers "
                          "as they are."),
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of German "
                "amateur radio traffic. It is spoken, colloquial German, at times with dialect, and some "
                "words are misheard. Translate it into {target}. Keep one line per line of the "
                "transcript. Mark unclear parts with [?]. Do not add anything that is not "
                "in the text.\n\n"
                "Radio conventions in this traffic:\n"
                "- 'kommen' or 'bitte kommen' at the end of a transmission means 'over', and so does handing "
                "the microphone back ('Mikrofon zurück', 'zurück an dich'); 'verstanden' means 'received' "
                "(roger); 'allgemeiner Anruf' is a general call (CQ); 'Ende' ends a contact. A 'Runde' is a "
                "round-table contact of several stations.\n"
                "- A signal report is two digits such as 'fünf neun' or 'fünf und neun' (5 9, also said as "
                "'neunundfünfzig', 59): write it as 5-9. 'Rapport' is a signal report.\n"
                "- '73' ('dreiundsiebzig') is the customary 'best regards' and '55' ('fünfundfünfzig') "
                "wishes success: keep them as 73 and 55. Write Q codes (QTH, QSO, QSL, QRZ, QRM, QSB, QRV) "
                "as Q codes. 'Rufzeichen' is a call sign, 'Standort' a location, 'OM' a fellow amateur, "
                "'YL' a woman operator; a 'DOK' is the code of a local club, a letter and two digits.\n"
                "- Call signs are spelled with a word for each letter, mostly the international words "
                "Alfa, Bravo, Charlie, Delta and so on, or with the German words: Anton, Berta, Cäsar, Dora, "
                "Emil, Friedrich, Gustav, Heinrich, Ida, Julius, Kaufmann, Ludwig, Martha, Nordpol, Otto, "
                "Paula, Quelle, Richard, Samuel or Siegfried, Theodor, Ulrich, Viktor, Wilhelm, Xanthippe, "
                "Ypsilon, Zacharias or Zeppelin. Digits are 'null, eins, zwei or zwo, drei, vier, fünf, "
                "sechs, sieben, acht, neun'. When a run of such words and digits forms a call sign, write "
                "the call sign in letters and digits (for example 'Delta Lima zwo Anton Berta Cäsar' is "
                "DL2ABC) instead of translating the words. 'Strich portabel' or 'portabel' after a call sign "
                "is /P and 'mobil' is /M. If you are not sure that it is a call sign, keep the words as they "
                "are.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "it_ssb",
        "group": "ssb",
        "icon": "\U0001F3A4",
        "name": "Italian amateur SSB",
        "summary": "Amateur traffic in Italian on 40 m or 80 m. Italian transcript with the turbo "
                   "model, then a translation into English or Finnish.",
        "tested": "The settings of the Finnish method, with Italian words to expect and a "
                  "translation that knows the customs of amateur traffic.",
        "language": "it",
        "transcript_title": "Italian transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "",
        "max_context": 64,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.30,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "Traffico radioamatoriale in 40 metri. CQ, chiamata generale, nominativo, "
                  "rapporto cinque nove, ricevuto, cambio, QTH, QRZ, 73.",
        "context_label": "Context for the translation",
        "context_hint": "Frequency, receiver, date and time, and what the talk is about if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Italian amateur radio traffic on 40 m LSB, 29 November 2026 evening",
        "context_default": "Italian amateur radio traffic on the HF bands.",
        # Lines Whisper is known to add to Italian audio, mostly in pauses.
        "drop_patterns": [
            r"Sottotitoli (creati|e revisione|a cura)",
            r"Amara\.org",
            r"\bQTSS\b",
            r"Grazie per (la visione|aver guardato)",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is amateur radio traffic in spoken Italian. 'Cambio' or 'passo' at the end of a "
                          "transmission means 'over'; 'ricevuto' means 'received'; 'cinque nove' is the signal report "
                          "5-9; keep 73 as 73 and Q codes as Q codes. Call signs are spelled with words for letters "
                          "(Alfa, Bravo, Charlie … or Ancona, Bologna, Como …) and digits: write such a run as a "
                          "call sign, for example IK2ABC. Keep other names and numbers as they are."),
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of Italian "
                "amateur radio traffic. It is spoken, colloquial Italian and some words are "
                "misheard. Translate it into {target}. Keep one line per line of the "
                "transcript. Mark unclear parts with [?]. Do not add anything that is not "
                "in the text.\n\n"
                "Radio conventions in this traffic:\n"
                "- 'cambio' at the end of a transmission means 'over', and so does 'passo' ('ti passo il "
                "microfono', 'passo e ascolto'); 'ricevuto' means 'received' (roger); 'avanti' means 'go "
                "ahead'; 'chiamata generale' is a general call (CQ); 'chiudo' ends a contact.\n"
                "- A signal report is two digits such as 'cinque nove' or 'cinque e nove' (5 9, also 59): "
                "write it as 5-9.\n"
                "- '73' ('settantatré') is the customary 'best regards'; keep it as 73. Write Q codes "
                "(QTH, QSO, QSL, QRZ, QRM, QSB) as Q codes. 'Nominativo' is a call sign.\n"
                "- Call signs are spelled with a word for each letter, mostly the international words "
                "Alfa, Bravo, Charlie, Delta and so on, said the Italian way ('Kilo', 'Zulu' or 'Zeta'), or "
                "with the Italian words: Ancona, Bologna, Como, Domodossola, Empoli, Firenze, Genova, Hotel, "
                "Imola, Jolly, Kappa, Livorno, Milano, Napoli, Otranto, Palermo, Quarto, Roma, Savona, "
                "Torino, Udine, Venezia, Washington, Ics, Ipsilon, Zara. 'Italia' is also said for I. Digits "
                "are 'zero, uno, due, tre, quattro, cinque, sei, sette, otto, nove'. When a run of such "
                "words and digits forms a call sign, write the call sign in letters and digits (for example "
                "'India Kilo due Ancona Bologna Como' is IK2ABC) instead of translating the words. 'Barra "
                "portatile' after a call sign is /P and 'barra mobile' is /M. If you are not sure that it "
                "is a call sign, keep the words as they are.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "ru_ssb",
        "group": "ssb",
        "icon": "\U0001F5E3\uFE0F",
        "name": "Russian amateur SSB",
        "summary": "Amateur traffic in Russian on 80 m. Russian transcript with the turbo model, "
                   "then a translation into English or Finnish.",
        "tested": "The settings of the Finnish method, with Russian words to expect and a "
                  "translation that knows the customs of amateur traffic.",
        "language": "ru",
        "transcript_title": "Russian transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "",
        "max_context": 64,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.30,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "Радиолюбительская связь на диапазоне 80 метров. Позывные, приём, "
                  "как слышно, слышу вас хорошо, 73.",
        "context_label": "Context for the translation",
        "context_hint": "Frequency, receiver, date and time, and what the talk is about if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Russian amateur radio traffic on 80 m LSB, KiwiSDR recording, "
                               "27 November 2026 evening",
        "context_default": "Russian amateur radio traffic on the 80 m band.",
        "drop_patterns": [
            r"Субтитры (сделал|создавал|делал)",
            r"Редактор субтитров",
            r"Продолжение следует",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is amateur radio traffic. 'Приём' at the end of a transmission means 'over'; "
                          "'принял' means 'received'; 'пять девять' is the signal report 5-9; keep 73 as 73 and Q "
                          "codes as Q codes. Call signs are spelled with names for letters (Анна=A, Борис=B, "
                          "Василий=W, Григорий=G, Дмитрий=D, Елена=E, Женя=V, Зинаида=Z, Иван=I, Константин=K, "
                          "Леонид=L, Михаил=M, Николай=N, Ольга=O, Павел=P, Роман=R, Семён=S, Татьяна or Тамара=T, "
                          "Ульяна=U, Фёдор=F, Харитон=H, Цапля=C, Щука=Q, Знак=X, Игрек=Y) and digits as "
                          "'единица, двойка, тройка …': write such a run as a call sign in Latin letters and "
                          "digits, for example RA3ABC. Keep other names and numbers as they are."),
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of Russian "
                "amateur radio traffic. It is spoken, colloquial Russian and some words are "
                "misheard. Translate it into {target}. Keep one line per line of the "
                "transcript. Mark unclear parts with [?]. Do not add anything that is not "
                "in the text.\n\n"
                "Radio conventions in this traffic:\n"
                "- 'приём' at the end of a transmission means 'over'; 'принял' or 'принято' means 'received' "
                "(roger); 'как принял' means 'how do you copy'; 'на приёме' means 'standing by'.\n"
                "- A signal report is two digits such as 'пять девять' (5 9, also 59): write it as 5-9.\n"
                "- '73' ('семьдесят три') is the customary 'best regards' at the end of a contact; keep it as 73.\n"
                "- Q codes are spoken as letters (QTH = location, QSO = contact, QSL = confirmation, "
                "QRZ = who is calling, QRM = interference, QSB = fading): write them as Q codes.\n"
                "- Call signs are spelled with names, one name for each letter, and digits as "
                "'единица, двойка, тройка, четвёрка, пятёрка, шестёрка, семёрка, восьмёрка, девятка, ноль' "
                "(1 to 9, 0). The names stand for Latin letters: Анна or Антон = A, Борис = B, Василий = W, "
                "Григорий or Галина = G, Дмитрий = D, Елена = E, Женя or Жук = V, Зинаида or Зоя = Z, Иван = I, "
                "Иван краткий or Йот = J, Константин or Киловатт = K, Леонид = L, Михаил or Мария = M, Николай = N, "
                "Ольга = O, Павел = P, Роман or Радио = R, Семён or Сергей = S, Татьяна or Тамара = T, "
                "Ульяна = U, Фёдор = F, Харитон = H, Цапля or Центр = C, Щука = Q, мягкий знак or Знак = X, "
                "Игрек or Еры = Y. When a run of such names and digits forms a call sign, write the call "
                "sign in Latin letters and digits (for example 'Роман Анна тройка Анна Борис Цапля' "
                "is RA3ABC) instead of translating the names. If you are not sure that it is a call sign, "
                "keep the names as they are. Remember that the names may be misheard.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "sv_ssb",
        "group": "ssb",
        "icon": "\U0001F4AC",
        "name": "Swedish amateur SSB",
        "summary": "Amateur traffic in Swedish on 80 m. Swedish transcript with the turbo model, "
                   "then a translation into English or Finnish.",
        "tested": "The settings of the Finnish method, with Swedish words to expect and a "
                  "translation that knows the customs of amateur traffic.",
        "language": "sv",
        "transcript_title": "Swedish transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "",
        "max_context": 64,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.30,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "Amatörradiotrafik på 80 meter. Anropssignaler, signalrapport, fem nio, "
                  "uppfattat, kom, QTH, 73.",
        "context_label": "Context for the translation",
        "context_hint": "Frequency, receiver, date and time, and what the talk is about if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Swedish amateur radio traffic on 80 m LSB, 28 November 2026 midday",
        "context_default": "Swedish amateur radio traffic on the 80 m band.",
        # Lines Whisper is known to add to Swedish audio, mostly in pauses.
        "drop_patterns": [
            r"Undertexter från Amara",
            r"[Ss]vensktextning",
            r"Textning\b.*(sdimedia|www\.)",
            r"Tack för att ni tittade",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is amateur radio traffic in spoken Swedish. 'Kom' at the end of a transmission "
                          "means 'over'; 'uppfattat' means 'received'; 'fem nio' is the signal report 5-9; keep 73 "
                          "as 73 and Q codes as Q codes. Call signs are spelled with names for letters (Adam, "
                          "Bertil, Cesar, David, Erik … or Alfa, Bravo, Charlie …) and digits: write such a run "
                          "as a call sign, for example SM5ABC. Keep other names and numbers as they are."),
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of Swedish "
                "amateur radio traffic. It is spoken, colloquial Swedish and some words are "
                "misheard. Translate it into {target}. Keep one line per line of the "
                "transcript. Mark unclear parts with [?]. Do not add anything that is not "
                "in the text.\n\n"
                "Radio conventions in this traffic:\n"
                "- 'kom' at the end of a transmission means 'over'; 'uppfattat' means 'received' (roger); "
                "'klart slut' ends a contact.\n"
                "- A signal report is two digits such as 'fem nio' (5 9, also 59): write it as 5-9.\n"
                "- '73' ('sjuttiotre') is the customary 'best regards'; keep it as 73. Write Q codes "
                "(QTH, QSO, QSL, QRZ, QRM, QSB) as Q codes.\n"
                "- Call signs are spelled with names, one for each letter: Adam, Bertil, Cesar, David, "
                "Erik, Filip, Gustav, Helge, Ivar, Johan, Kalle, Ludvig, Martin, Niklas, Olof, Petter, "
                "Qvintus, Rudolf, Sigurd, Tore, Urban, Viktor, Wilhelm, Xerxes, Yngve, Zäta, or with the "
                "international words Alfa, Bravo, Charlie and so on. Digits can be said as 'ett, tvåa, trea, "
                "fyra, femma, sexa, sju, åtta, nia, nolla'. When a run of such names and digits "
                "forms a call sign, write the call sign in letters and digits (for example 'Sigurd Martin "
                "femma Adam Bertil Cesar' is SM5ABC) instead of translating the names. If you are not sure "
                "that it is a call sign, keep the names as they are.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    # ── AM broadcast, by language ──────────────────────────
    {
        "id": "ar_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Arabic AM broadcast",
        "summary": "Broadcasts in Arabic on shortwave or medium wave. Arabic transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The "
                  "larger Whisper model is used, as for Chinese.",
        "language": "ar",
        "transcript_title": "Arabic transcript",
        "whisper_model": "large-v3",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Arabic radio news on shortwave, <frequency> kHz, 28 November 2026 at 18:00 UTC",
        "context_default": "Arabic radio broadcast on AM.",
        # Lines Whisper is known to add to Arabic audio, mostly in pauses and music.
        "drop_patterns": [
            r'ترجمة نانسي',
            r'اشتركوا في القناة',
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Arabic. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Arabic, received on shortwave or medium wave. Some words are "
                "misheard, and fading can cut words. Translate it into {target}. Keep one line "
                "per line of the transcript. Mark unclear parts with [?]. Do not add anything "
                "that is not in the text.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "yue_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Cantonese AM broadcast",
        "summary": "Broadcasts in Cantonese on shortwave or medium wave. Cantonese transcript, "
                   "then corrections and a translation into English or Finnish.",
        "tested": "The settings and the steps of the Chinese method: large-v3, which knows "
                  "Cantonese as a language of its own, no look-back, segments of at most 20 s; "
                  "the language model corrects homophones and translates.",
        "language": "yue",
        "transcript_title": "Cantonese transcript",
        "whisper_model": "large-v3",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time. The language model uses this "
                        "to choose between words that sound alike.",
        "context_placeholder": "Cantonese radio news on shortwave, <frequency> kHz, "
                               "2 December 2026 at 11:00 UTC (19:00 Hong Kong time).",
        "context_default": "Cantonese radio broadcast on AM.",
        # Lines Whisper is known to add to Chinese and Cantonese audio, mostly in pauses and music:
        # subtitle credits, thanks for watching, and requests to like and subscribe.
        "drop_patterns": [
            r"字幕由.*提供",
            r"多謝(收睇|收看|觀看)",
            r"請不吝點[贊讚]|请不吝点赞",
            r"優優獨播劇場|优优独播剧场",
        ],
        "llm": {
            "label": "Correct and translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is a radio broadcast in Cantonese. Speech recognition of Cantonese confuses "
                          "words that sound alike; choose the meaning that fits the context."),
            "default_on": True,
            "model": GEMMA,
            "thinking": True,
            "think_tokens": 1500,
            "part_tokens": 900,
            "headings": ["Corrections", "{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio broadcast "
                "in Cantonese. It is written as Cantonese is spoken: in Chinese characters, partly "
                "with words and particles that only Cantonese has (such as 嘅, 喺, 咗, 唔, 佢), "
                "partly in the wording of standard written Chinese. Both are as they should be "
                "and are not errors. Many of the real errors are homophones: characters that "
                "sound alike in Cantonese. "
                "First list the corrections you make, marking each as CERTAIN or GUESS. "
                "Then give a full {target} translation, made directly from the Cantonese.\n\n"
                "The form of the answer, to be followed exactly:\n"
                "- Begin with the line '## Corrections'. Write nothing before it, and use no "
                "other headings than the two named here.\n"
                "- Under it one correction per line, in this form: the words as written -> the "
                "words as meant (CERTAIN) or (GUESS), then a short reason in {target}. Use only "
                "these two marks. Do not list Cantonese wording as a correction. If you cannot "
                "tell what was said, do not list it as a correction; mark the place with [?] in "
                "the translation. If there is nothing to correct, write the single word: none.\n"
                "- Then the line '## {target} translation', and under it the translation as "
                "running text in natural {target}. The lines of the transcript are pieces cut "
                "at pauses, not sentences: put the pieces of a sentence together and translate "
                "whole sentences, never line by line. Begin a new paragraph, after an empty "
                "line, when the speaker or the subject changes. Write names as they are usually "
                "written in {target}: names from Hong Kong and Macau in their own spelling, "
                "names from mainland China in pinyin. Mark unclear parts with [?].\n"
                "- Plain text only: no bold or italic marks, no LaTeX, no tables, no numbering. "
                "Write the arrow as ->.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "zh_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Chinese AM broadcast",
        "summary": "Shortwave broadcasts in Mandarin, such as China National Radio on "
                   "12044 kHz. Chinese transcript, then corrections and a translation into "
                   "English or Finnish.",
        "tested": "Study log 10.4 and 12: large-v3, no look-back, segments of at most 20 s; "
                  "the language model corrects homophones and translates. Same steps as the "
                  "zh-radio script.",
        "language": "zh",
        "transcript_title": "Chinese transcript",
        "whisper_model": "large-v3",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time. The language model uses this "
                        "to choose between words that sound alike.",
        "context_placeholder": "Chinese radio news broadcast on 12044 kHz shortwave, recorded "
                               "27 November 2026 at 09:30 UTC (17:30 Beijing time).",
        "context_default": "Chinese shortwave radio broadcast.",
        "drop_patterns": [
            r"优优独播剧场",
            r"YoYo Television Series Exclusive",
            r"字幕由.*提供",
            r"请不吝点赞",
        ],
        "llm": {
            "label": "Correct and translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is a radio broadcast. Speech recognition of Chinese confuses words that sound "
                          "alike; choose the meaning that fits the context."),
            "default_on": True,
            "model": GEMMA,
            "thinking": True,
            "think_tokens": 1500,
            "part_tokens": 900,
            "headings": ["Corrections", "{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript in Chinese. "
                "Many errors are homophones (words that sound alike). "
                "First list the corrections you make, marking each as CERTAIN or GUESS. "
                "Then give a full {target} translation, made directly from the Chinese.\n\n"
                "The form of the answer, to be followed exactly:\n"
                "- Begin with the line '## Corrections'. Write nothing before it, and use no "
                "other headings than the two named here.\n"
                "- Under it one correction per line, in this form: the words as written -> the "
                "words as meant (CERTAIN) or (GUESS), then a short reason in {target}. Use only "
                "these two marks. If you cannot tell what was said, do not list it as a "
                "correction; mark the place with [?] in the translation. If there is nothing to "
                "correct, write the single word: none.\n"
                "- Then the line '## {target} translation', and under it the translation as "
                "running text in natural {target}. The lines of the transcript are pieces cut "
                "at pauses, not sentences: put the pieces of a sentence together and translate "
                "whole sentences, never line by line. Begin a new paragraph, after an empty "
                "line, when the speaker or the subject changes. Mark unclear parts with [?].\n"
                "- Names: speech recognition confuses words that sound alike, so correct a name "
                "only to one that sounds the same or nearly the same as what is written. A name "
                "you know is written in its usual {target} form, also a foreign name that the "
                "transcript spells in Chinese characters by its sound. A name that has a "
                "meaning, such as that of an organisation, is translated. Only a name that you "
                "neither know nor can translate is written by its sound, in pinyin without tone "
                "marks. In no case put another name in its place because that name would fit "
                "the subject, and do not say who is probably meant.\n"
                "- Plain text only: no bold or italic marks, no LaTeX, no tables, no numbering. "
                "Write the arrow as ->.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "cs_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Czech AM broadcast",
        "summary": "Broadcasts in Czech on shortwave or medium wave. Czech transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The turbo "
                  "model is used, as for the other European languages.",
        "language": "cs",
        "transcript_title": "Czech transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Czech radio news on medium wave, <frequency> kHz, 1 December 2026 at 12:00 UTC",
        "context_default": "Czech radio broadcast on AM.",
        # Lines Whisper is known to add to Czech audio, mostly in pauses and music.
        "drop_patterns": [
            r"Titulky (vytvořil|vyrobil|přeložil|připravil)",
            r"Titulky\s*:",
            r"Amara\.org",
            r"hradeckesluzby",
            r"[Dd]ěkuj\w+ za (sledování|zhlédnutí)",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Czech. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Czech, received on shortwave or medium wave. Some words are "
                "misheard, and fading can cut words. Translate it into natural {target}, as "
                "running text in paragraphs: one paragraph for each news item or topic. Write "
                "names of people and places in the spelling usual in {target}, and numbers as "
                "figures. Mark unclear parts with [?]. Do not add anything that is not in the "
                "text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "en_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "English AM broadcast",
        "summary": "Broadcasts in English on shortwave or medium wave. English transcript, then the same text written out in paragraphs, or a translation into Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method, with the "
                  "turbo model.",
        "language": "en",
        "transcript_title": "English transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the language model",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "English radio news on shortwave, <frequency> kHz, 28 November 2026 at 18:00 UTC",
        "context_default": "English radio broadcast on AM.",
        # Lines Whisper is known to add to English audio, mostly in pauses and music.
        "drop_patterns": [
            r'[Tt]hank(s| you) for watching',
            r'Amara\.org',
            r'[Ss]ubtitles by',
        ],
        "llm": {
            "label": "Write out in paragraphs, in",
            # In English the answer is the broadcast itself as running text; in another language it is a translation.
            "title": {"en": "Written out in paragraphs"},
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in English. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} text"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in English, received on shortwave or medium wave. Its lines are "
                "pieces cut at pauses, not sentences. Some words are misheard, and fading can "
                "cut words.\n\n"
                "Write it out in {target} as running text in paragraphs: one paragraph for each "
                "news item or topic, and a new one when the speaker changes. The broadcast is in "
                "English. When the text is written in English, keep the speakers' own words: "
                "join the pieces into sentences, put in the punctuation, and correct only a word "
                "that was plainly misheard, to the word that sounds like it and fits; do not "
                "shorten, summarise or rephrase. When it is written in another language, "
                "translate it naturally and leave nothing out. Write names of people and places "
                "in the spelling usual in {target}, and numbers as figures. Mark unclear parts "
                "with [?]. Do not add anything that is not in the text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} text'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "fa_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Farsi AM broadcast",
        "summary": "Broadcasts in Farsi (Persian) on shortwave or medium wave. Farsi transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The "
                  "larger Whisper model is used, as for Arabic.",
        "language": "fa",
        "transcript_title": "Farsi transcript",
        "whisper_model": "large-v3",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Farsi radio news on shortwave, <frequency> kHz, 1 December 2026 at 16:30 UTC",
        "context_default": "Radio broadcast in Farsi (Persian) on AM.",
        # Lines Whisper is known to add to Persian audio, mostly in pauses and music: subtitle
        # credits and a thanks for watching, in Persian, and the Arabic credit it also uses here.
        "drop_patterns": [
            r"زیرنویس\s*(توسط|از|:)",
            r"(ممنون|تشکر).{0,24}تماشا",
            r"ترجمة نانسي",
            r"Amara\.org",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Persian (Farsi). Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Persian (Farsi), received on shortwave or medium wave. Some words "
                "are misheard, and fading can cut words. Translate it into natural {target}, as "
                "running text in paragraphs: one paragraph for each news item or topic. Write "
                "Persian names in the romanised spelling usual in {target}, and numbers as "
                "figures. A date given in the Iranian calendar stays as it is said: do not "
                "convert it. Translate what is said as it is said, without softening it and "
                "without comment. Mark unclear parts with [?]. Do not add anything that is "
                "not in the text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "fr_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "French AM broadcast",
        "summary": "Broadcasts in French on shortwave or medium wave. French transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The turbo "
                  "model is used, as for the other European languages.",
        "language": "fr",
        "transcript_title": "French transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "French radio news on shortwave, <frequency> kHz, 28 November 2026 at 18:00 UTC",
        "context_default": "French radio broadcast on AM.",
        # Lines Whisper is known to add to French audio, mostly in pauses and music.
        "drop_patterns": [
            r'Sous-titr(es|age)\b',
            r"Merci d'avoir regardé",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in French. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in French, received on shortwave or medium wave. Some words are "
                "misheard, and fading can cut words. Translate it into {target}. Keep one line "
                "per line of the transcript. Mark unclear parts with [?]. Do not add anything "
                "that is not in the text.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "de_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "German AM broadcast",
        "summary": "Broadcasts in German on shortwave or medium wave. German transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The turbo "
                  "model is used, as for the other European languages.",
        "language": "de",
        "transcript_title": "German transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "German radio news on shortwave, <frequency> kHz, 6 December 2026 at 18:00 UTC",
        "context_default": "German radio broadcast on AM.",
        # Lines Whisper is known to add to German audio, mostly in pauses and music: credits of
        # subtitles from television, a copyright line of a broadcaster, a thanks for watching.
        "drop_patterns": [
            r"Untertitel(ung)?\s+(der|des|von|im Auftrag|aus)\b",
            r"Amara\.org",
            r"Copyright\s+(WDR|ZDF|SWR|NDR|ARD|BR)\b",
            r"(Vielen )?Dank fürs Zuschauen",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in German. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in German, received on shortwave or medium wave. The speakers may be "
                "from Germany, Austria or Switzerland, and dialect may have been written down "
                "poorly. Some words are misheard, and fading can cut words. Translate it into "
                "natural {target}, as running text in paragraphs: one paragraph for each news "
                "item or topic. Write names of people and places in the spelling usual in "
                "{target}, and numbers as figures. Mark unclear parts with [?]. Do not add "
                "anything that is not in the text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "hu_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Hungarian AM broadcast",
        "summary": "Broadcasts in Hungarian on shortwave or medium wave. Hungarian transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The turbo "
                  "model is used, as for the other European languages.",
        "language": "hu",
        "transcript_title": "Hungarian transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Hungarian radio news on medium wave, <frequency> kHz, 13 December 2026 at 18:00 UTC",
        "context_default": "Hungarian radio broadcast on AM.",
        # Lines Whisper is known to add to Hungarian audio, mostly in pauses and music: a thanks
        # for watching a video, credits of subtitles, a request to subscribe to a channel.
        "drop_patterns": [
            r"[Kk]öszön\w+,? hogy (meg)?néz\w+",
            r"[Kk]öszön\w+ a megtekintést",
            r"[Ff]elirat\w*\s*(:|készítette)",
            r"Amara\.org",
            r"[Ii]ratkozz(atok)? fel",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Hungarian. Keep names and numbers as they are; a "
                         "Hungarian's name is said family name first, so write the given name first.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Hungarian, received on shortwave or medium wave. Some words are "
                "misheard, and fading can cut words. Translate it into natural {target}, as "
                "running text in paragraphs: one paragraph for each news item or topic. Write "
                "names of people and places in the spelling usual in {target}, and numbers as "
                "figures. Hungarian puts the family name before the given name (Orbán Viktor): "
                "write the names of Hungarians with the given name first, as is usual in "
                "{target}, and leave the names of other people in the order they have. Mark "
                "unclear parts with [?]. Do not add anything that is not in the text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "ja_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Japanese AM broadcast",
        "summary": "Broadcasts in Japanese on shortwave or medium wave. Japanese transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The "
                  "larger Whisper model is used, as for Chinese.",
        "language": "ja",
        "transcript_title": "Japanese transcript",
        "whisper_model": "large-v3",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Japanese radio news on shortwave, <frequency> kHz, 28 November 2026 at 18:00 UTC",
        "context_default": "Japanese radio broadcast on AM.",
        # Lines Whisper is known to add to Japanese audio, mostly in pauses and music.
        "drop_patterns": [
            r"ご視聴ありがとうございました",
            r"チャンネル登録",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Japanese. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Japanese, received on shortwave or medium wave. Some words are "
                "misheard, and fading can cut words. Translate it into {target}. Keep one line "
                "per line of the transcript. Mark unclear parts with [?]. Do not add anything "
                "that is not in the text.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "ko_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Korean AM broadcast",
        "summary": "Broadcasts in Korean on shortwave or medium wave. Korean transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The "
                  "larger Whisper model is used, as for Chinese and Japanese.",
        "language": "ko",
        "transcript_title": "Korean transcript",
        "whisper_model": "large-v3",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Korean radio news on shortwave, <frequency> kHz, 30 November 2026 at 17:00 UTC",
        "context_default": "Korean radio broadcast on AM.",
        # Lines Whisper is known to add to Korean audio, mostly in pauses and music: thanks for
        # watching, a request to subscribe, subtitle credits, and the sign-off of a television reporter.
        "drop_patterns": [
            r"시청해\s?주셔서 감사합니다",
            r"구독과 좋아요",
            r"한글\s?자막|자막\s?(제공|제작)",
            r"MBC 뉴스 \S+입니다",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Korean. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Korean, received on shortwave or medium wave. Some words are "
                "misheard, and fading can cut words. Translate it into natural {target}, as "
                "running text in paragraphs: one paragraph for each news item or topic. Write "
                "Korean names in the romanised spelling usual in {target}, and numbers as "
                "figures. Translate what is said as it is said, without softening it and "
                "without comment. Mark unclear parts with [?]. Do not add anything that is "
                "not in the text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "mn_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Mongolian AM broadcast",
        "summary": "Broadcasts in Mongolian on shortwave or medium wave. Mongolian transcript in Cyrillic letters, then a translation into English or Finnish. "
                   "Whisper knows Mongolian less well than the large languages, so expect more errors.",
        "tested": "The audio filter and the detection settings of the Chinese method, with the "
                  "larger Whisper model, which is the better one for a language Whisper has "
                  "heard little of.",
        "language": "mn",
        "transcript_title": "Mongolian transcript",
        "whisper_model": "large-v3",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Mongolian radio news on shortwave, <frequency> kHz, 6 December 2026 at 10:00 UTC",
        "context_default": "Mongolian radio broadcast on AM.",
        # Lines Whisper is known to add in pauses and music. For a language written in Cyrillic
        # it borrows the Russian ones, and the English ones as for other small languages.
        "drop_patterns": [
            r"Субтитры (сделал|создавал|делал|подогнал)",
            r"Редактор субтитров",
            r"Продолжение следует",
            r"Спасибо за просмотр",
            r"Amara\.org",
            r"[Tt]hank(s| you) for watching",
            r"[Ss]ubtitles by",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is a radio broadcast in Mongolian. The transcript of Mongolian can be poor: translate what "
                          "is there, and write [?] for a line that makes no sense. Keep names and numbers as they are."),
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Mongolian, received on shortwave or medium wave. It is written in "
                "Cyrillic letters whichever country the broadcast comes from. Speech recognition "
                "is weak in Mongolian: expect wrong words, words run together or split, misspelt "
                "names and repeated phrases, on top of what fading has cut. A word may also "
                "have come out as a Russian or Kazakh word that sounds like it.\n\n"
                "Translate it into natural {target}, as running text in paragraphs: one "
                "paragraph for each news item or topic. Read a garbled word as the Mongolian "
                "word it most likely stands for when the sentence makes that clear, and mark "
                "the part with [?] when it does not. Keep names of people and places in the "
                "spelling usual in {target}, and write numbers as figures. If a number or a "
                "name is garbled, write [?] in its place; never put another number or name "
                "there because it occurred earlier. Translate what is said as it is said, "
                "without softening it and without comment. Do not add anything that is not in "
                "the text.\n\n"
                "If a passage is so broken that it has no meaning, do not invent a translation "
                "for it: say in one sentence that it could not be read, and go on.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "ro_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Romanian AM broadcast",
        "summary": "Broadcasts in Romanian on shortwave or medium wave. Romanian transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The turbo "
                  "model is used, as for the other European languages.",
        "language": "ro",
        "transcript_title": "Romanian transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Romanian radio news on shortwave, <frequency> kHz, 30 November 2026 at 17:00 UTC",
        "context_default": "Romanian radio broadcast on AM.",
        # Lines Whisper is known to add to Romanian audio, mostly in pauses and music.
        "drop_patterns": [
            r"Subtitr(are|area|ări|ari)\b",
            r"Amara\.org",
            r"[Mm]ul[țţt]um\w+ pentru vizionare",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Romanian. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Romanian, received on shortwave or medium wave. Some words are "
                "misheard, and fading can cut words. Translate it into natural {target}, as "
                "running text in paragraphs: one paragraph for each news item or topic. Write "
                "names of people and places in the spelling usual in {target}, and numbers as "
                "figures. Mark unclear parts with [?]. Do not add anything that is not in the "
                "text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "ru_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Russian AM broadcast",
        "summary": "Broadcasts in Russian on shortwave or medium wave. Russian transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The turbo "
                  "model is used, as for the other European languages.",
        "language": "ru",
        "transcript_title": "Russian transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Russian radio news on shortwave, <frequency> kHz, 30 November 2026 at 16:00 UTC",
        "context_default": "Russian radio broadcast on AM.",
        # Lines Whisper is known to add to Russian audio, mostly in pauses and music.
        "drop_patterns": [
            r"Субтитры (сделал|создавал|делал|подогнал)",
            r"Редактор субтитров",
            r"Продолжение следует",
            r"Спасибо за просмотр",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Russian. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Russian, received on shortwave or medium wave. Some words are "
                "misheard, and fading can cut words. Translate it into natural {target}, as "
                "running text in paragraphs: one paragraph for each news item or topic. Write "
                "names of people and places in the spelling usual in {target}, and numbers as "
                "figures. Mark unclear parts with [?]. Do not add anything that is not in the "
                "text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "so_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Somali AM broadcast",
        "summary": "Broadcasts in Somali on shortwave or medium wave. Somali transcript, then a translation into English or Finnish. "
                   "Whisper knows Somali less well than the large languages, so expect more errors.",
        "tested": "The audio filter and the detection settings of the Chinese method, with the "
                  "larger Whisper model, which is the better one for a language Whisper has "
                  "heard little of.",
        "language": "so",
        "transcript_title": "Somali transcript",
        "whisper_model": "large-v3",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Somali radio news on shortwave, <frequency> kHz, 1 December 2026 at 17:00 UTC",
        "context_default": "Somali radio broadcast on AM.",
        # Lines Whisper is known to add in pauses and music. For Somali it borrows them from
        # other languages: English credits and thanks, and an Arabic translator credit.
        "drop_patterns": [
            r"Amara\.org",
            r"[Tt]hank(s| you) for watching",
            r"[Ss]ubtitles by",
            r"ترجمة نانسي",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is a radio broadcast in Somali. The transcript of Somali can be poor: translate what "
                          "is there, and write [?] for a line that makes no sense. Keep names and numbers as they are."),
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Somali, received on shortwave or medium wave. Speech recognition "
                "is weak in Somali: expect wrong words, words run together or split, misspelt "
                "names and repeated phrases, on top of what fading has cut.\n\n"
                "Translate it into natural {target}, as running text in paragraphs: one "
                "paragraph for each news item or topic. Read a garbled word as the Somali word "
                "it most likely stands for when the sentence makes that clear, and mark the "
                "part with [?] when it does not. Keep names of people, clans and places in "
                "their usual Somali spelling, or the spelling usual in {target} where there is "
                "one, and write numbers as figures. Translate what is said as it is said, "
                "without softening it and without comment. Do not add anything that is not in "
                "the text.\n\n"
                "If a passage is so broken that it has no meaning, do not invent a translation "
                "for it: say in one sentence that it could not be read, and go on.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "es_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Spanish AM broadcast",
        "summary": "Broadcasts in Spanish on shortwave or medium wave. Spanish transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The turbo "
                  "model is used, as for the other European languages.",
        "language": "es",
        "transcript_title": "Spanish transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Spanish radio news on shortwave, <frequency> kHz, 2 December 2026 at 19:00 UTC",
        "context_default": "Spanish radio broadcast on AM.",
        # Lines Whisper is known to add to Spanish audio, mostly in pauses and music.
        "drop_patterns": [
            r"[Ss]ubt[ií]tulos? (realizados |creados |hechos )?por\b",
            r"Amara\.org",
            r"[Gg]racias por ver\b",
            r"[Ss]uscr[ií]bete al canal",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Spanish. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Spanish, received on shortwave or medium wave. The speakers may be from Spain or from Latin America. Some words are "
                "misheard, and fading can cut words. Translate it into natural {target}, as "
                "running text in paragraphs: one paragraph for each news item or topic. Write "
                "names of people and places in the spelling usual in {target}, and numbers as "
                "figures. Mark unclear parts with [?]. Do not add anything that is not in the "
                "text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "ta_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Tamil AM broadcast",
        "summary": "Broadcasts in Tamil on shortwave or medium wave. Tamil transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The "
                  "larger Whisper model is used, as for the other Asian languages.",
        "language": "ta",
        "transcript_title": "Tamil transcript",
        "whisper_model": "large-v3",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Tamil radio news on shortwave, <frequency> kHz, 1 December 2026 at 15:00 UTC",
        "context_default": "Tamil radio broadcast on AM.",
        # Lines Whisper is known to add in pauses and music; for Tamil it borrows English ones.
        "drop_patterns": [
            r"Amara\.org",
            r"[Tt]hank(s| you) for watching",
            r"[Ss]ubtitles by",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Tamil. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Tamil, received on shortwave or medium wave. Some words are "
                "misheard or misspelt, and fading can cut words. Translate it into natural "
                "{target}, as running text in paragraphs: one paragraph for each news item or "
                "topic. Write Tamil names in the romanised spelling usual in {target}, and "
                "numbers as figures. Translate what is said as it is said, without softening "
                "it and without comment. Mark unclear parts with [?]. Do not add anything that "
                "is not in the text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "tr_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Turkish AM broadcast",
        "summary": "Broadcasts in Turkish on shortwave or medium wave. Turkish transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The turbo "
                  "model is used, as for the other European languages.",
        "language": "tr",
        "transcript_title": "Turkish transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Turkish radio news on shortwave, <frequency> kHz, 14 December 2026 at 18:00 UTC",
        "context_default": "Turkish radio broadcast on AM.",
        # Lines Whisper is known to add to Turkish audio, mostly in pauses and music: the credit of
        # a subtitler, a thanks for watching, a request to subscribe, a goodbye until the next video.
        "drop_patterns": [
            r"[Aa]ltyaz[ıi]\s*(M\.\s?K\.?|:)",
            r"Çeviri ve [Aa]ltyaz[ıi]",
            r"[İIi]zlediğiniz için teşekkür",
            r"[Aa]bone ol(mayı|un|arak)\b",
            r"[Ss]onraki video\w* görüşmek üzere",
            r"Amara\.org",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Turkish. Keep names and numbers as they are. Turkish "
                         "does not tell he from she: do not guess which is meant.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Turkish, received on shortwave or medium wave. Some words are "
                "misheard, and fading can cut words. Translate it into natural {target}, as "
                "running text in paragraphs: one paragraph for each news item or topic. Write "
                "names of people and places in the spelling usual in {target}, and numbers as "
                "figures. Turkish has one word for he, she and it: where the text does not show "
                "whether a person is a man or a woman, do not guess, and use the name, the "
                "office or a neutral word. Mark unclear parts with [?]. Do not add anything "
                "that is not in the text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "uk_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Ukrainian AM broadcast",
        "summary": "Broadcasts in Ukrainian on shortwave or medium wave. Ukrainian transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The turbo "
                  "model is used, as for the other European languages.",
        "language": "uk",
        "transcript_title": "Ukrainian transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Ukrainian radio news on medium wave, <frequency> kHz, 30 November 2026 at 16:00 UTC",
        "context_default": "Ukrainian radio broadcast on AM.",
        # Lines Whisper is known to add to Ukrainian audio, mostly in pauses and music.
        "drop_patterns": [
            r"Субтитр(и|ування)\b",
            r"Amara\.org",
            r"Дякую за перегляд",
            r"Далі буде",
            # Whisper sometimes falls into Russian here; its Russian inventions are removed as well.
            r"Субтитры (сделал|создавал|делал|подогнал)",
            r"Редактор субтитров",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Ukrainian. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Ukrainian, received on shortwave or medium wave. Some words are "
                "misheard, and fading can cut words. Translate it into natural {target}, as "
                "running text in paragraphs: one paragraph for each news item or topic. Write "
                "names of people and places in the spelling usual in {target}; where there is "
                "none, transliterate the Ukrainian form of the name, not a Russian one. Write "
                "numbers as figures. Mark unclear parts with [?]. Do not add anything that is not in the "
                "text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "ur_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Urdu AM broadcast",
        "summary": "Broadcasts in Urdu on shortwave or medium wave. Urdu transcript, then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. The "
                  "larger Whisper model is used, as for Arabic and Farsi.",
        "language": "ur",
        "transcript_title": "Urdu transcript",
        "whisper_model": "large-v3",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. The language model uses this when a word is unclear.",
        "context_placeholder": "Urdu radio news on shortwave, <frequency> kHz, 6 December 2026 at 14:00 UTC",
        "context_default": "Radio broadcast in Urdu on AM.",
        # Lines Whisper is known to add in pauses and music. For Urdu it borrows them: the
        # Arabic translator credit, and English credits and thanks.
        "drop_patterns": [
            r"ترجمة نانسي",
            r"Amara\.org",
            r"[Tt]hank(s| you) for watching",
            r"[Ss]ubtitles by",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": "It is a radio broadcast in Urdu. Keep names and numbers as they are.",
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Urdu, received on shortwave or medium wave. Some words are "
                "misheard, and fading can cut words. English words, which are common in spoken "
                "Urdu, may stand in Urdu letters, and a passage may have come out in Hindi "
                "spelling or script: read it as the Urdu that was spoken. Translate it into "
                "natural {target}, as running text in paragraphs: one paragraph for each news "
                "item or topic. Write names in the romanised spelling usual in {target}, and "
                "numbers as figures; lakh and crore are converted (1 lakh is 100,000, 1 crore "
                "is 10 million). A date given in the Islamic calendar stays as it is said. "
                "Translate what is said as it is said, without softening it and without "
                "comment. Mark unclear parts with [?]. Do not add anything that is not in the "
                "text.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        # Whisper has no Uyghur among its languages. Uzbek is the nearest it knows: the two are
        # close relatives, and a published Whisper model trained for Uyghur works through the
        # Uzbek setting too and writes Uyghur in its Latin spelling. With such a model in the
        # models folder as ggml-small-uyghur.bin the method uses it; any other name can be chosen
        # under "Settings of the method". A transcript in the Latin spelling is turned into
        # Uyghur script for the language model (core/uyghur.py).
        "id": "ug_am",
        "group": "am",
        "icon": "\U0001F4E1",
        "name": "Uyghur AM broadcast",
        "summary": "Broadcasts in Uyghur on shortwave or medium wave. Whisper itself does not know Uyghur. With a Whisper "
                   "model trained for Uyghur (small-uyghur) the transcript is Uyghur in Latin letters; without one, "
                   "Whisper is asked for Uzbek and the transcript is rough. Then a translation into English or Finnish.",
        "tested": "The audio filter and the detection settings of the Chinese method. Whisper has no "
                  "Uyghur, so the language is set to Uzbek, the nearest it knows; that is also the "
                  "setting through which the published Whisper models for Uyghur were trained. "
                  "The method uses the model small-uyghur when its file is in the models folder, "
                  "and large-v3 otherwise. A transcript in the Latin spelling of Uyghur is given to "
                  "the language model in Uyghur script.",
        "language": "uz",
        "transcript_title": "Uyghur transcript",
        "whisper_model": "large-v3",
        # used instead when the file is there: a Whisper model trained for Uyghur
        "whisper_prefer": ["small-uyghur"],
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Station, frequency, date and time, and the kind of programme if you "
                        "know it. With a transcript this rough, the language model leans on it.",
        "context_placeholder": "Uyghur radio news on shortwave, <frequency> kHz, 6 December 2026 at 17:00 UTC",
        "context_default": "Uyghur radio broadcast on AM.",
        # Lines Whisper is known to add in pauses and music, borrowed from other languages.
        "drop_patterns": [
            r"Amara\.org",
            r"[Tt]hank(s| you) for watching",
            r"[Ss]ubtitles by",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is a radio broadcast in Uyghur, written down in Latin letters by a speech recogniser: in "
                          "the Latin spelling of Uyghur if it was trained for Uyghur, else as its Uzbek hears it. "
                          "Translate what can be understood, and write [?] for a line that makes no sense. "
                          "Keep names and numbers as they are."),
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            # the transcript is turned into Uyghur script before the model reads it, if it can be
            "script": "ug-arab",
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of a radio "
                "broadcast in Uyghur, received on shortwave or medium wave. It comes in one of "
                "two forms.\n\n"
                "In Uyghur script: a recogniser trained for Uyghur wrote it in Latin letters, and "
                "the letters were turned into Uyghur script by rule. Most words are right. It has "
                "no punctuation, so find the sentences yourself. Numbers are written out as "
                "words. A misheard word is still spelt like a word, so judge it by the sense of "
                "its sentence. Names from other languages are spelt by ear: a Chinese name such "
                "as Xiao Wang can stand as one Uyghur-looking word.\n\n"
                "In Latin letters: the recogniser did not know Uyghur. It was set to Uzbek, a "
                "closely related language, and wrote the speech partly as the Uzbek words that "
                "sound nearest and partly as sounds. Many words are wrong, run together or "
                "split. Read each word by its sound as the Uyghur word it most likely stands "
                "for.\n\n"
                "Translate into natural {target}, as running text in paragraphs: one paragraph "
                "for each news item or topic. Translate only what can be made out with some "
                "confidence. Mark a doubtful word or clause with [?]. Keep names of people and "
                "places in the spelling usual in {target}, and write numbers as figures. If a "
                "number or a name is garbled, write [?] in its place; never put another number "
                "or name there because it occurred earlier. Translate what is said as it is "
                "said, without softening it and without comment.\n\n"
                "Do not fill gaps with what such a broadcast would probably say. If a passage "
                "cannot be read, do not invent a translation for it: say in one sentence that it "
                "could not be read, and go on. A short translation with gaps is right; a fluent "
                "one that guesses is wrong.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    # ── Any language, and utility traffic ──────────────────
    {
        "id": "any_am",
        "group": "am",
        "icon": "\U0001F50E",
        "name": "Any language AM broadcast",
        "summary": "A broadcast in a language you do not know. Whisper detects the language from "
                   "the first speech, writes the transcript, then a translation into English or Finnish.",
        "tested": "The settings of the Arabic method, with the language left to Whisper, which "
                  "chooses among its 100 languages from the first 30 seconds of speech. The language "
                  "can also be chosen by hand under Settings of the method.",
        # "auto": Whisper detects the language. The start page then offers the list of languages.
        "language": "auto",
        "transcript_title": "Transcript",
        "whisper_model": "large-v3",
        "audio_filter": "highpass=f=100,lowpass=f=5000,dynaudnorm",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.35,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Frequency, date and time, and anything you know or guess about the station. "
                        "The language model uses this when a word is unclear.",
        "context_placeholder": "Unidentified broadcast on 9650 kHz shortwave, 29 November 2026 at 17:00 UTC",
        "context_default": "Radio broadcast on AM, station and language not known to the listener.",
        # Lines Whisper is known to add in pauses and music, in several languages.
        "drop_patterns": [
            r"Amara\.org",
            r"[Tt]hank(s| you) for watching",
            r"Sous-titres (réalisés|faits) par",
            r"Untertitel (der|von|im Auftrag)",
            r"Subtítulos (realizados|por la comunidad)",
            r"Legendas pela comunidade",
            r"Sottotitoli (creati|e revisione|a cura)",
            r"Субтитры (сделал|создавал|подогнал)|Редактор субтитров",
            r"ترجمة نانسي قنقر",
            r"ご視聴ありがとうございました",
            r"字幕由.*提供|明镜与点点栏目",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is a radio broadcast. The language was detected by the speech recognition and the "
                          "transcript of a less common language can be poor: translate what is there, and write "
                          "[?] for a line that makes no sense. Keep names and numbers as they are."),
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of {language} radio "
                "speech from an AM broadcast. The listener did not know the language: the speech "
                "recognition detected it. Reception was noisy, and for a less common language the "
                "transcript can be poor: wrong words, words run together, repeated phrases.\n\n"
                "Translate it into natural {target}, in paragraphs. Keep names of people, places and "
                "stations, and write numbers as figures. Mark unclear parts with [?]. Do not add "
                "anything that is not in the text.\n\n"
                "If the text is clearly not {language}, or is so broken that it has no meaning, do not "
                "invent a translation: say so in one sentence under the heading, and translate only "
                "the parts that can be read.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "any_ssb",
        "group": "utility",
        "icon": "\U0001F9ED",
        "name": "Any language SSB",
        "summary": "Utility traffic on SSB in a language you do not know: aviation, ships, military "
                   "and others. Whisper detects the language; then a translation into English or "
                   "Finnish. For your own listening; its content is not to be published.",
        "tested": "The settings of the amateur SSB methods (plain conversion, threshold 0.30, "
                  "look-back 64) with the larger model and the language left to Whisper, as in "
                  "Any language AM broadcast. The language can also be chosen by hand under "
                  "Settings of the method.",
        "language": "auto",
        "transcript_title": "Transcript",
        "whisper_model": "large-v3",
        "audio_filter": "",
        "max_context": 64,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.30,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "",
        "context_label": "Context for the translation",
        "context_hint": "Frequency and sideband, date and time, and what kind of station you think "
                        "it is. The language model uses this when a word is unclear.",
        "context_placeholder": "Unidentified voice traffic on 8992 kHz USB, 30 November 2026 at 12:40 UTC",
        "context_default": "Voice traffic on shortwave SSB, station and language not known to the listener.",
        # Lines Whisper is known to add in pauses, in several languages.
        "drop_patterns": [
            r"Amara\.org",
            r"[Tt]hank(s| you) for watching",
            r"Sous-titres (réalisés|faits) par",
            r"Untertitel (der|von|im Auftrag)",
            r"Subtítulos (realizados|por la comunidad)",
            r"Legendas pela comunidade",
            r"Sottotitoli (creati|e revisione|a cura)",
            r"Субтитры (сделал|создавал|подогнал)|Редактор субтитров",
            r"ترجمة نانسي قنقر",
            r"ご視聴ありがとうございました",
            r"字幕由.*提供|明镜与点点栏目",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is two-way radio traffic of a utility station: aviation, ships, military or other. The "
                          "language was detected by the speech recognition. Keep call signs, code words and groups "
                          "of letters or numbers exactly as they are; write letters spelled with spelling words as "
                          "letters. Write [?] for a line that makes no sense."),
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of {language} radio "
                "speech on shortwave SSB. It is two-way traffic of a utility station: aeronautical, "
                "maritime, military or other. The listener did not know the language: the speech "
                "recognition detected it. The transmissions are short and formal, reception was "
                "noisy, and for a less common language the transcript can be poor.\n\n"
                "Translate it into {target}, one line per line of the transcript. Mark unclear parts "
                "with [?]. Do not add anything that is not in the text.\n\n"
                "Conventions of this kind of traffic:\n"
                "- Keep call signs, station names, code words and groups of letters or numbers exactly "
                "as they are. Do not translate a code word and do not guess what it stands for.\n"
                "- Letters spelled with spelling words (Alfa, Bravo, Charlie, or the words of the "
                "language) are written as letters, and digits said one by one as a number: a group stays "
                "a group, such as 'KLM4' or '385 217'.\n"
                "- Write times, frequencies, positions, flight levels, courses and weather values as "
                "figures with their units, as they are said.\n"
                "- Words of procedure are translated by their meaning: over, out, roger, say again, "
                "stand by, read back.\n\n"
                "If the text is clearly not {language}, or is so broken that it has no meaning, do not "
                "invent a translation: say so in one sentence under the heading, and translate only "
                "the parts that can be read.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "en_hf_air",
        "group": "utility",
        "icon": "\u2708\uFE0F",
        "name": "English HF aviation",
        "summary": "Aircraft and radio stations on the oceanic HF channels, such as Shanwick, "
                   "Gander and Iceland. English transcript, then each transmission written out "
                   "plainly. For your own listening; its content is not to be published.",
        "tested": "The settings of the amateur SSB methods (plain conversion, turbo model, "
                  "threshold 0.30, look-back 64). The start page offers the Whisper model "
                  "large-v3-atco2, trained on air traffic control, once its file is in the "
                  "models folder; it is used only when ticked.",
        "language": "en",
        "transcript_title": "English transcript",
        "whisper_model": "large-v3-turbo",
        # A published Whisper large-v3 trained further on air traffic control (the ATCO2 recordings:
        # VHF traffic at airports). Offered when the file is there, for comparing on the same
        # recording; whether it helps on HF is not known, so it is never used unasked.
        "whisper_offer": {
            "model": "large-v3-atco2",
            "about": "Whisper large-v3 trained further on air traffic control",
            "label": "Use the Whisper model trained on air traffic control",
            "hint": "large-v3-atco2 in place of large-v3-turbo. It learnt the phraseology from VHF "
                    "traffic at airports, not from HF. Run the same recording with and without it "
                    "to see which hears your traffic better; Run again on a result keeps the "
                    "other settings.",
        },
        "audio_filter": "",
        "max_context": 64,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.30,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "Shanwick Radio, Speedbird one seven three, position five three north two zero "
                  "west at one two three four, flight level three six zero, estimating five three "
                  "north three zero west at one three one five, next five two north four zero west. "
                  "Selcal check Alfa Bravo Charlie Delta. Gander Radio, Iceland Radio, Santa Maria "
                  "Radio, New York Radio. Go ahead. Read back correct.",
        "context_label": "Context",
        "context_hint": "Frequency, the stations you expect, date and time. Kept with the result "
                        "and given to the language model.",
        "context_placeholder": "North Atlantic HF, 5616 kHz USB, 28 November 2026 at 20:10 UTC",
        "context_default": "English aeronautical radio traffic on HF between aircraft and radio stations.",
        "drop_patterns": [
            r'[Tt]hank(s| you) for watching',
            r'Amara\.org',
            r'[Ss]ubtitles by',
        ],
        "llm": {
            "label": "Write out each transmission plainly, in",
            "title": "Transmissions, written out",
            "targets": ["en", "fi"],
            "live_model": "",                      # nothing to translate live
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["Transmissions"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of English "
                "aeronautical radio traffic on HF: aircraft over the ocean and the radio stations "
                "that work them, such as Shanwick, Gander, Iceland, Santa Maria and New York. "
                "Transmissions are short and formulaic. Digits are spoken one by one and letters "
                "with the spelling alphabet (Alfa, Bravo, Charlie). Fading cuts words, and some "
                "words are misheard.\n\n"
                "Write it out plainly in {target}: one line for each transmission, in the same "
                "order.\n"
                "- Begin the line with who is speaking, if it can be told: the call sign of the "
                "aircraft or the name of the station, then a colon.\n"
                "- Write numbers as figures and spelled letters as letters: 'flight level three six "
                "zero' is FL360; 'five three north two zero west' is 53N 020W; a time 'one two three "
                "four' is 1234; 'mach decimal eight four' is M0.84; 'Selcal Alfa Bravo Charlie Delta' "
                "is SELCAL AB-CD; a frequency 'eight eight six four' is 8864 kHz.\n"
                "- Keep call signs, names of positions and the standard words of the traffic "
                "(position, estimating, next, request, cleared, maintain, climb, descend, read back, "
                "go ahead, roger, wilco) as they are. Do not explain them.\n"
                "- Mark what you cannot make out with [?]. Never complete a position report or a "
                "clearance from what would be usual: write only what is in the text.\n"
                "- Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## Transmissions'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "en_volmet",
        "group": "utility",
        "icon": "\U0001F326\uFE0F",
        "name": "English VOLMET (HF)",
        "summary": "Weather broadcasts for aircraft on HF, such as Shannon VOLMET. English "
                   "transcript, then the reports tidied into one line per airport, in English or Finnish.",
        "tested": "The settings of the amateur SSB methods (plain conversion, turbo model, "
                  "threshold 0.30) and no look-back, as for broadcasts.",
        "language": "en",
        "transcript_title": "English transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "",
        "max_context": 0,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.30,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        "prompt": "This is Shannon VOLMET. Dublin: wind two four zero degrees one five knots, "
                  "visibility one zero kilometres or more, few at two thousand feet, broken at four "
                  "thousand feet, temperature seven, dew point five, QNH one zero one three, NOSIG. "
                  "CAVOK. Scattered, overcast, becoming, tempo, SIGMET.",
        "context_label": "Context",
        "context_hint": "Station, frequency, date and time. Kept with the result and given to the "
                        "language model.",
        "context_placeholder": "Shannon VOLMET, 5505 kHz USB, 28 November 2026 at 19:20 UTC",
        "context_default": "English VOLMET broadcast on HF: weather reports for airports.",
        "drop_patterns": [
            r'[Tt]hank(s| you) for watching',
            r'Amara\.org',
            r'[Ss]ubtitles by',
        ],
        "llm": {
            "label": "Tidy into one line per airport, in",
            "title": "Reports, airport by airport",
            "targets": ["en", "fi"],
            "live_model": "",                      # nothing to translate live
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["Reports"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of an English VOLMET "
                "broadcast on HF: weather reports and forecasts for airports, read out for aircraft "
                "in flight. The speech is formulaic and numbers are spoken digit by digit. Fading "
                "cuts words, and some words are misheard.\n\n"
                "Tidy it into a list in {target}: one line for each airport and report, in the order "
                "in which they were read. Begin the line with the name of the airport, then what was "
                "said, in this order: kind of report and time; wind; visibility; weather; cloud; "
                "temperature and dew point; QNH; trend and remarks.\n"
                "- Write numbers as figures: 'two four zero degrees one five knots' is 240 degrees "
                "15 kt, 'one zero kilometres or more' is 10 km or more, 'QNH one zero one three' is "
                "QNH 1013, 'minus two' is -2.\n"
                "- Keep the terms of aviation weather as they are: CAVOK, NOSIG, BECMG, TEMPO, SIGMET, "
                "few, scattered, broken, overcast. Do not explain them.\n"
                "- Leave out what was not said. Mark what you cannot make out with [?]. Never fill in "
                "a value that would be usual or likely: write only what is in the text.\n"
                "- Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## Reports'.\n\n"
                "{text}"
            ),
        },
    },
    {
        "id": "ru_util",
        "group": "utility",
        "icon": "\U0001F4F6",
        "name": "Russian utility SSB",
        "summary": "Utility traffic in Russian on SSB: aircraft and ground stations, ships, military "
                   "nets, and weather broadcasts for aircraft (VOLMET). Russian transcript, then a "
                   "translation into English or Finnish. For your own listening; its content is not "
                   "to be published.",
        "tested": "The settings of the amateur SSB methods (plain conversion, turbo model, "
                  "threshold 0.30, look-back 64), with Russian words of radio procedure, aviation, "
                  "shipping and weather to expect. The larger model large-v3 can be chosen under "
                  "Settings of the method.",
        "language": "ru",
        "transcript_title": "Russian transcript",
        "whisper_model": "large-v3-turbo",
        "audio_filter": "",
        "max_context": 64,
        "vad_model": "silero-v6.2.0",
        "vad_threshold": 0.30,
        "vad_max_speech_s": 20,
        "vad_min_silence_ms": 500,
        "vad_speech_pad_ms": 300,
        # Words to expect only: no call sign and no figures, which Whisper would work back into
        # noise. 57 tokens of Whisper: with a look-back of 64, whisper.cpp uses the last 63 at most.
        "prompt": "Приём, вас понял, как слышите. Борт, эшелон, расчётное время. Ветер, видимость, "
                  "облачность, давление. Судно, широта, долгота, узлов. Конец связи.",
        "context_label": "Context for the translation",
        "context_hint": "Frequency and sideband, date and time, and what kind of station you think "
                        "it is: aircraft, ships, military, a weather broadcast. The language model "
                        "uses this when a word is unclear.",
        "context_placeholder": "Russian voice traffic on 8850 kHz USB, 11 December 2026 at 17:30 UTC, "
                               "sounds like aircraft and a ground station",
        "context_default": "Russian voice traffic of utility stations on shortwave SSB: aviation, "
                           "ships, military or a weather broadcast.",
        "drop_patterns": [
            r"Субтитры (сделал|создавал|делал|подогнал)",
            r"Редактор субтитров",
            r"Продолжение следует",
        ],
        "llm": {
            "label": "Translate into",
            "targets": ["en", "fi"],
            "live_model": SMALL,
            "live_hint": ("It is two-way radio traffic of a utility station in Russian: aircraft, ships, military, "
                          "or a weather broadcast for aircraft. 'Приём' at the end of a transmission means 'over'; "
                          "'понял' or 'принял' means 'roger'; 'я' before a name means 'this is'. A call sign or code "
                          "word is not translated: write it in Latin letters by its sound (Гранит is Granit) and "
                          "keep groups of digits exactly. 'Эшелон' is flight level; 'борт' with a number is an "
                          "aircraft called by that number. Weather values are written as figures with their units "
                          "(wind in degrees and m/s); cloud amounts: незначительная = few, рассеянная = scattered, "
                          "значительная = broken, сплошная = overcast. Write [?] for a line that makes no sense."),
            "default_on": True,
            "model": GEMMA,
            "thinking": False,
            "part_tokens": 1200,
            "headings": ["{target} translation"],
            "prompt": (
                "Context: {context}\n"
                "The text below is an automatic speech-recognition transcript of Russian radio speech "
                "on shortwave SSB. It is traffic of utility stations: aircraft and ground stations, "
                "ships and coast stations, military nets, or a weather broadcast for aircraft "
                "(VOLMET). The transmissions are short and formal, reception was noisy, and some "
                "words are misheard.\n\n"
                "Translate it into {target}, one line per line of the transcript. Mark unclear parts "
                "with [?]. Do not add anything that is not in the text.\n\n"
                "Conventions of this traffic:\n"
                "- Words of procedure are translated by their meaning: 'приём' at the end of a "
                "transmission is 'over'; 'понял', 'вас понял', 'принял' or 'принято' is 'roger'; 'как "
                "слышите' is 'how do you read'; 'на приёме' is 'standing by'; 'повторите' is 'say "
                "again'; 'подтвердите' is 'confirm'; 'конец связи' or 'до связи' is 'out'; 'я' before a "
                "name, as in 'я Гранит', is 'this is'.\n"
                "- Call signs and code words. A station is often called by a word, or by a word and a "
                "number, and a message may consist of groups of digits or letters. Do not translate "
                "such a word and do not guess what it stands for: write it in Latin letters by its "
                "sound ('Гранит' is Granit, 'Берёза 25' is Beryoza 25) and keep every group of digits "
                "exactly, in the same grouping.\n"
                "- Letters spelled with names. In call signs of ships and stations the names stand for "
                "Latin letters: Анна = A, Борис = B, Василий = W, Григорий = G, Дмитрий = D, Елена = E, "
                "Женя = V, Зинаида = Z, Иван = I, Иван краткий = J, Константин = K, Леонид = L, "
                "Михаил = M, Николай = N, Ольга = O, Павел = P, Роман = R, Семён = S, Татьяна = T, "
                "Ульяна = U, Фёдор = F, Харитон = H, Цапля = C, Щука = Q, мягкий знак = X, Еры = Y. When a "
                "run of such names and digits forms a call sign, write it in Latin letters and digits "
                "('Ульяна Борис Анна Фёдор' is UBAF). If you are not sure that it is a call sign, keep "
                "the names as they are.\n"
                "- Numbers are written as figures. Digits may be said as 'единица, двойка, тройка, "
                "четвёрка, пятёрка, шестёрка, семёрка, восьмёрка, девятка, ноль'; 'полсотни' is 50, so "
                "'полсотни два' is 52. Write times, frequencies, positions, heights, courses and speeds "
                "as figures with their units, as they are said.\n"
                "- Aviation. 'Борт' with a number is an aircraft called by that number ('борт 85123' "
                "is aircraft 85123); 'эшелон' is flight level; 'расчётное время' is estimated time; "
                "'взлёт разрешаю' is cleared for take-off and 'посадку разрешаю' cleared to land. "
                "Heights are often given in metres: keep the unit that is said.\n"
                "- Weather reports. Write each value as a figure with its unit: wind in degrees and "
                "metres per second ('ветер 240 градусов 5, порывы 9' is wind 240 degrees 5 m/s, gusts "
                "9 m/s), visibility in metres or kilometres, pressure with the unit that is said "
                "(гектопаскалей = hPa, миллиметров = mmHg). Cloud amounts: 'незначительная' is few, "
                "'рассеянная' scattered, 'значительная' broken, 'сплошная' overcast, followed by the "
                "height of the base ('нижняя граница'). 'Без изменений' or 'без существенных изменений' "
                "is no significant change, 'временами' is temporarily. Never fill in a value that "
                "would be usual or likely.\n"
                "- Ships. Names of ships are written in Latin letters by their sound, and places in "
                "their usual {target} form (Мурманск is Murmansk). 'Северной широты' and 'восточной "
                "долготы' are latitude north and longitude east; 'узлов' is knots. 'Баллов' counts on "
                "a scale: 'ветер 5 баллов' is wind force 5, 'море 3 балла' is sea state 3.\n\n"
                "If the text is clearly not Russian, or is so broken that it has no meaning, do not "
                "invent a translation: say so in one sentence under the heading, and translate only "
                "the parts that can be read.\n\n"
                "Plain text only: no bold marks, no tables, no numbering.\n\n"
                "Use exactly this heading on its own line: '## {target} translation'.\n\n"
                "{text}"
            ),
        },
    },
]

BY_ID = {p["id"]: p for p in PROFILES}


def grouped(methods=None):
    """The methods under their headings: a list of {"id", "name", "methods"}, empty groups left out.

    methods is a list of dictionaries with "id"; by default the methods themselves. The group of
    each is looked up by its id, so the lists the pages make from the methods can be passed too.
    """
    methods = PROFILES if methods is None else methods
    out = []
    for key, name in GROUPS:
        inside = [m for m in methods if BY_ID[m["id"]]["group"] == key]
        if inside:
            out.append({"id": key, "name": name, "methods": inside})
    return out


assert all(p["group"] in dict(GROUPS) for p in PROFILES), "a method has a group that GROUPS does not list"
DEFAULT = "fi_ssb"


def get(profile_id):
    return BY_ID.get(profile_id)
