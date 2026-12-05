"""Mock engines only: silent stdout, stop races, receipts and exclusive claims."""
import asyncio
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, patch

from queue_protocol import QueueProtocol
import test_confirmation_flow as flow

JID = 'abcdef1234'


class Engine:
    def __init__(self, text='', silent=False):
        self.returncode = None if silent else 0
        self.killed = False
        self.reaped = False
        self.stop = threading.Event()
        if silent:
            owner = self
            class Stream:
                def __iter__(self):
                    owner.stop.wait(2)
                    return iter(())
                def close(self):
                    pass
            self.stdout = Stream()
        else:
            self.stdout = io.StringIO(text)

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -9
        self.stop.set()

    def wait(self):
        self.reaped = True
        return self.returncode


class RunnerLifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, KASTOMA_TRX_ROOT=self.tmp.name,
                         KASTOMA_TRX_ENGINE_PATH=__file__)
        env.start()
        self.addCleanup(env.stop)
        spec = importlib.util.spec_from_file_location('queue_runner',
            Path(__file__).resolve().parents[1] / 'TRX/trx_vanity_console.py')
        self.runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.runner)
        self.q = QueueProtocol(self.tmp.name)
        self.job = dict(id=JID, coin='TRX', pattern='TUSDT')

    def run_queue(self, proc):
        self.q.publish(self.job)
        with patch.object(self.runner.subprocess, 'Popen', return_value=proc):
            self.runner.cmd_run(NS(exit_when_empty=True))

    def test_silent_timeout_kills_reaps_before_receipt(self):
        proc = Engine(silent=True)
        with patch.object(self.runner, 'ENGINE_TIMEOUT_SEC', 0):
            self.run_queue(proc)
        self.assertTrue(proc.killed and proc.reaped)
        self.assertEqual(self.q.terminal(JID)['status'], 'failed')

    def test_cancel_before_claim_never_spawns(self):
        self.q.cancel(JID)
        self.q.publish(self.job)
        with patch.object(self.runner.subprocess, 'Popen', side_effect=AssertionError('No engine')):
            self.runner.cmd_run(NS(exit_when_empty=True))
        self.assertEqual(self.q.terminal(JID)['status'], 'cancelled')

    def test_cancel_during_spawn_reaps_silent_engine(self):
        proc = Engine(silent=True)
        def spawn(*args, **kwargs):
            self.q.cancel(JID)
            return proc
        self.q.publish(self.job)
        with patch.object(self.runner.subprocess, 'Popen', side_effect=spawn):
            self.runner.cmd_run(NS(exit_when_empty=True))
        self.assertTrue(proc.killed and proc.reaped)
        self.assertEqual(self.q.terminal(JID)['status'], 'cancelled')

    def test_failed_kill_retains_claim_without_receipt(self):
        proc = Engine(silent=True)
        try:
            with patch.object(self.runner, 'ENGINE_TIMEOUT_SEC', 0), \
                 patch.object(proc, 'kill', side_effect=OSError('denied')):
                with self.assertRaises(OSError):
                    self.run_queue(proc)
            self.assertIsNone(self.q.terminal(JID))
            self.assertFalse(self.q.claim(JID))
        finally:
            proc.kill()

    def test_reader_start_failure_still_reaps(self):
        proc = Engine(silent=True)
        with patch.object(self.runner.threading.Thread, 'start', side_effect=RuntimeError('thread')):
            with self.assertRaises(RuntimeError):
                self.run_queue(proc)
        self.assertTrue(proc.killed and proc.reaped)
        self.assertIsNone(self.q.terminal(JID))

    def test_reader_constructor_failure_still_reaps(self):
        proc = Engine(silent=True)
        with patch.object(self.runner.threading, 'Thread', side_effect=RuntimeError('thread')):
            with self.assertRaises(RuntimeError):
                self.run_queue(proc)
        self.assertTrue(proc.killed and proc.reaped)
        self.assertIsNone(self.q.terminal(JID))

    def test_terminal_unarchived_job_reconciled_without_spawn(self):
        self.q.publish(self.job)
        self.q.claim(JID)
        self.q.finish(JID, 'cancelled')
        with patch.object(self.runner.subprocess, 'Popen', side_effect=AssertionError('No engine')):
            self.runner.cmd_run(NS(exit_when_empty=True))
        self.assertFalse(self.runner.list_jobs())
        self.assertTrue(self.runner.done_path(JID).exists())

    def test_eof_with_live_process_times_out(self):
        proc = Engine('')
        proc.returncode = None
        with patch.object(self.runner, 'ENGINE_TIMEOUT_SEC', 0.02):
            self.run_queue(proc)
        self.assertTrue(proc.killed and proc.reaped)
        self.assertEqual(self.q.terminal(JID)['status'], 'failed')

    def test_claim_exclusive_and_atomic_publication(self):
        self.q.publish(self.job)
        self.assertTrue(self.q.claim(JID))
        self.assertFalse(self.q.claim(JID))
        self.assertEqual(len(self.runner.list_jobs()), 1)
        self.assertEqual(self.runner.load_json(self.runner.job_path(JID))['protocol'], 2)

    def test_success_and_cancel_at_history_race(self):
        for coin, pattern in [('TRX', 'TUSDT'), ('LTC', 'LLove'), ('DOGE', 'DLove')]:
            proc = Engine('Address: public-fixture\nPrivkey: fake-fixture\n')
            with patch.object(self.runner.subprocess, 'Popen', return_value=proc), \
                 patch.object(self.runner, 'write_history') as history:
                result = self.runner.run_job(dict(self.job, coin=coin, pattern=pattern))
            self.assertTrue(result['ok'], result)
            self.assertTrue(proc.reaped)
            history.assert_called_once()
        proc = Engine('Address: public-fixture\nPrivkey: fake-fixture\n')
        self.q.publish(self.job)
        with patch.object(self.runner.subprocess, 'Popen', return_value=proc), \
             patch.object(self.runner, 'write_history', side_effect=lambda _: self.q.cancel(JID)):
            self.runner.cmd_run(NS(exit_when_empty=True))
        self.assertEqual(self.q.terminal(JID)['status'], 'cancelled')


