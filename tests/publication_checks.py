"""Offline publication inventory and heuristics; no application imports or network.
Not a comprehensive secret detector or a security certification.
"""
import ast
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST = {
    '.env.example', '.gitignore', 'README.md', 'SECURITY.md',
    'kastoma_vanity_wrapper.py', 'TRX/trx_vanity_console.py', 'vast_worker.py',
    'requirements-observed.txt', 'tests/static_checks.py', 'tests/publication_checks.py',
    'docs/architecture.md', 'docs/setup.md', 'docs/roadmap.md',
    'docs/third-party.md', 'docs/publication.md', 'docs/verification.md',
    'docs/source-integrity.json', 'docs/dependency-evidence.json',
    'docs/key-security-plan.md', 'docs/prefix-confirmation.md',
    'prefix_policy.py', 'prefix_confirmation.py', 'queue_protocol.py',
    'tests/test_queue_lifecycle.py', 'docs/queue-lifecycle.md',
    'tests/test_prefix_policy.py', 'tests/test_confirmation_flow.py', 'tests/test_runner_gate.py',
}
files = set()
for p in ROOT.rglob('*'):
    rel = p.relative_to(ROOT)
    if rel.parts[0] == '.git':
        continue
    assert not p.is_symlink(), f'Symlink: {rel}'
    if p.is_file():
        files.add(rel.as_posix())
assert files == ALLOWLIST, 'Publication inventory drift'
patterns = {
    'telegram': r'\b\d{7,12}:[A-Za-z0-9_-]{30,}\b',
    'github': r'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,})',
    'aws': r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
    'private-key': r'-----BEGIN (?:RSA |OPENSSH |EC |DSA |ENCRYPTED )?PRIVATE KEY-----',
    'ipv4': r'(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])',
    'email': r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',
    'user-path': r'(?:/home/|/Users/|[A-Za-z]:\\Users\\)[A-Za-z0-9_.-]+',
    'internal-host': r'\b[\w.-]+\.(?:internal|local|lan)\b',
    'wallet-or-wif': r'\b[123T5KL][1-9A-HJ-NP-Za-km-z]{25,51}\b',
    'eth-address': r'\b0x[0-9a-fA-F]{40}\b',
    'long-hex': r'\b[0-9a-fA-F]{64}\b',
}
# Only structured sha256 fields in the two evidence manifests may contain digests.
digests = set()
source = json.loads((ROOT / 'docs/source-integrity.json').read_text())
digests.update(row['sha256'] for row in source.values())
deps = json.loads((ROOT / 'docs/dependency-evidence.json').read_text())
for row in deps['distributions']:
    digests.update(item['sha256'] for item in row['licenses'])
for rel in sorted(files):
    text = (ROOT / rel).read_bytes().decode('utf-8')
    assert not re.search(r'[\u0400-\u04ff]', text), f'Untranslated Cyrillic: {rel}'
    assert all(ord(c) >= 32 or c in '\n\r\t' for c in text), f'Binary/control bytes: {rel}'
    if rel.endswith('.py'):
        ast.parse(text, filename=rel)
        compile(text, rel, 'exec')
    if rel.endswith('.json'):
        json.loads(text)
    for name, pattern in patterns.items():
        for hit in re.finditer(pattern, text):
            if name == 'long-hex' and rel in {'docs/source-integrity.json', 'docs/dependency-evidence.json'} and hit.group() in digests:
                continue
            # These are literal ordered Base58 character sets, not addresses/keys.
            if name == 'wallet-or-wif' and rel in {'kastoma_vanity_wrapper.py', 'prefix_policy.py', 'tests/publication_checks.py'} and hit.group() in {
                '123456789ABCDEFGHJKLMNPQRSUVYZabdefghijkmnpqrstvwz',
                '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz',
            }:
                continue
            raise AssertionError(f'Heuristic {name}: {rel}:{text[:hit.start()].count(chr(10)) + 1}; review without printing value')
    if rel.endswith('.md'):
        for target in re.findall(r'\]\(([^)]+)\)', text):
            if '://' not in target and not target.startswith('#'):
                assert ((ROOT / rel).parent / target.split('#')[0]).is_file(), f'Broken link: {rel}'
print(f'PASS: exact {len(files)}-file allowlist, UTF-8/no binary, syntax/JSON, links, all-file sensitive-data heuristics')
