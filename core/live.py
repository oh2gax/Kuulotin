"""Live transcription: the text follows the audio of a sound device a few seconds behind.

How it works:
  1. the capture hands over the audio in tenths of a second, as it is recorded
  2. the Cutter collects them into pieces that end at a pause, or at the quietest
     moment once a piece has grown long
  3. each piece is made 16 kHz mono by ffmpeg (with the method's audio filter) and
     sent to whisper-server, which keeps the model loaded on the graphics card
  4. the lines that come back are added to the job, with their times in the recording

whisper-server is part of whisper.cpp. It is started for one session and stopped
when the session ends, so that the graphics card is free for other jobs again.

Live translation (an experiment): a small language model, loaded by llama-server
into the part of the graphics card that Whisper leaves free, translates the lines
of each piece as soon as they are there. The English is stored with each line.
"""
import collections
import io
import json
import os
import queue
import re
import secrets
import shlex
import subprocess
import threading
import time
import urllib.error
import urllib.request
import wave

from core import languages, radio
from core.capture import CHUNK_FRAMES, RATE

CHUNK_S = CHUNK_FRAMES / float(RATE)        # 0.1 s
LANGUAGE_NAMES = languages.WHISPER_LANGUAGES
# A live session of a method that lets Whisper detect the language: the language is settled when
# this many pieces with speech in them were detected as the same one. From then on Whisper is told
# the language, so that a noisy piece cannot turn the text into another language.
LANGUAGE_VOTES = 2
SRT_TIME = re.compile(r"(\d+):(\d\d):(\d\d)[.,](\d{3})\s*-->\s*(\d+):(\d\d):(\d\d)[.,](\d{3})")
MAX_RESTARTS_IN_ROW = 3                     # of whisper-server, with no piece transcribed in between
# Lines of the server's log that say why it ended. When it crashes, ggml has a debugger print
# where, and the debugger's own closing line would otherwise be taken for the reason.
FATAL = re.compile(r"double free|corrupt|malloc\(\)|free\(\): |Segmentation|SIGSEGV|SIGABRT|Aborted|terminate called|"
                   r"Assertion|OutOfDeviceMemory|device lost|failed to allocate|std::bad_alloc", re.I)
NUMBERED = re.compile(r"^\s*(\d{1,2})\s*[.):]\s*(.+?)\s*$")
BLANK = re.compile(r"^\s*\[\s*BLANK_AUDIO\s*\]\s*$", re.I)


class LiveError(Exception):
    """The session cannot go on; the text is shown on the page."""


class GpuGone(LiveError):
    """Whisper was started again and found no graphics card, though it had one before."""


