"""Offline, case-sensitive prefix policy; no engines, keys or address generation.

Base58 admission is deliberately conservative: an entire numeric prefix bucket
must fit a public version-byte range, not merely intersect it. BTC additionally
accounts for each leading-zero-byte/leading-1 family. This proves structural
compatibility only: checksum bytes are correlated with the payload, so interval
arithmetic neither proves a checksum preimage exists nor promises search time.
Boundary buckets with valid addresses can be rejected intentionally.

Sources: https://en.bitcoin.it/wiki/Base58Check_encoding ; public mainnet version
bytes: Bitcoin 0, Litecoin 48, Dogecoin 30, TRON 65 (0x41).
EIP-55: https://eips.ethereum.org/EIPS/eip-55 . Keccak is supplied by the existing
pycryptodomex dependency, never SHA3-256 or a locally implemented hash.
"""

COINS = {
    'BTC': {'first_char': '1', 'alphabet': 'b58', 'max_len': 5, 'case_insensitive': False},
    'TRX': {'first_char': 'T', 'alphabet': 'b58', 'max_len': 5, 'case_insensitive': False},
    'ETH': {'first_char': '0x', 'alphabet': 'hex', 'max_len': 6, 'case_insensitive': False},
    'LTC': {'first_char': 'L', 'alphabet': 'b58', 'max_len': 5, 'case_insensitive': False},
    'DOGE': {'first_char': 'D', 'alphabet': 'b58', 'max_len': 5, 'case_insensitive': False},
}
BASE58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
HEX = '0123456789abcdefABCDEF'
_VERSIONS = {'BTC': 0, 'TRX': 65, 'LTC': 48, 'DOGE': 30}


def _config(coin):
    if not isinstance(coin, str) or coin not in COINS:
        raise ValueError('Unsupported coin')
    return COINS[coin]


def _bucket_fits(digits, low, high):
    """Some canonical digit length has this complete prefix bucket inside range."""
    value = 0
    for char in digits:
        value = value * 58 + BASE58.index(char)
    # 25 bytes require at most 35 Base58 digits; reject leading numeric zero.
    if not digits or digits[0] == '1':
        return False
    for length in range(len(digits), 36):
        scale = 58 ** (length - len(digits))
        left, right = value * scale, (value + 1) * scale - 1
        if low <= left <= right <= high:
            return True
    return False


def _base58_possible(coin, full):
    version = _VERSIONS[coin]
    if version:
        return _bucket_fits(full, version * 256**24, (version + 1) * 256**24 - 1)
    # A 25-byte BTC encoding has at least one zero byte. Each zero byte is
    # represented by a literal leading '1', separately from the numeric digits.
    zeros = len(full) - len(full.lstrip('1'))
    tail = full[zeros:]
    if not tail:
        # With policy length <= 6, choose a family with exactly this many
        # zero bytes and a nonzero next payload byte; its whole range is valid.
        return 1 <= zeros <= 20
    if not 1 <= zeros <= 24:
        return False
    remaining = 25 - zeros
    return _bucket_fits(tail, 256 ** (remaining - 1), 256**remaining - 1)


def validate_core(coin: str, core: str) -> None:
    """Validate an already separated core without trimming or changing its case."""
    cfg = _config(coin)
    if not isinstance(core, str) or not 1 <= len(core) <= cfg['max_len']:
        raise ValueError(f"Core must contain 1 to {cfg['max_len']} characters")
    alphabet = HEX if coin == 'ETH' else BASE58
    if any(char not in alphabet for char in core):
        raise ValueError('Core contains a disallowed character; no automatic replacement')
    if coin != 'ETH' and not _base58_possible(coin, cfg['first_char'] + core):
        raise ValueError('Prefix is outside the conservative network interval policy')


def parse_input(coin: str, text: str) -> str:
    """Remove exactly one optional fixed prefix, then validate without cleanup.

    Ambiguity is resolved as a full-address prefix: BTC '11' means core '1',
    not core '11'; TRX 'TT' means core 'T'. Call validate_core directly when
    the input is already a core. Whitespace, Unicode and punctuation are errors.
    ETH accepts either 0x or 0X here only; core case is preserved exactly.
    """
    cfg = _config(coin)
    if not isinstance(text, str):
        raise ValueError('Prefix must be text')
    fixed = cfg['first_char']
    if coin == 'ETH' and text.startswith(('0x', '0X')):
        core = text[2:]
    elif coin != 'ETH' and text.startswith(fixed):
        core = text[len(fixed):]
    else:
        core = text
    validate_core(coin, core)
    return core


