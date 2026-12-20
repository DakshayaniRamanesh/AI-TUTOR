"""Explicit, non-destructive repair of missing notebook catalog projections.

Board JSON owns content. Existing conflicting SQL/index entries require review;
this service never deletes a board, changes its contents or guesses ownership.
Run maintenance with notebook writers stopped; this is not a distributed lock.
"""
from pathlib import Path
import json
import threading

from .database import Notebook, Subject, get_session_factory
from .json_files import read_json, write_json
from .paths import get_data_root

_lock = threading.RLock()


class NotebookRecovery:
    def __init__(self, root=None, session_factory=None):
        self.root = Path(root) if root is not None else get_data_root()
        self.Session = session_factory or get_session_factory()

    def _board(self, notebook_id):
        if not notebook_id or Path(notebook_id).name != notebook_id or any(c in notebook_id for c in '/\\:'):
            raise ValueError('Invalid notebook identifier')
        # Project only a healthy primary; restoring an older backup is a separate decision.
        board = json.loads((self.root / 'boards' / (notebook_id + '.json')).read_text(encoding='utf-8'))
        if not isinstance(board, dict) or board.get('board_id') != notebook_id or not isinstance(board.get('items'), list):
            raise ValueError('Board identity/content shape requires manual review')
        return board

    def _index(self):
        try:
            index = read_json(self.root / 'notebooks_index.json', list)
        except FileNotFoundError:
            return []
        if not all(isinstance(row, dict) and isinstance(row.get('id'), str) for row in index):
            raise ValueError('Index entries require manual review')
        if len({row['id'] for row in index}) != len(index):
            raise ValueError('Duplicate notebook index identities require manual review')
        return index

    def inspect(self):
        """Read-only inventory, including SQL-only and index-only missing boards."""
        index = self._index()
        ids = {row['id'] for row in index}
        ids.update(p.stem for p in (self.root / 'boards').glob('*.json'))
        ids.update(p.name[:-9] for p in (self.root / 'boards').glob('*.json.bak'))
        with self.Session() as db:
            sql_ids = {row[0] for row in db.query(Notebook.id).all()}
        ids.update(sql_ids)
        result = []
        for notebook_id in sorted(ids):
            row = {'notebook_id': notebook_id, 'indexed': any(r['id'] == notebook_id for r in index),
                   'registered': notebook_id in sql_ids,
                   'backup_present': (self.root / 'boards' / (notebook_id + '.json.bak')).exists()}
            try:
                board = self._board(notebook_id)
                row.update(readable_board=True, title=board.get('title'), subject_id=board.get('subject_id'))
            except (OSError, ValueError) as error:
                row.update(readable_board=False, error=str(error))
            result.append(row)
        return result

    def repair_missing(self, notebook_id):
        """Retryable insert-only repair; conflicts are never overwritten."""
        with _lock, self.Session() as db:
            board = self._board(notebook_id)
            index = self._index()
            subject_id = board.get('subject_id')
            title = board.get('title') or 'Untitled Notebook'
            existing = db.get(Notebook, notebook_id)
            if subject_id and db.get(Subject, subject_id) is None:
                raise ValueError('Unknown subject; ownership requires manual review')
            if existing and (existing.subject_id != subject_id or existing.name != title):
                raise ValueError('Conflicting SQL metadata requires manual review')
            entry = next((r for r in index if r['id'] == notebook_id), None)
            if entry and (entry.get('subject_id') != subject_id or entry.get('name') != title):
                raise ValueError('Conflicting index metadata requires manual review')
            if entry is None:
                index.append({'id': notebook_id, 'name': title, 'subject_id': subject_id,
                    'folder_id': None, 'created_at': board.get('created_at', ''),
                    'updated_at': board.get('updated_at', '')})
                write_json(self.root / 'notebooks_index.json', index, list)
            if existing is None:
                db.add(Notebook(id=notebook_id, name=title, subject_id=subject_id))
                db.commit()
            return {'notebook_id': notebook_id, 'index_added': entry is None, 'sql_added': existing is None}
