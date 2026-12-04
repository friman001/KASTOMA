"""Offline policy fixtures: public addresses only, no keys or engine imports.
Run: python -m unittest discover -s tests -p test_prefix_policy.py -v
EIP-55 fixtures are published at https://eips.ethereum.org/EIPS/eip-55 .
"""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prefix_policy as policy

try:
    from Cryptodome.Hash import keccak
except ImportError:
    keccak = None


class PrefixPolicyTests(unittest.TestCase):
    def test_exact_configuration(self):
        for coin, fixed in [('BTC', '1'), ('TRX', 'T'), ('ETH', '0x'),
                            ('LTC', 'L'), ('DOGE', 'D')]:
            self.assertEqual(policy.COINS[coin], {
                'first_char': fixed, 'alphabet': 'hex' if coin == 'ETH' else 'b58',
                'max_len': 6 if coin == 'ETH' else 5, 'case_insensitive': False})

    def test_remove_exactly_one_prefix(self):
        for coin, text, core in [('BTC', '111', '11'), ('TRX', 'TT', 'T'),
                                 ('LTC', 'LLove', 'Love'), ('DOGE', 'DDoge', 'Doge'),
                                 ('ETH', '0xAbCd', 'AbCd'), ('ETH', '0XAbCd', 'AbCd'),
                                 ('BTC', 'Love', 'Love')]:
            self.assertEqual(policy.parse_input(coin, text), core)
        for coin in policy.COINS:
            with self.assertRaises(ValueError):
                policy.parse_input(coin, policy.COINS[coin]['first_char'])
        with self.assertRaises(ValueError):
            policy.parse_input('ETH', '0x0xabc')

    def test_no_silent_repair(self):
        for coin in policy.COINS:
            for bad in ['', ' ', '\nLove', 'Love ', 'A_B', 'a;b', '\u0410\u0412\u0421',
                        'a\x00b', None, 123, 'A' * 7]:
                with self.subTest(coin=coin, bad=bad), self.assertRaises(ValueError):
                    policy.parse_input(coin, bad)
        for bad in ['0', 'O', 'I', 'l', 'abcdef']:
            with self.assertRaises(ValueError):
                policy.validate_core('BTC', bad)
        policy.validate_core('ETH', 'aBcDEF')
        policy.validate_core('BTC', 'Love1')
        for unknown in ['btc', 'BTC ', 'NOPE', None, []]:
            with self.assertRaises(ValueError):
                policy.validate_core(unknown, 'A')

    def test_full_bucket_boundaries_not_second_character_whitelist(self):
        # Public version-range extrema, not addresses or checksum preimages.
        cases = [('TRX', '9yD13', '9yD15', 'ZJoz9', 'ZJozB'),
                 ('LTC', 'KDxGC', 'KDxGE', 'iZZFJ', 'iZZFL'),
                 ('DOGE', '596YE', '596YG', 'UUhXM', 'UUhXP')]
        for coin, below, inside_low, inside_high, above in cases:
            for core in [inside_low, inside_high]:
                policy.validate_core(coin, core)
            for core in [below, above]:
                with self.subTest(coin=coin, core=core), self.assertRaises(ValueError):
                    policy.validate_core(coin, core)
        # Partial overlap at a boundary is intentionally rejected.
        for coin, core in [('TRX', '9'), ('LTC', 'K'), ('DOGE', '5')]:
            with self.assertRaises(ValueError):
                policy.validate_core(coin, core)

    def test_btc_leading_zero_families(self):
        # Both ordinary and extra-zero-byte families, without stripping all 1s.
        for core in ['1', '11111', '1Love', '11abc', 'z', 'zLove', 'KAS']:
            policy.validate_core('BTC', core)
        self.assertEqual(policy.validate_engine_pattern('BTC', '111111'), '11111')

    def test_engine_contract_and_generation_gate(self):
        for coin in policy.COINS:
            core = policy.suggestions(coin, '')[0]
            pattern = core if coin == 'ETH' else policy.COINS[coin]['first_char'] + core
            self.assertEqual(policy.validate_engine_pattern(coin, pattern), core)
            if coin != 'ETH':
                policy.require_generation_enabled(coin)
                with self.assertRaises(ValueError):
                    policy.validate_engine_pattern(coin, core)
        with self.assertRaises(ValueError):
            policy.validate_engine_pattern('ETH', '0xabc')
        with self.assertRaisesRegex(ValueError, 'provenance'):
            policy.require_generation_enabled('ETH')
        with self.assertRaises(ValueError):
            policy.require_generation_enabled('UNKNOWN')

    def test_replacement_suggestions_and_rules(self):
        for coin in policy.COINS:
            alternatives = policy.suggestions(coin, '💥 arbitrary text')
            self.assertEqual(alternatives, policy.suggestions(coin, 'different text'))
            self.assertTrue(2 <= len(alternatives) <= 4)
            for core in alternatives:
                policy.validate_core(coin, core)
            text = policy.rules(coin)
            self.assertTrue(text.isascii())
            self.assertNotIn('_', text)
            self.assertNotIn('*', text)
            self.assertNotIn('`', text)

    def test_eth_fail_closed_without_dependency(self):
        with patch.dict(sys.modules, {'Cryptodome.Hash': None}):
            with self.assertRaisesRegex(ValueError, 'pycryptodomex'):
                policy.validate_eth_output('52908400098527886E0F7030069857D2E4169EE7', '529084')

    def test_eth_malformed_output(self):
        for address in [None, '', '0x1234', '0X' + 'a' * 40, ' ' + 'a' * 40,
                        'a' * 39, 'a' * 41, 'g' * 40]:
            with self.assertRaises(ValueError):
                policy.validate_eth_output(address, 'a')

    @unittest.skipIf(keccak is None, 'pycryptodomex is not installed; no hash substitute')
    def test_public_eip55_fixtures_exact_case(self):
        addresses = [
            '52908400098527886E0F7030069857D2E4169EE7',
            '8617E340B3D01FA5F11F306F4090FD50E238070D',
            'de709f2102306220921060314715629080e2fb77',
            '27b1fdb04752bbc536007a920d24acb045561c26',
            '5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed',
            'fB6916095ca1df60bB79Ce92cE3Ea74c37c5d359',
            'dbF03B407c01E7cD3CBea99509d93f8DDDC8C6FB',
            'D1220A0cf47c7B9Be7A2E6BA89F429762e7b9aDb',
        ]
        for raw in addresses:
            for address in [raw, '0x' + raw]:
                self.assertEqual(policy.validate_eth_output(address, raw[:6]), '0x' + raw)
            index = next(i for i, char in enumerate(raw) if char.isalpha())
            changed = raw[:index] + raw[index].swapcase() + raw[index + 1:]
            with self.assertRaisesRegex(ValueError, 'canonical'):
                policy.validate_eth_output(changed, raw[:1])
        raw = addresses[5]
        with self.assertRaisesRegex(ValueError, 'prefix'):
            policy.validate_eth_output(raw, 'Fb')
        with self.assertRaisesRegex(ValueError, 'canonical'):
            policy.validate_eth_output(raw.lower(), 'fb')


if __name__ == '__main__':
    unittest.main()
