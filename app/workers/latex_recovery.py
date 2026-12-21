"""Reattach the original scoped job from the desktop journal without submission."""
import time

from PyQt6.QtCore import QThread, pyqtSignal

from app.workers.media_client import MediaClient, MediaClientError, enabled


class LatexRecoveryWorker(QThread):
    progress = pyqtSignal(str, int)
    recovered = pyqtSignal(object, object, str)

    def __init__(self, actor, notebook, scope, parent=None):
        super().__init__(parent)
        self.actor, self.notebook, self.scope = actor, notebook, scope

    def run(self):
        if not enabled():
            return
        draft = None
        try:
            client = MediaClient(self.actor)
            draft, alias = client.latex_recovery(self.notebook, self.scope)
            if self.isInterruptionRequested():
                return
            if alias is None:
                if draft is not None:
                    self.recovered.emit(draft, None, "")
                return
            result = client.run(alias, observe_only=True, context=(self.notebook,),
                                stopped=self.isInterruptionRequested, pause=time.sleep,
                                progress=self.progress.emit)
            if result is None or self.isInterruptionRequested():
                return
            # Recheck immediately before presenting in case another desktop client
            # changed the draft or registered a more recent request while polling.
            current = client.latex_recovery(self.notebook, self.scope)
            if current != (draft, alias):
                return
            source = result.get("tex")
            if source is not None:
                source = source.decode("utf-8")
            else:
                source = draft
            path = client.save_playback(alias, result["pdf"], "pdf") if "pdf" in result else None
            if not self.isInterruptionRequested():
                self.recovered.emit(source, path, "")
        except (MediaClientError, OSError, UnicodeError) as error:
            if not self.isInterruptionRequested():
                # The original job and source remain available; nothing is submitted
                # and no previous export destination is reopened by this worker.
                message = str(error) if isinstance(error, MediaClientError) else "Could not read the original output."
                self.recovered.emit(draft, None, message)
