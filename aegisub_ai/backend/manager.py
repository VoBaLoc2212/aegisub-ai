"""One isolated local compute worker at a time, with persistent queue recovery."""

import logging
import os
import sqlite3
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from .store import Store, atomic_json

PROJECT = Path(__file__).resolve().parents[2]
COMPUTE_LOCK = PROJECT / "outputs" / "ai-compute.lock"
LOG = logging.getLogger(__name__)


class WorkerLock:
    def __init__(self, path):
        self.path = path
        self.file = None

    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open("a+b")
        try:
            if os.name == "nt":
                import msvcrt

                self.file.seek(0, 2)
                if self.file.tell() == 0:
                    self.file.write(b"0")
                    self.file.flush()
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.file.close()
            self.file = None
            raise RuntimeError("Another backend worker is already active") from exc

    def release(self):
        if self.file:
            self.file.close()
            self.file = None


class ComputeLock:
    """Serialize desktop requests with backend workers across processes."""

    def __init__(self, path=COMPUTE_LOCK):
        self.local = threading.Lock()
        self.path = Path(path)
        self.file_lock = None

    def __enter__(self):
        self.local.acquire()
        try:
            while True:
                lock = WorkerLock(self.path)
                try:
                    lock.acquire()
                    self.file_lock = lock
                    return self
                except RuntimeError:
                    time.sleep(0.2)
        except BaseException:
            self.local.release()
            raise

    def __exit__(self, *exc):
        try:
            self.file_lock.release()
            self.file_lock = None
        finally:
            self.local.release()


class Manager:
    def __init__(self, store, project=PROJECT, command=None):
        self.store = store
        self.project = Path(project)
        self.command = command or self.default_command
        self.stop_event = threading.Event()
        self.wake = threading.Event()
        self.lock = WorkerLock(store.root / "worker.lock")
        self.thread = None
        self.last_error = None

    @staticmethod
    def default_command(path):
        return [sys.executable, "-X", "utf8", "-u", "-m", "aegisub_ai.backend.worker", str(path)]

    def start(self):
        self.lock.acquire()
        try:
            self.store.recover()
            self.stop_event.clear()
            self.last_error = None
            self.thread = threading.Thread(target=self.loop, name="aegisub-ai-worker", daemon=True)
            self.thread.start()
        except BaseException:
            self.lock.release()
            raise

    def notify(self):
        self.wake.set()

    def stop(self):
        self.stop_event.set()
        self.notify()
        if self.thread:
            self.thread.join(20)
            if self.thread.is_alive():
                raise RuntimeError("Worker did not terminate")
        self.lock.release()

    def readiness(self):
        alive = bool(self.thread and self.thread.is_alive())
        return {"alive": alive, "ready": alive and not self.stop_event.is_set() and self.last_error is None,
                "error": self.last_error}

    def loop(self):
        pending = None
        delay = 0.25
        while not self.stop_event.is_set():
            try:
                if pending is not None:
                    self.store.finish(pending, "failed", "Worker interrupted by queue storage error; submit a new job")
                    pending = None
                job = self.store.claim()
                self.last_error = None
                delay = 0.25
                if job is None:
                    self.wake.wait(0.5)
                    self.wake.clear()
                    continue
                pending = job["id"]
                self.execute(job)
                pending = None
            except sqlite3.OperationalError as exc:
                self.last_error = "Queue storage temporarily unavailable"
                LOG.warning("Queue storage error: %s", type(exc).__name__)
                self.stop_event.wait(delay)
                delay = min(delay * 2, 5.0)
            except Exception:
                self.last_error = "Unexpected worker failure"
                LOG.exception("Worker stopped unexpectedly")
                if pending is not None:
                    try:
                        self.store.finish(pending, "failed", "Unexpected worker failure; see backend log")
                    except sqlite3.Error:
                        LOG.exception("Failed to mark interrupted job")
                return

    @staticmethod
    def terminate(process):
        if process.poll() is None:
            if os.name == "nt":
                try:
                    subprocess.run(
                        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        timeout=4, check=False,
                    )
                except (OSError, subprocess.TimeoutExpired):
                    pass
                if process.poll() is None:
                    process.terminate()
            else:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    process.kill()
                else:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                process.wait(5)

    def execute(self, job):
        job_id = job["id"]
        try:
            self.store.directory(job_id)
        except (OSError, KeyError):
            self.store.finish(job_id, "failed", "Unsafe or unavailable job storage")
            return
        compute = WorkerLock(self.project / "outputs" / "ai-compute.lock")
        waiting = False
        while not self.stop_event.is_set():
            current = self.store.get(job_id)
            if current and current["cancel_requested"]:
                self.store.finish(job_id, "cancelled")
                return
            try:
                compute.acquire()
                break
            except RuntimeError:
                if not waiting:
                    try:
                        atomic_json(self.store.job_path(job_id, "progress.json", kind="file", missing_ok=True),
                                    {"stage": "waiting_compute", "percent": 0})
                    except (OSError, KeyError):
                        self.store.finish(job_id, "failed", "Unsafe or unavailable job storage")
                        return
                    waiting = True
                self.stop_event.wait(0.4)
            except OSError:
                self.store.finish(job_id, "failed", "Cannot acquire the compute resource lock")
                return
        else:
            self.store.finish(job_id, "failed", "Backend stopped while waiting for compute")
            return
        try:
            self.execute_claimed(job)
        finally:
            compute.release()

    def execute_claimed(self, job):
        job_id = job["id"]
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["AEGISUB_BACKEND_PARENT_PID"] = str(os.getpid())
        try:
            path = self.store.directory(job_id)
            with self.store.job_path(job_id, "worker.log", kind="file", missing_ok=True).open("ab") as log:
                process = subprocess.Popen(
                    self.command(path),
                    cwd=self.project,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    start_new_session=os.name != "nt",
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
                )
                try:
                    while process.poll() is None:
                        if self.stop_event.wait(0.4):
                            self.terminate(process)
                            self.store.finish(job_id, "failed", "Backend stopped during execution")
                            return
                        current = self.store.get(job_id)
                        if current and current["cancel_requested"]:
                            self.terminate(process)
                            self.store.finish(job_id, "cancelled")
                            return
                    if process.returncode == 0 and self.store.job_path(
                            job_id, "result_manifest.json", kind="file", missing_ok=True).is_file():
                        self.store.finish(job_id, "succeeded")
                    else:
                        self.store.finish(job_id, "failed", "Worker failed. See the job log.")
                finally:
                    self.terminate(process)
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            self.store.finish(job_id, "failed", f"Unable to execute worker: {type(exc).__name__}")
