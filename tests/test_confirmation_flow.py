"""Offline handlers with fake Telegram and blocked process creation. No real wallets."""
import asyncio
import importlib
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, Mock, patch

from prefix_confirmation import issue, consume
from prefix_policy import COINS, suggestions


class Capabilities(unittest.TestCase):
    def test_bindings_expiry_and_replay(self):
        for coin in COINS:
            core = suggestions(coin, '!')[0]
            state = {'coin': coin}
            tokens, cancel = issue(state, 1, 2, coin, 'original', [core])
            for uid, chat, data in [(3, 2, tokens[0]), (1, 3, tokens[0]),
                                    (1, 2, 'pick:forged:0'), (1, 2, tokens[0][:-1] + '9')]:
                with self.assertRaises(ValueError):
                    consume(state, uid, chat, data)
            self.assertEqual(consume(state, 1, 2, tokens[0]), (coin, core))
            self.assertEqual(state['requested_input'], 'original')
            self.assertEqual(state['engine_pattern'], core)
            with self.assertRaises(ValueError):
                consume(state, 1, 2, tokens[0])
            tokens, cancel = issue(state, 1, 2, coin, 'original', [core])
            state['confirmation']['expires'] = 0
            with self.assertRaises(ValueError):
                consume(state, 1, 2, tokens[0])
            tokens, cancel = issue(state, 1, 2, coin, 'original', [core])
            self.assertIsNone(consume(state, 1, 2, cancel))
            self.assertEqual(state['phase'], 'gen_wait')

    def test_new_session_and_coin_invalidate(self):
        state = {'coin': 'BTC'}
        old, _ = issue(state, 1, 2, 'BTC', 'BANK', ['BANK'])
        new, _ = issue(state, 1, 2, 'BTC', 'cash', ['cash'])
        with self.assertRaises(ValueError):
            consume(state, 1, 2, old[0])
        state['coin'] = 'LTC'
        with self.assertRaises(ValueError):
            consume(state, 1, 2, new[0])


