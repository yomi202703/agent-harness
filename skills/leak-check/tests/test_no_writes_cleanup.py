#!/usr/bin/env python3
"""Verification must leave no fixtures behind, including when it fails."""
import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
import no_writes


class VerificationCleanup(unittest.TestCase):
    def check_cleanup(self, *, failure=None, large=False):
        created = []

        def verify(work, *, include_large):
            created.append(work)
            self.assertEqual(work.parent, Path(no_writes.__file__).resolve().parent)
            self.assertEqual(include_large, large)
            nested = work / 'fixture/.git/objects'
            nested.mkdir(parents=True)
            (nested / 'fixture-object').write_bytes(b'fixture')
            (work / 'results.json').write_text('[]\n')
            if failure:
                raise failure
            return 1

        output = io.StringIO()
        args = ['no_writes.py', '--large'] if large else ['no_writes.py']
        with patch.object(sys, 'argv', args), patch.object(sys, 'platform', 'darwin'), \
                patch.object(no_writes, 'verify', verify), contextlib.redirect_stdout(output):
            if failure:
                with self.assertRaises(type(failure)):
                    no_writes.main()
                self.assertNotIn('PASS:', output.getvalue())
            else:
                no_writes.main()
                self.assertIn('PASS: 1 scans; temporary evidence cleaned', output.getvalue())
        self.assertEqual(len(created), 1)
        self.assertFalse(created[0].exists(), created[0])

    def test_success(self):
        self.check_cleanup()

    def test_large_success(self):
        self.check_cleanup(large=True)

    def test_exception(self):
        self.check_cleanup(failure=RuntimeError('verification failed'))

    def test_interruption(self):
        self.check_cleanup(failure=KeyboardInterrupt())


if __name__ == '__main__':
    unittest.main()