def validate_engine_pattern(coin: str, pattern: str) -> str:
    """Require fixed-prefix-plus-core for Base58; bare core for ETH.

    This is syntax validation, not authorization to run an engine. Every launch
    must separately call require_generation_enabled, including ETH launches.
    """
    cfg = _config(coin)
    if not isinstance(pattern, str):
        raise ValueError('Engine pattern must be text')
    if coin == 'ETH':
        core = pattern
    else:
        if not pattern.startswith(cfg['first_char']):
            raise ValueError('Engine pattern must include the fixed network prefix')
        core = pattern[len(cfg['first_char']):]
    validate_core(coin, core)
    return core


def require_generation_enabled(coin: str) -> None:
    _config(coin)
    if coin == 'ETH':
        raise ValueError('ETH generation is disabled: engine provenance blocker')


def rules(coin: str) -> str:
    """Static English text, safe to include in a Markdown message."""
    cfg = _config(coin)
    common = (f"{coin}: enter 1 to {cfg['max_len']} core characters. "
              f"The fixed {cfg['first_char']} is not counted in this limit. "
              'Case is exact. No spaces, punctuation, truncation or transliteration. ')
    if coin == 'ETH':
        return common + ('Allowed: 0-9, a-f and A-F. One optional 0x or 0X is removed. '
                         'Output must match EIP-55 case exactly. Generation is disabled '
                         'until engine provenance is verified.')
    positions = {
        'BTC': 'Any Base58 character can follow 1; extra leading 1s represent zero bytes.',
        'TRX': 'After T: A-Y (excluding I and O) are interior; 9 and Z need a longer prefix passing the range check.',
        'LTC': 'After L: L-Z (excluding O) or a-h are interior; K and i need a longer prefix passing the range check.',
        'DOGE': 'After D: 6-9 or A-T (excluding I and O) are interior; 5 and U need a longer prefix passing the range check.',
    }
    return common + (positions[coin] + f" Later positions may use any Base58 character. Allowed: {BASE58}. One optional leading {cfg['first_char']} is removed, "
                     'even if you intended it as part of the core. Network interval '
                     'checks are conservative and do not guarantee checksum feasibility. '
                     'Suggestions are replacement alternatives, not transliterations.')


def suggestions(coin: str, text: str) -> list[str]:
    """Return deterministic replacement alternatives, NOT transliterations of text."""
    _config(coin)
    presets = {'BTC': ['KAS', 'Love', '111'], 'TRX': ['Love', 'Moon', 'Sun'],
               'LTC': ['Love', 'Moon', 'Sun'], 'DOGE': ['Love', 'Moon', 'Sun'],
               'ETH': ['abc', '123', 'CAFE']}
    result = presets[coin][:]
    for core in result:
        validate_core(coin, core)
    return result


def validate_eth_output(address: str, core: str) -> str:
    """Require exact EIP-55 raw spelling and prefix; return canonical 0x address.

    Only lowercase literal 0x is optional. No stripping, case repair or checksum
    cosmetic fix is allowed. Validating public output never enables generation.
    """
    validate_core('ETH', core)
    if not isinstance(address, str):
        raise ValueError('ETH address must be text')
    raw = address[2:] if address.startswith('0x') else address
    if len(raw) != 40 or any(char not in HEX for char in raw):
        raise ValueError('ETH address must contain exactly 40 hexadecimal characters')
    try:
        from Cryptodome.Hash import keccak
    except ImportError as exc:
        raise ValueError('EIP-55 verification requires pycryptodomex') from exc
    digest = keccak.new(digest_bits=256, data=raw.lower().encode('ascii')).hexdigest()
    canonical = ''.join(char.upper() if char in 'abcdef' and int(digest[i], 16) >= 8
                        else char for i, char in enumerate(raw.lower()))
    if raw != canonical:
        raise ValueError('ETH output is not exactly EIP-55 canonical')
    if not raw.startswith(core):
        raise ValueError('ETH output does not match the exact requested prefix')
    return '0x' + canonical
