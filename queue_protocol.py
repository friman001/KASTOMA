"""Local-filesystem queue v2: atomic publication, exclusive claim, stop acknowledgement.

A terminal receipt is written only by the owner after its engine is reaped.
Cancellation tombstones are retained: cancelling before publication is safe.
Claims are never stolen (a crashed owner requires operator reconciliation).
"""
import json
import os
import re
import uuid
from pathlib import Path


class QueueProtocol:
    def __init__(self, root):
        self.root = Path(root)
        for name in ('jobs', 'claims', 'cancel', 'terminal'):
            (self.root / name).mkdir(parents=True, exist_ok=True)

    def path(self, kind, jobid):
        if not re.fullmatch(r'[0-9a-f]{10,32}', jobid):
            raise ValueError('Invalid job ID')
        return self.root / kind / (jobid + '.json')

    def atomic(self, path, value):
        temp = path.with_suffix('.' + uuid.uuid4().hex + '.tmp')
        try:
            with temp.open('x', encoding='utf-8') as stream:
                json.dump(value, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)

    def publish(self, job):
        self.atomic(self.path('jobs', job['id']), dict(job, protocol=2))

    def claim(self, jobid):
        try:
            self.path('claims', jobid).mkdir()
            return True
        except FileExistsError:
            return False

    def cancel(self, jobid):
        self.atomic(self.path('cancel', jobid), {'cancel': True})

    def cancelled(self, jobid):
        return self.path('cancel', jobid).exists()

    def finish(self, jobid, status):
        self.atomic(self.path('terminal', jobid), {'protocol': 2, 'status': status})

    def terminal(self, jobid):
        try:
            value = json.loads(self.path('terminal', jobid).read_text(encoding='utf-8'))
        except FileNotFoundError:
            return None
        if value.get('protocol') != 2 or value.get('status') not in ('ok', 'failed', 'cancelled'):
            raise ValueError('Invalid queue receipt')
        return value
