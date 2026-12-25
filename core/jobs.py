"""Jobs: one folder per transcription, and one worker that runs them in turn.

The graphics card holds only one large model at a time, so jobs never run
side by side: a second upload waits in the queue.

A job that records from a sound device has the state "recording" first. It is
not in the queue yet: recording needs no graphics card, so other jobs run on.

A finished job can be archived: its audio is deleted and its texts stay. The
job then carries "archived" and is listed on the Archive page, not among the
results.
"""
import json
import os
import queue
import re
import secrets
import shutil
import threading
import time

JOB_ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}$")
# What counts as audio in the folder of a job: the recording as it came, and the copy made for Whisper.
AUDIO_EXT = {".wav", ".mp3", ".ogg", ".oga", ".flac", ".m4a", ".opus", ".aac", ".wma"}


class JobStore:
    def __init__(self, jobs_dir):
        self.jobs_dir = jobs_dir
        os.makedirs(jobs_dir, exist_ok=True)
        self.lock = threading.RLock()
        self.live = {}                    # job id -> state of jobs queued or running
        self.queue = queue.Queue()
        self.current = None
        self._mark_interrupted()

    # ── paths ──────────────────────────────────────────────
    def dir(self, job_id):
        if not JOB_ID_RE.match(job_id or ""):
            raise KeyError(job_id)
        return os.path.join(self.jobs_dir, job_id)

    def path(self, job_id, name):
        return os.path.join(self.dir(job_id), name)

    # ── reading and writing ────────────────────────────────
    def new_id(self):
        return time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)

    def create(self, job):
        os.makedirs(self.dir(job["id"]), exist_ok=True)
        with self.lock:
            self.live[job["id"]] = job
        self.save(job)

    def save(self, job):
        with self.lock:
            data = json.dumps(job, ensure_ascii=False, indent=1)
        tmp = self.path(job["id"], "job.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, self.path(job["id"], "job.json"))

    def get(self, job_id):
        """The state of a job: the live copy while it runs, else the stored one."""
        with self.lock:
            if job_id in self.live:
                return json.loads(json.dumps(self.live[job_id]))
        try:
            with open(self.path(job_id, "job.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError, KeyError):
            return None

    def list(self):
        jobs = []
        for name in sorted(os.listdir(self.jobs_dir), reverse=True):
            if JOB_ID_RE.match(name):
                job = self.get(name)
                if job:
                    jobs.append(job)
        return jobs

    def delete(self, job_id):
        with self.lock:
            if job_id in self.live:
                return False              # recording, queued or running: not deleted
        shutil.rmtree(self.dir(job_id), ignore_errors=True)
        return True

    # ── audio, and archiving ───────────────────────────────
    def audio_files(self, job_id):
        """The audio files in the folder of a job, as (name, bytes)."""
        out = []
        try:
            folder = self.dir(job_id)
            for name in sorted(os.listdir(folder)):
                path = os.path.join(folder, name)
                if os.path.splitext(name)[1].lower() in AUDIO_EXT and os.path.isfile(path) and not os.path.islink(path):
                    out.append((name, os.path.getsize(path)))
        except (OSError, KeyError):
            pass
        return out

    def audio_bytes(self, job_id):
        return sum(size for _name, size in self.audio_files(job_id))

    def archive(self, job_id):
        """Delete the audio of a finished job and keep its texts.

        Returns the job as it is afterwards; None if there is no such job, or it is recording,
        waiting or running. The job is marked first and its audio deleted second: if the program
        is stopped in between, audio is left over, and a result never points at audio that is gone.
        """
        with self.lock:
            if job_id in self.live:
                return None
            job = self.get(job_id)
            if not job or job.get("status") not in ("done", "error"):
                return None
            if job.get("archived"):
                return job
            files = self.audio_files(job_id)
            job["archived"] = {"at": time.time(), "freed": 0, "files": 0,
                               "input_file": job.get("input_file") or "",
                               "had_audio": bool(files)}
            job["input_file"] = ""            # nothing to play, and nothing to run again
            self.save(job)
            freed = count = 0
            for name, size in files:
                try:
                    os.remove(self.path(job_id, name))
                    freed += size
                    count += 1
                except OSError:
                    pass
            job["archived"].update(freed=freed, files=count, left=len(files) - count)
            self.save(job)
            return job

    def update(self, job, **changes):
        with self.lock:
            job.update(changes)

    def amend(self, job_id, **changes):
        """Change fields of a job whatever state it is in, and store it. Returns the job, or None."""
        with self.lock:
            job = self.live.get(job_id)
            if job is not None:
                job.update(changes)
        if job is None:
            job = self.get(job_id)
            if not job:
                return None
            job.update(changes)
        self.save(job)
        return job

    def finish(self, job):
        self.save(job)
        with self.lock:
            self.live.pop(job["id"], None)

    def _mark_interrupted(self):
        """Jobs left unfinished by an earlier run of the program."""
        for name in os.listdir(self.jobs_dir):
            if not JOB_ID_RE.match(name):
                continue
            job = self.get(name)
            if job and job.get("summary_state") in ("queued", "running"):
                # A summary that was waiting or being written: it is simply not there.
                job["summary_state"], job["task"] = "", None
                self.save(job)
            if job and job.get("status") in ("recording", "queued", "running"):
                job["error"] = ("The program was stopped while this recording was being made."
                                if job["status"] == "recording" else
                                "The program was stopped while this job was waiting or running.")
                job["status"] = "error"
                self.save(job)

    # ── the worker ─────────────────────────────────────────
    def start_worker(self, run_job):
        def loop():
            while True:
                job_id = self.queue.get()
                with self.lock:
                    job = self.live.get(job_id)
                    self.current = job_id
                if job is not None:
                    try:
                        while run_job(job):           # True: the job goes on at once (a live session that listens on)
                            pass
                    except Exception as exc:          # a fault in the program itself
                        self.update(job, status="error", error="Internal error: %r" % (exc,))
                    self.finish(job)
                    if job.get("discard"):            # a live session the user threw away
                        self.delete(job["id"])
                with self.lock:
                    self.current = None

        threading.Thread(target=loop, name="job-worker", daemon=True).start()

    def enqueue(self, job_id):
        self.queue.put(job_id)

    def status(self):
        with self.lock:
            cur = self.live.get(self.current) if self.current else None
            waiting = sum(1 for j in self.live.values()
                          if j.get("status") == "queued" or j.get("summary_state") == "queued")
            return {
                "busy": cur is not None,
                "job_id": cur["id"] if cur else None,
                "job_title": cur["title"] if cur else None,
                # A finished job that is in work again is having its summary made.
                "step": ("summary" if cur and cur.get("summary_state") in ("queued", "running")
                         else cur.get("step") if cur else None),
                "waiting": waiting,
            }
