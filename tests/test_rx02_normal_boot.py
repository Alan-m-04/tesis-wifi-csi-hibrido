"""Offline recovery contract, transport and byte-gate regressions."""
import contextlib
import copy
import errno
import io
import json
import os
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from campana_presencia_v4 import fixture_ready, fixture_row
from presence_v4_uart import UartEndpoint, audited_serial_type, verify_serial_runtime
from rx02_normal_boot import entry
from rx02_normal_boot.contract import LINE_UPDATES, OUTPUT, PLAN, PORT, REPORT, SETTINGS, opening_verified, template
from rx02_normal_boot.journal import audit
from rx02_normal_boot.session import RecoverySession
from test_reader_reset_executor import BOOT, META, ROM, RST, Clock, Endpoint, Monitor
from test_v4_startup_sequence import RETURN, SNIFFER
from verificar_arranque_normal_rx02 import display_notice, main


class AuditedEndpoint(Endpoint):
    updates = LINE_UPDATES

    def details(self):
        return dict(super().details(), dtr_requested=False, rts_requested=False, open_flush_suppressed=1,
                    actual_line_update_attempts=copy.deepcopy(self.updates), serial_settings=SETTINGS.copy())


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / 'attempt'
        self.clock, self.endpoint, self.monitor = Clock(), AuditedEndpoint(), Monitor()
        self.session = RecoverySession(self.output, template(), clock=self.clock, test_backend=dict(
            metadata=copy.deepcopy(META), monitor_factory=lambda: self.monitor,
            endpoint_factory=lambda: self.endpoint, verify_fd=lambda endpoint: endpoint.is_open,
            disk_usage=lambda unused: SimpleNamespace(free=1024**3)))
        self.addCleanup(self.session.stop)

    def step(self, data=b'', advance=200_000_000):
        self.endpoint.pending.extend(data)
        self.clock.advance(advance)
        self.session.step()

    def cue(self):
        if not self.session.open_started:
            self.step()
        with contextlib.redirect_stdout(io.StringIO()) as captured:
            display_notice(self.session, self.session.notices.get_nowait())
        self.assertIn('60 segundos', captured.getvalue())
        self.step()
        return self.clock()

    def report(self):
        self.session.submit('reset_action_reported', conform=True, statement=REPORT)
        self.step()

    def rows(self, ids=(0, 1, 2)):
        for i in ids:
            self.step(fixture_row(i, 100_000 + i * 200_000))

    def reach(self, deadline):
        self.step(advance=deadline - self.clock())

    def result(self):
        state = audit(self.output)['state']
        self.assertEqual(self.endpoint.open_attempts, 1)
        self.assertEqual(self.endpoint.close_attempts, 1)
        self.assertTrue(self.monitor.closed and state['closed']['confirmed'])
        with self.assertRaisesRegex(RuntimeError, 'No reads after closure'):
            self.session.step()
        return state

    def test_normal_boot_uses_three_consecutive_rows_and_full_report_window(self):
        old = b'\xfffragmento\r\n' + fixture_row(10, 400_000)
        self.step(old)
        self.cue()
        display_time = self.session.machine.notice_displayed_ns
        self.reach(display_time + 55_000_000_000)
        self.step(BOOT)
        self.rows()
        self.report()
        self.assertFalse(self.session.finished)
        deadline = self.session.machine.deadline
        self.step(fixture_row(3, 700_000))
        self.reach(deadline - 1)
        self.assertFalse(self.session.finished)
        self.reach(deadline)
        state = self.result()
        self.assertTrue(state['normal_boot_verified'] and state['USB_continuity_observed'])
        self.assertFalse(state['strict_quality_ok'])
        self.assertEqual(state['RST_report_deadline_ns'] - state['notice_displayed_ns'], 60_000_000_000)
        self.assertEqual(deadline - state['reset_report_ns'], 10_000_000_000)
        self.assertEqual([row['id'] for row in state['terna']], [0, 1, 2])
        self.assertTrue((self.output / 'rx-02.serial.log').read_bytes().startswith(old + BOOT))
        ops = [json.loads(line) for line in (self.output / 'operations.jsonl').read_text().splitlines()]
        order = [op['op'] for op in ops]
        first = [order.index(kind) for kind in ('usb_check', 'opened', 'read', 'reader_armed', 'reset_intent',
                                                'reset_notice', 'notice_displayed', 'reset_action_reported')]
        self.assertEqual(first, sorted(first))

    def test_CSI_without_READY_times_out(self):
        self.cue()
        self.step(ROM + RST + SNIFFER)
        self.report()
        self.rows()
        self.reach(self.session.machine.deadline)
        self.assertEqual(self.result()['fatal'], 'normal_boot_READY_CSI_timeout')

    def test_pre_notice_READY_and_CSI_cannot_satisfy_new_boot(self):
        self.step(BOOT)
        self.rows()
        self.cue()
        self.report()
        self.reach(self.session.machine.deadline)
        state = self.result()
        self.assertIsNone(state['target_READY'])
        self.assertEqual(state['rows_before_epoch'], 3)

    def test_boot_without_sniffer_cannot_succeed(self):
        self.cue()
        self.step(ROM + RST + fixture_ready('RX-02') + RETURN)
        self.assertEqual(self.result()['fatal'], 'sniffer_start_missing:RX-02')

    def test_download_marker_stops_and_preserves_raw(self):
        self.cue()
        payload = ROM + b'rst:0x1 (POWERON),boot:0x0 (DOWNLOAD(USB/UART0))\r\nwaiting for download\r\n'
        self.step(payload)
        self.assertEqual(self.result()['fatal'], 'download_mode_observed')
        self.assertEqual((self.output / 'rx-02.serial.log').read_bytes(), payload)

    def test_waiting_for_download_without_ROM_also_stops(self):
        self.cue()
        self.step(b'waiting for down')
        self.step(b'load\r\n')
        self.assertEqual(self.result()['fatal'], 'download_mode_observed')

    def test_download_from_opening_prevents_RST_notice(self):
        self.step(ROM + b'waiting for download\r\n')
        self.assertTrue(self.session.notices.empty())
        self.assertEqual(self.result()['fatal'], 'download_mode_observed')

    def test_missing_line_update_prevents_notice(self):
        self.endpoint.updates = LINE_UPDATES[1:]
        self.step()
        self.assertTrue(self.session.notices.empty())
        self.assertEqual(self.result()['fatal'], 'explicit_opening_policy_unverified')

    def test_exact_report_deadline_rejects_late_declaration(self):
        self.cue()
        self.clock.advance(self.session.machine.report_deadline - self.clock())
        self.report()
        self.assertEqual(self.result()['fatal'], 'RST_press_nonconforming_or_late')

    def test_no_report_expires_at_60_seconds(self):
        self.cue()
        self.reach(self.session.machine.report_deadline)
        self.assertEqual(self.result()['fatal'], 'RST_report_timeout')

    def test_usb_monitor_loss_after_gate_closes_without_reopen(self):
        self.cue()
        self.step(BOOT)
        self.report()
        self.rows()
        self.monitor.fault = 'lost_events'
        self.step()
        state = self.result()
        self.assertTrue(state['gate_observed'])
        self.assertFalse(state['normal_boot_verified'] or state['USB_continuity_observed'])
        self.assertEqual(state['fatal'], 'usb_continuity_lost')

    def test_bundle_detects_changed_raw(self):
        self.cue()
        self.step(ROM + b'waiting for download\r\n')
        raw = self.output / 'rx-02.serial.log'
        raw.write_bytes(b'altered')
        with self.assertRaisesRegex(ValueError, 'Integridad'):
            audit(self.output)

    def test_gap_in_target_rows_is_fatal(self):
        self.cue()
        self.step(BOOT)
        self.rows((0, 2))
        self.assertEqual(self.result()['fatal'], 'callback_gap:RX-02')

    def test_rows_in_bootstrap_read_and_third_row_at_deadline_do_not_count(self):
        self.cue()
        self.step(BOOT + fixture_row(0, 100_000))
        self.report()
        self.rows((1, 2))
        self.assertIsNone(self.session.machine.gate_ns)
        self.step(fixture_row(3, 700_000), advance=self.session.machine.deadline - self.clock())
        self.assertEqual(self.result()['fatal'], 'normal_boot_READY_CSI_timeout')


