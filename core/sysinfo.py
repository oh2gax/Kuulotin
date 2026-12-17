"""What this installation consists of and how it is doing, for the Status page.

Everything here only reads: the disks, the folders of the results and of the
models, the versions of the programs Kuulotin uses, the graphics card and its
driver, the memory. Nothing is changed and nothing needs special rights.

A look at all of it takes a moment (folders are walked, a few programs are
asked for their version), so the answer is kept for some seconds, and the
answers that hardly ever change (versions) for some minutes. "Refresh" on the
page asks everything anew.
"""
import json
import os
import platform
import re
import shlex
import shutil
import stat
import subprocess
import threading
import time
import urllib.request

from core import profiles
from core.jobs import AUDIO_EXT

KEEP_S = 15                 # the whole answer
KEEP_SLOW_S = 600           # versions and other things that change only with an update
LOW_DISK_BYTES = 10 * 1024 ** 3
WALK_LIMIT = 20000          # files looked at in one folder of models, at most

_lock = threading.Lock()
_cache = {"at": 0.0, "info": None}
_slow = {"at": 0.0, "data": None}
_brief = {"at": 0.0, "data": None}


# ── small helpers ──────────────────────────────────────────
def fmt_size(n):
    """Bytes in the units that du, df and free use: 28.8 GiB, 512 MiB."""
    if not isinstance(n, (int, float)):
        return ""
    n = float(n)
    for unit, step in (("GiB", 1024.0 ** 3), ("MiB", 1024.0 ** 2), ("KiB", 1024.0)):
        if n >= step:
            v = n / step
            return ("%.0f %s" if v >= 100 else "%.1f %s") % (v, unit)
    return "%d B" % n


