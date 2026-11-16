"""Límites de revisión/práctica R6 y correspondencia con la propuesta existente."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import ejecutar_devrep_r6_n01 as entry
import practica_devrep_r6_n01 as practice
def review():
    return dict(plan=entry.prep.template())


class Capture(io.StringIO):
    def fileno(self):
        return 1


class IntegrationTests(unittest.TestCase):
    def test_integrated_plan_matches_review_and_offline_cli_never_queries_hardware(self):
        proposed = review()['plan']
        prepared = json.loads((entry.ROOT / 'config/devrep_r6_N01.review.json').read_text())
        self.assertEqual(proposed, prepared)
        self.assertEqual(prepared, entry.prep.template())
        with (patch('serial.Serial', side_effect=AssertionError('No UART')),
              patch.object(entry.prep, 'metadata_snapshot', side_effect=AssertionError('No USB')),
              patch.object(entry, 'DevrepSession', side_effect=AssertionError('No session')),
              patch('subprocess.run', side_effect=AssertionError('No audio')),
              contextlib.redirect_stdout(io.StringIO()) as out):
            self.assertEqual(entry.main([]), 0)
        result = json.loads(out.getvalue())
        self.assertFalse(result['authorization_granted'])
        for source in ('src/devrep_operator_interface_v2.py', 'src/devrep_operation_view.py'):
            self.assertEqual(result['sources'][source], entry.digest(entry.ROOT / source))

    def test_template_drift_blocks_integrated_review_before_hardware(self):
        proposal = copy.deepcopy(review())
        proposal['plan']['schedule']['label_due_offsets_ns'][1] += 1
        with (patch.object(entry.prep, 'template', return_value=proposal['plan']),
              patch.object(entry.prep, 'metadata_snapshot', side_effect=AssertionError('No USB')),
              patch.object(entry, 'DevrepSession', side_effect=AssertionError('No session')),
              self.assertRaisesRegex(ValueError, 'Plan R6')):
            entry.main([])

    def test_old_R5_plan_and_authorization_cannot_be_reused(self):
        plan = json.loads((entry.ROOT / 'config/devrep_r5_N01.review.json').read_text())
        with self.assertRaises(ValueError):
            entry.prep.validate(plan)
        grant = dict(schema='r5-n01-new-human-authorization-1',
            connection_id='RX02-DEVREP-R5-N01', request_sha256='a' * 64,
            authorization_granted=True, ready_risk_reviewed=True, max_attempts=1,
            retry_allowed=False, operator_terminal_only=True, user_statement='Old fixture')
        with self.assertRaises(ValueError):
            entry.validate_authorization(grant, 'a' * 64)


class PracticeEntryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.addCleanup(patch.stopall)
        patch.object(practice, 'ROOT', self.root).start()
        patch.object(practice, 'practice_sources', return_value={'synthetic_source.py': 'a' * 64}).start()
        interface = self.root / 'src/devrep_keyboard_prompt.py'
        interface.parent.mkdir()
        interface.write_text('synthetic interface')
        patch.object(practice.shutil, 'which', return_value='/unused/aplay').start()
        patch.object(practice, 'KeyboardInput', return_value=Mock()).start()
        patch.object(practice, 'PromptConsole', return_value=Mock()).start()
        patch.object(practice, 'LaptopNotifier', return_value=Mock()).start()
        patch('serial.Serial', side_effect=AssertionError('No UART')).start()
        patch.object(entry.prep, 'metadata_snapshot', side_effect=AssertionError('No USB')).start()
        self.ask = patch('builtins.input', return_value='CONFIRMO').start()
        self.target = self.root / entry.prep.KEYBOARD_PRACTICE

    def completed(self, *args, **kwargs):
        result = dict(code='completed', exit_code=0,
                      recognized_practice_slots=['PRACTICA-GUIADA-E', 'PRACTICA-GUIADA-S'])
        kwargs['log'].finish(result)
        return result

    def test_only_completed_and_human_confirmed_practice_is_recorded_without_grant(self):
        with patch.object(practice, 'practice', side_effect=self.completed), contextlib.redirect_stdout(Capture()):
            self.assertEqual(practice.main([]), 0)
        record = json.loads(self.target.read_text())
        self.assertTrue(record['practice_only'] and record['operator_reported_audible_outside'])
        self.assertEqual(record['connection_id'], 'RX02-DEVREP-R6-N01')
        self.assertFalse(record['authorization_granted'] or record['capture_executed'] or record['physical_UART_opened'])
        for path, sha in record['log_files'].items():
            self.assertEqual(practice.digest(self.root / path), sha)
        before = self.target.read_bytes()
        with self.assertRaisesRegex(ValueError, 'existente'):
            practice.main([])
        self.assertEqual(self.target.read_bytes(), before)

    def test_declined_audibility_or_failed_practice_cannot_become_confirmation(self):
        self.ask.return_value = 'no'
        with patch.object(practice, 'practice', side_effect=self.completed), contextlib.redirect_stdout(Capture()):
            self.assertEqual(practice.main([]), 1)
        self.assertFalse(self.target.exists())
        self.ask.reset_mock()
        def failed(*args, **kwargs):
            result = dict(code='audio_error', exit_code=5)
            kwargs['log'].finish(result)
            return result
        with patch.object(practice, 'practice', side_effect=failed):
            self.assertEqual(practice.main([]), 5)
        self.ask.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_missing_player_blocks_before_terminal_or_confirmation(self):
        with patch.object(practice.shutil, 'which', return_value=None), self.assertRaisesRegex(ValueError, 'aplay'):
            practice.main([])
        practice.KeyboardInput.assert_not_called()
        self.ask.assert_not_called()