class PreparationTests(unittest.TestCase):
    def test_default_and_missing_permission_stay_offline(self):
        with tempfile.TemporaryDirectory() as tmp, patch('verificar_arranque_normal_rx02.ROOT', Path(tmp)), \
                patch.object(entry, 'ROOT', Path(tmp)), patch.object(entry, 'snapshot') as usb, \
                patch('verificar_arranque_normal_rx02.RecoverySession') as session, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([]), 0)
            with self.assertRaises(FileNotFoundError):
                main(['--execute-after-approval'])
            usb.assert_not_called()
            session.assert_not_called()

    def test_preflight_and_separate_request_bind_current_metadata(self):
        meta = copy.deepcopy(META)
        meta.update(driver='cdc_acm')
        meta['identity'].update(by_id=PORT, resolved='/dev/ttyACM0')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / PLAN).parent.mkdir()
            (root / PLAN).write_text(json.dumps(template()))
            with (patch.object(entry, 'ROOT', root), patch.object(entry, 'sources', return_value={'plan': 'hash'}),
                  patch.object(entry, 'boot_id', return_value='synthetic-boot') as boot,
                  patch.object(entry, 'snapshot', side_effect=[meta, copy.deepcopy(meta)]) as usb,
                  patch.object(entry, 'verify_serial_runtime'), patch('builtins.input', return_value='CONFIRMO'),
                  contextlib.redirect_stdout(io.StringIO())):
                receipt = entry.preflight(confirm=True)
                request = entry.make_request()
                self.assertEqual(receipt['metadata']['identity']['resolved'], '/dev/ttyACM0')
                self.assertEqual(usb.call_count, 2)
                self.assertEqual(request['output_new'], str(OUTPUT))
                self.assertFalse((root / entry.AUTHORIZATION).exists() or (root / OUTPUT).exists())
                boot.return_value = 'changed-boot'
                with self.assertRaisesRegex(ValueError, 'recibo'):
                    entry.validate_receipt(receipt, current_boot=True)

    def test_real_pyserial_POSIX_on_owned_PTY_checks_order_and_ignored_ioctl_error(self):
        serial = verify_serial_runtime()
        from serial import serialposix

        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        node = os.ttyname(slave)
        st = os.fstat(slave)
        expected = dict(by_id=node, node_fingerprint=[st.st_dev, st.st_ino, st.st_rdev])
        real_ioctl = serialposix.fcntl.ioctl
        for fail_dtr in (False, True):
            with self.subTest(fail_dtr=fail_dtr):
                calls = []

                def ioctl(fd, op, *args):
                    if op == serialposix.TIOCMBIC:
                        calls.append(struct.unpack('I', args[0])[0])
                        if fail_dtr:
                            raise OSError(errno.ENOTTY, 'synthetic modem line failure')
                        return 0
                    return real_ioctl(fd, op, *args)

                endpoint = UartEndpoint('RX-02', expected, audited_serial_type(serial.Serial), lambda *args: None)
                self.assertFalse(endpoint.serial.is_open)
                with patch.object(serialposix.fcntl, 'ioctl', side_effect=ioctl), \
                        patch.object(serialposix.termios, 'tcflush', side_effect=AssertionError('unexpected flush')):
                    try:
                        endpoint.open()
                        self.assertEqual(opening_verified(endpoint.details()), not fail_dtr)
                        expected_calls = [serialposix.TIOCM_DTR] if fail_dtr else [serialposix.TIOCM_DTR, serialposix.TIOCM_RTS]
                        self.assertEqual(calls, expected_calls)
                    finally:
                        self.assertTrue(endpoint.close_receiver())