# ── cutting the stream into pieces ──────────────────────────
class Cutter:
    """Collects tenth-of-a-second chunks into pieces for Whisper.

    A piece ends
      - at a pause: the level has stayed near the noise floor for `pause_s`, after
        something louder was heard, and the piece is at least `min_s` long; or
      - when it reaches `max_s`: then it is cut at its quietest moment after `soft_s`,
        and the rest starts the next piece.

    The noise floor is measured from the last 30 seconds, so the rule does not
    depend on how loud the input is. On a band where the receiver's gain control
    fills every pause with noise, only the second rule ends pieces.
    """

    def __init__(self, min_s=4.0, soft_s=9.0, max_s=15.0, pause_s=0.6):
        n = lambda s: max(1, int(round(s / CHUNK_S)))
        self.min_n, self.soft_n, self.max_n, self.pause_n = n(min_s), n(soft_s), n(max_s), n(pause_s)
        self.soft_n = min(self.soft_n, self.max_n - 1)
        self.chunks = []                    # (bytes, level) of the piece being collected
        self.first = 0                      # number of the first of them, counted from the start
        self.recent = collections.deque(maxlen=int(30 / CHUNK_S))
        self.floor = None

    def _piece(self, count, why):
        part, self.chunks = self.chunks[:count], self.chunks[count:]
        piece = {"data": b"".join(c[0] for c in part), "t0": self.first * CHUNK_S,
                 "seconds": len(part) * CHUNK_S, "why": why}
        self.first += len(part)
        return piece

    def feed(self, data, level):
        """Add one chunk; returns a finished piece or None."""
        self.chunks.append((data, level))
        self.recent.append(level)
        if len(self.recent) >= 20 and len(self.recent) % 5 == 0:
            ordered = sorted(self.recent)
            self.floor = max(ordered[len(ordered) // 10], 1.0)
        n = len(self.chunks)
        if self.floor is not None and n >= self.min_n:
            quiet_at = self.floor * 1.6
            run = 0
            for _, lvl in reversed(self.chunks):
                if lvl > quiet_at:
                    break
                run += 1
            if run >= self.pause_n and run < n:
                heard = any(lvl >= self.floor * 2.5 for _, lvl in self.chunks[:n - run])
                if heard:
                    return self._piece(n - run // 2, "pause")
        if n >= self.max_n:
            best, best_level = n, None
            for i in range(self.soft_n, n):
                around = [lvl for _, lvl in self.chunks[max(0, i - 1):i + 2]]
                mean = sum(around) / len(around)
                if best_level is None or mean < best_level:
                    best, best_level = i + 1, mean
            return self._piece(best, "length")
        return None

    def flush(self):
        """The rest, when the recording has ended."""
        return self._piece(len(self.chunks), "end") if self.chunks else None


# ── whisper-server ─────────────────────────────────────────
def server_command(cfg, s, model_path, vad_path):
    cmd = [cfg.whisper_server, "-m", model_path, "-l", s["language"], "-mc", str(s["max_context"]),
           "--vad", "-vm", vad_path,
           "-vt", "%.2f" % s["vad_threshold"],
           "-vmsd", str(s["vad_max_speech_s"]),
           "-vsd", str(s["vad_min_silence_ms"]),
           "-vp", str(s["vad_speech_pad_ms"]),
           "--host", "127.0.0.1", "--port", str(cfg.live_port)]
    return cmd


def _multipart(fields, wav_bytes):
    boundary = "----kuulotin" + secrets.token_hex(12)
    out = []
    for key, value in fields.items():
        out.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
                    % (boundary, key, value)).encode("utf-8"))
    out.append(('--%s\r\nContent-Disposition: form-data; name="file"; filename="piece.wav"\r\n'
                'Content-Type: audio/wav\r\n\r\n' % boundary).encode("utf-8"))
    out.append(wav_bytes)
    out.append(("\r\n--%s--\r\n" % boundary).encode("utf-8"))
    return b"".join(out), "multipart/form-data; boundary=%s" % boundary


class WhisperServer:
    """One whisper-server process: started, asked piece by piece, stopped."""

    def __init__(self, cfg, settings, model_path, vad_path, log_path):
        self.cfg = cfg
        self.s = settings
        self.cmd = server_command(cfg, settings, model_path, vad_path)
        self.log_path = log_path
        self.url = "http://127.0.0.1:%d" % cfg.live_port
        self.proc = None
        self.log = None
        self.language = settings["language"]    # "auto" until a live session has settled it
        self.detected = None                    # what the last piece was detected as, if it was asked

    def _log_size(self):
        try:
            return os.path.getsize(self.log_path)
        except OSError:
            return 0

    def _log_from(self, position):
        try:
            with open(self.log_path, "rb") as f:
                f.seek(position)
                return f.read().decode("utf-8", errors="replace")
        except OSError:
            return ""

    def command_text(self):
        return " ".join(shlex.quote(c) for c in self.cmd)

    def _log_tail(self, lines=10):
        try:
            with open(self.log_path, encoding="utf-8", errors="replace") as f:
                return "".join(f.readlines()[-lines:]).strip()
        except OSError:
            return ""

    def crash_line(self):
        """The line of the log that best says why the server ended."""
        try:
            with open(self.log_path, encoding="utf-8", errors="replace") as f:
                lines = [x.strip() for x in f.readlines()[-400:] if x.strip()]
        except OSError:
            return ""
        for line in reversed(lines):
            if "started again by Kuulotin" in line:
                break
            if FATAL.search(line):
                return line[-200:]
        return lines[-1][-200:] if lines else ""

    def _log_since_start(self):
        try:
            with open(self.log_path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            return ""
        return text.rsplit("started again by Kuulotin", 1)[-1]

    def gpu_state(self):
        """'gpu', 'cpu' or '' (cannot tell), from what the server wrote when it loaded the model."""
        text = self._log_since_start()
        if re.search(r"whisper_backend_init_gpu: using \S+ backend", text):
            return "gpu"
        if "No devices found" in text or "no GPU found" in text:
            return "cpu"
        return ""

    def device_lost(self):
        """The graphics card dropped out under the running server (Vulkan: device lost)."""
        return "device lost" in self._log_since_start()

    def wait_dead(self, seconds):
        """True if the process has ended, or ends within `seconds`.

        A crashing server closes its connection a moment before the process is gone
        (longer when a debugger prints where it crashed), so 'is it alive' asked at
        once can still say yes.
        """
        end = time.time() + seconds
        while time.time() < end:
            if not self.alive():
                return True
            time.sleep(0.1)
        return not self.alive()

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, timeout=180, again=False):
        # On a restart the log is added to, so that what the stopped server said last is kept.
        self.log = open(self.log_path, "a" if again else "w", encoding="utf-8")
        if again:
            self.log.write("\n--- whisper-server is started again by Kuulotin ---\n")
            self.log.flush()
        try:
            self.proc = subprocess.Popen(self.cmd, stdout=self.log, stderr=subprocess.STDOUT,
                                         cwd=self.cfg.whisper_dir)
        except OSError as exc:
            raise LiveError("whisper-server could not be started: %s" % exc)
        end = time.time() + timeout
        while time.time() < end:
            if not self.alive():
                tail = self._log_tail()
                hint = ""
                if "OutOfDeviceMemory" in tail or "failed to allocate" in tail:
                    hint = "The graphics card was full. Check with nvidia-smi what holds its memory.\n"
                elif "bind" in tail.lower() or "address already in use" in tail.lower():
                    hint = ("Port %d is taken, perhaps by a whisper-server left running. "
                            "End it, or set another port under [live] in config.ini.\n" % self.cfg.live_port)
                raise LiveError("whisper-server stopped while starting.\n%s%s" % (hint, tail[-900:]))
            try:
                with urllib.request.urlopen(self.url + "/health", timeout=2) as r:
                    if r.status == 200:
                        return
            except urllib.error.HTTPError as exc:
                if exc.code == 404:          # an older build without /health: it answers, so it is up
                    return
            except (OSError, ValueError):
                pass
            time.sleep(0.5)
        self.stop()
        raise LiveError("whisper-server did not get ready within %d seconds.\n%s" % (timeout, self._log_tail()))

    def warm_up(self):
        """The first request after loading is several times slower than the rest; get it over with.

        A second of silence, sent without the speech detection so that it really goes
        through the model. What comes back is not used.
        """
        try:
            # Silence has no language: one is named, so that nothing is detected from it.
            self.transcribe(silent_wav(), vad=False, timeout=120,
                            language="en" if self.language == languages.AUTO else None)
        except LiveError:
            if not self.alive():
                raise

    def transcribe(self, wav_bytes, vad=True, timeout=300, language=None):
        """One piece of 16 kHz mono WAV -> [(start_s, end_s, text)].

        With the language "auto" Whisper detects it for this piece and says so in its log;
        self.detected then holds what it found.
        """
        language = language or self.language
        self.detected = None
        log_at = self._log_size() if language == languages.AUTO else None
        # The answer is asked for as subtitles: lines with their times and nothing more. The
        # richer formats make the server work out a time for every word, which is not needed here.
        # vad is sent with every request: some builds keep a setting from one request to the next.
        fields = {"response_format": "srt", "language": language,
                  "token_timestamps": "false", "vad": "true" if vad else "false"}
        if self.s.get("prompt"):
            fields["prompt"] = self.s["prompt"]
        body, ctype = _multipart(fields, wav_bytes)
        req = urllib.request.Request(self.url + "/inference", data=body, headers={"Content-Type": ctype})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                said = r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            said = exc.read().decode("utf-8", errors="replace")[:300]
            raise LiveError("whisper-server could not process a piece (HTTP %d): %s" % (exc.code, said))
        except (OSError, ValueError) as exc:
            raise LiveError("whisper-server did not answer a piece: %s" % exc)
        if said.lstrip().startswith("{"):       # an error comes as JSON whatever format was asked for
            try:
                data = json.loads(said)
            except ValueError:
                data = {}
            if data.get("error"):
                raise LiveError("whisper-server: %s" % data["error"])
        if log_at is not None:
            found = languages.detections(self._log_from(log_at))
            self.detected = found[-1] if found else None
        return read_srt(said)

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=8)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    self.proc.kill()
                except OSError:
                    pass
        if self.log:
            try:
                self.log.close()
            except OSError:
                pass
            self.log = None


