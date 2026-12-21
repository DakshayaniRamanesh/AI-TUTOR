"""Single-host worker and dependency-injected executor protocol."""
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
from threading import Event, Thread
from typing import Callable, Protocol

from .media_jobs import MediaJobError, MediaJobs
from .media_artifacts import MediaArtifacts


class OutcomeUncertain(Exception):
    """Executor cannot prove whether its work completed or stopped."""


class ConfirmedCancellation(Exception):
    """Executor confirms it stopped and did not complete a usable output."""


class ExecutionFailed(Exception):
    """Executor confirms it finished unsuccessfully, with no outstanding work."""


class WorkerBusy(Exception):
    pass


class Executor(Protocol):
    def __call__(self, kind: str, payload: dict, stage: Path,
                 cancellation_requested: Callable[[], bool]) -> dict[str, bytes]: ...


@contextmanager
def exclusive_worker(lock):
    """OS-released lock; never delete/replace a lock file while the service is in use."""
    with Path(lock).open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise WorkerBusy("A local media worker already holds the database lock.") from error
        yield


@dataclass(frozen=True)
class Worker:
    jobs: MediaJobs
    artifacts: MediaArtifacts
    target: str
    executors: dict[str, Executor]
    lock: Path

    def serve(self, stopped: Event, *, once=False):
        with exclusive_worker(self.lock):
            self.jobs.recover_exclusive(self.target)
            self._poll(stopped, once=once)

    def _poll(self, stopped, *, once=False):
        while not stopped.is_set():
            claimed = self.jobs.claim(self.target, tuple(self.executors))
            if claimed:
                self._execute(*claimed)
            if once:
                return
            if not claimed:
                stopped.wait(0.4)

    def _execute(self, job_id, claim):
        if not self.jobs.start(job_id, claim):
            return
        job = self.jobs.get(job_id)
        try:
            stage = self.artifacts.staging(job_id, claim)
        except (OSError, MediaJobError):
            self.jobs.finish(job_id, claim, "FAILED", error="artifact_invalid")
            return

        def cancelled():
            return self.jobs.get(job_id).state == "CANCEL_REQUESTED"

        try:
            outputs = self.executors[job.kind](job.kind, json.loads(job.payload), stage, cancelled)
        except ConfirmedCancellation:
            if not self.jobs.finish(job_id, claim, "CANCELLED"):
                self.jobs.finish(job_id, claim, "UNCERTAIN", error="execution_unconfirmed")
        except ExecutionFailed:
            self.jobs.finish(job_id, claim, "FAILED", error="executor_failed")
        except Exception:
            # Unknown exceptions do not establish that an external action has stopped.
            self.jobs.finish(job_id, claim, "UNCERTAIN", error="execution_unconfirmed")
        else:
            try:
                result = self.artifacts.publish(job, claim, outputs)
            except (OSError, MediaJobError, TypeError, AttributeError):
                self.jobs.finish(job_id, claim, "FAILED", error="artifact_invalid")
            else:
                self.jobs.finish(job_id, claim, "SUCCEEDED", result=result)


@contextmanager
def background_worker(worker):
    # Hold the lock until the actual worker finishes, even after service shutdown.
    stopped, ready = Event(), Event()
    errors = []

    def run():
        try:
            with exclusive_worker(worker.lock):
                worker.jobs.recover_exclusive(worker.target)
                ready.set()
                worker._poll(stopped)
        except Exception as exc:
            errors.append(exc)
            ready.set()

    thread = Thread(target=run, daemon=True, name="owned-media-worker")
    thread.start()
    if not ready.wait(10):
        stopped.set()
        raise WorkerBusy("The local media worker could not start.")
    if errors:
        raise WorkerBusy("The local media worker could not acquire or recover the database.") from errors[0]
    try:
        yield
    finally:
        stopped.set()
        thread.join(timeout=2)