class Handlers(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        env = dict(TELEGRAM_BOT_TOKEN='placeholder', KASTOMA_BTC_ENGINE_PATH='never-run',
                   KASTOMA_TRX_ROOT=cls.tmp.name, KASTOMA_TRX_CONSOLE_PATH='never-run',
                   KASTOMA_LOGO_PATH='absent', KASTOMA_DATA_DIR=cls.tmp.name,
                   KASTOMA_CHANNEL_USERNAME='placeholder', KASTOMA_ADMIN_IDS='')
        cls.env = patch.dict(os.environ, env)
        cls.env.start()
        cls.bot = importlib.import_module('kastoma_vanity_wrapper')
        cls.real_oclv = staticmethod(cls.bot.run_oclv_and_reply)

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.tmp.cleanup()

    def setUp(self):
        self.bot.USER_STATE.clear()
        self.bot.QUOTA.clear()
        self.bot.BUSY.update(active=False, owner=None)
        self.bot.DELETE_USER_TEXT = False
        self.patches = [patch.object(self.bot, name, AsyncMock()) for name in
                        ['upsert_status', 'run_vanity_and_reply', 'run_oclv_and_reply', 'send_busy_banner']]
        self.patches += [patch('asyncio.create_subprocess_exec', side_effect=AssertionError('No processes'))]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.update = NS(effective_user=NS(id=1), effective_chat=NS(id=2),
                         message=NS(text='', message_id=3))
        self.context = NS()

    async def click(self, data, chat=2):
        self.update.callback_query = NS(data=data, from_user=NS(id=1),
                                       message=NS(chat=NS(id=chat)), answer=AsyncMock())
        await self.bot.on_callback(self.update, self.context)

    async def test_all_coins_no_queue_before_confirmation_and_single_charge(self):
        for coin in COINS:
            with self.subTest(coin=coin):
                self.bot.QUOTA.clear()
                self.bot.run_vanity_and_reply.reset_mock()
                self.bot.run_oclv_and_reply.reset_mock()
                self.bot.USER_STATE[1] = {'coin': coin, 'phase': 'gen_wait'}
                self.update.message.text = 'not valid!'
                await self.bot.on_text(self.update, self.context)
                self.assertEqual(self.bot.QUOTA, {})
                self.bot.run_vanity_and_reply.assert_not_called()
                self.bot.run_oclv_and_reply.assert_not_called()
                markup = self.bot.upsert_status.call_args.kwargs['reply_markup']
                token = markup.inline_keyboard[0][0].callback_data
                await self.click(token, chat=99)
                self.assertEqual(self.bot.QUOTA, {})
                await asyncio.gather(self.click(token), self.click(token))
                runner = self.bot.run_vanity_and_reply if coin == 'BTC' else self.bot.run_oclv_and_reply
                if coin == 'ETH':
                    runner.assert_not_called()
                    self.assertEqual(self.bot.QUOTA, {})
                else:
                    runner.assert_awaited_once()
                    self.assertEqual(self.bot.QUOTA[1]['count'], 1)
                self.assertFalse(self.bot.BUSY['active'])

    async def test_eth_original_case_retained_but_blocked(self):
        for text in ['BEEF', 'beef', 'bEeF', '0xBEEF', '0XBEEF']:
            self.bot.USER_STATE[1] = {'coin': 'ETH', 'phase': 'gen_wait'}
            self.update.message.text = text
            await self.bot.on_text(self.update, self.context)
            state = self.bot.USER_STATE[1]
            self.assertEqual(state['confirmation']['original'], text)
            token = self.bot.upsert_status.call_args.kwargs['reply_markup'].inline_keyboard[0][0].callback_data
            await self.click(token)
            self.assertEqual(state['requested_core'], text[2:] if text.startswith(('0x', '0X')) else text)
            self.bot.run_oclv_and_reply.assert_not_called()

    async def test_quota_cancel_busy_and_legacy_callbacks(self):
        state = self.bot.USER_STATE[1] = {'coin': 'BTC'}
        tokens, cancel = issue(state, 1, 2, 'BTC', 'BANK', ['BANK'])
        await self.click(cancel)
        await self.click('confirm:BANK')
        self.assertEqual(self.bot.QUOTA, {})
        tokens, _ = issue(state, 1, 2, 'BTC', 'BANK', ['BANK'])
        self.bot.BUSY.update(active=True, owner=9)
        await self.click(tokens[0])
        self.assertEqual(self.bot.QUOTA, {})
        self.bot.BUSY.update(active=False, owner=None)
        tokens, _ = issue(state, 1, 2, 'BTC', 'BANK', ['BANK'])
        with patch.object(self.bot, 'quota_check_and_inc', return_value=(False, 0)):
            await self.click(tokens[0])
        self.bot.run_vanity_and_reply.assert_not_called()

    async def test_eth_delivery_rejects_bad_candidate_before_persistence(self):
        # Bypass only the queue call with a mock to exercise the dormant guard.
        self.bot.USER_STATE[1] = {'coin': 'ETH', 'phase': 'generating'}
        with patch.object(self.bot, 'oclv_add_job', AsyncMock(return_value=('mock', '', 'BEEF'))), \
             patch.object(self.bot, 'trx_tail_history_find', return_value={'ok': True, 'address': 'malformed', 'priv': None}), \
             patch.object(self.bot, 'edit_progress', AsyncMock()), \
             patch.object(self.bot, 'trx_append_found') as persist:
            await self.real_oclv(self.update, self.context, 'ETH', 'BEEF')
            persist.assert_not_called()
            self.assertNotIn('pending_result', self.bot.USER_STATE[1])

    async def test_backend_and_zip_fail_closed(self):
        with self.assertRaises(ValueError):
            await self.bot.oclv_add_job('ETH', 'BEEF')
        for coin in COINS:
            with self.assertRaises(ValueError):
                await self.bot.oclv_add_job(coin, 'bad!')
        with patch.object(self.bot, 'create_password_zip_single') as archive:
            with self.assertRaises(ValueError):
                await self.bot.send_zip_with_keys(self.update, self.context, 'unused', '0xBEEF', 'malformed', None, None)
            archive.assert_not_called()


if __name__ == '__main__':
    unittest.main()
