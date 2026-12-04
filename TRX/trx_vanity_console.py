"""
TRX vanity queue runner for vanitygen-plusplus (OpenCL)
- Job queue (add/run/list/cancel), case-sensitive by default
- Does not write separate result files (results/ is unused)
- Writes results, including plaintext keys, to history.jsonl; the bot reads address/priv
"""
import argparse, os, sys, json, time, re, uuid, shutil, math, subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional
# Script is also invoked directly from the TRX directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prefix_policy import validate_engine_pattern, require_generation_enabled, validate_eth_output
try:
    import sys as _sys
    _sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    _sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass
ROOT = Path(os.environ['KASTOMA_TRX_ROOT'])
JOBS_DIR = ROOT / 'jobs'
DONE_DIR = ROOT / 'done'
TMP_DIR = ROOT / 'tmp'
HIST_FILE = ROOT / 'history.jsonl'
for p in (JOBS_DIR, DONE_DIR, TMP_DIR):
    p.mkdir(parents=True, exist_ok=True)
OCL_BIN = os.environ['KASTOMA_TRX_ENGINE_PATH']

def now_ts() -> float:
    return time.time()

def now_iso() -> str:
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

def human_time(sec: float) -> str:
    if sec <= 0:
        return '—'
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    d, h = divmod(h, 24)
    if d:
        return f'{d}d {h}h'
    if h:
        return f'{h}h {m}m'
    if m:
        return f'{m}m {s}s'
    return f'{s}s'

def eta50(difficulty: int, rate_keys_per_s: float) -> float:
    if rate_keys_per_s <= 0:
        return 0.0
    return math.log(2) * float(difficulty) / float(rate_keys_per_s)

def write_history(entry: dict):
    with open(HIST_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')

def job_path(jobid: str) -> Path:
    return JOBS_DIR / f'{jobid}.json'

def done_path(jobid: str) -> Path:
    return DONE_DIR / f'{jobid}.json'

def list_jobs() -> list[Path]:
    return sorted(JOBS_DIR.glob('*.json'))

def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding='utf-8'))

def save_json(p: Path, obj: dict):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
_re_diff = re.compile('^Difficulty:\\s*([0-9]+)', re.I)
_re_speed = re.compile('\\[([0-9]+(?:\\.[0-9]+)?)\\s*([MKGT]?)[kK]?ey/s\\]', re.I)
_SI = {'': 1.0, 'K': 1000.0, 'M': 1000000.0, 'G': 1000000000.0, 'T': 1000000000000.0}

def parse_speed(line: str) -> Optional[float]:
    m = _re_speed.search(line)
    if not m:
        return None
    val = float(m.group(1))
    unit = (m.group(2) or '').upper()
    return val * _SI.get(unit, 1.0)
_ADDR_RE = re.compile('^\\s*(?:[A-Z]{2,5}\\s+)?Address:\\s*(\\S+)')
_PRIV_RE = re.compile('^\\s*(?:[A-Z]{2,5}\\s+)?Privkey(?:\\s*\\(hex\\))?:\\s*(\\S+)', re.I)
_PUB_RE = re.compile('^\\s*Pubkey\\s*\\(hex\\):\\s*(\\S+)', re.I)

def parse_result(lines: list[str]) -> dict:
    """[deployment value removed]"""
    addr = priv = pub = None
    for s in lines:
        if addr is None:
            m = _ADDR_RE.match(s)
            if m:
                addr = m.group(1).strip()
                continue
        if priv is None:
            m = _PRIV_RE.match(s)
            if m:
                priv = m.group(1).strip()
                continue
        if pub is None:
            m = _PUB_RE.match(s)
            if m:
                pub = m.group(1).strip()
    return {'address': addr, 'priv': priv, 'pub': pub}
_BASE58_BAD = set('0OIl')
_HEX_OK = set('0123456789abcdefABCDEF')

def valid_pattern(coin: str, p: str) -> tuple[bool, str]:
    try:
        validate_engine_pattern(coin, p)
        require_generation_enabled(coin)
    except ValueError as exc:
        return False, str(exc)
    return True, ''

