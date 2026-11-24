"""Offline RF/CSI checks with synthetic radiotap and a process-owned UART PTY."""
from contextlib import ExitStack, redirect_stdout
from io import StringIO
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import diagnostico_checkpoints_rx02 as native
import diagnostico_rf_csi_rx02 as paired
from presence_v4_journal import digest, write_new
from rx02_diagnostic.checkpoint import CheckpointRx02Session
from rx02_diagnostic.rf_capture import DUMPCAP, FILTER, capture_statistics, dumpcap_command, read_frames, verify_filter
from test_presence_rx02 import Rig, boot, fixture_row


PCAP_HEADER = struct.pack('<IHHIIII', 0xa1b2c3d4, 2, 4, 0, 0, 65535, 127)


class RfCsiTests(unittest.TestCase):
    def test_review_validates_fixed_scope_without_device_access(self):
        with (patch.object(paired, 'command', side_effect=AssertionError('No live network query')),
              patch.object(paired, 'preflight_rx02', side_effect=AssertionError('No USB')),
              redirect_stdout(StringIO()) as out):
            self.assertEqual(paired.main(['--review']), 0)
        self.assertIn(paired.RF_CSI_CONNECTION, out.getvalue())
        self.assertIn(FILTER, dumpcap_command(paired.WIFI, Path('example.pcap')))
        self.assertFalse(paired.BUNDLE.exists())

    def test_dumpcap_can_write_and_finalize_classic_radiotap_from_offline_pipe(self):
        verify_filter()
        radiotap = b'\x00\x00\x08\x00\x00\x00\x00\x00'
        body = bytearray(28)
        body[0] = 0xd0
        body[10:16] = bytes.fromhex('1a0000000000')
        body[24:28] = b'\x7f\x18\xfe\x34'
        data = radiotap + body
        pcap = PCAP_HEADER + struct.pack('<IIII', 1700000000, 123456, len(data), len(data)) + data
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.pcap'
            result = subprocess.run([DUMPCAP, '-i', '-', '-q', '-F', 'pcap', '-w', str(path)],
                                    input=pcap, capture_output=True, timeout=8, check=True)
            self.assertIn(b'File:', result.stderr)
            self.assertIn(b'Packets captured: 1', result.stderr)
            log = path.with_suffix('.stderr')
            log.write_bytes(result.stderr)
            self.assertEqual(capture_statistics(log)['captured'], 1)
            report = read_frames(path)
            self.assertEqual(report['frame_count'], 1)
            self.assertEqual(report['espnow_vendor_action_count'], 1)
            self.assertEqual(report['frames'][0]['realtime_ns'], 1700000000123456000)

    def sequence(self, *, rf_failure=None):
        rig = Rig()
        self.addCleanup(rig.dispose)
        rig.pair.fixture_write(boot('RX-02'))
        root = rig.output.parent
        prep = root / 'prep'
        prep.mkdir()
        plan = paired.read_json(paired.TEMPLATE)
        plan.update(execution_mode='physical_after_approval', actor='Operador sintético',
                    mounting_reference='Fixture PTY')
        plan['unused_receiver']['operator_confirmation'] = 'confirmed_current'
        plan['environment'] = dict.fromkeys(plan['environment'], 'Declaración sintética')
        write_new(prep / 'plan.local.json', plan)
        write_new(prep / 'monitor.json', {'fixture': True})
        snapshot = {'fixture': 'Intel monitor / Ethernet'}
        usb = dict(host_boot_id='fixture-boot', usb={'identity': rig.identity})
        sequence = []

        class Radio:
            def __init__(self, folder, interface):
                assert interface == paired.WIFI
                self.log = folder / 'dumpcap.stderr'
                self.path = folder / 'tx01.pcap'
                self.command = dumpcap_command(interface, self.path)
                self.process = SimpleNamespace(returncode=None)
                self.stop_method = None

            def start(self):
                sequence.append('rf_start')
                if rf_failure == 'startup':
                    raise RuntimeError('synthetic RF startup failure')
                self.path.write_bytes(PCAP_HEADER)
                self.log.write_text('File: test.pcap\nPackets captured: 0\n')

            def require_running(self):
                if rf_failure == 'during' and rig.clock() > 12_000_000_000:
                    self.process.returncode = 2
                    raise RuntimeError('synthetic RF failure')

            def stop(self):
                sequence.append('rf_stop')
                self.stop_method = 'SIGINT' if self.process.returncode is None else 'already_exited'
                if self.process.returncode is None:
                    self.process.returncode = 0

        def hold(radio, duration):
            radio.require_running()
            sequence.append('rf_hold')
            rig.clock.advance(duration * 1_000_000_000)

        def uart_constructor(session, output, authorized, *, metadata, authorization_reference):
            sequence.append('uart_construct')
            session.approved_metadata = metadata
            CheckpointRx02Session.__init__(session, output, authorized, test_backend=rig.backend, clock=rig.clock)

        def serve(session):
            step = session.step

            def tick():
                rig.clock.advance(200_000_000)
                ident = rig.ident
                rig.ident += 1
                rig.pair.fixture_write(fixture_row(ident, 100000 + ident * 200000))
                step()

            with patch.object(session, 'step', side_effect=tick):
                native.serve(session)
            sequence.append('uart_closed')

        def metadata_command(args, **kwargs):
            if args[-1] == '-L':
                return '  IEEE802_11_RADIO (radiotap)\n'
            if args[-1] == '--list-time-stamp-types':
                return '  host (Host)\n'
            if args[-1] == '-v':
                return 'Dumpcap (fixture)\n'
            raise AssertionError(args)

        with ExitStack() as ctx:
            for name, value in dict(PREP=prep, BUNDLE=rig.output, RfCapture=Radio,
                                    hold_rf=hold, serve=serve).items():
                ctx.enter_context(patch.object(paired, name, value))
            ctx.enter_context(patch.object(paired, 'check_monitor', return_value=snapshot))
            ctx.enter_context(patch.object(paired, 'host_boot', return_value='fixture-boot'))
            ctx.enter_context(patch.object(paired, 'continuity_metadata', return_value=usb))
            ctx.enter_context(patch.object(paired, 'preflight_rx02', return_value={'RX-02': rig.identity}))
            ctx.enter_context(patch.object(paired, 'command', side_effect=metadata_command))
            ctx.enter_context(patch.object(native, 'continuity_metadata', return_value=usb))
            ctx.enter_context(patch.object(native.ContinuitySession, '__init__', uart_constructor))
            ctx.enter_context(patch.object(paired.time, 'monotonic_ns', side_effect=rig.clock))
            ctx.enter_context(patch.object(paired.time, 'sleep'))
            ctx.enter_context(redirect_stdout(StringIO()))
            receipt = paired.preflight()
            with self.assertRaisesRegex(ValueError, 'difieren'):
                paired.authorize('0' * 64, 'Permiso de fixture')
            self.assertFalse(rig.calls)
            paired.authorize(receipt['request_sha256'], 'Permiso de fixture')
            self.assertFalse(rig.calls)
            result = paired.execute()
            with self.assertRaises(ValueError):
                paired.execute()
        return sequence, result, rig

    def test_zero_rf_frames_preserves_bracketing_and_csi(self):
        sequence, report, rig = self.sequence()
        self.assertEqual(sequence, ['rf_start', 'rf_hold', 'uart_construct', 'uart_closed', 'rf_hold', 'rf_stop'],
                         report['rf_status']['failure'])
        self.assertTrue(report['rf_bracketed_uart'])
        self.assertTrue(report['rf_data_verified'])
        self.assertEqual(report['rf']['frame_count'], 0)
        self.assertGreater(report['uart']['continuity']['valid_rows'], 0)
        self.assertTrue(report['uart']['diagnostic']['close_ok'])
        self.assertFalse(report['experimental_admission'])
        self.assertEqual(sum(call[0] == 'open' for call in rig.calls), 1)
        self.assertEqual(paired.read_json(rig.output / 'authorization-consumed.json')['consumed'], True)
        self.assertEqual(digest(rig.output / 'tx01.pcap'),
                         paired.read_json(rig.output / 'manifest.json')['files']['tx01.pcap'])

    def test_rf_exit_during_uart_closes_without_retry(self):
        sequence, report, rig = self.sequence(rf_failure='during')
        self.assertEqual(sequence, ['rf_start', 'rf_hold', 'uart_construct', 'uart_closed', 'rf_stop'])
        self.assertFalse(report['rf_bracketed_uart'])
        self.assertFalse(report['rf_status']['tail_completed'])
        self.assertTrue(report['uart']['diagnostic']['close_ok'])
        self.assertEqual(report['uart']['state']['fatal'], 'interrupt')
        self.assertEqual(sum(call[0] == 'open' for call in rig.calls), 1)

    def test_rf_start_failure_keeps_uart_closed_and_preserves_attempt(self):
        sequence, report, rig = self.sequence(rf_failure='startup')
        self.assertEqual(sequence, ['rf_start', 'rf_stop'])
        self.assertFalse(report['rf_bracketed_uart'])
        self.assertIsNone(report['uart'])
        self.assertFalse(rig.calls)
        self.assertTrue((rig.output / 'authorization-consumed.json').is_file())

    def test_monitor_recipe_touches_only_wifi_and_binds_otherbss(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            monitor = {'fixture': 'indexed interface with HT20'}
            with (patch.object(paired, 'PREP', root / 'prep'),
                  patch.object(paired, 'BUNDLE', root / 'bundle'),
                  patch.object(paired, 'ethernet_defaults'),
                  patch.object(paired, 'intel_identity'),
                  patch.object(paired, 'network_snapshot', return_value=monitor),
                  patch.object(paired, 'host_boot', return_value='boot-fixture'),
                  patch.object(paired, 'command') as run):
                receipt = paired.prepare_monitor()
                argv = [entry.args[0] for entry in run.call_args_list]
                self.assertIn(['/usr/bin/sudo', '-n', paired.IW, 'dev', paired.WIFI,
                               'set', 'monitor', 'otherbss'], argv)
                self.assertIn(['/usr/bin/sudo', '-n', paired.IW, 'dev', paired.WIFI,
                               'set', 'channel', '11', 'HT20'], argv)
                self.assertTrue(all(paired.WIFI in args and paired.ETHERNET not in args for args in argv))
                self.assertEqual(receipt['snapshot'], paired.check_monitor())