class WrapperLifecycle(unittest.IsolatedAsyncioTestCase):
    setUpClass = classmethod(flow.Handlers.setUpClass.__func__)
    tearDownClass = classmethod(flow.Handlers.tearDownClass.__func__)
    setUp = flow.Handlers.setUp
    click = flow.Handlers.click
    async def test_cancel_twice_keeps_busy_until_ack_and_no_delivery(self):
        state = self.bot.USER_STATE[1] = {'coin': 'TRX', 'phase': 'gen_wait'}
        from prefix_confirmation import issue
        tokens, _ = issue(state, 1, 2, 'TRX', 'USDT', ['USDT'])
        q = QueueProtocol(self.bot.TRX_ROOT)
        q.path('terminal', JID).unlink(missing_ok=True)
        with patch.object(self.bot, 'run_oclv_and_reply', self.real_oclv), \
             patch.object(self.bot, 'oclv_add_job', AsyncMock(return_value=(JID, '', 'TUSDT'))), \
             patch.object(self.bot, 'edit_progress', AsyncMock()), \
             patch.object(self.bot, 'trx_tail_history_find', return_value={'ok': True}), \
             patch.object(self.bot, 'trx_append_found') as persist:
            task = asyncio.create_task(self.click(tokens[0]))
            await asyncio.sleep(0.01)
            task.cancel()
            await asyncio.sleep(0.01)
            task.cancel()
            await asyncio.sleep(0.01)
            self.assertEqual(state['phase'], 'stopping')
            self.assertTrue(self.bot.BUSY['active'])
            self.assertFalse(task.done())
            q.finish(JID, 'ok')  # Late success must be suppressed by caller.
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(task, 1)
            self.assertFalse(self.bot.BUSY['active'])
            self.assertNotIn('pending_result', state)
            persist.assert_not_called()

    async def test_cleanup_worker_cancelled_does_not_spin_or_release(self):
        state = self.bot.USER_STATE[1] = {'phase': 'generating'}
        self.bot.BUSY.update(active=True, owner=1)
        async def shutdown_cancel(_):
            raise asyncio.CancelledError
        with patch.object(self.bot, 'oclv_stop_and_wait', shutdown_cancel):
            with self.assertRaises(asyncio.CancelledError):
                await self.bot.oclv_cleanup(1, JID)
        self.assertEqual(state['phase'], 'stopping')
        self.assertTrue(self.bot.BUSY['active'])

    async def test_cancel_request_io_failure_retains_busy(self):
        from prefix_confirmation import issue
        state = self.bot.USER_STATE[1] = {'coin': 'TRX', 'phase': 'gen_wait'}
        tokens, _ = issue(state, 1, 2, 'TRX', 'Love', ['Love'])
        with patch.object(self.bot, 'run_oclv_and_reply', self.real_oclv), \
             patch.object(self.bot, 'oclv_add_job', AsyncMock(return_value=(JID, '', 'TLove'))), \
             patch.object(self.bot, 'edit_progress', AsyncMock(side_effect=RuntimeError('UI'))), \
             patch.object(self.bot.QueueProtocol, 'cancel', side_effect=OSError('disk')):
            with self.assertRaises(OSError):
                await self.click(tokens[0])
        self.assertEqual(state['phase'], 'stopping')
        self.assertTrue(self.bot.BUSY['active'])

    async def test_ui_failure_after_publish_waits_for_stop(self):
        self.bot.USER_STATE[1] = {'coin': 'TRX', 'phase': 'generating'}
        q = QueueProtocol(self.bot.TRX_ROOT)
        q.path('terminal', JID).unlink(missing_ok=True)
        with patch.object(self.bot, 'oclv_add_job', AsyncMock(return_value=(JID, '', 'TUSDT'))), \
             patch.object(self.bot, 'edit_progress', AsyncMock(side_effect=RuntimeError('UI'))):
            task = asyncio.create_task(self.real_oclv(self.update, self.context, 'TRX', 'USDT'))
            await asyncio.sleep(0.01)
            self.assertFalse(task.done())
            self.assertTrue(q.cancelled(JID))
            q.finish(JID, 'cancelled')
            with self.assertRaises(RuntimeError):
                await asyncio.wait_for(task, 1)

    async def test_add_publishes_without_external_process(self):
        for coin in ('TRX', 'LTC', 'DOGE'):
            jobid, _, pattern = await self.bot.oclv_add_job(coin, 'Love')
            q = QueueProtocol(self.bot.TRX_ROOT)
            import json
            job = json.loads(q.path('jobs', jobid).read_text())
            self.assertEqual(job['pattern'], pattern)
            self.assertEqual(job['protocol'], 2)

    async def test_timeout_waits_for_receipt(self):
        self.bot.USER_STATE[1] = {'coin': 'TRX', 'phase': 'generating'}
        q = QueueProtocol(self.bot.TRX_ROOT)
        q.path('terminal', JID).unlink(missing_ok=True)
        with patch.object(self.bot, 'oclv_add_job', AsyncMock(return_value=(JID, '', 'TUSDT'))), \
             patch.object(self.bot, 'WAIT_TIMEOUT_SEC', -1), \
             patch.object(self.bot, 'edit_progress', AsyncMock()), \
             patch.object(self.bot, 'trx_append_found') as persist:
            task = asyncio.create_task(self.real_oclv(self.update, self.context, 'TRX', 'USDT'))
            await asyncio.sleep(0.01)
            self.assertFalse(task.done())
            self.assertEqual(self.bot.USER_STATE[1]['phase'], 'stopping')
            q.finish(JID, 'cancelled')
            await asyncio.wait_for(task, 1)
            persist.assert_not_called()