def read_srt(text):
    """Subtitle text -> [(start_s, end_s, text)]."""
    out = []
    for block in text.replace("\r", "").strip().split("\n\n"):
        lines = block.split("\n")
        for i, line in enumerate(lines):
            m = SRT_TIME.search(line)
            if m:
                g = [int(x) for x in m.groups()]
                start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0
                end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0
                said = " ".join(x.strip() for x in lines[i + 1:]).strip()
                if said:
                    out.append((start, end, said))
                break
    return out


# ── audio of one piece ─────────────────────────────────────
def silent_wav(seconds=1.0):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(bytes(int(16000 * seconds) * 2))
    return buf.getvalue()


def piece_to_wav(cfg, data, channels, audio_filter):
    """A piece as recorded (48 kHz, one or two channels) -> 16 kHz mono WAV bytes."""
    cmd = [cfg.ffmpeg, "-loglevel", "error", "-f", "s16le", "-ar", str(RATE), "-ac", str(channels), "-i", "pipe:0"]
    if audio_filter:
        cmd += ["-af", audio_filter]
    cmd += ["-ar", "16000", "-ac", "1", "-f", "s16le", "pipe:1"]
    try:
        r = subprocess.run(cmd, input=data, capture_output=True, timeout=120)
    except FileNotFoundError:
        raise LiveError("ffmpeg was not found. Install it with: sudo apt install ffmpeg")
    except subprocess.TimeoutExpired:
        raise LiveError("ffmpeg did not finish a piece within two minutes.")
    if r.returncode != 0:
        raise LiveError("ffmpeg could not convert a piece.\n" + r.stderr.decode("utf-8", "replace")[-400:])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(r.stdout)
    return buf.getvalue()


