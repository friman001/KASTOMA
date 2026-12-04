import asyncio
import os, re, sys, math, time, zipfile, tempfile, json
from pathlib import Path
from datetime import datetime
from telegram import Update, InputFile, ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
from telegram.error import BadRequest
try:
    from vast_worker import run_btc_6char as _vast_btc_6, run_trx_6char_local as _vast_trx_6
    VAST_WORKER_OK = True
except ImportError:
    VAST_WORKER_OK = False
TELEGRAM_BOT_TOKEN = os.environ['TELEGRAM_BOT_TOKEN']
VANITY_EXE = Path(os.environ['KASTOMA_BTC_ENGINE_PATH'])
USE_GPU = True
TRX_ROOT = Path(os.environ['KASTOMA_TRX_ROOT'])
TRX_HIST = TRX_ROOT / 'history.jsonl'
TRX_CONSOLE = Path(os.environ['KASTOMA_TRX_CONSOLE_PATH'])
TRX_PYEXE = sys.executable
TRX_FOUND_TXT = TRX_ROOT / 'trx_found_keys.txt'
MAX_PREFIX_LEN = 5
MIN_VISUAL_SECONDS = 5.0
WAIT_TIMEOUT_SEC = 1800
POLL_INTERVAL_SEC = 1.5
VANITYSEARCH_GH = 'https://github.com/JeanLucPons/VanitySearch'
TRX_ENGINE_GH = 'https://github.com/venomous0x/vanitygen-plusplus'
USE_WELCOME_VIDEO = False
WELCOME_TG_FILE_ID = os.environ.get('KASTOMA_WELCOME_TG_FILE_ID', '')
LOGO_LOCAL = Path(os.environ['KASTOMA_LOGO_PATH'])
GEN_BTN = '🚀 Generate'
INFO_BTN = '✨ Why vanity?'
REPLY_KB = ReplyKeyboardMarkup([[GEN_BTN, INFO_BTN]], resize_keyboard=True, is_persistent=True, one_time_keyboard=False)
DELETE_USER_TEXT = True
USER_TEXT_TTL = 30
KEEP_LOCAL_FILES = False
SHOW_CONSOLE_PROGRESS = True
SAVE_ALL_TO_TXT = True
KEYS_ARCHIVE_TXT = Path(os.environ['KASTOMA_DATA_DIR']) / 'generated_keys.txt'
STATE_SNAPSHOT_FILE = Path(os.environ['KASTOMA_DATA_DIR']) / 'state_snapshot.json'
DONATE_BTC = os.environ.get('KASTOMA_DONATE_BTC', '')
START_DEBOUNCE_SEC = 2.0
CHANNEL_USERNAME = os.environ['KASTOMA_CHANNEL_USERNAME']
ADMIN_IDS: set[int] = {int(x.strip()) for x in os.environ['KASTOMA_ADMIN_IDS'].split(',') if x.strip()}
DAILY_LIMIT = 3
COINS = {'BTC': {'first_char': '1', 'alphabet': 'b58', 'max_len': 5, 'case_insensitive': False}, 'TRX': {'first_char': 'T', 'alphabet': 'b58', 'max_len': 5, 'case_insensitive': False}, 'ETH': {'first_char': '0x', 'alphabet': 'hex', 'max_len': 6, 'case_insensitive': True}, 'LTC': {'first_char': 'L', 'alphabet': 'b58', 'max_len': 5, 'case_insensitive': False}, 'DOGE': {'first_char': 'D', 'alphabet': 'b58', 'max_len': 5, 'case_insensitive': False}}
VALID_2ND_CHAR = {'LTC': set('KLMNPQRSTUVWXYZabcdefghi'), 'DOGE': set('56789ABCDEFGHJKLMNPQRSTU'), 'TRX': set('9ABCDEFGHJKLMNPQRSTUVWXYZ'), 'BTC': set('123456789ABCDEFGHJKLMNPQRSUVYZabdefghijkmnpqrstvwz')}

def max_prefix_len(uid: int, coin: str) -> int:
    return COINS.get(coin, COINS['BTC'])['max_len']
QUOTA_DB_PATH = Path(os.environ['KASTOMA_DATA_DIR']) / 'quota.json'
BASE58_ALLOWED = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
HEX_ALLOWED = '0123456789abcdefABCDEF'
BAD_MAP = {'0': '3', 'O': 'Q', 'I': 'J', 'l': 'L'}
USER_STATE: dict[int, dict] = {}
RUNNING: dict[int, asyncio.subprocess.Process] = {}
QUOTA: dict[int, dict] = {}
GPU_LOCK = asyncio.Lock()
BUSY = {'active': False, 'owner': None, 'kind': '', 'started_at': 0.0}
WAITERS: set[int] = set()
if QUOTA_DB_PATH.exists():
    try:
        _raw = json.loads(QUOTA_DB_PATH.read_text('utf-8'))
        for _k, _v in (_raw or {}).items():
            try:
                _day = _v.get('day') or _v.get('date') or ''
                QUOTA[int(_k)] = {'day': _day, 'count': int(_v.get('count') or 0)}
            except Exception:
                pass
    except Exception:
        pass

