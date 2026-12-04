"""Offline syntax/configuration/secret heuristics. Never imports application modules."""
import ast
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
MODULES = ['kastoma_vanity_wrapper.py', 'TRX/trx_vanity_console.py', 'vast_worker.py']
PATTERNS = [r'\b\d{7,12}:[A-Za-z0-9_-]{30,}\b', r'gh[pousr]_[A-Za-z0-9]{20,}',
            r'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----',
            r'\b(?:10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+)\b',
            r'[A-Za-z]:\\\\Users\\\\', r'\b[0-9a-fA-F]{64}\b']
required = set()
for rel in MODULES:
    source = (ROOT / rel).read_text(encoding='utf-8')
    tree = ast.parse(source)
    compile(source, rel, 'exec')  # compilation only; no bytecode write or execution
    for pattern in PATTERNS:
        assert not re.search(pattern, source), f'Secret heuristic hit: {rel}'
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and ast.unparse(node.value) == 'os.environ':
            required.add(node.slice.value)
        if isinstance(node, ast.Call) and ast.unparse(node.func) == 'os.environ.get':
            required.add(node.args[0].value)
    print(rel + ': syntax / secret heuristic PASS')
example = (ROOT / '.env.example').read_text()
actual = {line.split('=', 1)[0] for line in example.splitlines() if '=' in line and not line.startswith('#')}
assert actual == required, 'Environment example drift'
assert all(not line.split('=', 1)[1] for line in example.splitlines() if '=' in line and not line.startswith('#'))
wrapper = ast.parse((ROOT / MODULES[0]).read_text())
admin = next(n for n in wrapper.body if isinstance(n, ast.AnnAssign) and getattr(n.target, 'id', '') == 'ADMIN_IDS')
assert isinstance(admin.value, ast.SetComp), 'Hardcoded admins'
cloud = ast.parse((ROOT / MODULES[2]).read_text())
entry = next(n for n in cloud.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'run_btc_6char')
assert any(isinstance(n, ast.Return) for n in entry.body[:3]), 'Cloud gate missing'
manifest = json.loads((ROOT / 'docs/source-integrity.json').read_text())
for rel in MODULES:
    assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == manifest[rel]['sha256']
for rel in ['prefix_policy.py', 'prefix_confirmation.py', 'queue_protocol.py']:
    compile((ROOT / rel).read_text(), rel, 'exec')
for p in ROOT.rglob('*'):
    assert not p.is_symlink(), 'Symlink in staging'
    assert p.suffix.lower() not in {'.exe', '.dll', '.zip', '.key', '.pem'}, 'Forbidden artifact'
print('Environment coverage / empty placeholders / cloud gate / hashes / artifact checks PASS')
