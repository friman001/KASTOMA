"""Queue boundary tests; every external process is forbidden."""
import importlib.util
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class RunnerGate(unittest.TestCase):
    def test_queue_and_run_revalidate(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {
                'KASTOMA_TRX_ROOT': root, 'KASTOMA_TRX_ENGINE_PATH': 'never-run'}):
            spec = importlib.util.spec_from_file_location('offline_runner', Path(__file__).resolve().parents[1] / 'TRX/trx_vanity_console.py')
            runner = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(runner)
            with patch.object(runner.subprocess, 'Popen', side_effect=AssertionError('No engine')):
                for coin, pattern in [('ETH', 'BEEF'), ('TRX', 'Tbad!'), ('LTC', 'Lzzzzz'),
                                      ('DOGE', 'D000'), ('UNKNOWN', 'ABC'), ('BTC', '')]:
                    args = SimpleNamespace(coin=coin, pattern=pattern, device=0, insensitive=False, note='')
                    with self.assertRaises(ValueError):
                        runner.cmd_add(args)
                    self.assertFalse(runner.run_job(dict(id='mock', coin=coin, pattern=pattern))['ok'])
                self.assertEqual(list(runner.JOBS_DIR.iterdir()), [])
                self.assertFalse(runner.HIST_FILE.exists())
                args = SimpleNamespace(coin='TRX', pattern='TUSDT', device=0, insensitive=True, note='')
                with self.assertRaises(ValueError):
                    runner.cmd_add(args)
                self.assertFalse(runner.run_job(dict(id='mock', coin='TRX', pattern='TUSDT', case_insensitive=True))['ok'])


if __name__ == '__main__':
    unittest.main()
