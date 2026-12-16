"""Sound devices: listen to an input of this machine and record from it.

The audio is read through ALSA's `arecord` (package alsa-utils), 48 kHz,
16 bit, two channels, as a plain stream. This module measures the level of
that stream and, while a recording runs, writes it to a WAV file.

One device is read at a time. Two uses share the same reader:

    listening   the start page shows the level so the input can be adjusted;
                it ends by itself when the page stops asking
    recording   the stream is also written to the WAV file of a job; a live
                transcription gets the same audio handed over as it arrives

While the reader runs, the audio can also be played to an output of the machine, so
that what Kuulotin hears can be heard on a speaker (monitoring). It goes to `aplay`,
or, on a card that can do it, the card passes its input to its own output directly.
"""
import array
import collections
import json
import math
import operator
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import wave

RATE = 48000
CHANNELS = 2
CHUNK_FRAMES = RATE // 10                 # the level is measured ten times a second
CHUNK_BYTES = CHUNK_FRAMES * CHANNELS * 2
FLOOR_DB = -90.0
CLIP_AT = 32700                           # a sample this close to full scale counts as clipped
HOLD_S = 3.0                              # how long the meter remembers the highest peak
IDLE_S = 6.0                              # listening ends when nobody has asked for this long
KEEP_OPEN_S = 300.0                       # ... unless a live session is on its way: it is waited for this long
# ... or unless the input is monitored and a page of Kuulotin is open somewhere: every page says
# so when it asks for the state of things. A browser lets a tab that is not looked at ask only
# once a minute, so the reading is kept for longer than that after each time.
MONITOR_KEEP_S = 90.0
MIN_LEFT_S = 5          # a recording cannot be shortened to end sooner than this from now

DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{1,32}:\d{1,2}$")
LAST_KEY = "(last used)"         # in mixer.json: the card a recording was made from last
CARD_LINE_RE = re.compile(r"^card (\d+): (\S+) \[(.*?)\], device (\d+): (.*?) \[(.*?)\]")
CHANNEL_CHOICES = ("both", "left", "right")


# ── the mixer of a sound card: which socket is recorded, and how loud ──
MIXER_BLOCK = re.compile(r"^Simple mixer control '(.+?)',(\d+)\s*$")
CAPTURE_VALUE = re.compile(r"Capture (\d+) \[(\d+)%\](?: \[(-?[\d.]+)dB\])?(?: \[(on|off)\])?")


PLAYBACK_VALUE = re.compile(r"Playback (\d+) \[(\d+)%\](?: \[(-?[\d.]+)dB\])?(?: \[(on|off)\])?")
# The output volume of a card, by the names cards give it, in the order they are looked for.
OUTPUT_CONTROLS = ("Speaker", "Headphone", "PCM", "Master", "Line Out", "Front")
DIRECT = "direct"                         # monitoring: the card passes its input to its own output
MONITOR_QUEUE = 4                         # tenths of a second waiting for aplay; older audio is dropped
MONITOR_BUFFER_US = 300000                # aplay's buffer: the delay of what is heard


def parse_amixer(text):
    """What `amixer -c <card>` prints -> the controls that matter for recording.

    Returns {"source": {"control", "items", "current"} or None,
             "gains": {name: {"value", "min", "max", "db", "on", "switch"}},
             "playback": {name: {"pct", "on", "switch", "volume"}}}.
    Cards differ a great deal; whatever is not understood is left out.
    """
    blocks, name = {}, None
    for line in text.splitlines():
        m = MIXER_BLOCK.match(line)
        if m:
            name = m.group(1) if m.group(2) == "0" else "%s,%s" % (m.group(1), m.group(2))
            blocks[name] = []
        elif name is not None:
            blocks[name].append(line.strip())
    source, gains, playback = None, {}, {}
    for name, lines in blocks.items():
        caps = next((x.split(":", 1)[1].split() for x in lines if x.startswith("Capabilities:")), [])
        played = next((PLAYBACK_VALUE.search(x) for x in lines if PLAYBACK_VALUE.search(x)), None)
        if played and ("pvolume" in caps or "pvolume-joined" in caps or "pswitch" in caps or "pswitch-joined" in caps):
            playback[name] = {"pct": int(played.group(2)), "on": played.group(4) != "off",
                              "switch": "pswitch" in caps or "pswitch-joined" in caps,
                              "volume": "pvolume" in caps or "pvolume-joined" in caps}
        if "enum" in caps or "cenum" in caps:
            items = next((re.findall(r"'([^']*)'", x) for x in lines if x.startswith("Items:")), [])
            current = next((re.findall(r"'([^']*)'", x) for x in lines if x.startswith("Item0:")), [])
            if items and current and re.search(r"capture source|input source", name, re.I) and source is None:
                source = {"control": name, "items": items, "current": current[0]}
        elif "cvolume" in caps or "cvolume-joined" in caps:
            limits = next((re.search(r"Capture (\d+) - (\d+)", x) for x in lines if x.startswith("Limits:")), None)
            value = next((CAPTURE_VALUE.search(x) for x in lines if CAPTURE_VALUE.search(x)), None)
            if limits and value:
                gains[name] = {"value": int(value.group(1)), "min": int(limits.group(1)), "max": int(limits.group(2)),
                               "db": float(value.group(3)) if value.group(3) else None,
                               "on": value.group(4) != "off",
                               "switch": "cswitch" in caps or "cswitch-joined" in caps}
    return {"source": source, "gains": gains, "playback": playback}


