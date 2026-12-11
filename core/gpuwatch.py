"""The graphics card, watched: temperature, power, fan and memory every few seconds.

As long as Kuulotin runs, one `nvidia-smi` process reports the card at a fixed
interval. The samples are kept in memory for a day and in one CSV file per day
under <data_dir>/gpu, so that a fault of the card can be looked at afterwards:
what the card was doing in the minutes before, during a job and at rest.

If the card stops answering (it "falls off the bus"), nvidia-smi ends with an
error. That moment is recorded as a row without values, and the watch tries
again every twenty seconds.
"""
import collections
import os
import shutil
import subprocess
import threading
import time

FIELDS = ["temperature.gpu", "power.draw", "fan.speed", "utilization.gpu",
          "memory.used", "memory.total", "power.limit"]
KEYS = ["temp", "power", "fan", "util", "mem", "mem_total", "power_limit"]
CSV_HEAD = "time," + ",".join(KEYS) + ",state"
KEEP_S = 24 * 3600


def _num(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None                         # nvidia-smi writes [N/A] for what a card does not report


class GpuWatch:
    def __init__(self, folder, interval_s=5, program="nvidia-smi", keep_days=14):
        self.folder = folder
        self.interval = max(0, int(interval_s))
        self.program = program
        self.keep_days = keep_days
        self.lock = threading.Lock()
        self.samples = collections.deque()  # dicts: t, temp, power, fan, util, mem, mem_total, power_limit, state
        self.state = "off" if self.interval == 0 else "starting"   # ok, lost, none (no nvidia-smi), off
        self.name = ""
        self.said = ""                      # what nvidia-smi said when it failed
        self.proc = None

    # ── running ────────────────────────────────────────────
    def start(self):
        if self.interval == 0:
            return
        os.makedirs(self.folder, exist_ok=True)
        self._load_recent()
        self._prune_files()
        threading.Thread(target=self._loop, name="gpu-watch", daemon=True).start()

    def stop(self):
        proc = self.proc
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass

    def _day_file(self, t):
        return os.path.join(self.folder, time.strftime("%Y-%m-%d", time.localtime(t)) + ".csv")

    def _load_recent(self):
        """Yesterday's and today's file: the graph has its history right after a restart."""
        now = time.time()
        for t in (now - 86400, now):
            try:
                with open(self._day_file(t), encoding="utf-8") as f:
                    for line in f:
                        parts = line.strip().split(",")
                        if len(parts) < len(KEYS) + 2 or parts[0] == "time":
                            continue
                        ts = _num(parts[0])
                        if ts is None or ts < now - KEEP_S:
                            continue
                        s = {"t": ts, "state": parts[len(KEYS) + 1] or "ok"}
                        for key, value in zip(KEYS, parts[1:]):
                            s[key] = _num(value)
                        self.samples.append(s)
            except OSError:
                pass

    def _prune_files(self):
        limit = time.time() - self.keep_days * 86400
        try:
            for name in os.listdir(self.folder):
                path = os.path.join(self.folder, name)
                if name.endswith(".csv") and os.path.getmtime(path) < limit:
                    os.remove(path)
        except OSError:
            pass

    def _add(self, sample):
        with self.lock:
            self.samples.append(sample)
            while self.samples and self.samples[0]["t"] < sample["t"] - KEEP_S:
                self.samples.popleft()
        path = self._day_file(sample["t"])
        new = not os.path.exists(path)
        try:
            with open(path, "a", encoding="utf-8") as f:
                if new:
                    f.write(CSV_HEAD + "\n")
                f.write("%.0f,%s,%s\n" % (sample["t"], ",".join(
                    "" if sample.get(k) is None else ("%g" % sample[k]) for k in KEYS), sample["state"]))
        except OSError:
            pass

    def _mark(self, state):
        """A row without values: the card was lost, or the watch (and Kuulotin) started."""
        self._add(dict({k: None for k in KEYS}, t=time.time(), state=state))

    def _loop(self):
        self._mark("start")                 # the line of the graph breaks where Kuulotin was not running
        while True:
            if shutil.which(self.program) is None:
                self.state = "none"
                time.sleep(60)
                continue
            if not self.name:
                try:
                    r = subprocess.run([self.program, "--query-gpu=name", "--format=csv,noheader"],
                                       capture_output=True, text=True, timeout=20)
                    if r.returncode == 0 and r.stdout.strip():
                        self.name = r.stdout.strip().splitlines()[0][:80]
                except (OSError, subprocess.TimeoutExpired):
                    pass
            got_any = False
            try:
                self.proc = subprocess.Popen(
                    [self.program, "--query-gpu=" + ",".join(FIELDS), "--format=csv,noheader,nounits",
                     "-l", str(self.interval)],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
                for line in self.proc.stdout:
                    parts = [p.strip() for p in line.strip().split(",")]
                    values = [_num(p) for p in parts]
                    if len(parts) == len(FIELDS) and values[0] is not None:
                        sample = dict(zip(KEYS, values), t=time.time(), state="ok")
                        self._add(sample)
                        self.state, self.said, got_any = "ok", "", True
                    elif line.strip():
                        self.said = line.strip()[:200]     # an error in words, not a row of numbers
                self.proc.wait()
            except OSError as exc:
                self.said = str(exc)
            # nvidia-smi ended: the card does not answer (or there is none in this machine)
            was_ok = self.state == "ok" or got_any
            self.state = "lost" if (was_ok or self._ever_ok()) else "none"
            if was_ok:
                self._mark("lost")
            time.sleep(20 if self.state == "lost" else 60)

    def _ever_ok(self):
        with self.lock:
            return any(s["state"] == "ok" for s in self.samples)

    # ── for the pages ──────────────────────────────────────
    def current(self):
        with self.lock:
            last = next((s for s in reversed(self.samples) if s["state"] == "ok"), None)
        out = {"state": self.state, "name": self.name, "interval": self.interval, "said": self.said}
        if last and self.state == "ok":
            out.update({k: last[k] for k in KEYS}, t=last["t"])
        elif last:
            out["last_seen"] = last["t"]
        return out

    def between(self, t0, t1):
        with self.lock:
            return [s for s in self.samples if t0 <= s["t"] <= t1]

    def series(self, t0, t1, max_points=480):
        """Samples of a time span, thinned for a graph: per step the highest temperature and power.

        Returns (step_seconds, points). A point without values is a break in the line:
        the card was lost there, or Kuulotin was not running.
        """
        rows = self.between(t0, t1)
        step = max(self.interval or 5, int((t1 - t0) / max_points) + 1)
        if step <= (self.interval or 5):
            step = self.interval or 5
        buckets, order = {}, []
        for s in rows:
            key = int(s["t"] // step)
            b = buckets.get(key)
            if b is None:
                b = buckets[key] = {"t": key * step + step / 2.0, "temp": None, "power": None, "state": "ok"}
                order.append(key)
            if s["state"] != "ok":
                b["state"] = s["state"] if b["state"] != "lost" else "lost"
                continue
            for k in ("temp", "power"):
                if s[k] is not None and (b[k] is None or s[k] > b[k]):
                    b[k] = s[k]
        points, last_key = [], None
        for key in order:
            b = buckets[key]
            if last_key is not None and key - last_key > 3:      # nothing was recorded in between
                points.append({"t": (last_key + 1) * step, "temp": None, "power": None, "state": "gap"})
            points.append(b)
            last_key = key
        return step, points

    def stats(self, t0, t1):
        """What the card did between two moments, for the record of a job."""
        rows = self.between(t0, t1)
        good = [s for s in rows if s["state"] == "ok"]
        if not good:
            return {"samples": 0, "lost": any(s["state"] == "lost" for s in rows)} if rows else None
        temps = [s["temp"] for s in good if s["temp"] is not None]
        powers = [s["power"] for s in good if s["power"] is not None]
        mems = [s["mem"] for s in good if s["mem"] is not None]
        fans = [s["fan"] for s in good if s["fan"] is not None]
        return {
            "samples": len(good), "interval": self.interval,
            "temp_min": min(temps) if temps else None, "temp_max": max(temps) if temps else None,
            "power_mean": round(sum(powers) / len(powers), 1) if powers else None,
            "power_max": max(powers) if powers else None,
            "mem_max": max(mems) if mems else None, "fan_max": max(fans) if fans else None,
            "lost": any(s["state"] == "lost" for s in rows),
        }

    def write_csv(self, path, t0, t1):
        rows = self.between(t0, t1)
        if not rows:
            return False
        with open(path, "w", encoding="utf-8") as f:
            f.write(CSV_HEAD + "\n")
            for s in rows:
                f.write("%.0f,%s,%s\n" % (s["t"], ",".join(
                    "" if s.get(k) is None else ("%g" % s[k]) for k in KEYS), s["state"]))
        return True


def read_csv(path):
    """The samples of a job's gpu.csv, as points for a graph."""
    points = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split(",")
                if len(parts) < len(KEYS) + 2 or parts[0] == "time":
                    continue
                ts = _num(parts[0])
                if ts is None:
                    continue
                points.append({"t": ts, "temp": _num(parts[1]), "power": _num(parts[2]),
                               "state": parts[len(KEYS) + 1] or "ok"})
    except OSError:
        pass
    return points
