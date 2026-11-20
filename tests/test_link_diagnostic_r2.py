"""New attempt entry and inherited link gate with owned PTYs and USB metadata fixtures."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import diagnostico_enlace_rx02_r2 as cli
from presence_v4_journal import write_new
import rx02_link_diagnostic_r2 as r2
from test_presence_rx02 import PREFIX, Rig, boot, fixture_row


class LinkTests(unittest.TestCase):
    def probe(self, *, ready, rows):
        rig = Rig()
        self.addCleanup(rig.dispose)
        if ready:
            rig.pair.fixture_write(PREFIX + boot('RX-02'))

        def pause(_):
            rig.clock.advance(200_000_000)
            if rows:
                rig.pair.fixture_write(fixture_row(rig.ident, 100_000 + rig.ident * 200_000))
                rig.ident += 1

        with r2.LinkSessionR2(rig.output, r2.template(), test_backend=rig.backend, clock=rig.clock) as session:
            r2.serve(session, pause=pause)
        report = r2.audit_link_r2(rig.output)
        self.assertTrue(report['integrity_ok'] and report['replay_ok'])
        self.assertTrue(report['state']['closed']['RX-02']['confirmed'])
        self.assertEqual(report['persistence_status']['pending_ops_bytes'], 0)
        self.assertEqual(sum(call[0] == 'open' for call in rig.calls), 1)
        self.assertEqual(sum(call[0] == 'close' and call[1] for call in rig.calls), 1)
        return rig.output, report

    def test_ready_and_three_valid_rows_use_the_new_identity_and_confirm_link(self):
        output, report = self.probe(ready=True, rows=True)
        self.assertTrue(report['link_confirmed'])
        self.assertFalse(report['strict_quality_ok'])
        self.assertTrue((output / 'rx-02.serial.log').read_bytes().startswith(PREFIX))
        events = json.loads((output / 'events.json').read_text())
        self.assertEqual(events[0]['connection_id'], r2.ATTEMPT)
        gate = next(event for event in events if event['kind'] == 'initial_available')
        self.assertEqual(len(gate['evidence']['RX-02']['row_lines']), 3)

    def test_ready_without_csi_and_csi_without_ready_time_out(self):
        for ready in (True, False):
            with self.subTest(ready=ready):
                _, report = self.probe(ready=ready, rows=not ready)
                self.assertFalse(report['link_confirmed'])
                self.assertEqual(report['state']['fatal'], 'initial_availability_timeout')

    def test_missing_approval_precedes_metadata_and_transport(self):
        with (patch.object(r2, 'metadata_snapshot') as metadata, patch.object(r2, 'UartEndpoint') as endpoint,
              self.assertRaisesRegex(ValueError, 'autorización')):
            r2.LinkSessionR2(r2.ROOT / r2.OUTPUT, r2.runtime_plan(r2.template()))
        metadata.assert_not_called()
        endpoint.assert_not_called()


class PreflightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / cli.PLAN).parent.mkdir()
        write_new(self.root / cli.PLAN, r2.template())
        self.enterContext(patch.object(cli, 'ROOT', self.root))
        self.enterContext(patch.object(cli, 'host_boot', return_value='synthetic-boot'))
        self.enterContext(patch.object(cli, 'source_hashes', return_value={'fixture': 'sha'}))
        self.enterContext(patch('builtins.input', return_value='CONFIRMO'))
        self.enterContext(redirect_stdout(StringIO()))
        self.metadata = {
            'driver': 'cdc_acm',
            'identity': {'serial': '5C93200689', 'by_id': r2.template()['ports']['RX-02'],
                         'bus': 'usb', 'vid': '1a86', 'pid': '55d3'},
        }
        self.snapshot = self.enterContext(patch.object(cli, 'metadata_snapshot', return_value=self.metadata))

    def test_preflight_and_request_bind_new_mounting_and_reject_old_authorization(self):
        receipt = cli.preflight(confirm=True)
        self.assertIn('TX-01 (5C93200755', receipt['operator_statement'])
        self.assertIn('cargador', receipt['operator_statement'])
        self.assertEqual(self.snapshot.call_count, 2)
        self.assertFalse(receipt['authorization_granted'])
        request = cli.make_request()
        self.assertEqual(request['output_new'], str(cli.OUTPUT))
        self.assertFalse((self.root / cli.AUTHORIZATION).exists() or (self.root / cli.OUTPUT).exists())

        grant = dict(schema='rx02-link-authorization-1', connection_id='RX02-DIAG-ENLACE-R1',
                     request_sha256=cli.serialized_hash(request), authorization_granted=True,
                     ready_risk_reviewed=True, max_attempts=1, retry_allowed=False, reopen_allowed=False,
                     operator_terminal_only=True, user_statement='Permiso sintético')
        entry = dict(receipt=receipt, authorization=grant, request=request)
        with self.assertRaisesRegex(ValueError, 'permiso'):
            cli.validate_entry(entry, r2.runtime_plan(r2.template()))
        grant.update(schema=r2.REVISION + '-authorization', connection_id=r2.ATTEMPT)
        write_new(self.root / cli.AUTHORIZATION, grant)
        cli.validate_entry(entry, r2.runtime_plan(r2.template()))

    def test_changed_metadata_does_not_write_receipt(self):
        self.snapshot.side_effect = [self.metadata, dict(self.metadata, driver='changed')]
        with self.assertRaisesRegex(ValueError, 'cambiaron'):
            cli.preflight(confirm=True)
        self.assertFalse((self.root / cli.RECEIPT).exists())

    def test_tx_plugged_into_host_is_rejected(self):
        tx_device = self.root / 'usb' / '1-2'
        tx_device.mkdir(parents=True)
        with patch.object(r2, 'USB_DEVICES', tx_device.parent), patch.object(r2, 'snapshot', return_value=self.metadata):
            self.assertEqual(r2.metadata_snapshot(), self.metadata)
            (tx_device / 'serial').write_text(r2.TX_SERIAL)
            with self.assertRaisesRegex(ValueError, 'aparece en el USB'):
                r2.metadata_snapshot()