def output_control(parsed):
    """The control that sets how loud a card plays, or None."""
    return next((n for n in OUTPUT_CONTROLS if parsed["playback"].get(n, {}).get("volume")), None)


def direct_control(parsed):
    """The control with which a card passes the input in use to its own output, or None."""
    source = parsed["source"]["current"] if parsed["source"] else None
    names = [source] if source else [n for n in parsed["playback"] if n in parsed["gains"]]
    return next((n for n in names if parsed["playback"].get(n, {}).get("switch")), None)


def to_db(sample_value):
    """A sample value (0 to 32768) as dB below full scale."""
    if sample_value < 1:
        return FLOOR_DB
    return max(FLOOR_DB, round(20.0 * math.log10(sample_value / 32768.0), 1))


class _Recording:
    def __init__(self, job_id, path, channel, max_seconds, on_done, on_audio=None):
        self.on_audio = on_audio          # called with (bytes as written, level) for every tenth of a second
        self.job_id = job_id
        self.path = path
        self.channel = channel if channel in CHANNEL_CHOICES else "both"
        self.max_frames = int(max_seconds * RATE) if max_seconds else 0
        self.limit_s = max_seconds or 0
        self.on_done = on_done
        self.frames = 0
        self.peak = [0, 0]                # highest sample of the whole recording, left and right
        self.clipped = 0                  # tenths of a second that touched full scale
        self.stop = None                  # None, "keep" or "discard"
        self.wav = None                   # no path: the audio is passed on (on_audio) and not stored
        if path:
            self.wav = wave.open(path, "wb")
            self.wav.setnchannels(2 if self.channel == "both" else 1)
            self.wav.setsampwidth(2)
            self.wav.setframerate(RATE)


class _Monitor:
    """One running aplay, fed with the audio as it is read, so that it can be heard."""

    def __init__(self, aplay, output):
        self.output = output
        self.error = ""
        self.stopped = False
        self.started = time.time()
        self.queue = collections.deque(maxlen=MONITOR_QUEUE)
        self.wake = threading.Event()
        self.proc = subprocess.Popen(
            [aplay, "-q", "-D", output["alsa"], "-f", "S16_LE", "-r", str(RATE), "-c", str(CHANNELS),
             "-t", "raw", "-B", str(MONITOR_BUFFER_US)],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            env=dict(os.environ, LC_ALL="C"))
        self.said = collections.deque(maxlen=6)
        threading.Thread(target=self._write, name="monitor", daemon=True).start()
        threading.Thread(target=self._listen, name="monitor-err", daemon=True).start()

    def feed(self, data):
        """Called by the reader. Never waits: if aplay is behind, the oldest audio is dropped."""
        self.queue.append(data)
        self.wake.set()

    def alive(self):
        return not self.stopped and self.proc.poll() is None

    def _write(self):
        try:
            while not self.stopped:
                self.wake.wait(1.0)
                self.wake.clear()
                while self.queue:
                    self.proc.stdin.write(self.queue.popleft())
                self.proc.stdin.flush()
        except (OSError, ValueError):
            pass
        if not self.stopped:                  # aplay ended by itself: say why
            time.sleep(0.1)
            self.error = ("The output %s could not be played to. %s"
                          % (self.output["label"], " ".join(self.said)[-300:])).strip()

    def _listen(self):
        try:
            for line in self.proc.stderr:
                text = line.decode("utf-8", errors="replace").strip()
                if text and "underrun" not in text:
                    self.said.append(text)
        except (OSError, ValueError):
            pass

    def stop(self):
        self.stopped = True
        self.wake.set()
        try:
            self.proc.terminate()
            self.proc.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            try:
                self.proc.kill()
            except OSError:
                pass


class _Session:
    """One running arecord and what is known about its stream."""

    def __init__(self, device, proc):
        self.device = device
        self.proc = proc
        self.last_asked = time.time()
        self.asked_by = ""                # the page that listens (pages choose their own name)
        self.peak = [0, 0]
        self.rms = [0.0, 0.0]
        self.history = collections.deque(maxlen=int(HOLD_S * RATE / CHUNK_FRAMES))
        self.clip_time = 0.0
        self.chunks = 0
        self.stderr_tail = ""
        self.rec = None
        self.monitor = None               # the aplay that makes this stream audible, if asked for
        self.thread = None
        self.closing = False              # the program itself asked arecord to stop
        self.hold_until = 0.0             # kept open until then although nobody asks (see Capture.hold)
        self.heard_until = 0.0            # ... and until then while it is monitored (see Capture.heard)
        self.leaving = False              # the reader has decided to end: nothing new may be attached
        self.ended = False

    def usable(self):
        """Still reading, and going to stay: a recording can be attached to it."""
        return not self.ended and not self.leaving


