"""Settings: built-in defaults, replaced by config.ini when that file exists."""
import configparser
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The data folder of the first version, when the page was called Radio Transcriber.
LEGACY_DATA_DIR = "~/radio_transcriber_data"

DEFAULTS = {
    "server": {"host": "0.0.0.0", "port": "8090"},
    "station": {"callsign": ""},
    "paths": {
        "whisper_dir": "~/whisper.cpp",
        "data_dir": "~/kuulotin_data",
        "ffmpeg": "ffmpeg",
    },
    "llama": {
        "url": "http://127.0.0.1:8080",
        # Frees the graphics card before Whisper runs. Leave empty to skip.
        "restart_cmd": "systemctl --user restart llama-server",
        "restart_wait_s": "3",
        "timeout_s": "3600",
    },
    "audio": {
        # Reads the sound devices of this machine (package alsa-utils).
        "arecord": "arecord",
        # Longest recording from a sound device, in minutes.
        "max_record_min": "120",
        # Sets the input socket and gain of a sound card, as chosen on the start page.
        "amixer": "amixer",
        # Plays the input to an output of this machine when monitoring is on (package alsa-utils).
        "aplay": "aplay",
        # yes: when the input of a card has changed from what was last used in Kuulotin
        # (as after a restart of the machine), set it back. no: only show what it is.
        "restore_input": "yes",
    },
    "live": {
        # whisper-server is started on this port (this machine only) for a live session.
        "port": "8091",
        # A piece of audio is sent to Whisper at a pause, or at the latest after this many seconds.
        "piece_max_s": "15",
    },
    "gpu": {
        # The graphics card is asked for its temperature and power at this interval,
        # in seconds, as long as Kuulotin runs. 0 switches the watch off.
        "interval_s": "5",
        "nvidia_smi": "nvidia-smi",
    },
    "schedules": {
        # The station list (page "Stations") is EiBi's schedule of the season. yes: Kuulotin looks
        # for a newer one by itself; no: only when "Check for a new list" is pressed.
        "update": "yes",
        # The server is not asked before the copy is this many days old.
        "update_days": "7",
        "eibi_url": "http://www.eibispace.de/dx/",
    },
    "limits": {"max_upload_mb": "1024"},
}


class Config:
    def __init__(self, path=None):
        cp = configparser.ConfigParser()
        cp.read_dict(DEFAULTS)
        self.path = path or os.path.join(HERE, "config.ini")
        self.loaded = bool(cp.read(self.path, encoding="utf-8"))

        self.host = cp.get("server", "host")
        self.port = cp.getint("server", "port")
        self.callsign = cp.get("station", "callsign").strip()

        self.whisper_dir = os.path.expanduser(cp.get("paths", "whisper_dir"))
        self.data_dir = os.path.expanduser(cp.get("paths", "data_dir"))
        self.migrated_from = None
        legacy = os.path.expanduser(LEGACY_DATA_DIR)
        if (cp.get("paths", "data_dir") == DEFAULTS["paths"]["data_dir"]
                and not os.path.exists(self.data_dir) and os.path.isdir(legacy)):
            os.rename(legacy, self.data_dir)          # keep the results made so far
            self.migrated_from = legacy
        self.ffmpeg = cp.get("paths", "ffmpeg")
        self.whisper_cli = os.path.join(self.whisper_dir, "build", "bin", "whisper-cli")
        self.whisper_server = os.path.join(self.whisper_dir, "build", "bin", "whisper-server")
        self.models_dir = os.path.join(self.whisper_dir, "models")
        self.jobs_dir = os.path.join(self.data_dir, "jobs")
        self.doc_dir = os.path.join(HERE, "doc")

        self.llama_url = cp.get("llama", "url").rstrip("/")
        self.restart_cmd = cp.get("llama", "restart_cmd").strip()
        self.restart_wait_s = cp.getfloat("llama", "restart_wait_s")
        self.llama_timeout_s = cp.getint("llama", "timeout_s")

        self.arecord = cp.get("audio", "arecord").strip() or "arecord"
        self.max_record_min = max(1, cp.getint("audio", "max_record_min"))
        self.amixer = cp.get("audio", "amixer").strip() or "amixer"
        self.aplay = cp.get("audio", "aplay").strip() or "aplay"
        self.restore_input = cp.getboolean("audio", "restore_input")

        self.live_port = cp.getint("live", "port")
        self.live_piece_max_s = min(28.0, max(6.0, cp.getfloat("live", "piece_max_s")))

        self.gpu_interval_s = max(0, cp.getint("gpu", "interval_s"))
        self.nvidia_smi = cp.get("gpu", "nvidia_smi").strip() or "nvidia-smi"

        self.sked_update = cp.getboolean("schedules", "update")
        self.sked_days = max(1, cp.getint("schedules", "update_days"))
        self.eibi_url = cp.get("schedules", "eibi_url").strip() or DEFAULTS["schedules"]["eibi_url"]
        self.sked_dir = os.path.join(self.data_dir, "schedules")

        self.max_upload_mb = cp.getint("limits", "max_upload_mb")
