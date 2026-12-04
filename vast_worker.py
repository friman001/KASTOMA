"""[deployment value removed]"""
import asyncio
import json
import os
import re
import subprocess
import time
VAST_SSH_KEY = os.environ.get('KASTOMA_VAST_SSH_KEY_PATH', '')
VAST_CLI = os.environ.get('KASTOMA_VAST_CLI', '')
BINS_DIR = os.environ.get('KASTOMA_VAST_BINS_DIR', '')
INSTANCE_FILE = os.environ.get('KASTOMA_VAST_INSTANCE_FILE', '')
SEARCH_MAX_SEC = 2400

def _load_instance() -> dict:
    """[deployment value removed]"""
    try:
        with open(INSTANCE_FILE, 'r') as f:
            return json.load(f)
    except Exception:
        return {}

def _ssh(host: str, port: int, cmd: str, timeout: int=60) -> tuple[int, str]:
    """Run a command on the server over SSH (bash -s)."""
    ssh_cmd = ['ssh', '-o', 'StrictHostKeyChecking=no', '-o', 'ConnectTimeout=10', '-i', VAST_SSH_KEY, '-p', str(port), f'root@{host}', 'bash -s']
    r = subprocess.run(ssh_cmd, input=cmd, capture_output=True, text=True, timeout=timeout + 15)
    return (r.returncode, (r.stdout + r.stderr).strip())

def _ensure_binary(host: str, port: int) -> bool:
    """Upload the binary if it is missing from the server."""
    rc, out = _ssh(host, port, 'test -f /root/VanitySearch && echo YES || echo NO', timeout=15)
    if 'YES' in out:
        return True
    bin_path = os.path.join(BINS_DIR, 'VanitySearch_sm61')
    if not os.path.exists(bin_path):
        return False
    scp_cmd = ['scp', '-o', 'StrictHostKeyChecking=no', '-o', 'ConnectTimeout=10', '-i', VAST_SSH_KEY, '-P', str(port), bin_path, f'root@{host}:/root/VanitySearch']
    r = subprocess.run(scp_cmd, capture_output=True, text=True, timeout=60)
    if r.returncode == 0:
        _ssh(host, port, 'chmod +x /root/VanitySearch', timeout=10)
        return True
    return False

async def run_btc_6char(prefix: str, progress_cb=None) -> dict:
    """
    Legacy six-character BTC vanity search on a persistent GPU server; disabled in this copy.
    Returns {"ok": True, "address": ..., "wif": ..., "hex": ...}
    or {"ok": False, "error": ...}
    """

    async def _progress(msg: str):
        if progress_cb:
            await progress_cb(msg)
    # Public staging: cloud execution intentionally disabled.
    return {'ok': False, 'error': 'Cloud execution is disabled in this staging copy'}
    inst = _load_instance()
    if not inst:
        return {'ok': False, 'error': '[deployment value removed]'}
    host = inst['ssh_host']
    port = inst['ssh_port']
    await _progress('🔌 Connecting to GPU server…')
    try:
        rc, out = _ssh(host, port, 'echo ONLINE', timeout=15)
        if 'ONLINE' not in out:
            return {'ok': False, 'error': f'GPU server not responding: {out[:200]}'}
    except Exception as e:
        return {'ok': False, 'error': f'SSH failed: {e}'}
    if not _ensure_binary(host, port):
        return {'ok': False, 'error': 'VanitySearch binary not found on server'}
    await _progress(f'⚡ Searching `{prefix}` on GTX 1080 Ti…\n_(this may take up to 30 min for 6-char prefix)_')
    t_start = time.time()
    run_cmd = f"nohup /root/VanitySearch -gpu -stop '{prefix}' > /tmp/vs_out.txt 2>&1 & echo $!"
    rc0, pid_str = _ssh(host, port, run_cmd, timeout=15)
    pid = pid_str.strip().split()[-1] if pid_str.strip() else ''
    sout = ''
    while time.time() - t_start < SEARCH_MAX_SEC:
        await asyncio.sleep(20)
        elapsed = int(time.time() - t_start)
        _, sout = _ssh(host, port, 'cat /tmp/vs_out.txt 2>/dev/null', timeout=15)
        if 'Priv (WIF):' in sout or 'Addr:' in sout:
            break
        speed = ''
        for line in sout.split('\n'):
            if 'Mkey/s' in line:
                speed = line.strip()[-60:]
        mins = elapsed // 60
        secs = elapsed % 60
        await _progress(f"⚡ Searching `{prefix}`…\n⏱ {mins}m {secs}s elapsed\n{('📊 ' + speed if speed else '')}")
    else:
        if pid:
            _ssh(host, port, f'kill {pid} 2>/dev/null', timeout=5)
        return {'ok': False, 'error': 'Search timeout (40 min exceeded)'}
    if pid:
        _ssh(host, port, f'kill {pid} 2>/dev/null', timeout=5)
    try:
        pass
    except subprocess.TimeoutExpired:
        return {'ok': False, 'error': 'Search timeout'}
    addr = wif = hexkey = None
    for line in sout.split('\n'):
        line = line.strip()
        if line.startswith('Addr:'):
            addr = line.split('Addr:')[-1].strip()
        elif line.startswith('Priv (WIF):'):
            wif = line.split('Priv (WIF):')[-1].strip()
        elif line.startswith('Priv (HEX):'):
            hexkey = line.split('Priv (HEX):')[-1].strip()
    if not addr or not addr.startswith(prefix):
        return {'ok': False, 'error': f'Search failed. Output:\n{sout[-400:]}'}
    elapsed = time.time() - t_start
    await _progress(f'✅ Found in {elapsed:.0f}s!')
    return {'ok': True, 'address': addr, 'wif': wif, 'hex': hexkey, 'elapsed': elapsed}

async def run_trx_6char_local(prefix: str, progress_cb=None) -> dict:
    """[deployment value removed]"""
    import sys
    from pathlib import Path
    TRX_ROOT = Path(os.environ['KASTOMA_TRX_ROOT'])
    TRX_CONSOLE = Path(os.environ['KASTOMA_TRX_CONSOLE_PATH'])
    TRX_HIST = TRX_ROOT / 'history.jsonl'
    if progress_cb:
        await progress_cb(f'🔎 Searching TRX `T{prefix}`…')
    pattern = 'T' + prefix[:1].upper() + prefix[1:]
    proc = await asyncio.create_subprocess_exec(sys.executable, '-u', str(TRX_CONSOLE), 'add', '--pattern', pattern, '--device', '0', cwd=str(TRX_ROOT), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out_b, _ = await proc.communicate()
    out = out_b.decode('utf-8', 'ignore') if out_b else ''
    m = re.search('Added job ([0-9a-f]{10})', out, re.I)
    if not m:
        return {'ok': False, 'error': f'Failed to add TRX job: {out[:300]}'}
    jobid = m.group(1)
    t0 = time.time()
    while time.time() - t0 < 300:
        await asyncio.sleep(1)
        if TRX_HIST.exists():
            with TRX_HIST.open('r', encoding='utf-8') as f:
                for line in reversed(f.readlines()[-200:]):
                    if jobid in line:
                        try:
                            h = json.loads(line)
                            if h.get('ok'):
                                return {'ok': True, 'address': h['address'], 'priv': h['priv']}
                            else:
                                return {'ok': False, 'error': h.get('error', 'unknown')}
                        except Exception:
                            pass
    return {'ok': False, 'error': 'Timeout waiting for TRX result'}
