"""Проверка защиты временных данных на синтетических примерах."""
import unittest
from unittest.mock import patch

from mail_lens import sealing


class Availability(unittest.TestCase):
    def test_no_evp_means_no_storage(self):
        with patch.object(sealing, '_EVP', None):
            self.assertFalse(sealing.available())
            for operation in (sealing.seal, sealing.unseal):
                with self.assertRaises(ValueError) as error:
                    operation(b'private!' * 4, b'synthetic input' * 3)
                self.assertNotIn('private', str(error.exception))
                self.assertNotIn('synthetic', str(error.exception))

    def test_never_load_by_relative_name(self):
        try:
            import _ssl
            import ctypes
        except ImportError:
            self.assertFalse(sealing.available())
            return
        with patch.object(_ssl, '__file__', '_ssl.so', create=True), patch.object(ctypes, 'CDLL') as load:
            self.assertIsNone(sealing._load())
            load.assert_not_called()


@unittest.skipUnless(sealing.available(), 'Python не предоставляет EVP для AES-GCM')
class Sealing(unittest.TestCase):
    def test_aes_256_gcm_vectors(self):
        # NIST GCM, нулевой ключ 256 бит и нулевой IV 96 бит, без AAD.
        for plain, expected in ((b'', '530f8afbc74536b9a963b4f1c4cb738b'),
                                (bytes(16), 'cea7403d4d606b6e074ec5d3baf39d18d0d1c8a799996bf0265b98b5d48ab919')):
            packed = bytes(12) + bytes.fromhex(expected)
            with patch.object(sealing, 'token_bytes', return_value=bytes(12)):
                self.assertEqual(sealing.seal(bytes(32), plain), packed)
            self.assertEqual(sealing.unseal(bytes(32), packed), plain)

    def test_binary_and_fresh_nonce(self):
        key, data = bytes(range(32)), bytes(range(256)) * 1024 + b'\x00'
        first = sealing.seal(key, data)
        self.assertNotEqual(first[:12], sealing.seal(key, data)[:12])
        self.assertEqual(len(first), len(data) + 28)
        self.assertEqual(sealing.unseal(key, first), data)

    def test_bad_random_source_stops_encryption(self):
        for result in (OSError('synthetic input'), bytes(11)):
            with patch.object(sealing, 'token_bytes', side_effect=[result]), self.assertRaises(ValueError) as error:
                sealing.seal(bytes(32), b'example')
            self.assertNotIn('synthetic input', str(error.exception))

    def test_tampering_truncation_and_wrong_key(self):
        key = bytes(range(32))
        data = sealing.seal(key, b'synthetic input')
        for i in range(len(data)):
            changed = data[:i] + bytes([data[i] ^ 1]) + data[i+1:]
            for invalid in (changed, data[:i]):
                with self.assertRaises(ValueError):
                    sealing.unseal(key, invalid)
        with self.assertRaises(ValueError):
            sealing.unseal(bytes(32), data)

    def test_reject_invalid_types_and_lengths(self):
        for operation in (sealing.seal, sealing.unseal):
            for key in (None, '', 'a' * 32, bytearray(32), bytes(31), bytes(33)):
                with self.assertRaises(ValueError):
                    operation(key, bytes(32))
            for data in (None, 'a' * 32, bytearray(32), 42):
                with self.assertRaises(ValueError):
                    operation(bytes(32), data)