def fmt_age(seconds):
    """A length of time in words: 3 d 4 h, 2 h 15 min, 40 s."""
    s = int(max(0, seconds))
    if s >= 86400:
        return "%d d %d h" % (s // 86400, s % 86400 // 3600)
    if s >= 3600:
        return "%d h %02d min" % (s // 3600, s % 3600 // 60)
    if s >= 60:
        return "%d min" % (s // 60)
    return "%d s" % s


def fmt_day(ts):
    return time.strftime("%d %b %Y", time.localtime(ts)) if ts else ""


def fmt_when(ts):
    return time.strftime("%d %b %Y %H:%M", time.localtime(ts)) if ts else ""


def _run(cmd, timeout=4):
    """A program's answer as (exit code, text); (None, "") if it is not there or does not answer."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None, ""
    return r.returncode, ((r.stdout or "") + ("\n" + r.stderr if r.stderr else "")).strip()


def _read(path, limit=20000):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


def _first_line(text):
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()[:200]
    return ""


def folder_bytes(path):
    """Bytes and number of the files under a folder. Links are not followed, a file is counted once."""
    total = count = 0
    seen = set()
    for root, _dirs, files in os.walk(path, followlinks=False):
        for name in files:
            try:
                st = os.lstat(os.path.join(root, name))
            except OSError:
                continue
            if not _is_file(st) or (st.st_dev, st.st_ino) in seen:
                continue
            seen.add((st.st_dev, st.st_ino))
            total += st.st_size
            count += 1
            if count >= 200000:
                return total, count
    return total, count


def _is_file(st):
    return stat.S_ISREG(st.st_mode)


def disk_of(path):
    """The disk a path lies on: total, used and free bytes; None if the path cannot be asked."""
    probe = path
    while probe and not os.path.exists(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    try:
        u = shutil.disk_usage(probe)
        return {"total": u.total, "used": u.total - u.free, "free": u.free, "dev": os.stat(probe).st_dev}
    except OSError:
        return None


def disk_brief(cfg):
    """Free space where the results are kept, for the side panel. Asked at most every 15 seconds."""
    now = time.time()
    if _brief["data"] is None or now - _brief["at"] > KEEP_S:
        d = disk_of(cfg.data_dir)
        _brief["data"] = {"free": d["free"], "total": d["total"], "text": fmt_size(d["free"]),
                          "low": d["free"] < LOW_DISK_BYTES} if d else None
        _brief["at"] = now
    return _brief["data"]


def forget():
    """Something was archived or deleted: the kept answers are out of date."""
    _cache["at"] = 0.0
    _brief["at"] = 0.0


# ── the results ────────────────────────────────────────────
def results_usage(store):
    """How much space the results take, and what archiving could free."""
    out = {"kept": 0, "with_audio": 0, "text_only": 0, "archived": 0, "freed": 0,
           "original": 0, "prepared": 0, "texts": 0, "left_over": 0,
           "audio_seconds": 0.0, "largest": [], "folder": store.jobs_dir}
    rows = []
    for job in store.list():
        jid = job["id"]
        audio = store.audio_files(jid)
        audio_total = sum(size for _n, size in audio)
        try:
            whole, _count = folder_bytes(store.dir(jid))
        except KeyError:
            continue
        out["texts"] += max(0, whole - audio_total)
        if job.get("archived"):
            out["archived"] += 1
            out["freed"] += job["archived"].get("freed") or 0
            out["left_over"] += audio_total          # audio that could not be deleted
            continue
        out["kept"] += 1
        if audio_total:
            out["with_audio"] += 1
            out["audio_seconds"] += job.get("audio_seconds") or 0
        elif job.get("no_audio") or job.get("translate_of"):
            out["text_only"] += 1
        for name, size in audio:
            if name == "audio_16k.wav":
                out["prepared"] += size
            else:
                out["original"] += size
        if audio_total and job.get("status") in ("done", "error", "recorded"):
            rows.append({"id": jid, "title": job.get("title", ""), "created": job.get("created"),
                         "bytes": audio_total, "seconds": job.get("audio_seconds"),
                         "method": job.get("profile_name", "")})
    out["audio"] = out["original"] + out["prepared"]
    out["total"] = out["audio"] + out["texts"] + out["left_over"]
    out["largest"] = sorted(rows, key=lambda r: -r["bytes"])[:8]
    return out


# ── Whisper models ─────────────────────────────────────────
def whisper_models(cfg):
    used, used_vad = {}, {}
    prefer = {}                           # models a method uses when they are there; not missed when not
    for p in profiles.PROFILES:
        used[p["whisper_model"]] = used.get(p["whisper_model"], 0) + 1
        used_vad[p["vad_model"]] = used_vad.get(p["vad_model"], 0) + 1
        for name in p.get("whisper_prefer", []):
            prefer[name] = prefer.get(name, 0) + 1
        offer = p.get("whisper_offer")
        if offer:                         # offered with a tick box when its file is there
            prefer[offer["model"]] = prefer.get(offer["model"], 0) + 1
    rows, have = [], set()
    try:
        names = sorted(os.listdir(cfg.models_dir))
    except OSError:
        names = []
    for n in names:
        if not (n.startswith("ggml-") and n.endswith(".bin")) or "for-tests" in n:
            continue
        short = n[5:-4]
        vad = short.startswith("silero")
        try:
            st = os.stat(os.path.join(cfg.models_dir, n))
        except OSError:
            continue
        have.add(short)
        rows.append({"name": short, "file": n, "kind": "speech detection" if vad else "Whisper",
                     "bytes": st.st_size, "mtime": st.st_mtime,
                     "methods": (used_vad if vad else used).get(short, 0) + (0 if vad else prefer.get(short, 0))})
    rows.sort(key=lambda r: (r["kind"] != "Whisper", -r["bytes"]))
    missing = sorted((set(used) | set(used_vad)) - have)
    total = folder_bytes(cfg.models_dir)[0] if os.path.isdir(cfg.models_dir) else 0
    return {"folder": cfg.models_dir, "rows": rows, "missing": missing, "bytes": total,
            "listed": sum(r["bytes"] for r in rows)}


# ── language models ────────────────────────────────────────
def _get_json(url, timeout=3):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


def _repo_of(path):
    """org/name for a file in a Hugging Face cache folder (models--org--name); else its folder's name."""
    for part in path.split(os.sep):
        if part.startswith("models--"):
            return part[len("models--"):].replace("--", "/")
    return os.path.basename(os.path.dirname(path))


def _cache_root(path):
    """The cache folder a model file lies in: the folder above models--org--name, else the file's own."""
    parts = path.split(os.sep)
    for i, part in enumerate(parts):
        if part.startswith("models--"):
            return os.sep.join(parts[:i]) or os.sep
    return os.path.dirname(path)


def model_folders(extra=()):
    """Folders in which llama.cpp keeps downloaded models, as far as they exist."""
    home = os.path.expanduser("~")
    cands = [os.environ.get("LLAMA_CACHE"), os.environ.get("HF_HUB_CACHE"),
             os.path.join(os.environ["HF_HOME"], "hub") if os.environ.get("HF_HOME") else None,
             os.path.join(home, ".cache", "huggingface", "hub"),
             os.path.join(home, ".cache", "llama.cpp")] + list(extra)
    out = []
    for c in cands:
        if not c:
            continue
        c = os.path.realpath(os.path.expanduser(c))
        if os.path.isdir(c) and c not in out and not any(c.startswith(o + os.sep) for o in out):
            out.append(c)
    return out


def gguf_files(folders):
    """Every .gguf under the folders, each real file once: repo, name, bytes, date."""
    rows, seen, looked = [], set(), 0
    for folder in folders:
        for root, dirs, files in os.walk(folder, followlinks=False):
            if root[len(folder):].count(os.sep) >= 6:
                dirs[:] = []
            for name in files:
                looked += 1
                if looked > WALK_LIMIT:
                    return rows
                if not name.lower().endswith(".gguf"):
                    continue
                path = os.path.join(root, name)
                real = os.path.realpath(path)
                try:
                    st = os.stat(real)
                except OSError:
                    continue                  # a link whose file is gone
                if real in seen:
                    continue
                seen.add(real)
                rows.append({"repo": _repo_of(path), "file": name, "path": path, "real": real,
                             "bytes": st.st_size, "mtime": st.st_mtime,
                             "extra": "mmproj" in name.lower()})
    rows.sort(key=lambda r: (r["repo"].lower(), -r["bytes"]))
    return rows


def _tag_matches(tag, filename):
    """Does the part after the colon of a model name (Q4_K_M) name this file?"""
    return bool(tag) and tag.lower() in filename.lower()


def language_models(cfg):
    """What llama-server offers, what lies on the disk, and what the methods ask for."""
    base = cfg.llama_url
    health = _get_json(base + "/health", timeout=2)
    listing = _get_json(base + "/v1/models") if health is not None else None
    props = _get_json(base + "/props", timeout=2) if health is not None else None
    served = []
    for m in (listing or {}).get("data", []) if isinstance(listing, dict) else []:
        if not isinstance(m, dict) or not m.get("id") or m["id"] == "default":
            continue
        status = m.get("status") if isinstance(m.get("status"), dict) else {}
        served.append({"id": m["id"], "path": m.get("path") if isinstance(m.get("path"), str) else "",
                       "state": str(status.get("value", "")), "failed": bool(status.get("failed"))})

    wanted, wanted_live = {}, {}
    for p in profiles.PROFILES:
        llm = p.get("llm")
        if not llm:
            continue
        wanted[llm["model"]] = wanted.get(llm["model"], 0) + 1
        if llm.get("live_model"):
            wanted_live[llm["live_model"]] = wanted_live.get(llm["live_model"], 0) + 1

    extra = [_cache_root(m["path"]) for m in served if m["path"] and os.path.isabs(m["path"])]
    folders = model_folders(extra)
    files = gguf_files(folders)
    by_real = {f["real"]: f for f in files}

    rows = []
    for m in sorted(served, key=lambda x: x["id"].lower()):
        size, where = None, ""
        if m["path"]:
            real = os.path.realpath(m["path"])
            f = by_real.get(real)
            if f:
                size, where = f["bytes"], f["path"]
                f["served"] = True
            else:
                try:
                    size, where = os.stat(real).st_size, m["path"]
                except OSError:
                    pass
        if size is None and ":" in m["id"]:         # no path given: find the file by the name
            repo, tag = m["id"].rsplit(":", 1)
            hit = [f for f in files if f["repo"].lower() == repo.lower() and not f["extra"]
                   and _tag_matches(tag, f["file"])]
            if hit:
                size, where = sum(f["bytes"] for f in hit), hit[0]["path"]
                for f in hit:
                    f["served"] = True
        rows.append(dict(m, bytes=size, file=where,
                         methods=wanted.get(m["id"], 0), live=wanted_live.get(m["id"], 0)))
    ids = {m["id"] for m in served}
    missing = sorted((set(wanted) | set(wanted_live)) - ids) if listing is not None else []

    folder_rows = []
    for folder in folders:
        size, count = folder_bytes(folder)
        folder_rows.append({"path": folder, "bytes": size, "files": count})
    build = ""
    if isinstance(props, dict):
        build = str(props.get("build_info") or "")
    return {"url": base, "answers": health is not None, "listed": listing is not None,
            "rows": rows, "missing": missing, "files": files, "folders": folder_rows,
            "bytes": sum(f["bytes"] for f in folder_rows), "build": build,
            "loaded": [m["id"] for m in served if m["state"] == "loaded"]}


# ── programs and their versions ────────────────────────────
SECRET_AFTER = {"--api-key", "--hf-token", "-hft", "--api-key-file", "--ssl-key-file"}


def _hide_secrets(argv):
    out, hide = [], False
    for a in argv:
        if hide:
            out.append("***")
            hide = False
            continue
        key = a.split("=", 1)[0]
        if key in SECRET_AFTER:
            if "=" in a:
                out.append(key + "=***")
            else:
                out.append(a)
                hide = True
            continue
        out.append(a)
    return out


def service_of(restart_cmd):
    """(systemctl arguments, unit) if the restart command is `systemctl [--user] restart <unit>`."""
    try:
        parts = shlex.split(restart_cmd or "")
    except ValueError:
        return None
    if len(parts) < 3 or os.path.basename(parts[0]) != "systemctl" or "restart" not in parts:
        return None
    unit = parts[-1]
    if unit.startswith("-") or not re.match(r"^[\w@.\-:]+$", unit):
        return None
    return (["--user"] if "--user" in parts else []), unit


def service_state(restart_cmd):
    """The state of the llama-server service, as systemd tells it."""
    found = service_of(restart_cmd)
    if not found:
        return None
    flags, unit = found
    rc, text = _run(["systemctl"] + flags + ["show", unit, "--no-pager", "-p", "ActiveState", "-p", "SubState",
                                               "-p", "ActiveEnterTimestamp", "-p", "NRestarts", "-p", "ExecStart",
                                               "-p", "MemoryCurrent", "-p", "MainPID", "-p", "LoadState"])
    if rc != 0:
        return {"unit": unit, "user": bool(flags), "known": False}
    kv = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            kv[k] = v
    argv, binary = [], ""
    m = re.search(r"argv\[\]=(.*?) ; ", kv.get("ExecStart", ""))
    if m:
        try:
            argv = shlex.split(m.group(1))
        except ValueError:
            argv = m.group(1).split()
        binary = argv[0] if argv else ""
    try:
        memory = int(kv.get("MemoryCurrent", ""))
        if memory > 1 << 60:                  # systemd's way of saying "not counted"
            memory = None
    except ValueError:
        memory = None
    return {"unit": unit, "user": bool(flags), "known": kv.get("LoadState") != "not-found",
            "state": kv.get("ActiveState", ""), "sub": kv.get("SubState", ""),
            "since": kv.get("ActiveEnterTimestamp", ""), "restarts": kv.get("NRestarts", ""),
            "command": " ".join(a if a == "***" or a.endswith("=***") else shlex.quote(a)
                                for a in _hide_secrets(argv)), "binary": binary,
            "memory": memory, "pid": kv.get("MainPID", "")}


def _version_line(text):
    """The line of a program's answer that names its version, shortened to what matters."""
    for line in (text or "").splitlines():
        if "version" in line.lower():
            return re.sub(r"\s+Copyright.*$", "", line.strip())[:120]
    return ""


def _git_version(folder):
    if not os.path.isdir(os.path.join(folder, ".git")):
        return ""
    rc, tag = _run(["git", "-C", folder, "describe", "--tags", "--always"], timeout=5)
    rc2, day = _run(["git", "-C", folder, "log", "-1", "--format=%cs"], timeout=5)
    tag = _first_line(tag) if rc == 0 else ""
    day = _first_line(day) if rc2 == 0 else ""
    return (tag + (", last change " + day if day else "")) if tag else ""


def _built(path):
    try:
        return "built " + fmt_day(os.stat(path).st_mtime)
    except OSError:
        return ""


def nvidia(cfg):
    """The card and its driver as nvidia-smi tells them, and the driver inside the running kernel."""
    out = {"program": shutil.which(cfg.nvidia_smi) is not None, "cards": [], "said": "",
           "module": _first_line(_read("/sys/module/nvidia/version")), "library": ""}
    if not out["program"]:
        return out
    fields = ["name", "driver_version", "vbios_version", "memory.total", "memory.used", "pci.bus_id"]
    rc, text = _run([cfg.nvidia_smi, "--query-gpu=" + ",".join(fields), "--format=csv,noheader,nounits"], timeout=8)
    if rc == 0:
        for line in text.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) == len(fields):
                out["cards"].append(dict(zip(["name", "driver", "vbios", "mem_total", "mem_used", "bus"], parts)))
        if out["cards"]:
            out["library"] = out["cards"][0]["driver"]
    if not out["cards"]:
        out["said"] = (text or "nvidia-smi gave no answer").strip()[:400]
    return out


def slow_facts(cfg):
    """Versions, and what llama.cpp sees of the graphics card: asked seldom, they change with an update."""
    service = service_state(cfg.restart_cmd)
    llama_bin = next((b for b in ((service or {}).get("binary"), shutil.which("llama-server"))
                      if b and os.path.exists(b)), "")
    facts = {"service": service, "llama_bin": llama_bin, "llama_version": "", "devices": [],
             "whisper_git": _git_version(cfg.whisper_dir), "whisper_built": _built(cfg.whisper_cli),
             "ffmpeg": "", "arecord": "", "os": "", "git_llama": ""}
    if llama_bin and os.path.exists(llama_bin):
        rc, text = _run([llama_bin, "--version"], timeout=8)
        lines = [l.strip() for l in text.splitlines() if l.strip().lower().startswith(("version", "built with"))]
        facts["llama_version"] = "; ".join(lines)[:240]
        facts["llama_built"] = _built(llama_bin)
        rc, text = _run([llama_bin, "--list-devices"], timeout=12)
        if rc == 0 and "Available devices" in text:
            tail = text.split("Available devices", 1)[1].splitlines()[1:]
            facts["devices"] = [l.strip() for l in tail if l.strip()][:8]
            facts["devices_asked"] = True
    rc, text = _run([cfg.ffmpeg, "-version"])
    facts["ffmpeg"] = _version_line(text)
    rc, text = _run([cfg.arecord, "--version"])
    facts["arecord"] = _version_line(text) or ("found" if rc is not None else "")
    for line in _read("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            facts["os"] = line.split("=", 1)[1].strip().strip('"')
    return facts


# ── the machine ────────────────────────────────────────────
def machine():
    mem = {}
    for line in _read("/proc/meminfo").splitlines():
        m = re.match(r"^(\w+):\s+(\d+) kB", line)
        if m:
            mem[m.group(1)] = int(m.group(2)) * 1024
    cpu = ""
    for line in _read("/proc/cpuinfo", limit=4000).splitlines():
        if line.lower().startswith("model name"):
            cpu = line.split(":", 1)[1].strip()
            break
    try:
        uptime = float(_read("/proc/uptime").split()[0])
    except (ValueError, IndexError):
        uptime = None
    try:
        load = os.getloadavg()
    except (OSError, AttributeError):
        load = None
    rss = None
    m = re.search(r"VmRSS:\s+(\d+) kB", _read("/proc/self/status"))
    if m:
        rss = int(m.group(1)) * 1024
    return {"name": platform.node(), "kernel": platform.release(), "arch": platform.machine(),
            "cpu": cpu, "threads": os.cpu_count(), "mem": mem, "uptime": uptime, "load": load,
            "cmdline": _read("/proc/cmdline").strip()[:400], "rss": rss}


# ── everything together ────────────────────────────────────
def collect(cfg, store, capture, gpu, started, version, fresh=False):
    with _lock:
        now = time.time()
        if not fresh and _cache["info"] is not None and now - _cache["at"] < KEEP_S:
            return _cache["info"]
        if fresh or _slow["data"] is None or now - _slow["at"] > KEEP_SLOW_S:
            _slow["data"], _slow["at"] = slow_facts(cfg), now
        info = _collect(cfg, store, capture, gpu, started, version, _slow["data"], _slow["at"])
        _cache["info"], _cache["at"] = info, time.time()
        return info


def _collect(cfg, store, capture, gpu, started, version, slow, slow_at):
    now = time.time()
    res = results_usage(store)
    wm = whisper_models(cfg)
    lm = language_models(cfg)
    nv = nvidia(cfg)
    mc = machine()
    card = gpu.current()
    service = slow.get("service")

    # ── the disks ──
    places = [("Results", cfg.jobs_dir, res["total"]),
              ("Graphics card samples", os.path.join(cfg.data_dir, "gpu"), None),
              ("Whisper models", cfg.models_dir, wm["bytes"])]
    places += [("Language models", f["path"], f["bytes"]) for f in lm["folders"]]
    disks = []
    for label, path, size in places:
        if size is None:
            size = folder_bytes(path)[0] if os.path.isdir(path) else 0
        d = disk_of(path)
        if not d:
            continue
        disk = next((x for x in disks if x["dev"] == d["dev"]), None)
        if disk is None:
            disk = dict(d, holds=[], pct=round(100.0 * d["used"] / d["total"], 1) if d["total"] else 0)
            disks.append(disk)
        disk["holds"].append({"label": label, "path": path, "bytes": size,
                              "pct": round(100.0 * size / d["total"], 2) if d["total"] else 0})
    main_disk = disk_of(cfg.data_dir) or {"free": 0, "total": 0, "used": 0}

    # ── what looks wrong ──
    problems = []

    def problem(kind, title, text):
        problems.append({"kind": kind, "title": title, "text": text})

    said = (nv["said"] or card.get("said") or "")
    if nv["program"] and not nv["cards"]:
        low = said.lower()
        if "mismatch" in low:
            problem("err", "The graphics card driver was updated while the system was running",
                    "nvidia-smi says: %s\nThe driver on the disk and the one inside the running system are of "
                    "different versions, so no program reaches the card. A restart of the machine cures it." % said)
        elif "no devices were found" in low or "unable to determine the device handle" in low or "fallen off the bus" in low:
            problem("err", "The graphics card does not answer",
                    "nvidia-smi says: %s\nThe card is not on its bus any more. A restart of the programs does not "
                    "bring it back: the machine has to be switched off and on. The kernel log of that moment tells "
                    "more (journalctl -k | grep -iE \"xid|nvrm\")." % said)
        else:
            problem("err", "nvidia-smi does not show a graphics card", "It says: %s" % said)
    elif not nv["program"]:
        problem("warn", "nvidia-smi was not found",
                "Without it the graphics card is not watched. [gpu] nvidia_smi in config.ini names the program.")
    if nv["module"] and nv["library"] and nv["module"] != nv["library"]:
        problem("warn", "Two versions of the graphics card driver",
                "The running system has %s, nvidia-smi reports %s. A restart of the machine brings them together."
                % (nv["module"], nv["library"]))
    if slow.get("devices_asked") and not slow.get("devices") and nv["cards"]:
        problem("warn", "llama.cpp sees no graphics card",
                "nvidia-smi shows the card, but llama-server --list-devices lists none: this build of llama.cpp "
                "was most likely made without support for the card (for Vulkan: cmake -B build -DGGML_VULKAN=ON).")
    if not os.path.exists(cfg.whisper_cli):
        problem("err", "whisper-cli was not found", "Looked for %s. [paths] whisper_dir in config.ini names the folder of whisper.cpp."
                % cfg.whisper_cli)
    if shutil.which(cfg.ffmpeg) is None:
        problem("err", "ffmpeg was not found", "It prepares every recording for Whisper (sudo apt install ffmpeg).")
    if not lm["answers"]:
        problem("warn", "llama-server does not answer",
                "Asked at %s. Transcripts are still made; translations and summaries are not.%s"
                % (cfg.llama_url, (" The service %s is %s." % (service["unit"], service.get("state") or "unknown"))
                   if service and service.get("known") else ""))
    if wm["missing"]:
        problem("warn", "Methods name Whisper models that are not on this machine",
                "%s. A method that uses one of them fails when Whisper starts. In the folder of whisper.cpp: "
                "sh ./models/download-ggml-model.sh <name>" % ", ".join(wm["missing"]))
    if lm["missing"]:
        problem("warn", "Methods name language models that llama-server does not offer",
                "%s. A translation with one of them fails, or llama-server tries to download the model first."
                % ", ".join(lm["missing"]))
    if main_disk["total"] and main_disk["free"] < LOW_DISK_BYTES:
        problem("warn", "Little disk space is left",
                "%s free where the results are kept. Archiving the results with audio would free %s."
                % (fmt_size(main_disk["free"]), fmt_size(res["audio"])))
    if res["left_over"]:
        problem("warn", "Audio left in the Archive",
                "%s of audio lies in the folders of archived results: it could not be deleted when they were archived."
                % fmt_size(res["left_over"]))

    # ── the rows of the tables ──
    queue = store.status()
    devices = capture.devices() if capture.available() else []
    mem = mc["mem"]
    llama_version = lm["build"] or slow.get("llama_version") or ""
    programs = [
        ("Kuulotin", version or "", "Python %s, Flask %s" % (platform.python_version(), _flask_version())),
        ("whisper.cpp", slow.get("whisper_git") or ("found" if os.path.exists(cfg.whisper_cli) else "not found"),
         "; ".join(x for x in (slow.get("whisper_built"), cfg.whisper_dir) if x)),
        ("llama.cpp", llama_version or ("answers" if lm["answers"] else "no answer"),
         "; ".join(x for x in ((slow.get("llama_version") if lm["build"] else ""), slow.get("llama_built"),
                               slow.get("llama_bin")) if x)),
        ("ffmpeg", slow.get("ffmpeg") or "not found", shutil.which(cfg.ffmpeg) or ""),
        ("arecord (alsa-utils)", slow.get("arecord") or "not found", shutil.which(cfg.arecord) or ""),
        ("Graphics card driver", nv["library"] or ("not answering" if nv["program"] else "nvidia-smi not found"),
         "inside the running system: %s" % nv["module"] if nv["module"] else ""),
        ("Operating system", slow.get("os") or platform.system(), "kernel %s, %s" % (mc["kernel"], mc["arch"])),
    ]
    machine_rows = [
        ("Name", mc["name"]),
        ("Processor", "%s (%s threads)" % (mc["cpu"] or "unknown", mc["threads"] or "?")),
        ("Memory", "%s in all, %s available%s" % (
            fmt_size(mem.get("MemTotal")), fmt_size(mem.get("MemAvailable")),
            ("; swap %s, %s of it in use" % (fmt_size(mem["SwapTotal"]), fmt_size(mem["SwapTotal"] - mem.get("SwapFree", 0))))
            if mem.get("SwapTotal") else "; no swap") if mem else "unknown"),
    ]
    for c in nv["cards"]:
        machine_rows.append(("Graphics card", "%s, %s MiB of %s MiB in use, at %s%s" % (
            c["name"], c["mem_used"], c["mem_total"], c["bus"], (", VBIOS " + c["vbios"]) if c["vbios"] else "")))
    if card.get("state") == "ok" and card.get("temp") is not None:
        machine_rows.append(("Graphics card now", "%d °C%s" % (round(card["temp"]),
                             (", %.1f W" % card["power"]) if card.get("power") is not None else "")))
    if slow.get("devices"):
        machine_rows.append(("What llama.cpp sees", "\n".join(slow["devices"])))
    if mc["load"]:
        machine_rows.append(("Load", "%.2f, %.2f, %.2f (1, 5 and 15 minutes)" % mc["load"]))
    if mc["uptime"] is not None:
        machine_rows.append(("Running since", "%s (%s)" % (fmt_when(now - mc["uptime"]), fmt_age(mc["uptime"]))))
    if mc["cmdline"]:
        machine_rows.append(("Kernel started with", mc["cmdline"]))

    kuulotin_rows = [
        ("Version", version or ""),
        ("Running since", "%s (%s)%s" % (fmt_when(started), fmt_age(now - started),
                                         (", using %s of memory" % fmt_size(mc["rss"])) if mc["rss"] else "")),
        ("Settings", cfg.path if cfg.loaded else "built-in defaults (no config.ini)"),
        ("Address", "%s, port %d" % ("every address of this machine" if cfg.host == "0.0.0.0" else cfg.host, cfg.port)),
        ("Results are kept in", cfg.data_dir),
        ("Queue", (("working on %s" % queue["job_title"]) if queue["busy"] else "nothing running")
         + (", %d waiting" % queue["waiting"] if queue["waiting"] else "")),
        ("Sound devices", ", ".join("%s (%s)" % (d["label"], d["id"]) for d in devices)
         or ("none" if capture.available() else "arecord not found")),
        ("Live transcription", "whisper-server found, port %d" % cfg.live_port if os.path.exists(cfg.whisper_server)
         else "off: whisper-server not found"),
        ("Graphics card watch", "every %d s" % cfg.gpu_interval_s if cfg.gpu_interval_s else "off"),
        ("Largest upload", "%d MB" % cfg.max_upload_mb),
        ("Longest recording", "%d min" % cfg.max_record_min),
    ]
    llama_rows = [("Address", cfg.llama_url + (", answers" if lm["answers"] else ", no answer"))]
    if llama_version:
        llama_rows.append(("Version", llama_version))
    if service and service.get("known"):
        llama_rows.append(("Service", "%s%s: %s%s%s%s" % (
            service["unit"], " (of this user)" if service["user"] else "", service.get("state") or "unknown",
            (" (%s)" % service["sub"]) if service.get("sub") else "",
            (" since " + service["since"]) if service.get("since") else "",
            (", holding %s of memory, file cache included" % fmt_size(service["memory"])) if service.get("memory") else "")))
        if service.get("command"):
            llama_rows.append(("Started as", service["command"]))
    llama_rows.append(("Before Whisper runs", cfg.restart_cmd or "nothing (restart_cmd is empty)"))
    if lm["loaded"]:
        llama_rows.append(("Loaded now", ", ".join(lm["loaded"])))

    tiles = [
        {"label": "Disk space free", "value": fmt_size(main_disk["free"]),
         "sub": "of %s, where the results are" % fmt_size(main_disk["total"]),
         "state": "warn" if main_disk["total"] and main_disk["free"] < LOW_DISK_BYTES else ""},
        {"label": "Results", "value": fmt_size(res["total"]),
         "sub": "%d result%s, %s of it audio" % (res["kept"], "" if res["kept"] == 1 else "s", fmt_size(res["audio"]))},
        {"label": "Archive", "value": "%d result%s" % (res["archived"], "" if res["archived"] == 1 else "s"),
         "sub": "%s freed so far" % fmt_size(res["freed"])},
        {"label": "Models", "value": fmt_size(wm["bytes"] + lm["bytes"]),
         "sub": "Whisper %s, language models %s" % (fmt_size(wm["bytes"]), fmt_size(lm["bytes"]))},
        {"label": "Memory available", "value": fmt_size(mem.get("MemAvailable")) or "unknown",
         "sub": "of %s" % fmt_size(mem.get("MemTotal")) if mem else ""},
        {"label": "Graphics card", "value": ("%d °C" % round(card["temp"])) if card.get("state") == "ok" and card.get("temp") is not None
         else {"lost": "no answer", "none": "none found", "off": "not watched"}.get(card.get("state"), "…"),
         "sub": (nv["cards"][0]["name"] if nv["cards"] else card.get("name") or ""),
         "state": "err" if card.get("state") == "lost" or (nv["program"] and not nv["cards"]) else ""},
    ]
    return {"at": now, "at_text": time.strftime("%d %b %Y %H:%M:%S"), "zone": time.strftime("%Z"),
            "slow_at_text": fmt_when(slow_at), "tiles": tiles, "problems": problems, "disks": disks,
            "results": res, "whisper": wm, "llm": lm, "programs": programs, "machine": machine_rows,
            "kuulotin": kuulotin_rows, "llama": llama_rows}


def _flask_version():
    try:
        from importlib.metadata import version
        return version("flask")
    except Exception:                         # a version that cannot be read is no fault
        return "?"


# ── the same as plain text ─────────────────────────────────
def as_text(info):
    """The Status page as text: to keep with a note of a fault, or to paste where help is asked."""
    out = ["Kuulotin status, %s %s" % (info["at_text"], info["zone"]), ""]

    def head(title):
        out.extend([title, "-" * len(title)])

    def rows(pairs):
        width = max([len(str(p[0])) for p in pairs] + [1])
        for p in pairs:
            value = "; ".join(str(x) for x in p[1:] if x)
            lines = value.split("\n")
            out.append("%-*s  %s" % (width, p[0], lines[0]))
            for more in lines[1:]:
                out.append("%-*s  %s" % (width, "", more))
        out.append("")

    if info["problems"]:
        head("Needs a look")
        for p in info["problems"]:
            out.append("* %s" % p["title"])
            for line in p["text"].split("\n"):
                out.append("  " + line)
        out.append("")
    head("Programs")
    rows(info["programs"])
    head("Machine")
    rows(info["machine"])
    head("Kuulotin")
    rows(info["kuulotin"])
    head("llama-server")
    rows(info["llama"])

    head("Disks")
    for d in info["disks"]:
        out.append("%s free of %s (%s%% used)" % (fmt_size(d["free"]), fmt_size(d["total"]), d["pct"]))
        for h in d["holds"]:
            out.append("  %-22s %10s  %s" % (h["label"], fmt_size(h["bytes"]), h["path"]))
    out.append("")
    r = info["results"]
    head("Results")
    rows([("Results", "%d (%d with audio, %d text only)" % (r["kept"], r["with_audio"], r["text_only"])),
          ("Recordings as they came", fmt_size(r["original"])),
          ("Copies prepared for Whisper", fmt_size(r["prepared"])),
          ("Texts and records", fmt_size(r["texts"])),
          ("Archived", "%d, %s freed" % (r["archived"], fmt_size(r["freed"])))])

    w = info["whisper"]
    head("Whisper models (%s, %s)" % (w["folder"], fmt_size(w["bytes"])))
    for m in w["rows"]:
        out.append("  %-28s %10s  %-16s %s" % (m["name"], fmt_size(m["bytes"]), m["kind"],
                                               "%d method%s" % (m["methods"], "" if m["methods"] == 1 else "s") if m["methods"] else "no method"))
    out.append("")
    lm = info["llm"]
    head("Language models offered by llama-server")
    if not lm["rows"]:
        out.append("  none listed" if lm["answers"] else "  llama-server does not answer")
    for m in lm["rows"]:
        out.append("  %-58s %10s  %s%s" % (m["id"], fmt_size(m["bytes"]) or "?", m["state"] or "",
                                           ("  %d method%s" % (m["methods"], "" if m["methods"] == 1 else "s")) if m["methods"] else ""))
    out.append("")
    head("Model files on the disk (%s)" % fmt_size(lm["bytes"]))
    for f in lm["folders"]:
        out.append("  %s  %s, %d files" % (f["path"], fmt_size(f["bytes"]), f["files"]))
    for f in lm["files"]:
        out.append("  %-44s %-44s %10s" % (f["repo"], f["file"], fmt_size(f["bytes"])))
    out.append("")
    return "\n".join(out)