def save_quota():
    try:
        QUOTA_DB_PATH.write_text(json.dumps({str(_u): _q for _u, _q in QUOTA.items()}, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception:
        pass

def set_phase(uid: int, phase: str):
    st = USER_STATE.get(uid) or {}
    st['phase'] = phase
    USER_STATE[uid] = st
_PERSIST_KEYS = ('status_msg_id', 'welcome_msg_id', 'selfdestruct_msg_id')

def save_state_snapshot():
    """Persist each user's message IDs for cleanup after a restart."""
    try:
        snap = {}
        for uid, st in list(USER_STATE.items()):
            if not isinstance(st, dict):
                continue
            row = {k: st.get(k) for k in _PERSIST_KEYS if st.get(k)}
            if row:
                snap[str(uid)] = row
        tmp = STATE_SNAPSHOT_FILE.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(snap), encoding='utf-8')
        tmp.replace(STATE_SNAPSHOT_FILE)
    except Exception:
        pass

def load_state_snapshot() -> dict:
    try:
        if not STATE_SNAPSHOT_FILE.exists():
            return {}
        data = json.loads(STATE_SNAPSHOT_FILE.read_text(encoding='utf-8') or '{}')
        out = {}
        for k, v in (data or {}).items():
            try:
                out[int(k)] = v or {}
            except Exception:
                pass
        return out
    except Exception:
        return {}

async def cleanup_orphans_on_startup(application):
    """Delete stale chat messages from previous bot sessions, silently and best-effort."""
    asyncio.create_task(_persist_loop())
    snap = load_state_snapshot()
    if not snap:
        return
    bot = application.bot
    n = 0
    for uid, ids in snap.items():
        for _, mid in ids.items():
            if not mid:
                continue
            try:
                await bot.delete_message(chat_id=int(uid), message_id=int(mid))
                n += 1
            except Exception:
                pass
    print(f'[orphan-cleanup] removed {n} stale messages from {len(snap)} chats')
    try:
        STATE_SNAPSHOT_FILE.unlink(missing_ok=True)
    except Exception:
        pass

async def _persist_loop():
    while True:
        try:
            await asyncio.sleep(3)
            save_state_snapshot()
        except asyncio.CancelledError:
            return
        except Exception:
            pass

def get_coin(uid: int) -> str:
    return (USER_STATE.get(uid) or {}).get('coin', 'BTC')
PREVIEW_TEXT = f'🚀 *KASTOMA Vanity Wallets — BTC · TRX · ETH · LTC · DOGE*\n\nBranded addresses with your word baked in:\n`1WHALE…` BTC · `TVEGAS…` TRX · `0xDEAD…` ETH · `Lcash…` LTC · `DABCD…` DOGE\n\nUp to *5* chars (base58) or *6* for ETH hex — *free*, no payment, no sign-up.\n\n⚠️ Experimental — not for real funds. The server sees and stores plaintext keys. ZIP encryption can fail and fall back to an unencrypted archive. This is not a secure release.\n\n[KASTOMA on GitHub](https://github.com/friman001/KASTOMA)\n\n🧩 Open-source engines on GitHub: [VanitySearch]({VANITYSEARCH_GH}) • [oclvanitygen++]({TRX_ENGINE_GH}).\n\n▶ Tap *Generate* → pick a coin → send your word → wait → set a password → get the ZIP (message deletion is attempted after 2 minutes).'
INFO_TEXT = '✨ *Why vanity?*\n\n• *Memorable branding.* Your name right in the address:\n   BTC  → `1BANK…`, `1WHALE…`, `1shark…`\n   TRX  → `TUSDT…`, `TWHALE…`, `Tshark…`\n   ETH  → `0xBAD…`, `0xDEAD…`, `0xBEEF…`, `0xCAFE…`\n   LTC  → `Lcash…`, `LTCbr…`, `Lgold…`\n   DOGE → `DABCD…` (2nd char limited by base58check)\n• *Characters.* BTC/TRX/LTC/DOGE up to *5*; ETH up to *6* hex.\n• *Alphabets.* base58 excludes `0 O I l`. ETH uses hex only: `0-9 a-f`.\n• *Security warning.* Experimental — not for real funds. This code stores plaintext keys, may log ZIP passwords, and can send an unencrypted ZIP.\n'
VANITY_EXAMPLES = {('BTC', 4): ['1BANK', '1MEGA', '1cash', '1DUKE'], ('BTC', 5): ['1BRAND', '1WHALE', '1shark', '1TRUMP'], ('TRX', 4): ['TUSDT', 'TBANK', 'TMega', 'TCASH'], ('TRX', 5): ['TWHALE', 'TVEGAS', 'Tshark', 'TCROWN'], ('ETH', 4): ['0xBAD', '0xDEAD', '0xFACE', '0xCAFE'], ('ETH', 5): ['0xDEAD1', '0xBEEF0', '0xCAFE5', '0xBABE9'], ('ETH', 6): ['0xDEAD00', '0xBEEF12', '0xFACE55', '0xCAFE88'], ('LTC', 4): ['Lcash', 'LTCbr', 'Lgold'], ('LTC', 5): ['Lcash1', 'LTCbr8', 'Lgold3'], ('DOGE', 4): ['DABCD', 'DGbr9', 'DHmoon'], ('DOGE', 5): ['DABCDe', 'DGbr99', 'DGcoin']}

def vanity_examples(coin: str, mx: int, k: int=3) -> str:
    pool = VANITY_EXAMPLES.get((coin, mx)) or VANITY_EXAMPLES.get((coin, 5)) or VANITY_EXAMPLES.get((coin, 4)) or VANITY_EXAMPLES['BTC', 5]
    return ', '.join((f'`{e}…`' for e in pool[:k]))

def prompt_enter_word(uid: int, coin: str) -> str:
    mx = max_prefix_len(uid, coin)
    cfg = COINS.get(coin, COINS['BTC'])
    if cfg['alphabet'] == 'hex':
        rules = f'✍️ Send your ETH prefix — up to *{mx}* hex chars (allowed: `0-9 a-f`).\n\n'
    else:
        extra = ''
        valid = VALID_2ND_CHAR.get(coin)
        if valid and coin in ('LTC', 'DOGE'):
            allowed = ''.join((c for c in BASE58_ALLOWED if c in valid))
            extra = f'\n⚠️ The 1st letter of your word must be one of: `{allowed}`\n(bot auto-fixes case when possible, e.g. `rud` → `Rud` for LTC)'
        rules = f'✍️ Send your word/logo — up to *{mx}* base58 chars (`0 O I l` are not allowed).{extra}\n\n'
    return rules + f'👉 Like this: {vanity_examples(coin, mx)}'
BUSY_BANNER_TTL = 8

def busy_banner_text() -> str:
    if BUSY.get('active'):
        if BUSY.get('kind') == 'gen6':
            return "⛔️ Generator is busy with a paid 6-char order.\nPlease wait - you'll get a notification."
        return '⛔️ Generator is busy. Please wait…'
    return ''

async def send_busy_banner(update: Update, context: ContextTypes.DEFAULT_TYPE):
    WAITERS.add(update.effective_user.id)
    try:
        m = await update.effective_chat.send_message(busy_banner_text())
        _bg(delete_message_later(context, m.chat_id, m.message_id, BUSY_BANNER_TTL))
    except Exception:
        pass

async def notify_waiters_now_free(context: ContextTypes.DEFAULT_TYPE):
    if not WAITERS:
        return
    ids = list(WAITERS)
    WAITERS.clear()
    for uid in ids:
        try:
            await context.bot.send_message(uid, '✅ Generator is free. You can generate now.')
        except Exception:
            pass

async def delete_safe(context: ContextTypes.DEFAULT_TYPE, chat_id: int, msg_id: int):
    try:
        await context.bot.delete_message(chat_id, msg_id)
    except Exception:
        pass

def sanitize_to_base58(s: str) -> str:
    cleaned = []
    for ch in (s or '').strip():
        if ch in BAD_MAP:
            ch = BAD_MAP[ch]
        if ch in BASE58_ALLOWED:
            cleaned.append(ch)
    return ''.join(cleaned)

def sanitize_to_hex(s: str) -> str:
    """Keep only [0-9 a-f], strip optional leading 0x. Lowercase for consistency."""
    s = (s or '').strip()
    if s.lower().startswith('0x'):
        s = s[2:]
    return ''.join((ch for ch in s.lower() if ch in HEX_ALLOWED))

def autofix_second_char(coin: str, core: str) -> tuple[str, bool]:
    """For LTC/DOGE/TRX, if the 1st char of `core` isn't valid as the 2nd address char,
    try swapping its case. Returns (fixed_core, was_changed).
    If still invalid even after case-swap — returns core unchanged (caller must warn)."""
    valid = VALID_2ND_CHAR.get(coin)
    if not valid or not core:
        return (core, False)
    c0 = core[0]
    if c0 in valid:
        return (core, False)
    alt = c0.swapcase()
    if alt in valid:
        return (alt + core[1:], True)
    return (core, False)

def make_prefix_core(user_text: str) -> str:
    t = sanitize_to_base58(user_text).lstrip('1')
    return (t or 'KAS')[:MAX_PREFIX_LEN]
_SI = {'': 1, 'k': 1000.0, 'K': 1000.0, 'M': 1000000.0, 'G': 1000000000.0, 'T': 1000000000000.0}
_rate_re = re.compile('([0-9]+(?:\\.[0-9]+)?)\\s*([kMGTK]?)\\s*(?:keys?/s|key/s)', re.I)

def parse_rate(line: str) -> float | None:
    m = _rate_re.search(line.replace('key/s', 'keys/s'))
    return float(m.group(1)) * _SI.get(m.group(2) or '', 1) if m else None

def human_time(sec: float) -> str:
    if sec < 1:
        return f'{sec:.2f}s'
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

def prob_found(elapsed_s: float, rate: float, n: int) -> float:
    if rate <= 0:
        return 0.0
    lam = rate * elapsed_s / 58 ** n
    return max(0.0, min(1.0, 1.0 - math.exp(-lam)))
_BG_TASKS: set = set()

def _bg(coro):
    t = asyncio.create_task(coro)
    _BG_TASKS.add(t)
    t.add_done_callback(_BG_TASKS.discard)
    return t

async def delete_message_later(context: ContextTypes.DEFAULT_TYPE, chat_id: int, msg_id: int, seconds: int):
    try:
        await asyncio.sleep(seconds)
        await context.bot.delete_message(chat_id, msg_id)
    except Exception:
        pass

def block_bar(pct: int, width: int=10) -> str:
    pct = max(0, min(100, int(pct)))
    filled = pct * width // 100
    return '[' + '▓' * filled + '░' * (width - filled) + f'] ({pct}%)'
TRX_ASSUMED_RATE = 78000000

def fmt_mmss(sec: float) -> str:
    m, s = divmod(int(max(0, sec)), 60)
    return f'{m}:{s:02d}'

def forge_ui(prefix: str, pct: int, elapsed_s: float, width: int=14) -> str:
    pct = max(0, min(99, int(pct)))
    filled = pct * width // 100
    bar = '█' * filled + '░' * (width - filled)
    return f'🔍 Forging your address `{prefix}`…\n[{bar}] {pct}%\n⏱ elapsed {fmt_mmss(elapsed_s)} · odds rising'
_MEDIAN_BTC = {1: 1, 2: 1, 3: 2, 4: 6, 5: 150}
_MEDIAN_TRX = {1: 1, 2: 1, 3: 1, 4: 1, 5: 6}
_MEDIAN_LTC = {1: 1, 2: 1, 3: 1, 4: 1, 5: 6}
_MEDIAN_DOGE = {1: 1, 2: 1, 3: 1, 4: 1, 5: 6}
_MEDIAN_ETH = {1: 1, 2: 1, 3: 1, 4: 1, 5: 2, 6: 3, 7: 20}
_MEDIAN_TABLES = {'BTC': _MEDIAN_BTC, 'TRX': _MEDIAN_TRX, 'LTC': _MEDIAN_LTC, 'DOGE': _MEDIAN_DOGE, 'ETH': _MEDIAN_ETH}

def expected_median(coin: str, n: int) -> float:
    table = _MEDIAN_TABLES.get(coin, _MEDIAN_BTC)
    if n in table:
        return float(table[n])
    base = 16 if coin == 'ETH' else 58
    anchor_n = max(table.keys())
    return float(table[anchor_n]) * base ** max(0, n - anchor_n)

def synth_pct(elapsed_s: float, median_s: float) -> int:
    if median_s <= 0:
        return 99
    lam = 0.6931 * elapsed_s / median_s
    return max(1, min(99, int((1.0 - math.exp(-lam)) * 100)))
SELF_DESTRUCT_SECONDS = 180
SELF_DESTRUCT_TICK_S = 10

def selfdestruct_bar(remaining_s: float, total_s: float=SELF_DESTRUCT_SECONDS, width: int=12) -> str:
    pct = max(0, min(100, int(100 * remaining_s / total_s)))
    filled = pct * width // 100
    bar = '█' * filled + '░' * (width - filled)
    return f'⌛ Self-destruct in *{fmt_mmss(remaining_s)}* [{bar}] · forfeit if no password'

def done_text(prefix: str, addr: str, remaining_s: float) -> str:
    return f'✅ Done!\nPrefix: `{prefix}`\nAddress: `{addr}`\n\n🔒 Enter a *password for ZIP* (6-64 chars, latin letters+digits, at least 1 letter and 1 digit).\n\n' + selfdestruct_bar(remaining_s)

def _wipe_addr_from_file(path, addr: str):
    try:
        if not path.exists() or not addr:
            return
        content = path.read_text(encoding='utf-8', errors='ignore')
        blocks = content.split('----- ')
        kept = [b for b in blocks if addr not in b]
        path.write_text('----- '.join(kept), encoding='utf-8')
    except Exception:
        pass

def wipe_pending_key(uid: int):
    """Clear pending_result and remove matching address records from selected files; not secure erasure."""
    st = USER_STATE.get(uid, {})
    pdata = st.get('pending_result') or {}
    addr = (pdata.get('addr') or '').strip()
    st['pending_result'] = None
    USER_STATE[uid] = st
    _wipe_addr_from_file(KEYS_ARCHIVE_TXT, addr)
    _wipe_addr_from_file(TRX_FOUND_TXT, addr)

async def _release_busy_if_owner(context: ContextTypes.DEFAULT_TYPE, uid: int):
    if BUSY.get('active') and BUSY.get('owner') == uid:
        BUSY.update({'active': False, 'owner': None, 'kind': '', 'started_at': 0.0})
        try:
            if GPU_LOCK.locked():
                GPU_LOCK.release()
        except Exception:
            pass
        try:
            await notify_waiters_now_free(context)
        except Exception:
            pass

async def start_selfdestruct(context: ContextTypes.DEFAULT_TYPE, chat_id: int, uid: int, msg_id: int, prefix: str, addr: str):
    """Update the countdown; on expiry, delete the message and attempt key-record cleanup."""
    st = USER_STATE.get(uid, {})
    old = st.get('selfdestruct_task')
    if old and (not old.done()):
        old.cancel()
    deadline = time.time() + SELF_DESTRUCT_SECONDS
    st['selfdestruct_msg_id'] = msg_id
    USER_STATE[uid] = st

    async def _ticker():
        try:
            while True:
                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                txt = done_text(prefix, addr, remaining)
                try:
                    await context.bot.edit_message_text(chat_id=chat_id, message_id=msg_id, text=txt, parse_mode='Markdown', disable_web_page_preview=True)
                except BadRequest as e:
                    s = str(e).lower()
                    if 'not modified' in s:
                        pass
                    elif 'message to edit not found' in s or "message can't be edited" in s:
                        return
                except Exception:
                    pass
                await asyncio.sleep(min(SELF_DESTRUCT_TICK_S, max(1.0, remaining)))
            cur_st = USER_STATE.get(uid, {})
            if cur_st.get('phase') != 'await_password':
                return
            await delete_safe(context, chat_id, msg_id)
            if cur_st.get('status_msg_id') == msg_id:
                cur_st['status_msg_id'] = None
                USER_STATE[uid] = cur_st
            wipe_pending_key(uid)
            set_phase(uid, 'idle')
            await _release_busy_if_owner(context, uid)
            try:
                m = await context.bot.send_message(chat_id, '⌛ Session expired — wallet forfeited.\nTap *Generate* to start over.', parse_mode='Markdown')
                _bg(delete_message_later(context, chat_id, m.message_id, 20))
            except Exception:
                pass
        except asyncio.CancelledError:
            return
    task = _bg(_ticker())
    st = USER_STATE.get(uid, {})
    st['selfdestruct_task'] = task
    USER_STATE[uid] = st

def cancel_selfdestruct(uid: int):
    st = USER_STATE.get(uid, {})
    task = st.get('selfdestruct_task')
    if task and (not task.done()):
        task.cancel()
    st['selfdestruct_task'] = None
    st['selfdestruct_msg_id'] = None
    USER_STATE[uid] = st

async def edit_progress(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    uid = update.effective_user.id
    st = USER_STATE.get(uid, {})
    mid = st.get('status_msg_id')
    if not mid:
        try:
            await upsert_status(update, context, text)
        except Exception:
            pass
        return
    try:
        await context.bot.edit_message_text(chat_id=update.effective_chat.id, message_id=mid, text=text, parse_mode='Markdown', disable_web_page_preview=True)
    except BadRequest as e:
        if 'message is not modified' in str(e).lower():
            return
    except Exception:
        pass

def coin_select_kb():
    return InlineKeyboardMarkup([[InlineKeyboardButton('BTC 1…', callback_data='coin:BTC'), InlineKeyboardButton('TRX T…', callback_data='coin:TRX'), InlineKeyboardButton('ETH 0x…', callback_data='coin:ETH')], [InlineKeyboardButton('LTC L…', callback_data='coin:LTC'), InlineKeyboardButton('DOGE D…', callback_data='coin:DOGE')]])

async def refresh_keyboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        ghost = await update.effective_chat.send_message(' ', reply_markup=REPLY_KB)
        await asyncio.sleep(0.15)
        await context.bot.delete_message(update.effective_chat.id, ghost.message_id)
    except Exception:
        pass

async def send_welcome_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not USE_WELCOME_VIDEO:
        return
    st = USER_STATE.setdefault(update.effective_user.id, {})
    old = st.get('welcome_msg_id')
    if old:
        await delete_safe(context, update.effective_chat.id, old)
        st['welcome_msg_id'] = None
    try:
        m = await update.effective_chat.send_video(WELCOME_TG_FILE_ID, reply_markup=REPLY_KB)
    except Exception:
        if LOGO_LOCAL.exists():
            with open(LOGO_LOCAL, 'rb') as fh:
                m = await update.effective_chat.send_video(InputFile(fh, filename='logo.mp4'), reply_markup=REPLY_KB)
        else:
            return
    st['welcome_msg_id'] = m.message_id
    USER_STATE[update.effective_user.id] = st

async def ensure_keyboard_on_preview(update: Update, context: ContextTypes.DEFAULT_TYPE):
    st = USER_STATE.get(update.effective_user.id, {})
    mid = st.get('welcome_msg_id')
    if not mid:
        return
    try:
        await context.bot.edit_message_caption(chat_id=update.effective_chat.id, message_id=mid, caption='', reply_markup=REPLY_KB)
    except Exception:
        pass

async def upsert_status(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str, reply_markup=None):
    uid = update.effective_user.id
    st = USER_STATE.get(uid, {})
    mid = st.get('status_msg_id')
    try:
        if mid:
            await context.bot.edit_message_text(chat_id=update.effective_chat.id, message_id=mid, text=text, parse_mode='Markdown', disable_web_page_preview=True, reply_markup=reply_markup)
        else:
            m = await update.effective_chat.send_message(text, parse_mode='Markdown', disable_web_page_preview=True, reply_markup=reply_markup)
            st['status_msg_id'] = m.message_id
            USER_STATE[uid] = st
    except BadRequest:
        if mid:
            await delete_safe(context, update.effective_chat.id, mid)
        m = await update.effective_chat.send_message(text, parse_mode='Markdown', disable_web_page_preview=True, reply_markup=reply_markup)
        st['status_msg_id'] = m.message_id
        USER_STATE[uid] = st

async def clear_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    st = USER_STATE.get(uid, {})
    mid = st.get('status_msg_id')
    if mid:
        await delete_safe(context, update.effective_chat.id, mid)
        st['status_msg_id'] = None
        USER_STATE[uid] = st

async def show_coin_select(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user:
        return
    uid = update.effective_user.id
    st = USER_STATE.setdefault(uid, {})
    mid = st.get('status_msg_id')
    if mid:
        await delete_safe(context, update.effective_chat.id, mid)
        st['status_msg_id'] = None
    wmid = st.get('welcome_msg_id')
    if wmid:
        await delete_safe(context, update.effective_chat.id, wmid)
        st['welcome_msg_id'] = None
    m = await update.effective_chat.send_message('Choose the coin to generate:', parse_mode='Markdown', disable_web_page_preview=True, reply_markup=coin_select_kb())
    st['status_msg_id'] = m.message_id
    USER_STATE[uid] = st

def quota_check_and_inc(uid: int) -> tuple[bool, int]:
    if uid in ADMIN_IDS:
        return (True, 999999)
    today = datetime.now().strftime('%Y-%m-%d')
    q = QUOTA.get(uid, {'day': today, 'count': 0})
    if q['day'] != today:
        q = {'day': today, 'count': 0}
    if q['count'] >= DAILY_LIMIT:
        return (False, 0)
    q['count'] += 1
    QUOTA[uid] = q
    save_quota()
    return (True, DAILY_LIMIT - q['count'])

async def is_subscribed(uid: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    try:
        member = await context.bot.get_chat_member(chat_id=CHANNEL_USERNAME, user_id=uid)
        print(f'[sub check] uid={uid} status={member.status}')
        return member.status in ('member', 'administrator', 'creator')
    except Exception as e:
        print(f'[sub check] uid={uid} ERROR: {e}')
        return False

async def send_subscribe_wall(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send a message asking the user to subscribe to the channel."""
    if not update.effective_user:
        return
    uid = update.effective_user.id
    st = USER_STATE.setdefault(uid, {})
    prev_ids = st.get('sub_msg_ids', [])
    for mid in prev_ids:
        await delete_safe(context, update.effective_chat.id, mid)
    st['sub_msg_ids'] = []
    kb = InlineKeyboardMarkup([[InlineKeyboardButton('📢 Join our channel', url=f"https://t.me/{CHANNEL_USERNAME.lstrip('@')}")], [InlineKeyboardButton("✅ I've subscribed", callback_data='check_sub')]])
    msg = await context.bot.send_message(chat_id=update.effective_chat.id, text=f"👋 Hey!\n\nTo use this bot, please subscribe to our channel:\n{CHANNEL_USERNAME}\n\nThen press the button below ✅ I've subscribed", reply_markup=kb)
    st['sub_msg_ids'] = [msg.message_id]
    USER_STATE[uid] = st
    _bg(delete_message_later(context, update.effective_chat.id, msg.message_id, 300))

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user:
        return
    uid = update.effective_user.id
    st = USER_STATE.get(uid, {}) or {}
    if time.time() - st.get('last_start_ts', 0) < START_DEBOUNCE_SEC:
        return
    st['last_start_ts'] = time.time()
    USER_STATE[uid] = st
    if DELETE_USER_TEXT and update.message:
        _bg(delete_message_later(context, update.effective_chat.id, update.message.message_id, 1))
    if not await is_subscribed(uid, context):
        await send_subscribe_wall(update, context)
        return
    if st.get('status_msg_id'):
        await clear_status(update, context)
    if st.get('welcome_msg_id'):
        await delete_safe(context, update.effective_chat.id, st['welcome_msg_id'])
        st['welcome_msg_id'] = None
    if st.get('zip_msg_id'):
        await delete_safe(context, update.effective_chat.id, st['zip_msg_id'])
        st['zip_msg_id'] = None
    USER_STATE[uid] = {'status_msg_id': None, 'welcome_msg_id': None, 'zip_msg_id': None, 'phase': 'idle', 'last_start_ts': st['last_start_ts'], 'coin': 'BTC'}
    await send_welcome_video(update, context)
    try:
        m = await update.effective_chat.send_message(PREVIEW_TEXT, parse_mode='Markdown', disable_web_page_preview=True, reply_markup=REPLY_KB)
        st2 = USER_STATE.get(uid, {})
        st2['welcome_msg_id'] = m.message_id
        st2['status_msg_id'] = None
        USER_STATE[uid] = st2
    except Exception:
        await refresh_keyboard(update, context)

async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user:
        return
    uid = update.effective_user.id
    txt = (update.message.text or '').strip()
    st = USER_STATE.get(uid, {}) or {}
    print(f"[on_text] uid={uid} txt={txt!r} phase={st.get('phase')!r} coin={st.get('coin')!r}", flush=True)
    if DELETE_USER_TEXT:
        _bg(delete_message_later(context, update.effective_chat.id, update.message.message_id, USER_TEXT_TTL))
    if txt == INFO_BTN:
        await upsert_status(update, context, INFO_TEXT)
        _imid = (USER_STATE.get(uid, {}) or {}).get('status_msg_id')
        if _imid:
            _bg(delete_message_later(context, update.effective_chat.id, _imid, 120))
        return
    if txt == GEN_BTN:
        if BUSY.get('active'):
            await send_busy_banner(update, context)
            return
        set_phase(uid, 'coin_select')
        await show_coin_select(update, context)
        return
    if st.get('phase') != 'gen_wait':
        return
    if BUSY.get('active'):
        await send_busy_banner(update, context)
        return
    allowed, _left = quota_check_and_inc(uid)
    if not allowed:
        status = f'⛔ Daily limit reached: *{DAILY_LIMIT}*/day.\n\nResets tomorrow — thanks for keeping it fair 🙏'
        await upsert_status(update, context, status)
        return
    coin = get_coin(uid)
    cfg = COINS.get(coin, COINS['BTC'])
    mx = max_prefix_len(uid, coin)
    first = cfg['first_char']
    if cfg['alphabet'] == 'hex':
        core_raw = sanitize_to_hex(txt)
        core = core_raw[:mx]
        if not core:
            pool = VANITY_EXAMPLES.get((coin, mx)) or VANITY_EXAMPLES.get((coin, 6)) or VANITY_EXAMPLES.get((coin, 5)) or VANITY_EXAMPLES.get((coin, 4)) or []
            kb_rows = []
            for ex in pool[:5]:
                opt_core = ex[2:] if ex.lower().startswith('0x') else ex
                kb_rows.append([InlineKeyboardButton(f'✅ {ex}', callback_data=f'confirm:{opt_core}')])
            kb_rows.append([InlineKeyboardButton('✏️ Enter another word', callback_data='confirm:cancel')])
            st['pending_coin'] = coin
            USER_STATE[uid] = st
            set_phase(uid, 'await_confirm')
            await upsert_status(update, context, f'⚠️ `{txt}` has no hex characters.\nETH addresses use `0-9` and `a-f` only.\n\n💡 *Pick a ready-made ETH vanity:*', reply_markup=InlineKeyboardMarkup(kb_rows))
            return
    else:
        core_raw = sanitize_to_base58(txt).lstrip(first)
        core = (core_raw or '')[:mx]
        if coin == 'TRX' and core:
            core = core[:1].upper() + core[1:]
        valid = VALID_2ND_CHAR.get(coin)
        if valid and core and (core[0] not in valid):
            tail = core[1:] or ''
            options = []
            alt = core[0].swapcase()
            if alt in valid:
                options.append(alt + tail)
            preferred = ['T', 'L', 'D', 'S', 'R', 'M', 'K', 'C', 'B', 'A']
            for ch in preferred:
                if ch in valid and first + ch + tail not in {first + o for o in options}:
                    options.append(ch + tail)
                if len(options) >= 5:
                    break
            for ch in valid:
                if len(options) >= 5:
                    break
                cand = ch + tail
                if cand not in options:
                    options.append(cand)
            kb_rows = []
            for opt in options[:5]:
                lbl = first + opt
                kb_rows.append([InlineKeyboardButton(f'✅ {lbl}', callback_data=f'confirm:{opt}')])
            kb_rows.append([InlineKeyboardButton('✏️ Enter another word', callback_data='confirm:cancel')])
            allowed_chars = ''.join((c for c in BASE58_ALLOWED if c in valid))
            msg = f"⚠️ `{first}{core}` isn't possible for {coin}.\n(2nd char must be one of: `{allowed_chars}`)\n\n💡 *Pick one of these valid variants:*"
            st['pending_coin'] = coin
            USER_STATE[uid] = st
            set_phase(uid, 'await_confirm')
            await upsert_status(update, context, msg, reply_markup=InlineKeyboardMarkup(kb_rows))
            return
    print(f'[on_text] valid prefix path: coin={coin} core={core!r}', flush=True)
    prefix_shown = first + core
    user_input = txt.strip()
    diff_note = ''
    if cfg['alphabet'] == 'hex' and user_input.lower() != core:
        diff_note = f'\n_(from `{user_input}` only hex characters kept: `{core}`)_'
    elif cfg['alphabet'] == 'b58':
        clean = sanitize_to_base58(user_input).lstrip(first)
        if clean != core and clean[:mx] != core:
            diff_note = f'\n_(cleaned: `{core}`)_'
    kb = InlineKeyboardMarkup([[InlineKeyboardButton('🚀 Generate', callback_data=f'confirm:{core}'), InlineKeyboardButton('✏️ Change', callback_data='confirm:cancel')]])
    st['pending_coin'] = coin
    USER_STATE[uid] = st
    set_phase(uid, 'await_confirm')
    await upsert_status(update, context, f'👀 Your {coin} prefix will be: `{prefix_shown}`{diff_note}\n\nGenerate?', reply_markup=kb)

async def password_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user:
        return
    uid = update.effective_user.id
    st = USER_STATE.get(uid, {})
    if st.get('phase') != 'await_password':
        return
    pwd = (update.message.text or '').strip()
    if DELETE_USER_TEXT:
        _bg(delete_message_later(context, update.effective_chat.id, update.message.message_id, USER_TEXT_TTL))
    if not re.fullmatch('[A-Za-z0-9]{6,64}', pwd) or not re.search('[A-Za-z]', pwd) or (not re.search('\\d', pwd)):
        await upsert_status(update, context, '🔒 Password must be 6-64 characters, *letters+digits*, with at least 1 letter and 1 digit. Try again.')
        return
    cancel_selfdestruct(uid)
    pdata = st.get('pending_result') or {}
    await send_zip_with_keys(update, context, pwd, prefix=pdata.get('prefix'), addr=pdata.get('addr'), wif=pdata.get('wif'), hexkey=pdata.get('hex'))
    if BUSY.get('active') and BUSY.get('owner') == uid:
        BUSY.update({'active': False, 'owner': None, 'kind': '', 'started_at': 0.0})
        try:
            if GPU_LOCK.locked():
                GPU_LOCK.release()
        except Exception:
            pass
        await notify_waiters_now_free(context)
    set_phase(uid, 'idle')
    await clear_status(update, context)
    await ensure_keyboard_on_preview(update, context)
    await refresh_keyboard(update, context)

async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data or ''
    if data == 'check_sub':
        uid = q.from_user.id
        if await is_subscribed(uid, context):
            await q.answer('✅ Subscribed!', show_alert=False)
            st = USER_STATE.get(uid, {})
            for mid in st.get('sub_msg_ids', []):
                await delete_safe(context, q.message.chat.id, mid)
            st['sub_msg_ids'] = []
            USER_STATE[uid] = st
            await start(update, context)
        else:
            await q.answer("❌ You haven't subscribed yet!", show_alert=True)
        return
    await q.answer()
    if data.startswith('coin:'):
        coin = data.split(':', 1)[1]
        uid = q.from_user.id
        st = USER_STATE.setdefault(uid, {})
        st['coin'] = coin if coin in COINS else 'BTC'
        set_phase(uid, 'gen_wait')
        try:
            await delete_safe(context, q.message.chat.id, q.message.message_id)
        except Exception:
            pass
        st['status_msg_id'] = None
        m = await context.bot.send_message(chat_id=q.message.chat.id, text=prompt_enter_word(uid, st['coin']), parse_mode='Markdown', disable_web_page_preview=True, reply_markup=REPLY_KB)
        st['status_msg_id'] = m.message_id
        USER_STATE[uid] = st
        return
    if data.startswith('confirm:'):
        uid = q.from_user.id
        st = USER_STATE.setdefault(uid, {})
        if st.get('phase') != 'await_confirm':
            return
        arg = data.split(':', 1)[1]
        if arg == 'cancel':
            set_phase(uid, 'gen_wait')
            await upsert_status(update, context, prompt_enter_word(uid, st.get('coin', 'BTC')))
            return
        coin = st.get('pending_coin') or st.get('coin') or 'BTC'
        cfg = COINS.get(coin, COINS['BTC'])
        core = arg
        prefix_shown = cfg['first_char'] + core
        st.update({'phase': 'generating', 'started_at': time.time(), 'n': len(core), 'rate': None})
        USER_STATE[uid] = st
        await upsert_status(update, context, f'🚀 Starting: `{prefix_shown}`\nWorking…')
        if coin == 'BTC':
            await run_vanity_and_reply(update, context, '1' + core)
        else:
            await run_oclv_and_reply(update, context, coin, core)
        return

def eta(rate, n):
    if not rate:
        return '-'
    try:
        return human_time(58 ** n / rate if n > 0 else 1 / rate)
    except Exception:
        return '-'

async def run_vanity_and_reply(update: Update, context: ContextTypes.DEFAULT_TYPE, prefix: str):
    if not update.effective_user:
        return
    uid = update.effective_user.id
    if uid in RUNNING and RUNNING[uid].returncode is None:
        await upsert_status(update, context, 'Another job is already running for you. Please wait.')
        return
    cmd = [VANITY_EXE]
    if USE_GPU:
        cmd.append('-gpu')
    cmd += ['-stop', prefix]
    if not Path(VANITY_EXE).exists():
        await upsert_status(update, context, '[deployment value removed]')
        set_phase(uid, 'gen_wait')
        if BUSY.get('active') and BUSY.get('owner') == uid:
            BUSY.update({'active': False, 'owner': None, 'kind': '', 'started_at': 0.0})
            try:
                if GPU_LOCK.locked():
                    GPU_LOCK.release()
            except Exception:
                pass
            await notify_waiters_now_free(context)
        return
    try:
        if SHOW_CONSOLE_PROGRESS:
            print(f"[{datetime.now():%H:%M:%S}] RUN: {' '.join(cmd)}")
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        RUNNING[uid] = proc
    except Exception as e:
        await upsert_status(update, context, f'Failed to start VanitySearch: {e}')
        set_phase(uid, 'gen_wait')
        if BUSY.get('active') and BUSY.get('owner') == uid:
            BUSY.update({'active': False, 'owner': None, 'kind': '', 'started_at': 0.0})
            try:
                if GPU_LOCK.locked():
                    GPU_LOCK.release()
            except Exception:
                pass
            await notify_waiters_now_free(context)
        return
    found_addr = found_wif = found_hex = None
    st = USER_STATE.get(uid, {})
    start_ts = st.get('started_at', time.time())
    n = st.get('n', max(len(prefix) - 1, 0))
    last_rate = None
    last_ui = 0.0
    med = expected_median('BTC', n)

    async def _tick():
        now = time.time()
        await edit_progress(update, context, forge_ui(prefix, synth_pct(now - start_ts, med), now - start_ts))
    try:
        while True:
            try:
                line = await asyncio.wait_for(proc.stdout.readline(), timeout=1.0)
            except asyncio.TimeoutError:
                await _tick()
                last_ui = time.time()
                continue
            if not line:
                break
            s = line.decode(errors='ignore')
            if SHOW_CONSOLE_PROGRESS:
                print(s, end='')
            if s.startswith('PubAddress: '):
                found_addr = s.strip().split('PubAddress: ', 1)[1]
            elif s.startswith('Pub Addr: '):
                found_addr = s.strip().split('Pub Addr: ', 1)[1]
            elif s.startswith('Priv (WIF):'):
                found_wif = s.strip().split(':', 1)[1].strip()
            elif s.startswith('Priv (HEX):'):
                found_hex = s.strip().split('0x', 1)[-1].strip()
            now = time.time()
            if now - last_ui >= 1.0:
                await _tick()
                last_ui = now
        await proc.wait()
    finally:
        RUNNING.pop(uid, None)
    elapsed = time.time() - start_ts
    if elapsed < MIN_VISUAL_SECONDS:
        steps = max(1, int((MIN_VISUAL_SECONDS - elapsed) / 1.0))
        for i in range(steps):
            t_now = elapsed + (i + 1) * 1.0
            frac = min(0.99, t_now / MIN_VISUAL_SECONDS)
            await edit_progress(update, context, forge_ui(prefix, int(frac * 100), t_now))
            await asyncio.sleep(1.0)
    if not found_addr:
        await upsert_status(update, context, '⚠️ Could not capture a result. Try again or use a shorter prefix.')
        set_phase(uid, 'gen_wait')
        if BUSY.get('active') and BUSY.get('owner') == uid:
            BUSY.update({'active': False, 'owner': None, 'kind': '', 'started_at': 0.0})
            try:
                if GPU_LOCK.locked():
                    GPU_LOCK.release()
            except Exception:
                pass
            await notify_waiters_now_free(context)
        return
    if SAVE_ALL_TO_TXT:
        try:
            with KEYS_ARCHIVE_TXT.open('a', encoding='utf-8') as f:
                f.write(f"----- {datetime.now():%Y-%m-%d %H:%M:%S} -----\nPrefix: {prefix}\nAddress: {found_addr}\nWIF: {found_wif or ''}\nHEX: {('0x' + found_hex if found_hex else '')}\n\n")
        except Exception as e:
            print('[WARN] cannot write generated_keys.txt:', e)
    USER_STATE[uid].update({'phase': 'await_password', 'pending_result': {'prefix': prefix, 'addr': found_addr, 'wif': found_wif, 'hex': found_hex}})
    await upsert_status(update, context, done_text(prefix, found_addr, SELF_DESTRUCT_SECONDS))
    _mid = USER_STATE.get(uid, {}).get('status_msg_id')
    if _mid:
        await start_selfdestruct(context, update.effective_chat.id, uid, _mid, prefix, found_addr)
JOBID_RE = re.compile('Added job ([0-9a-f]{10})', re.I)

async def oclv_add_job(coin: str, core: str, device: int=0) -> tuple[str | None, str, str]:
    """Universal queue-add for oclvanitygen++. coin ∈ {TRX, ETH, LTC, DOGE, ...}.
    Returns (jobid|None, raw_out, pattern_sent_to_oclv).
    pattern is first_char + core, EXCEPT for ETH where oclvanitygen expects the hex-prefix WITHOUT 0x."""
    cfg = COINS.get(coin, COINS['TRX'])
    if cfg['alphabet'] == 'hex':
        pattern = core
    else:
        pattern = cfg['first_char'] + core
    cmd = [str(TRX_PYEXE), '-u', str(TRX_CONSOLE), 'add', '--coin', coin, '--pattern', pattern, '--device', str(device)]
    if cfg['case_insensitive']:
        cmd.append('--insensitive')
    proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(TRX_ROOT), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out_b, _ = await proc.communicate()
    out = out_b.decode('utf-8', 'ignore') if isinstance(out_b, (bytes, bytearray)) else out_b or ''
    m = JOBID_RE.search(out or '')
    return (m.group(1) if m else None, out, pattern)

def trx_tail_history_find(jobid: str) -> dict | None:
    if not TRX_HIST.exists():
        return None
    try:
        with TRX_HIST.open('r', encoding='utf-8') as f:
            lines = f.readlines()
        for line in reversed(lines[-500:]):
            if jobid in line:
                return json.loads(line)
    except Exception:
        pass
    return None

async def trx_wait_history_ok(jobid: str, timeout_sec: int=WAIT_TIMEOUT_SEC) -> tuple[dict | None, str]:
    t0 = time.time()
    while True:
        h = trx_tail_history_find(jobid)
        if h:
            return (h, 'ok') if h.get('ok') else (None, f"fail: {h.get('error')}")
        if time.time() - t0 > timeout_sec:
            return (None, 'timeout')
        await asyncio.sleep(1.0)

def trx_append_found(prefix: str, addr: str, priv: str | None):
    try:
        with TRX_FOUND_TXT.open('a', encoding='utf-8') as f:
            f.write(f"----- {datetime.now():%Y-%m-%d %H:%M:%S} -----\nPrefix: {prefix}\nAddress: {addr}\nPriv (HEX): {priv or ''}\n\n")
    except Exception as e:
        print('[WARN] cannot write', TRX_FOUND_TXT, ':', e)

async def run_oclv_and_reply(update: Update, context: ContextTypes.DEFAULT_TYPE, coin: str, core: str):
    """Route TRX/ETH/LTC/DOGE through the shared TRX queue runner (oclvanitygen++)."""
    if not update.effective_user:
        return
    uid = update.effective_user.id
    cfg = COINS.get(coin, COINS['TRX'])
    jobid, out, pattern = await oclv_add_job(coin, core, device=0)
    if not jobid:
        await upsert_status(update, context, f'❗️ {coin}: failed to add job.\n' + (out or 'no output'))
        set_phase(uid, 'gen_wait')
        return
    prefix_shown = cfg['first_char'] + core
    n = max(len(core), 1)
    t0 = time.time()
    hist, stt = (None, 'timeout')
    last_ui = 0.0
    await edit_progress(update, context, forge_ui(prefix_shown, 0, 0))
    while True:
        h = trx_tail_history_find(jobid)
        if h:
            hist = h
            stt = 'ok' if h.get('ok') else f"fail: {h.get('error')}"
            break
        if time.time() - t0 > WAIT_TIMEOUT_SEC:
            stt = 'timeout'
            break
        now = time.time()
        if now - last_ui >= 1.0:
            pct = synth_pct(now - t0, expected_median(coin, n))
            await edit_progress(update, context, forge_ui(prefix_shown, pct, now - t0))
            last_ui = now
        await asyncio.sleep(0.5)
    if stt.startswith('fail'):
        err = (hist or {}).get('error') if hist else stt
        err_s = str(err or '').lower()
        if 'not possible' in err_s:
            msg = f"⚠️ Prefix `{prefix_shown}` isn't possible for {coin} (base58check limits the 2nd char). Try: {vanity_examples(coin, max_prefix_len(uid, coin))}"
        elif 'invalid character' in err_s:
            msg = f'⚠️ Invalid character in prefix. {err}'
        else:
            msg = '❌ Generation failed. Try again.'
        await upsert_status(update, context, msg)
        set_phase(uid, 'gen_wait')
        return
    if stt == 'timeout':
        await upsert_status(update, context, f'⏳ Timeout waiting for {coin} result.')
        set_phase(uid, 'gen_wait')
        return
    addr_raw = hist.get('address') or ''
    priv = hist.get('priv') or ''
    if coin == 'ETH':
        addr = addr_raw if addr_raw.startswith('0x') else '0x' + addr_raw
        priv_show = priv if priv.lower().startswith('0x') else '0x' + priv
    else:
        addr = addr_raw
        priv_show = priv
    pretty_prefix = cfg['first_char'] + core
    trx_append_found(pretty_prefix, addr, priv_show)
    USER_STATE[uid].update({'phase': 'await_password', 'pending_result': {'prefix': pretty_prefix, 'addr': addr, 'wif': None, 'hex': priv_show, 'coin': coin}})
    await upsert_status(update, context, done_text(pretty_prefix, addr, SELF_DESTRUCT_SECONDS))
    _mid = USER_STATE.get(uid, {}).get('status_msg_id')
    if _mid:
        await start_selfdestruct(context, update.effective_chat.id, uid, _mid, pretty_prefix, addr)

def create_password_zip_single(src_file: str, arcname: str, out_zip: str, password: str):
    """Try pyminizip, then pyzipper (AES-256); return an error if both fail."""
    try:
        import pyminizip
        if os.path.exists(out_zip):
            os.remove(out_zip)
        pyminizip.compress(src_file, arcname, out_zip, password, 5)
        return (True, 'pyminizip', None)
    except Exception as e1:
        err1 = str(e1)
    try:
        import pyzipper
        import zipfile as _zf
        with pyzipper.AESZipFile(out_zip, 'w', compression=_zf.ZIP_DEFLATED, encryption=pyzipper.WZ_AES) as zf:
            zf.setpassword(password.encode('utf-8'))
            zf.setencryption(pyzipper.WZ_AES, nbits=256)
            zf.write(src_file, arcname)
        return (True, 'pyzipper(AES-256)', None)
    except Exception as e2:
        return (False, None, f'pyminizip: {err1} | pyzipper: {e2}')

def _coin_from_prefix(prefix: str) -> str:
    p = prefix or ''
    if p.startswith('0x') or p.startswith('0X'):
        return 'ETH'
    if p.startswith('1'):
        return 'BTC'
    if p.startswith('T'):
        return 'TRX'
    if p.startswith('L'):
        return 'LTC'
    if p.startswith('D'):
        return 'DOGE'
    return 'BTC'
_IMPORT_HINTS = {'BTC': 'Import into wallets:\n- Electrum (desktop): File -> New/Restore -> Import Bitcoin addresses or private keys -> paste WIF.\n- Sparrow (desktop): File -> New Wallet -> Import -> paste WIF.\n- BlueWallet (iOS/Android): Add wallet -> Import wallet -> paste WIF.\n- Unisat (Chrome/Brave): Import Private Key -> paste WIF.\n', 'TRX': 'Import into wallets:\n- TronLink (Chrome/Brave or mobile): Add Account -> Import -> Private Key -> paste HEX.\n- Trust Wallet: Settings -> Wallets -> + -> I already have a wallet -> TRON -> Private Key -> paste HEX.\n- Exodus: Settings -> Developer -> Assets -> TRON -> Import Private Key -> paste HEX.\n- TokenPocket / MathWallet / Klever: Add Wallet -> TRON -> Import -> Private Key -> paste HEX.\n', 'ETH': 'Import into wallets:\n- MetaMask (Chrome/Brave or mobile): Account menu -> Import account -> paste Private Key (0x...).\n- Trust Wallet: Settings -> Wallets -> + -> I already have a wallet -> Ethereum -> Private Key.\n- Rabby (desktop): Add Address -> Import Private Key.\n- MyEtherWallet (web): Access My Wallet -> Software -> Private Key.\n', 'LTC': 'Import into wallets:\n- Electrum-LTC (desktop): File -> New/Restore -> Import Litecoin addresses or private keys -> paste WIF.\n- Trust Wallet: Settings -> Wallets -> + -> Litecoin -> Private Key.\n- Exodus: Assets -> Litecoin -> Import Private Key.\n', 'DOGE': 'Import into wallets:\n- Dogecoin Core (desktop): Debug Console -> importprivkey <WIF>.\n- Trust Wallet: Settings -> Wallets -> + -> Dogecoin -> Private Key.\n- Exodus: Assets -> Dogecoin -> Import Private Key.\n'}
_COIN_LONG = {'BTC': 'Bitcoin', 'TRX': 'TRON', 'ETH': 'Ethereum', 'LTC': 'Litecoin', 'DOGE': 'Dogecoin'}

async def send_zip_with_keys(update: Update, context: ContextTypes.DEFAULT_TYPE, password: str, prefix: str, addr: str, wif: str | None, hexkey: str | None):
    coin = _coin_from_prefix(prefix)
    core_name = (prefix or '').lstrip('0xX1TLD').upper() or 'KAS'
    zip_name = f'{coin}_{core_name}.zip'
    hexnorm = '0x' + hexkey if hexkey and (not str(hexkey).lower().startswith('0x')) else hexkey or ''
    if coin == 'BTC':
        key_lines = f'WIF (for import): {wif}\nHEX (optional): {hexnorm}'
    elif coin == 'ETH':
        key_lines = f'Private key: {hexnorm}'
    else:
        key_lines = f"Private key (HEX): {hexkey or ''}"
        if wif:
            key_lines += f'\nWIF: {wif}'
    pretty_txt = f"{_COIN_LONG.get(coin, coin)} ({coin}) - vanity address\n-----------------------------------\nPrefix: {prefix}\nAddress: {addr}\n{key_lines}\n\n{_IMPORT_HINTS.get(coin, '')}\nRecommendations:\n- Experimental output: do not send real funds to this address.\n- Keep your private key offline (vault/password manager). Avoid clouds and chats.\n- Do not use this experimental output for donations or savings.\n\nSecurity:\n- The ZIP in Telegram is just a transport. Unzip, save keys.txt offline, then delete the chat message.\n\nWith love, KASTOMA\n"
    txt_path = None
    zip_path = os.path.join(tempfile.gettempdir(), zip_name)
    try:
        with tempfile.NamedTemporaryFile(mode='w+', delete=False, suffix='.txt', encoding='utf-8', newline='\n') as tf:
            tf.write(pretty_txt)
            tf.flush()
            txt_path = tf.name
        ok, backend, err = create_password_zip_single(txt_path, 'keys.txt', zip_path, password)
        if not ok:
            import zipfile as _zip
            with _zip.ZipFile(zip_path, 'w', compression=_zip.ZIP_DEFLATED) as z:
                z.write(txt_path, arcname='keys.txt')
            caption = '⚠️ UNENCRYPTED ZIP: encryption failed. Experimental output only; do not use for real funds.'
            if err:
                caption += f'\nEncryption error: {err}'
        else:
            caption = '🔐 Your keys are inside — open the ZIP with the password you set.'
        caption += "\n\n⏳ Message deletion is attempted after 2 minutes.\n⚠️ The server stores plaintext keys. Deleting this message does not securely erase them. Not for real funds."
        with open(zip_path, 'rb') as fh:
            msg = await update.effective_chat.send_document(InputFile(fh, filename=zip_name), caption=caption, reply_markup=REPLY_KB)
        try:
            USER_STATE.setdefault(update.effective_user.id, {})['zip_msg_id'] = msg.message_id
        except Exception:
            pass
        _bg(delete_message_later(context, msg.chat_id, msg.message_id, 120))
        return msg
    finally:
        if not KEEP_LOCAL_FILES:
            for p in (txt_path, zip_path):
                try:
                    if p and os.path.exists(p):
                        os.remove(p)
                except Exception:
                    pass

async def cleanup_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not DELETE_USER_TEXT:
        return
    try:
        if update.message:
            await context.bot.delete_message(update.effective_chat.id, update.message.message_id)
    except Exception:
        pass

async def test6_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /test6 KASTOM BTC  - test a 6-character BTC prefix (admin only)
    /test6 KASTOM TRX  - test a 6-character TRX prefix (admin only)
    """
    if not update.effective_user:
        return
    uid = update.effective_user.id
    if uid not in ADMIN_IDS:
        await update.message.reply_text('⛔️ Admin only.')
        return
    try:
        await context.bot.delete_message(update.effective_chat.id, update.message.message_id)
    except Exception:
        pass
    args = context.args or []
    if len(args) < 2:
        await update.effective_chat.send_message('Usage: `/test6 <word> <BTC|TRX>`\nExample: `/test6 KASTOM BTC`', parse_mode='Markdown')
        return
    raw_word = args[0].strip()
    coin = args[1].strip().upper()
    if coin not in ('BTC', 'TRX'):
        await update.effective_chat.send_message('Coin must be BTC or TRX.')
        return
    core = sanitize_to_base58(raw_word)
    if coin == 'BTC':
        core = core.lstrip('1')
    else:
        core = core.lstrip('T')
        core = core[:1].upper() + core[1:] if core else core
    core = core[:6]
    if len(core) < 6:
        await update.effective_chat.send_message(f'❗️ Need at least 6 base58 chars. Got `{core}` ({len(core)} chars).\nForbidden: 0 O I l → replaced to 3 Q J L.', parse_mode='Markdown')
        return
    status_msg = await update.effective_chat.send_message(f"🔧 *Admin test6*: `{('1' if coin == 'BTC' else 'T')}{core}` ({coin})\nStarting…", parse_mode='Markdown')

    async def _progress(text: str):
        try:
            await status_msg.edit_text(f"🔧 *Admin test6*: `{('1' if coin == 'BTC' else 'T')}{core}` ({coin})\n{text}", parse_mode='Markdown')
        except Exception:
            pass
    if not VAST_WORKER_OK:
        await _progress('❌ vast_worker.py not found or import error.')
        return
    if coin == 'BTC':
        prefix = '1' + core
        result = await _vast_btc_6(prefix, progress_cb=_progress)
        if not result['ok']:
            await _progress(f"❌ Error: {result['error']}")
            return
        USER_STATE[uid] = USER_STATE.get(uid, {})
        USER_STATE[uid].update({'phase': 'await_password', 'pending_result': {'prefix': prefix, 'addr': result['address'], 'wif': result.get('wif'), 'hex': result.get('hex')}})
        await status_msg.edit_text(done_text(prefix, result['address'], SELF_DESTRUCT_SECONDS), parse_mode='Markdown')
        USER_STATE[uid]['status_msg_id'] = status_msg.message_id
        await start_selfdestruct(context, update.effective_chat.id, uid, status_msg.message_id, prefix, result['address'])
    else:
        result = await _vast_trx_6(core, progress_cb=_progress)
        if not result['ok']:
            await _progress(f"❌ Error: {result['error']}")
            return
        USER_STATE[uid] = USER_STATE.get(uid, {})
        USER_STATE[uid].update({'phase': 'await_password', 'pending_result': {'prefix': 'T' + core, 'addr': result['address'], 'wif': None, 'hex': result.get('priv')}})
        _prefix = 'T' + core
        await status_msg.edit_text(done_text(_prefix, result['address'], SELF_DESTRUCT_SECONDS), parse_mode='Markdown')
        USER_STATE[uid]['status_msg_id'] = status_msg.message_id
        await start_selfdestruct(context, update.effective_chat.id, uid, status_msg.message_id, _prefix, result['address'])
from telegram.error import Forbidden, BadRequest, NetworkError, TimedOut

async def _global_error_handler(update, context):
    err = context.error
    if isinstance(err, (Forbidden, BadRequest, NetworkError, TimedOut)):
        try:
            uid = update.effective_user.id if update and update.effective_user else '?'
        except Exception:
            uid = '?'
        print(f'[err-silenced] {type(err).__name__} uid={uid}: {str(err)[:120]}')
        return
    import traceback
    print(f'[err] {type(err).__name__}: {err}')
    traceback.print_exception(type(err), err, err.__traceback__)

def main():
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).connect_timeout(30.0).read_timeout(30.0).write_timeout(30.0).pool_timeout(30.0).get_updates_read_timeout(45.0).connection_pool_size(16).post_init(cleanup_orphans_on_startup).build()
    app.add_error_handler(_global_error_handler)
    app.add_handler(CommandHandler('start', start))
    app.add_handler(CommandHandler('test6', test6_command))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, password_router), group=1)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text), group=2)
    app.add_handler(MessageHandler(filters.COMMAND & ~filters.Regex('^/start(?:@\\w+)?$'), cleanup_command), group=3)
    print('Bot is running…')
    app.run_polling(close_loop=False)
if __name__ == '__main__':
    main()