class Capture:
    def __init__(self, arecord="arecord", max_record_min=120, state_dir=None, amixer="amixer", aplay="aplay"):
        self.amixer = amixer
        self.aplay = aplay
        self.mixer_file = os.path.join(state_dir, "mixer.json") if state_dir else None
        self.monitor_file = os.path.join(state_dir, "monitor.json") if state_dir else None
        self.monitor = {"on": False, "output": "", "volume": None, "direct": None}
        self.monitor_error = ""
        self._outputs = {"at": 0.0, "list": []}
        try:
            with open(self.monitor_file, encoding="utf-8") as f:
                self.monitor.update({k: v for k, v in json.load(f).items() if k in self.monitor})
        except (OSError, ValueError, TypeError):
            pass
        self._input_check = None             # (time, result) of the last look for the sidebar
        self.mixer_notes = {}                # card -> (time, what Kuulotin changed back)
        self.arecord = arecord
        self.max_record_s = max(1, int(max_record_min)) * 60
        self.lock = threading.RLock()
        self.sess = None
        self.last_error = ""
        self.failed_at = 0.0
        self._devices = {"at": 0.0, "list": []}

    # ── what is there ──────────────────────────────────────
    def available(self):
        return shutil.which(self.arecord) is not None

    def _listed(self, program):
        """The devices `arecord -l` or `aplay -l` lists."""
        found = []
        try:
            r = subprocess.run([program, "-l"], capture_output=True, text=True, errors="replace",
                               timeout=5, env=dict(os.environ, LC_ALL="C"))
            for line in r.stdout.splitlines():
                m = CARD_LINE_RE.match(line.strip())
                if not m:
                    continue
                card_no, card_id, card_name, dev_no, _dev_id, dev_name = m.groups()
                dev_id = "%s:%s" % (card_id, dev_no)
                if not DEVICE_ID_RE.match(dev_id):
                    continue
                label = card_name if dev_name in ("", card_name) else "%s, %s" % (card_name, dev_name)
                found.append({
                    "id": dev_id, "card": int(card_no), "card_id": card_id, "card_name": card_name,
                    "device": int(dev_no), "device_name": dev_name, "label": label,
                    # The card's name rather than its number: numbers can change between starts.
                    "alsa": "plughw:CARD=%s,DEV=%s" % (card_id, dev_no),
                })
        except (OSError, subprocess.TimeoutExpired):
            pass
        return found

    def devices(self):
        """The inputs ALSA offers, as `arecord -l` lists them. Looked up at most every three seconds."""
        if time.time() - self._devices["at"] < 3:
            return self._devices["list"]
        self._devices = {"at": time.time(), "list": self._listed(self.arecord)}
        return self._devices["list"]

    def outputs(self):
        """The outputs ALSA offers, as `aplay -l` lists them. Looked up at most every three seconds."""
        if time.time() - self._outputs["at"] < 3:
            return self._outputs["list"]
        self._outputs = {"at": time.time(), "list": self._listed(self.aplay)}
        return self._outputs["list"]

    # ── the input socket and its gain ──────────────────────
    def _amixer(self, card_id, *args):
        try:
            r = subprocess.run([self.amixer, "-c", card_id] + list(args), capture_output=True, text=True,
                               errors="replace", timeout=5, env=dict(os.environ, LC_ALL="C"))
            return r.stdout if r.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            return ""

    def _remembered(self):
        try:
            with open(self.mixer_file, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError, TypeError):
            return {}

    def _remember(self, card_id, wanted):
        if not self.mixer_file:
            return
        data = self._remembered()
        label = next((d["label"] for d in self.devices() if d["card_id"] == card_id), card_id)
        data[card_id] = dict(wanted, label=label)
        data[LAST_KEY] = card_id
        self._input_check = None
        try:
            os.makedirs(os.path.dirname(self.mixer_file), exist_ok=True)
            with open(self.mixer_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1)
        except OSError:
            pass

    @staticmethod
    def _gain_control(parsed):
        """The gain that belongs to the socket in use: a control named like it, else 'Capture', else the only one."""
        gains, source = parsed["gains"], parsed["source"]
        if source and source["current"] in gains:
            return source["current"]
        if "Capture" in gains:
            return "Capture"
        return next(iter(gains)) if len(gains) == 1 else None

    def mixer_state(self, device_id):
        """The input of a device as the page shows it; None if this card's mixer is not understood."""
        device = self.device(device_id)
        if not device:
            return None
        parsed = parse_amixer(self._amixer(device["card_id"]))
        control = self._gain_control(parsed)
        if not parsed["source"] and not control:
            return None
        out = {"device": device_id, "source": parsed["source"], "gain": None}
        if control:
            out["gain"] = dict(parsed["gains"][control], control=control)
        note = self.mixer_notes.get(device["card_id"])
        if note and time.time() - note[0] < 600:
            out["note"] = note[1]
        source = parsed["source"]
        if source and re.search(r"mic", source["current"], re.I) and any(re.search(r"line", i, re.I) for i in source["items"]):
            out["hint"] = ("The device is recording its microphone socket (%s). If the cable is in Line-In, "
                           "choose Line here." % source["current"])
        if control and parsed["gains"][control]["switch"] and not parsed["gains"][control]["on"]:
            out["hint"] = "Recording from %s is switched off on the device. Move the gain to switch it on." % control
        return out

    def _wanted_now(self, card_id):
        parsed = parse_amixer(self._amixer(card_id))
        control = self._gain_control(parsed)
        wanted = {}
        if parsed["source"]:
            wanted["source_control"], wanted["source"] = parsed["source"]["control"], parsed["source"]["current"]
        if control:
            wanted["gain_control"], wanted["gain"] = control, parsed["gains"][control]["value"]
        return wanted

    def set_mixer(self, device_id, source=None, gain=None):
        """Choose the socket and/or set its gain, as asked on the page; the result is remembered."""
        device = self.device(device_id)
        if not device:
            return "This sound device is not there (any more)."
        card = device["card_id"]
        parsed = parse_amixer(self._amixer(card))
        if source is not None:
            src = parsed["source"]
            if not src or source not in src["items"]:
                return "This device has no input called %r." % source
            self._amixer(card, "sset", src["control"], source)
            parsed = parse_amixer(self._amixer(card))
        control = self._gain_control(parsed)
        if control:
            g = parsed["gains"][control]
            value = g["value"] if gain is None else max(g["min"], min(g["max"], int(gain)))
            if gain is not None or (g["switch"] and not g["on"]):
                self._amixer(card, "sset", control, "capture", str(value), *(["cap"] if g["switch"] else []))
        self.mixer_notes.pop(card, None)
        self._remember(card, self._wanted_now(card))
        return ""

    def remember_mixer(self, device_id):
        """Called when a recording starts: the input in force is the one to come back to."""
        device = self.device(device_id)
        if device:
            wanted = self._wanted_now(device["card_id"])
            if wanted:
                self._remember(device["card_id"], wanted)

    def restore_mixer(self, device_id=None):
        """Set remembered inputs again where they have changed (as after a restart of the machine).

        Returns the notes of what was changed, as texts.
        """
        notes = []
        remembered = self._remembered()
        for device in self.devices():
            if device_id and device["id"] != device_id:
                continue
            card = device["card_id"]
            wanted = remembered.get(card)
            if not wanted:
                continue
            now = self._wanted_now(card)
            changed = []
            if wanted.get("source") and now.get("source") != wanted["source"] and now.get("source_control") == wanted.get("source_control"):
                self._amixer(card, "sset", wanted["source_control"], wanted["source"])
                changed.append("the input from %s back to %s" % (now.get("source"), wanted["source"]))
            parsed = parse_amixer(self._amixer(card))
            control = wanted.get("gain_control")
            if control in parsed["gains"]:
                g = parsed["gains"][control]
                if g["value"] != wanted.get("gain") or (g["switch"] and not g["on"]):
                    self._amixer(card, "sset", control, "capture", str(wanted["gain"]), *(["cap"] if g["switch"] else []))
                    changed.append("the gain of %s from %d back to %d" % (control, g["value"], wanted["gain"]))
            if changed:
                self._input_check = None
                text = "%s: Kuulotin set %s." % (device["label"], " and ".join(changed))
                self.mixer_notes[card] = (time.time(), text)
                notes.append(text)
        return notes

    def last_card(self):
        """The card a recording was made from last (its ALSA name), or ''."""
        return str(self._remembered().get(LAST_KEY) or "")

    def input_check(self):
        """One line for the sidebar: is the input used last still there, and still set as it was?

        Looks only; nothing is changed here. Asked at most every ten seconds.
        """
        cached = self._input_check
        if cached and time.time() - cached[0] < 10:
            return cached[1]
        remembered = self._remembered()
        cards = [k for k in remembered if k != LAST_KEY]
        card = remembered.get(LAST_KEY) or (cards[0] if len(cards) == 1 else None)
        wanted = remembered.get(card) if card else None
        if not isinstance(wanted, dict):
            out = None                       # nothing was recorded from a sound device yet
        elif not any(d["card_id"] == card for d in self.devices()):
            out = {"ok": False, "text": "not found", "label": wanted.get("label", card), "card": card,
                   "problem": "%s, the sound device used last, is not found. Check its cable, or choose another device "
                              "on the start page." % wanted.get("label", card)}
        else:
            now = self._wanted_now(card)
            out = {"ok": True, "label": wanted.get("label", card), "card": card,
                   "text": ", ".join(str(x) for x in (now.get("source"), now.get("gain")) if x is not None) or "found"}
            if wanted.get("source") and now.get("source") != wanted["source"]:
                out.update(ok=False, text="%s, not %s" % (now.get("source"), wanted["source"]),
                           problem="%s records from %s, not from %s as it did last. Open the start page to set it back."
                                   % (out["label"], now.get("source"), wanted["source"]))
            elif wanted.get("gain") is not None and now.get("gain") != wanted["gain"]:
                out.update(ok=False, text="gain %s, not %s" % (now.get("gain"), wanted["gain"]),
                           problem="The input gain of %s is %s, not %s as it was last. Open the start page to set it back."
                                   % (out["label"], now.get("gain"), wanted["gain"]))
        self._input_check = (time.time(), out)
        return out

    def why_none(self):
        """Why the list of devices is empty, in words for the page."""
        if self.devices():
            return ""
        try:
            with open("/proc/asound/cards", encoding="utf-8", errors="replace") as f:
                cards = [line for line in f if "]:" in line]
        except OSError:
            cards = []
        if cards:
            # The system has sound cards, but this user may not open them. Linux gives them to
            # whoever is logged in at the machine's own screen, and to the group "audio".
            return ("This machine has %d sound card%s, but the user that runs Kuulotin may not use them. "
                    "On the machine: sudo usermod -aG audio $USER, then log out, log in again and restart Kuulotin. "
                    % (len(cards), "" if len(cards) == 1 else "s"))
        return "No input was found. Connect the device, then look again. "

    def device(self, device_id):
        if not DEVICE_ID_RE.match(device_id or ""):
            return None
        for d in self.devices():
            if d["id"] == device_id:
                return d
        return None

    # ── monitoring: hearing what is read ───────────────────
    def _save_monitor(self):
        if not self.monitor_file:
            return
        try:
            with open(self.monitor_file + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.monitor, f)
            os.replace(self.monitor_file + ".tmp", self.monitor_file)
        except OSError:
            pass

    def _monitor_output(self, device):
        """Where the input `device` is played: "direct", an output of the machine, or None."""
        parsed = parse_amixer(self._amixer(device["card_id"]))
        wanted = self.monitor["output"]
        if wanted == DIRECT and direct_control(parsed):
            return DIRECT
        outputs = self.outputs()
        chosen = next((o for o in outputs if o["id"] == wanted), None)
        # Unless another is chosen: the output of the card the audio comes in on, as they share a clock.
        return chosen or next((o for o in outputs if o["card_id"] == device["card_id"]), None) or (outputs[0] if outputs else None)

    def _direct(self, card, on):
        """Switch the card's own path from its input to its output on or off."""
        control = direct_control(parse_amixer(self._amixer(card)))
        if control:
            self._amixer(card, "sset", control, "unmute" if on else "mute")
        return control

    def _apply_monitor(self, device=None):
        """Bring what plays in line with what is asked for. Called with the lock held.

        `device` is the input the page shows; a running session decides instead, as its
        input is the one that can be heard.
        """
        sess = self.sess if self.sess and self.sess.usable() else None
        device = sess.device if sess else device
        output = self._monitor_output(device) if device and self.monitor["on"] else None
        # The card's own path. It is set every time: a restart of the machine may have closed it.
        was = self.monitor.get("direct")
        card = device["card_id"] if output == DIRECT else None
        if was and was != card:
            self._direct(was, False)
        if card:
            self._direct(card, True)
        self.monitor["direct"] = card
        # aplay, which plays only while the input is being read
        want = output if sess and isinstance(output, dict) else None
        mon = sess.monitor if sess else None
        if mon and (not want or mon.output["id"] != want["id"] or not mon.alive()):
            self.monitor_error = mon.error or self.monitor_error    # why it ended, kept for the page
            mon.stop()
            sess.monitor = mon = None
        if want and not mon:
            if self.monitor.get("volume") is not None:
                self._set_volume(want["card_id"], self.monitor["volume"])
            try:
                sess.monitor = _Monitor(self.aplay, want)
            except OSError as exc:
                self.monitor_error = "aplay could not be started: %s" % exc

    def _set_volume(self, card, pct):
        parsed = parse_amixer(self._amixer(card))
        control = output_control(parsed)
        if control:
            self._amixer(card, "sset", control, "playback", "%d%%" % max(0, min(100, int(pct))),
                         *(["unmute"] if parsed["playback"][control]["switch"] else []))

    def set_monitor(self, device_id, on=None, output=None, volume=None):
        """Switch monitoring on or off, choose where it plays, set how loud. Returns an error text or ''."""
        device = self.device(device_id)
        if not device:
            return "This sound device is not there (any more)."
        with self.lock:
            if output is not None:
                if output != DIRECT and not any(o["id"] == output for o in self.outputs()):
                    return "This output is not there (any more)."
                self.monitor["output"] = output
            if on is not None:
                self.monitor["on"] = bool(on)
            if output is not None or on is not None:
                self.monitor_error = ""           # a new try: what went wrong before is forgotten
            if volume is not None:
                self.monitor["volume"] = max(0, min(100, int(volume)))
            self._apply_monitor(device)
            if volume is not None:
                where = self._monitor_output(device)
                card = device["card_id"] if where == DIRECT else (where or {}).get("card_id")
                if card:
                    self._set_volume(card, self.monitor["volume"])
            self._save_monitor()
        return ""

    def monitor_state(self, device_id):
        """Monitoring as the page shows it, for the input `device_id`."""
        device = self.device(device_id)
        if not device:
            return None
        with self.lock:
            parsed = parse_amixer(self._amixer(device["card_id"]))
            choices = [{"id": o["id"], "label": o["label"]} for o in self.outputs()]
            if direct_control(parsed):
                choices.append({"id": DIRECT, "label": "%s itself, directly (no delay)" % device["card_name"]})
            where = self._monitor_output(device)
            sess = self.sess if self.sess and self.sess.usable() else None
            mon = sess.monitor if sess else None
            if mon and mon.alive() and time.time() - mon.started > 1.5:
                self.monitor_error = ""           # it plays: an earlier fault is over
            out = {"on": bool(self.monitor["on"]), "outputs": choices, "volume": None,
                   "output": DIRECT if where == DIRECT else (where or {}).get("id", ""),
                   "available": bool(choices) and (where == DIRECT or shutil.which(self.aplay) is not None),
                   "playing": bool(self.monitor["on"]) and (where == DIRECT or bool(mon and mon.alive())),
                   "error": (mon.error if mon else "") or self.monitor_error}
            card = device["card_id"] if where == DIRECT else (where or {}).get("card_id")
            vol_parsed = parsed if card == device["card_id"] else (parse_amixer(self._amixer(card)) if card else None)
            control = output_control(vol_parsed) if vol_parsed else None
            if control:
                c = vol_parsed["playback"][control]
                out["volume"] = {"pct": c["pct"], "muted": c["switch"] and not c["on"], "control": control}
        return out

    # ── starting and stopping ──────────────────────────────
    def _start_session(self, device):
        cmd = [self.arecord, "-q", "-D", device["alsa"], "-f", "S16_LE",
               "-r", str(RATE), "-c", str(CHANNELS), "-t", "raw"]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env=dict(os.environ, LC_ALL="C"))
        sess = _Session(device, proc)
        sess.thread = threading.Thread(target=self._read, args=(sess,), name="capture", daemon=True)
        threading.Thread(target=self._read_stderr, args=(sess,), name="capture-err", daemon=True).start()
        sess.thread.start()
        return sess

    def _monitor_session(self, sess):
        """Start playing a new session if monitoring is on. A fault here must not stop the reading."""
        try:
            self._apply_monitor(sess.device)
        except Exception as exc:
            self.monitor_error = "Monitoring could not be started: %s" % exc

    def _end_session(self, sess):
        """Stop arecord, and aplay if it plays, and wait until the devices are free again."""
        sess.closing = sess.leaving = True
        mon, sess.monitor = sess.monitor, None
        if mon:
            mon.stop()
        try:
            sess.proc.terminate()
            sess.proc.wait(timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def _session_for(self, device):
        """The running session if it reads this device, else a new one. Called with the lock held."""
        sess = self.sess
        if sess and sess.usable() and sess.device["id"] == device["id"]:
            return sess
        if sess and not sess.ended:
            # Another device, or a session that is on its way out: it is ended here and now, so that
            # nothing is attached to a reader that is about to stop.
            self._end_session(sess)
        self.last_error = ""
        self.sess = self._start_session(device)
        self._monitor_session(self.sess)
        return self.sess

    def listen(self, device_id, asked_by=""):
        """Make sure the level of this device is being measured. Returns an error text or ''.

        Only one device is read at a time. A page that asks for another device than the
        one a second page is listening to waits until that page has gone quiet.
        """
        device = self.device(device_id)
        if not device:
            return "This sound device is not there (any more)."
        with self.lock:
            sess = self.sess
            if sess and not sess.ended and sess.rec:
                return ""                 # a recording runs: its level is shown instead
            if (sess and not sess.ended and sess.device["id"] != device["id"]
                    and sess.asked_by != asked_by and time.time() - sess.last_asked < 2):
                return "Another page is listening to %s. Close it, or choose the same device." % sess.device["label"]
            if self.last_error and time.time() - self.failed_at < 3:
                return ""                 # it failed a moment ago: not tried again at once
            try:
                sess = self._session_for(device)
                sess.last_asked, sess.asked_by = time.time(), asked_by
            except OSError as exc:
                return "arecord could not be started: %s" % exc
        return ""

    def hold(self, device_id, seconds=KEEP_OPEN_S):
        """Keep this device being read although no page asks for its level.

        A live session takes the input over only when Whisper is loaded, which takes longer
        than the level meter stays on after its page has gone. Held, the reading goes on
        without a gap (and so does monitoring) until record() takes it over.
        """
        device = self.device(device_id)
        if not device:
            return
        with self.lock:
            sess = self.sess
            if sess and sess.usable() and sess.rec:
                return
            try:
                self._session_for(device).hold_until = time.time() + seconds
            except OSError:
                pass

    def heard(self):
        """A page of Kuulotin is open: if the input is monitored, the reading is kept for it.

        The level meter of the start page keeps the reading only while that page is open. With
        monitoring on, any page keeps it, so that what is heard goes on from page to page. A
        reading is never started here: that is done where the device is chosen. Returns what is
        monitored, {'input', 'output'}, or None.
        """
        with self.lock:
            sess = self.sess
            if not self.monitor["on"] or not sess or not sess.usable():
                return None
            mon = sess.monitor
            if self.monitor.get("direct"):
                output = "%s itself" % sess.device["card_name"]
            elif mon and mon.alive():
                output = mon.output["label"]
            else:
                return None               # nothing plays: nothing to keep
            sess.heard_until = time.time() + MONITOR_KEEP_S
            return {"input": sess.device["label"], "output": output}

    def release(self):
        """What hold() asked for is no longer needed: the reading may end when nobody asks."""
        with self.lock:
            if self.sess:
                self.sess.hold_until = 0.0

    def record(self, device_id, job_id, path, channel, max_seconds, on_done, on_audio=None):
        """Start writing the stream of this device to `path`. Returns an error text or ''.

        Without a path nothing is written: the audio only goes to on_audio, as for a live
        session of which the text alone is wanted.

        on_done(job_id, seconds, error, discarded, info) is called once, when the
        recording has ended for whatever reason. on_audio(data, level), if given, is
        called from the reader for every tenth of a second: the audio as it is
        written (one or two channels) and its level as a sample value.
        """
        device = self.device(device_id)
        if not device:
            return "This sound device is not there (any more)."
        max_seconds = min(max_seconds or self.max_record_s, self.max_record_s)
        with self.lock:
            if self.sess and not self.sess.ended and self.sess.rec:
                return "Another recording is running. Only one sound device is recorded at a time."
            try:
                rec = _Recording(job_id, path, channel, max_seconds, on_done, on_audio)
                self._session_for(device).rec = rec
            except (OSError, wave.Error) as exc:
                return "The recording could not be started: %s" % exc
        return ""

    def change_recording_time(self, job_id, seconds):
        """Move the end of a running recording: later by so many seconds, or earlier if negative.

        The end stays within the longest recording allowed, and at least MIN_LEFT_S after
        what is recorded already; to end a recording now there is stop_recording().
        Returns (new limit in seconds, longest allowed), or None if this recording is not
        running, or "short" if less time is left than is to be taken away.
        """
        with self.lock:
            sess = self.sess
            rec = sess.rec if sess else None
            if not (rec and rec.job_id == job_id and not rec.stop):
                return None
            limit = min(self.max_record_s, int(rec.limit_s + seconds))
            if seconds < 0 and limit < rec.frames / RATE + MIN_LEFT_S:
                return "short"
            rec.limit_s = limit
            rec.max_frames = int(limit * RATE)
            return limit, self.max_record_s

    def stop_recording(self, job_id, discard=False):
        with self.lock:
            sess = self.sess
            if not (sess and sess.rec and sess.rec.job_id == job_id):
                return False
            sess.rec.stop = "discard" if discard else "keep"
        return True

    def shutdown(self):
        with self.lock:
            sess = self.sess
        if sess and not sess.ended:
            self._end_session(sess)

    # ── the reader ─────────────────────────────────────────
    def _read_stderr(self, sess):
        try:
            for raw in iter(sess.proc.stderr.readline, b""):
                sess.stderr_tail = (sess.stderr_tail + raw.decode("utf-8", "replace"))[-1500:]
        except (OSError, ValueError):
            pass

    def _measure(self, sess, samples):
        now = time.time()
        peaks = []
        for ch in (0, 1):
            part = samples[ch::2]
            if not len(part):
                peaks.append(0)
                continue
            peak = max(max(part), -min(part))
            sess.rms[ch] = math.sqrt(sum(map(operator.mul, part, part)) / len(part))
            sess.peak[ch] = peak
            peaks.append(peak)
        sess.history.append(peaks)
        sess.chunks += 1
        clipped = max(peaks) >= CLIP_AT
        if clipped:
            sess.clip_time = now
        return peaks, clipped

    def _read(self, sess):
        out = sess.proc.stdout
        reason = ""
        try:
            while True:
                data = out.read(CHUNK_BYTES)
                if not data:
                    reason = "" if sess.closing else "ended"
                    break
                samples = array.array("h")
                samples.frombytes(data[:len(data) - len(data) % 4])
                if sys.byteorder == "big":
                    samples.byteswap()
                peaks, clipped = self._measure(sess, samples)
                mon = sess.monitor
                if mon:
                    mon.feed(data)
                with self.lock:
                    rec = sess.rec
                    now = time.time()
                    idle = (now - sess.last_asked > IDLE_S and now > sess.hold_until
                            and not (self.monitor["on"] and now < sess.heard_until))
                    if idle and not rec:
                        # Decided with the lock held: from here on no recording is attached to this
                        # session; whoever wants the device gets a new one.
                        sess.leaving = True
                if rec:
                    if rec.channel == "left":
                        written, level = samples[0::2].tobytes(), sess.rms[0]
                    elif rec.channel == "right":
                        written, level = samples[1::2].tobytes(), sess.rms[1]
                    else:
                        written, level = samples.tobytes(), (sess.rms[0] + sess.rms[1]) / 2.0
                    if rec.wav:
                        rec.wav.writeframesraw(written)
                    if rec.on_audio:
                        try:
                            rec.on_audio(written, level)
                        except Exception:     # a fault of the listener must not stop the recording
                            pass
                    rec.frames += len(samples) // 2
                    rec.peak = [max(rec.peak[0], peaks[0]), max(rec.peak[1], peaks[1])]
                    rec.clipped += 1 if clipped else 0
                    if rec.stop or (rec.max_frames and rec.frames >= rec.max_frames):
                        break
                elif idle:
                    break
        except (OSError, ValueError) as exc:
            reason = "" if sess.closing else "error: %s" % exc
        finally:
            try:
                sess.proc.terminate()
                sess.proc.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    sess.proc.kill()
                except OSError:
                    pass
            time.sleep(0.05)              # lets the last words of arecord arrive
            mon, sess.monitor = sess.monitor, None
            if mon:
                mon.stop()
            self._finish(sess, reason)

    def _finish(self, sess, reason):
        error = ""
        if reason:                        # arecord stopped by itself: say why
            said = sess.stderr_tail.strip()
            error = "The sound device could not be read (%s)." % sess.device["alsa"]
            if said:
                error += "\n" + said[-600:]
            elif sess.chunks == 0:
                error += "\nNo audio arrived. Is another program using the device?"
        with self.lock:
            rec, sess.rec = sess.rec, None
            sess.ended = True
            if error:
                self.last_error = error
                self.failed_at = time.time()
        if not rec:
            return
        try:
            if rec.wav:
                rec.wav.close()           # also writes the true length into the WAV header
        except (OSError, wave.Error):
            pass
        seconds = rec.frames / float(RATE)
        info = {"peak_db": [to_db(rec.peak[0]), to_db(rec.peak[1])],
                "clipped_s": round(rec.clipped * CHUNK_FRAMES / float(RATE), 1)}
        if rec.channel == "left":
            info["peak_db"] = [info["peak_db"][0]]
        elif rec.channel == "right":
            info["peak_db"] = [info["peak_db"][1]]
        # Audio recorded before the device failed is kept: the error is passed on only
        # when there is next to nothing.
        if error and seconds >= 2:
            info["cut_short"] = error
            error = ""
        try:
            rec.on_done(rec.job_id, seconds, error, rec.stop == "discard", info)
        except Exception:                 # the page's own handling must not kill the reader
            pass

    # ── for the pages ──────────────────────────────────────
    def state(self):
        with self.lock:
            sess = self.sess
            out = {"available": self.available(), "active": False, "recording": False,
                   "error": self.last_error}
            if not sess or sess.ended:
                return out
            hold = [max((p[ch] for p in sess.history), default=0) for ch in (0, 1)]
            out.update({
                "active": True, "error": "",
                "device": sess.device["id"], "device_label": sess.device["label"],
                "peak_db": [to_db(sess.peak[0]), to_db(sess.peak[1])],
                "rms_db": [to_db(sess.rms[0]), to_db(sess.rms[1])],
                "hold_db": [to_db(hold[0]), to_db(hold[1])],
                "clip": time.time() - sess.clip_time < HOLD_S,
                "started": sess.chunks > 0,
                "monitor": bool(sess.monitor and sess.monitor.alive()),
            })
            rec = sess.rec
            if rec:
                out.update({
                    "recording": True, "job_id": rec.job_id, "channel": rec.channel,
                    "seconds": round(rec.frames / float(RATE), 1), "limit_s": rec.limit_s,
                    "clipped_s": round(rec.clipped * CHUNK_FRAMES / float(RATE), 1),
                })
            return out