# ── live translation ───────────────────────────────────────
def llama_chat(cfg, model, prompt, timeout=120, max_tokens=500):
    """One short request to llama-server, without reasoning. Returns the answer text."""
    body = {"model": model, "stream": False, "max_tokens": max_tokens, "temperature": 0.2,
            "messages": [{"role": "user", "content": prompt}],
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(cfg.llama_url + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        raise LiveError("llama-server refused the request (HTTP %d). Is the model '%s' downloaded?\n%s"
                        % (exc.code, model, exc.read().decode("utf-8", errors="replace")[:300]))
    except (OSError, ValueError) as exc:
        raise LiveError("llama-server did not answer: %s" % exc)
    if isinstance(data, dict) and data.get("error"):
        err = data["error"]
        raise LiveError("llama-server reported an error: %s" % (err.get("message") if isinstance(err, dict) else err))
    try:
        return (data["choices"][0]["message"].get("content") or "").strip()
    except (KeyError, IndexError, TypeError, AttributeError):
        raise LiveError("llama-server gave an answer this program cannot read.")


def translation_prompt(language, hint, context, earlier, lines, target="English", received=True):
    """The request for a few lines: numbered in, numbered out.

    received=False: the lines are those of a finished transcript, not of a session that is running.
    """
    name = languages.name(language)
    parts = ["You translate %s radio speech into %s, a few lines at a time, while it is being received." % (name, target)
             if received else
             "You translate a transcript of %s radio speech into %s, a few lines at a time." % (name, target),
             "The text comes from speech recognition of a radio signal and can contain wrong words. "
             "Translate the most plausible meaning. Do not explain, do not comment."]
    if hint:
        parts.append(hint)
    if context:
        parts.append("About the recording: %s" % context)
    if earlier:
        parts.append("Earlier lines, for context only (do not translate them again):\n" + "\n".join(earlier))
    parts.append("Translate these lines into %s. Answer with the same numbers, one %s line for each, nothing else:\n" % (target, target)
                 + "\n".join("%d. %s" % (i + 1, t) for i, t in enumerate(lines)))
    return "\n\n".join(parts)


def read_translation(answer, count):
    """The model's numbered answer -> a list of `count` texts ('' where nothing came)."""
    out = [""] * count
    plain = [x.strip() for x in answer.splitlines() if x.strip()]
    hits = 0
    for line in plain:
        m = NUMBERED.match(line)
        if m and 1 <= int(m.group(1)) <= count and not out[int(m.group(1)) - 1]:
            out[int(m.group(1)) - 1] = m.group(2)
            hits += 1
    if hits == 0 and plain:
        if len(plain) == count:              # the right number of lines, only without numbers
            return plain
        out[0] = " ".join(plain)             # one block for all lines: shown under the first
    return out


# ── one session ────────────────────────────────────────────
class LiveSession:
    """Connects the capture, the cutter and whisper-server for one job."""

    def __init__(self, cfg, store, job, server, channels):
        self.cfg, self.store, self.job, self.server = cfg, store, job, server
        self.channels = channels
        self.cutter = Cutter(max_s=cfg.live_piece_max_s)
        self.pieces = queue.Queue()
        self.ended = threading.Event()      # the recording has ended
        self.result = None                  # (seconds, error, discarded, info) from the capture
        self.patterns = [re.compile(p) for p in job["settings"].get("drop_patterns", [])]
        self.count = 0
        self.failed = 0
        self.restarts = 0                   # of whisper-server, in the whole session
        self.restarts_in_row = 0
        self.had_gpu = False                # set by the pipeline after the first start
        self.gpu_gone_at = None             # seconds into the recording at which the card was lost
        self.keep_audio = True              # False: the audio is not stored (set by the pipeline)
        self.votes = {}                     # language code -> probabilities, while Whisper detects it
        self.settled = None                 # the language the session has settled on
        self.stop_capture = None            # ends the listening (set by the pipeline)
        # A session that listens on after it had ended (set by the pipeline): the seconds of the
        # session before this part, which the times of the new lines are counted from, and the
        # pause before it, noted with the first new line.
        self.offset = 0.0
        self.pause = None
        # live translation
        s = job["settings"]
        self.tr_on = bool(s.get("live_translate"))
        self.tr_model = s.get("live_llm_model", "")
        self.tr_hint = s.get("live_hint", "")
        self.tr_queue = queue.Queue()       # lists of line numbers (positions in job["segments"])
        self.tr_failed = 0
        self.tr_thread = None

    # called by the capture's reader thread: must be quick
    def feed(self, data, level):
        piece = self.cutter.feed(data, level)
        if piece:
            self.pieces.put(piece)

    def on_done(self, job_id, seconds, error, discarded, info):
        last = self.cutter.flush()
        if last and not discarded:
            self.pieces.put(last)
        self.result = (seconds, error, discarded, info)
        self.ended.set()

    def _note(self, **fields):
        with self.store.lock:
            self.job["steps"]["live"].update(fields)

    def _transcribe(self, piece, vad=True):
        if piece["seconds"] < 0.5:
            return
        wav = piece_to_wav(self.cfg, piece["data"], self.channels, self.job["settings"]["audio_filter"])
        t_ask = time.time()
        lines = self.server.transcribe(wav, vad=vad)
        took = time.time() - t_ask
        if self.server.detected and any(not BLANK.match(text) for _s, _e, text in lines):
            self._vote(self.server.detected)
        added = []
        with self.store.lock:
            for start, end, text in lines:
                at = self.offset + piece["t0"]
                seg = {"t0": round(at + start, 2), "t1": round(at + max(end, start), 2), "text": text}
                if BLANK.match(text):
                    continue
                if any(p.search(text) for p in self.patterns):
                    self.job["removed"].append(seg)
                else:
                    if self.pause is not None:
                        seg["pause"] = self.pause           # the first line after the session was continued
                        self.pause = None
                    added.append(len(self.job["segments"]))
                    self.job["segments"].append(seg)
        if added and self.tr_on:
            self.tr_queue.put(added)
        with self.store.lock:
            self.count += 1
            self.job["steps"]["live"].update(
                pieces=self.count, lines=len(self.job["segments"]), waiting=self.pieces.qsize(),
                last_piece_s=round(piece["seconds"], 1), last_took_s=round(took, 1))

    # ── the language, when Whisper is left to detect it ────
    def _vote(self, found):
        """Count what a piece with speech was detected as; settle on a language detected often enough."""
        votes = self.votes.setdefault(found["code"], [])
        votes.append(found["p"] or 0.0)
        if len(votes) >= LANGUAGE_VOTES:
            self.settled = dict(found, p=round(sum(votes) / len(votes), 2), pieces=len(votes), settled=True)
            self.server.language = found["code"]        # from now on Whisper is told the language
        self.store.update(self.job, detected=self.language_heard())

    def detect_again(self):
        """Forget the language heard so far: the next pieces are detected afresh and vote anew."""
        self.votes = {}
        self.settled = None
        self.server.language = languages.AUTO
        self.store.update(self.job, detected=None)

    def language_heard(self):
        """The language settled on, or the one detected most often so far; None if none was."""
        if self.settled:
            return self.settled
        if not self.votes:
            return None
        code, votes = max(self.votes.items(), key=lambda kv: (len(kv[1]), sum(kv[1])))
        return {"code": code, "name": languages.name(code, code), "p": round(sum(votes) / len(votes), 2),
                "pieces": len(votes), "settled": False}

    # ── live translation: its own thread, so that the transcript never waits for it ──
    def tr_stop(self, why):
        """Give up live translation for the rest of the session; the transcript goes on."""
        self.tr_on = False
        self._note(tr_on=False, tr_note=why)

    def tr_warm_up(self):
        """Have llama-server load the small model now, into the memory Whisper has left free."""
        llama_chat(self.cfg, self.tr_model, "Answer with the single word: ready", timeout=600, max_tokens=8)

    def _translate(self, numbers):
        segs = self.job["segments"]
        with self.store.lock:
            lines = [segs[i]["text"] for i in numbers]
            earlier = [segs[i]["text"] for i in range(max(0, numbers[0] - 4), numbers[0])]
        t_ask = time.time()
        answer = llama_chat(self.cfg, self.tr_model,
                            translation_prompt(languages.spoken(self.job)[0], self.tr_hint,
                                               radio.told_context(self.job, "context_given"), earlier, lines,
                                               self.job["settings"].get("live_target_name")
                                               or self.job["settings"].get("target_name", "English")))
        english = read_translation(answer, len(lines))
        with self.store.lock:
            for i, text in zip(numbers, english):
                if text:
                    segs[i]["en"] = text
            st = self.job["steps"]["live"]
            st.update(tr_done=st.get("tr_done", 0) + len(numbers), tr_waiting=self.tr_queue.qsize(),
                      tr_last_s=round(time.time() - t_ask, 1))

    def _translator(self):
        while True:
            numbers = self.tr_queue.get()
            if numbers is None:
                return
            # When the model has fallen behind, the waiting lines go into one request (twelve at most).
            while len(numbers) < 12:
                try:
                    more = self.tr_queue.get_nowait()
                except queue.Empty:
                    break
                if more is None:
                    self.tr_queue.put(None)
                    break
                numbers = numbers + more
            if not self.tr_on or (self.result and self.result[2]):
                continue
            try:
                self._translate(numbers)
                self.tr_failed = 0
            except LiveError as exc:
                self.tr_failed += 1
                if self.tr_failed >= 3:
                    self.tr_stop("Live translation stopped after three failed requests. %s" % str(exc).split("\n")[0])

    def run(self):
        """Transcribe pieces until the recording has ended and none is left. Runs in the worker."""
        if self.tr_on:
            self.tr_thread = threading.Thread(target=self._translator, name="live-translate", daemon=True)
            self.tr_thread.start()
        try:
            return self._run()
        finally:
            if self.tr_thread:
                # The lines still waiting are translated before the session is closed.
                self._note(note="Finishing the translation" if self.tr_on and not self.tr_queue.empty() else "")
                self.tr_queue.put(None)
                self.tr_thread.join(timeout=300)
                self._note(note="", tr_waiting=0)

    # ── when a piece fails ─────────────────────────────────
    def _gap(self, t0, t1):
        """A stretch of the recording that got no text. Never left out silently."""
        t0, t1 = t0 + self.offset, t1 + self.offset
        with self.store.lock:
            gaps = self.job.setdefault("live_gaps", [])
            if gaps and abs(gaps[-1]["t1"] - t0) < 0.2:
                gaps[-1]["t1"] = round(t1, 1)          # joins the gap before it
            else:
                gaps.append({"t0": round(t0, 1), "t1": round(t1, 1)})

    def _restart(self):
        """Start whisper-server again. Raises GpuGone if the graphics card is not there any more."""
        self.restarts += 1
        self.restarts_in_row += 1
        if self.restarts_in_row > MAX_RESTARTS_IN_ROW:
            raise LiveError("whisper-server stopped %d times in a row during the session; given up.\n%s"
                            % (self.restarts_in_row, self.server._log_tail(6)))
        lost = self.server.device_lost()
        with self.store.lock:
            st = self.job["steps"]["live"]
            st.update(note="Whisper stopped; starting it again", restarts=self.restarts,
                      last_crash=self.server.crash_line())
        self.server.stop()
        self.server.start(again=True)
        if self.had_gpu and self.server.gpu_state() == "cpu":
            self.server.stop()
            raise GpuGone("The graphics card dropped out%s. Started again, Whisper found no graphics card."
                          % (" (Vulkan: device lost)" if lost else ""))
        self.server.warm_up()
        self._note(note="")

    def _failed(self, piece):
        """A piece came back with an error. Find out what is wrong and save what can be saved."""
        if not (self.server.wait_dead(4.0) or self.server.device_lost()):
            # The server lives and the card is there: once more, then give the piece up.
            try:
                self._transcribe(piece)
                return
            except LiveError:
                if not (self.server.wait_dead(4.0) or self.server.device_lost()):
                    self.failed += 1
                    self._gap(piece["t0"], piece["t0"] + piece["seconds"])
                    if self.failed >= 5:
                        raise
                    return
        # The server is gone, or its graphics card is: start it again and send the piece once
        # more, without the speech detection (the first stop seen came right after it).
        self._restart()
        try:
            self._transcribe(piece, vad=False)
            return
        except LiveError:
            self._gap(piece["t0"], piece["t0"] + piece["seconds"])
            if self.server.wait_dead(4.0) or self.server.device_lost():
                self._restart()

    def _give_up_transcribing(self, piece, why):
        """The graphics card is gone. The recording goes on to its end; the text stops here."""
        self.gpu_gone_at = piece["t0"] if piece else self.cutter.first * CHUNK_S
        self.tr_stop("Live translation stopped with the graphics card.") if self.tr_on else None
        self._note(note="No graphics card: recording only" if self.keep_audio else "No graphics card: the session ends",
                   gpu_gone_at=round(self.offset + self.gpu_gone_at, 1), gpu_gone=str(why))
        if not self.keep_audio and self.stop_capture:
            self.stop_capture()             # nothing is recorded, so there is nothing to go on for

    def _run(self):
        last_save = time.time()
        while True:
            try:
                piece = self.pieces.get(timeout=0.3)
            except queue.Empty:
                if self.ended.is_set():
                    break
                if self.gpu_gone_at is None and not self.server.alive():
                    try:
                        self._restart()
                    except GpuGone as exc:
                        self._give_up_transcribing(None, exc)
                continue
            if self.result and self.result[2]:          # thrown away: nothing more to do
                continue
            if self.gpu_gone_at is not None:            # only recording now
                continue
            try:
                self._transcribe(piece)
                self.failed = 0
                self.restarts_in_row = 0
            except LiveError:
                try:
                    self._failed(piece)
                except GpuGone as exc:
                    self._give_up_transcribing(piece, exc)
            self._note(waiting=self.pieces.qsize())
            if time.time() - last_save > 10:
                self.store.save(self.job)
                last_save = time.time()
        if self.gpu_gone_at is not None and self.result:
            self._gap(self.gpu_gone_at, self.result[0])  # from there to the end of the recording
        return self.result


def write_srt(path, segs):
    def stamp(t):
        ms = int(round(t * 1000))
        return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)
    with open(path, "w", encoding="utf-8") as f:
        for i, seg in enumerate(segs, 1):
            f.write("%d\n%s --> %s\n%s\n\n" % (i, stamp(seg["t0"]), stamp(seg["t1"]), seg["text"]))
