"""In-memory, single-use confirmation capabilities; no queue or Telegram side effects."""
import secrets
import time
from prefix_policy import validate_core

TTL_SECONDS = 600


def issue(state, uid, chat_id, coin, original, options):
    if not 1 <= len(options) <= 4:
        raise ValueError('Invalid option count')
    for core in options:
        validate_core(coin, core)
    nonce = secrets.token_hex(12)
    state['confirmation'] = dict(nonce=nonce, uid=uid, chat_id=chat_id,
                                 coin=coin, original=original, options=tuple(options),
                                 expires=time.monotonic() + TTL_SECONDS)
    state['phase'] = 'await_confirm'
    return [f'pick:{nonce}:{i}' for i in range(len(options))], f'pick:{nonce}:cancel'


def consume(state, uid, chat_id, data):
    """Validate then consume synchronously, before any await/quota/queue operation."""
    pending = state.get('confirmation')
    parts = data.split(':')
    if (state.get('phase') != 'await_confirm' or not pending or len(parts) != 3
            or parts[0] != 'pick' or not secrets.compare_digest(parts[1], pending['nonce'])
            or pending['uid'] != uid or pending['chat_id'] != chat_id
            or pending['coin'] != state.get('coin')
            or time.monotonic() >= pending['expires']):
        raise ValueError('This selection expired. Enter your prefix again.')
    if parts[2] == 'cancel':
        state.pop('confirmation', None)
        state['phase'] = 'gen_wait'
        return None
    if parts[2] not in tuple(str(i) for i in range(len(pending['options']))):
        raise ValueError('Invalid selection')
    core = pending['options'][int(parts[2])]
    validate_core(pending['coin'], core)
    state.pop('confirmation', None)
    state['phase'] = 'confirmed'
    state['requested_input'] = pending['original']
    state['requested_core'] = core
    # Native exact engine needs case preserved, not the byte-search lowercase form.
    state['engine_pattern'] = core
    return pending['coin'], core