def run_job(job: dict) -> dict:
    """
    job = {
      "id": "...",
      "coin": "TRX",
      "pattern": "TLoVE",
      "device": 0,
      "case_insensitive": False
    }
    """
    jobid = job['id']
    coin = job.get('coin', 'TRX')
    pattern = job['pattern']
    device = int(job.get('device', 0))
    case_ins = bool(job.get('case_insensitive', False))
    ok, reason = valid_pattern(coin, pattern)
    if not ok:
        return {'ok': False, 'error': f'Pattern invalid: {reason}'}
    if case_ins:
        return {'ok': False, 'error': 'Only exact-case patterns are supported'}
    if not Path(OCL_BIN).exists():
        return {'ok': False, 'error': f'[deployment value removed]{OCL_BIN}'}
    cmd = [OCL_BIN, '-C', coin, '-d', str(device), '-1', pattern]
    if case_ins:
        cmd.insert(1, '-i')
    print(f'[{now_iso()}] RUN job={jobid} | {pattern} | dev={device}')
    print('CMD:', ' '.join(cmd))
    sys.stdout.flush()
    start = now_ts()
    lines: list[str] = []
    dif = None
    last_rate = None
    bin_dir = os.path.dirname(OCL_BIN) or '.'
    try:
        proc = subprocess.Popen(cmd, cwd=bin_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, universal_newlines=True)
    except Exception as e:
        return {'ok': False, 'error': f'spawn error: {e}'}
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            s = line.rstrip('\r\n')
            lines.append(s)
            print(s)
            m = _re_diff.search(s)
            if m:
                try:
                    dif = int(m.group(1))
                except:
                    pass
            r = parse_speed(s)
            if r:
                last_rate = r
    except Exception as e:
        proc.kill()
        return {'ok': False, 'error': f'read error: {e}'}
    finally:
        proc.wait()
    elapsed = now_ts() - start
    res = parse_result(lines)
    if not res.get('address') or not res.get('priv'):
        if any(('not possible' in x for x in lines)):
            return {'ok': False, 'error': 'Prefix not possible for this coin'}
        if any(('Invalid character' in x for x in lines)):
            bad = next((x for x in lines if 'Invalid character' in x), '')
            return {'ok': False, 'error': bad.strip() or 'Invalid character in prefix'}
        return {'ok': False, 'error': 'No result captured'}
    if coin == 'ETH':
        try:
            res['address'] = validate_eth_output(res['address'], pattern)
        except ValueError:
            return {'ok': False, 'error': 'ETH checksum or exact-prefix integrity failure'}
    hist = {'ts': now_iso(), 'jobid': jobid, 'coin': coin, 'pattern': pattern, 'device': device, 'difficulty': dif, 'rate_last': last_rate, 'eta50_guess': human_time(eta50(dif or 0, last_rate or 0.0)) if dif and last_rate else '—', 'elapsed_sec': round(elapsed, 3), 'address': res['address'], 'priv': res['priv'], 'ok': True}
    write_history(hist)
    return {'ok': True, 'elapsed': elapsed, 'difficulty': dif, 'rate_last': last_rate, 'address': res['address'], 'priv': res['priv'], 'out_dir': None, 'zip': None, 'zip_backend': 'in-bot'}

def cmd_add(args):
    ok, reason = valid_pattern(args.coin.upper(), args.pattern)
    if not ok or args.insensitive:
        raise ValueError(reason or 'Only exact-case patterns are supported')
    jobid = uuid.uuid4().hex[:10]
    job = {'id': jobid, 'coin': args.coin.upper(), 'pattern': args.pattern, 'device': args.device, 'case_insensitive': args.insensitive, 'note': args.note or ''}
    p = job_path(jobid)
    save_json(p, job)
    print(f'Added job {jobid}: {p}')

def cmd_list(_args):
    items = list_jobs()
    if not items:
        print('Queue is empty.')
        return
    for p in items:
        j = load_json(p)
        print(f"{p.stem}: {j['coin']} {j['pattern']} dev={j.get('device', 0)} {('-i' if j.get('case_insensitive') else '')}")

def cmd_cancel(args):
    p = job_path(args.jobid)
    if p.exists():
        target = done_path(args.jobid).with_suffix('.cancelled.json')
        shutil.move(str(p), str(target))
        print(f'Cancelled and moved to {target}')
    else:
        print('No such job in queue.')

def cmd_run(args):
    print(f'[{now_iso()}] Queue runner started. Bin: {OCL_BIN}')
    if not Path(OCL_BIN).exists():
        print(f'[deployment value removed]{OCL_BIN}')
        sys.exit(2)
    while True:
        jobs = list_jobs()
        if not jobs:
            if args.exit_when_empty:
                print('Queue empty. Exit.')
                return
            time.sleep(0.8)
            continue
        p = jobs[0]
        job = load_json(p)
        jid = job['id']
        try:
            res = run_job(job)
            if res.get('ok'):
                print(f"[{now_iso()}] ✅ DONE {jid} | addr={res.get('address')} | elapsed={res.get('elapsed'):.2f}s")
            else:
                print(f"[{now_iso()}] ❌ FAIL {jid} | {res.get('error')}")
                write_history({'ts': now_iso(), 'jobid': jid, 'ok': False, 'error': res.get('error'), 'pattern': job.get('pattern'), 'coin': job.get('coin')})
        except KeyboardInterrupt:
            print('\n[!] Interrupted by user.')
            break
        except Exception as e:
            print(f'[ERR] Job {jid} crashed: {e}')
            write_history({'ts': now_iso(), 'jobid': jid, 'ok': False, 'error': str(e), 'pattern': job.get('pattern'), 'coin': job.get('coin')})
        finally:
            try:
                shutil.move(str(p), str(done_path(jid)))
            except Exception:
                try:
                    p.unlink(missing_ok=True)
                except Exception:
                    pass
        if args.exit_when_empty and (not list_jobs()):
            print('Queue empty. Exit.')
            return
        time.sleep(0.2)

def main():
    ap = argparse.ArgumentParser(description='[deployment value removed]')
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('add', help='Add a job')
    a.add_argument('--coin', default='TRX')
    a.add_argument('--pattern', required=True)
    a.add_argument('--device', type=int, default=0)
    a.add_argument('--insensitive', action='store_true')
    a.add_argument('--note', default='')
    a.set_defaults(func=cmd_add)
    r = sub.add_parser('run', help='Run queue')
    r.add_argument('--exit-when-empty', action='store_true')
    r.set_defaults(func=cmd_run)
    l = sub.add_parser('list', help='List queue')
    l.set_defaults(func=cmd_list)
    c = sub.add_parser('cancel', help='Cancel job by id')
    c.add_argument('jobid')
    c.set_defaults(func=cmd_cancel)
    args = ap.parse_args()
    args.func(args)
if __name__ == '__main__':
    main()
