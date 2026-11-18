"""In-memory regression for the read-before-reset proposal; no new UART executor.

The historical reducer remains frozen. These tests also expose why it cannot
be reused unchanged for a controlled reset after receiving an existing stream.
"""
import unittest

from campana_presencia_v4 import fixture_ready, fixture_row
from rx02_dtr_diagnostic.contract import LinkPresence, template
from test_v4_startup_sequence import boot, RETURN

SECOND = 1_000_000_000
ROM = b'ESP-ROM:esp32s3-20210327\r\n'


class ReadBeforeResetReviewTests(unittest.TestCase):
    def machine(self):
        m = LinkPresence(template())
        m.apply('begin', 0)
        m.apply('opened', 0, receiver='RX-02')
        return m

    def send(self, m, data, t):
        m.apply('chunk', t, receiver='RX-02', chunk=data, started_ns=t, returned_ns=t)
        m.apply('tick', t)

    def rows(self, m, count, start=200_000_000, first_id=0, local_start=100_000):
        for i in range(count):
            self.send(m, fixture_row(first_id+i, local_start+i*200_000), start+i*200_000_000)

    def close(self, m, t):
        m.apply('close_request', t)
        m.apply('closing', t)
        m.apply('closed', t, receiver='RX-02', confirmed=True, reader_stopped=True)

    def test_midstream_49_valid_rows_without_READY_still_timeout(self):
        m = self.machine()
        self.rows(m, 49, first_id=15376)
        rows = [line for line in m.states['RX-02']['lines'] if line['kind'] == 'row']
        self.assertEqual(len(rows), 49)
        self.assertTrue(all(line['continuity_error'] is None for line in rows))
        self.assertIsNone(m.states['RX-02']['ready'])
        self.assertIsNone(m.initial_available)
        m.apply('tick', 10*SECOND)
        self.assertEqual(m.fatal, 'initial_availability_timeout')
        self.close(m, 10*SECOND+1)
        self.assertFalse(m.summary()['connection']['quality_ok'])
        self.assertEqual(m.summary()['tails']['RX-02']['bytes'], 0)

    def test_initial_fragment_is_preserved_and_does_not_replace_READY(self):
        m = self.machine()
        fragment = b'\xffpartial,CSI_DATA,15375,\r\n'
        self.send(m, fragment, 1)
        self.rows(m, 49, first_id=15376)
        first = m.states['RX-02']['lines'][0]
        self.assertEqual(first['kind'], 'invalid')
        self.assertEqual(first['reason'], 'invalid_utf8')
        self.assertEqual(first['byte_offset'], 0)
        self.assertEqual(first['byte_end'], len(fragment))
        m.apply('tick', 10*SECOND)
        self.assertEqual(m.fatal, 'initial_availability_timeout')
        self.assertIsNone(m.initial_available)
        self.assertIn('format:RX-02', m.connection_reasons)
        self.assertIn('preamble_anomaly:RX-02', m.connection_reasons)

    def test_fragment_and_embedded_ROM_remain_invalid_even_if_later_gate_confirms(self):
        m = self.machine()
        fragment = b'\xffpartial,' + ROM
        self.send(m, fragment, 1)
        self.send(m, boot('RX-02'), 2)
        self.rows(m, 3)
        self.assertIsNotNone(m.initial_available)
        self.assertIsNone(m.fatal)
        self.close(m, SECOND)
        summary = m.summary()
        self.assertFalse(summary['connection']['quality_ok'])
        self.assertEqual(m.states['RX-02']['lines'][0]['reason'], 'invalid_utf8')
        self.assertEqual(m.states['RX-02']['lines'][0]['byte_end'], len(fragment))
        self.assertFalse(summary['windows'])

    def test_READY_without_bootstrap_return_and_with_three_rows_never_confirms(self):
        m = self.machine()
        self.send(m, fixture_ready('RX-02'), 1)
        self.rows(m, 3)
        self.assertIsNone(m.initial_available)
        self.assertFalse(m.startup_messages['RX-02']['returned'])
        m.apply('tick', 10*SECOND)
        self.assertEqual(m.fatal, 'initial_availability_timeout')

    def test_complete_bootstrap_requires_three_new_rows_in_later_reads(self):
        m = self.machine()
        self.send(m, fixture_ready('RX-02') + fixture_row(0, 100_000) + RETURN, 1)
        self.assertIsNotNone(m.bootstrap)
        self.assertEqual(m.states['RX-02']['streak'], [])
        self.rows(m, 2, first_id=1, local_start=300_000)
        self.assertIsNone(m.initial_available)
        self.send(m, fixture_row(3, 700_000), 600_000_000)
        self.assertIsNotNone(m.initial_available)
        self.assertEqual([row['id'] for row in m.states['RX-02']['streak']], [1, 2, 3])

    def test_READY_after_deadline_does_not_rearm_or_extend_wait(self):
        m = self.machine()
        self.rows(m, 49, first_id=15376)
        m.apply('tick', 10*SECOND)
        self.send(m, fixture_ready('RX-02'), 10*SECOND+1)
        self.assertEqual(m.fatal, 'initial_availability_timeout')
        self.assertIsNone(m.initial_available)
        self.assertEqual(m.a, 0)

    def test_existing_reducer_rejects_reset_after_old_READY(self):
        m = self.machine()
        self.send(m, boot('RX-02'), 1)
        self.send(m, ROM, 2)
        self.assertEqual(m.fatal, 'post_ready_reset:RX-02')
        self.assertIsNone(m.initial_available)

    def test_existing_reducer_cannot_silently_reset_preexisting_CSI_continuity(self):
        m = self.machine()
        self.rows(m, 2, first_id=15376)
        # Isolate continuity: RX-02 permits return without the sniffer log.
        self.send(m, ROM + fixture_ready('RX-02') + RETURN, SECOND)
        self.send(m, fixture_row(0, 100_000), SECOND+200_000_000)
        self.assertEqual(m.fatal, 'callback_restart:RX-02')
        self.assertIsNone(m.initial_available)

    def test_existing_reducer_rejects_new_sniffer_after_preexisting_CSI(self):
        m = self.machine()
        self.rows(m, 2, first_id=15376)
        self.send(m, ROM + boot('RX-02'), SECOND)
        self.assertEqual(m.fatal, 'startup_message_order:RX-02')
        self.assertIsNone(m.initial_available)


if __name__ == '__main__':
    unittest.main()
