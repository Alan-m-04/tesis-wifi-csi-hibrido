"""Literal oracle from IDF table, independent of decoder constants/helpers.

Synthetic signed test vectors; no physical data, calibration or inference.
"""
import copy
import json
import math
import unittest

from csi_decode_idf54_v1 import decode_documented_ht20_v1


class DocumentedDecoderTests(unittest.TestCase):
    def setUp(self):
        self.raw = [0, 0] * 128
        self.meta = dict(sig_mode=1, bandwidth=0, secondary_channel=0, stbc=0,
                         mcs=0, ant=0, rx_state=0, len=256, first_word_invalid=0,
                         host_monotonic_ns='18014398509481985', label='unknown',
                         cadence_accepted=False)
        self.config = dict(target='esp32s3',
                           idf_commit='67c1de1eebe095d554d281952fde63c16ee2dca0',
                           lltf_en=True, htltf_en=True, stbc_htltf2_en=True,
                           ltf_merge_en=True, channel_filter_en=True,
                           manu_scale=False, shift=0, dump_ack_en=False)
        self.ref = dict(receiver_id='RX-01', usb_serial='5C93199744',
                        source_file='synthetic.serial.log', source_sha256='a' * 64,
                        line_sha256='b' * 64, local_build_elf_sha256='c' * 64,
                        byte_offset=17, byte_length=900, evidence_type='synthetic')

    def decode(self):
        return decode_documented_ht20_v1(self.raw, self.meta, self.config, self.ref)

    def test_literal_full_index_oracle_and_block_boundaries(self):
        expected = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
                    16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31,
                    -32, -31, -30, -29, -28, -27, -26, -25, -24, -23, -22, -21,
                    -20, -19, -18, -17, -16, -15, -14, -13, -12, -11, -10, -9,
                    -8, -7, -6, -5, -4, -3, -2, -1]
        blocks = self.decode()['blocks']
        self.assertEqual([(b['ltf'], b['byte_start'], b['byte_stop']) for b in blocks],
                         [('LLTF', 0, 128), ('HT-LTF', 128, 256)])
        for b in blocks:
            self.assertEqual([c['subcarrier_index'] for c in b['coefficients']], expected)

    def test_literal_offsets_cross_wrap_and_ltf_boundary_with_sign(self):
        # (global byte offset, LTF slot, coefficient slot, frequency, Re, Im)
        oracle = [(0, 0, 0, 0, 3, -4), (2, 0, 1, 1, -3, 4),
                  (62, 0, 31, 31, -3, -4), (64, 0, 32, -32, 3, 4),
                  (126, 0, 63, -1, 127, -128), (128, 1, 0, 0, -128, 127),
                  (130, 1, 1, 1, 12, -5), (192, 1, 32, -32, -12, 5),
                  (254, 1, 63, -1, 8, -15)]
        for offset, _, _, _, real, imag in oracle:
            self.raw[offset:offset + 2] = [imag, real]
        blocks = self.decode()['blocks']
        for offset, block, slot, tone, real, imag in oracle:
            with self.subTest(offset=offset):
                c = blocks[block]['coefficients'][slot]
                self.assertEqual((c['byte_offset'], c['global_pair_index'],
                                  c['subcarrier_index'], c['real'], c['imag']),
                                 (offset, offset // 2, tone, real, imag))
                self.assertAlmostEqual(c['phase_rad'], math.atan2(imag, real))
        self.assertEqual(blocks[0]['coefficients'][0]['amplitude'], 5)
        self.assertEqual(blocks[1]['coefficients'][1]['amplitude'], 13)
        # Independently tabulated 3-4-5 angles, including all four quadrants.
        for slot, expected in [(0, -0.9272952180016122), (1, 2.214297435588181),
                               (31, -2.214297435588181), (32, 0.9272952180016122)]:
            self.assertAlmostEqual(blocks[0]['coefficients'][slot]['phase_rad'], expected)

    def test_invalid_word_masks_only_global_first_two_pairs(self):
        self.raw = [-4, 3] * 128
        self.meta['first_word_invalid'] = 1
        out = self.decode()
        self.assertEqual(out['invalid_byte_ranges'], [[0, 4]])
        a, b = [x['coefficients'] for x in out['blocks']]
        self.assertEqual([c['hardware_valid'] for c in a[:3]], [False, False, True])
        self.assertTrue(all(c['hardware_valid'] for c in b))
        for c in a[:2]:
            self.assertIsNone(c['real']); self.assertIsNone(c['imag'])
            self.assertIsNone(c['amplitude']); self.assertIsNone(c['phase_rad'])
            self.assertFalse(c['cfr_usable']); self.assertFalse(c['phase_known'])
        self.assertEqual((a[2]['subcarrier_index'], a[2]['real'], a[2]['imag']), (2, 3, -4))
        self.assertEqual(out['raw_signed_int8'][:6], [-4, 3, -4, 3, -4, 3])

    def test_literal_null_masks_are_not_derived_from_zero_values(self):
        self.raw = [1, -2] * 128
        a, b = [x['coefficients'] for x in self.decode()['blocks']]
        self.assertEqual([c['subcarrier_index'] for c in a if not c['cfr_usable']],
                         [0, 27, 28, 29, 30, 31, -32, -31, -30, -29, -28, -27])
        self.assertEqual([c['subcarrier_index'] for c in b if not c['cfr_usable']],
                         [0, 29, 30, 31, -32, -31, -30, -29])
        for coefficients in (a, b):
            self.assertTrue(all(c['hardware_valid'] for c in coefficients))
            self.assertEqual([c['subcarrier_index'] for c in coefficients
                              if c['nominal_role'] == 'pilot'], [7, 21, -21, -7])
        self.assertEqual(sum(c['cfr_usable'] for c in a), 52)
        self.assertEqual(sum(c['cfr_usable'] for c in b), 56)

    def test_zero_active_tone_has_unknown_phase_and_is_not_a_missing_byte(self):
        c = self.decode()['blocks'][0]['coefficients'][1]
        self.assertTrue(c['hardware_valid']); self.assertTrue(c['cfr_usable'])
        self.assertEqual(c['amplitude'], 0); self.assertFalse(c['phase_known'])
        self.assertIsNone(c['phase_rad'])

    def test_length_does_not_select_layout(self):
        for key, wrong in [('sig_mode', 0), ('bandwidth', 1), ('secondary_channel', 1),
                           ('secondary_channel', 2), ('stbc', 1), ('mcs', 1),
                           ('ant', 1), ('rx_state', 1), ('first_word_invalid', 2), ('len', 128)]:
            with self.subTest(key=key, wrong=wrong):
                meta = dict(self.meta, **{key: wrong})
                with self.assertRaises(ValueError):
                    decode_documented_ht20_v1(self.raw, meta, self.config, self.ref)

    def test_missing_required_metadata_and_false_as_zero_rejected(self):
        for key in ('sig_mode', 'bandwidth', 'secondary_channel', 'stbc', 'mcs', 'ant',
                    'rx_state', 'first_word_invalid', 'len'):
            meta = dict(self.meta); del meta[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                decode_documented_ht20_v1(self.raw, meta, self.config, self.ref)
        self.meta['bandwidth'] = False
        with self.assertRaises(ValueError): self.decode()

    def test_every_effective_configuration_field_required_and_fixed(self):
        for key in self.config:
            cfg = dict(self.config); del cfg[key]
            with self.subTest(missing=key), self.assertRaises(ValueError):
                decode_documented_ht20_v1(self.raw, self.meta, cfg, self.ref)
        for key, wrong in [('ltf_merge_en', False), ('channel_filter_en', False),
                           ('shift', 1), ('manu_scale', True), ('target', 'esp32c6'),
                           ('dump_ack_en', True), ('lltf_en', 1), ('shift', False)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                decode_documented_ht20_v1(self.raw, self.meta, dict(self.config, **{key: wrong}), self.ref)

    def test_bad_int8_and_truncated_vectors_rejected(self):
        for wrong in (128, -129, True, 2.5, '1'):
            self.raw[90] = wrong
            with self.subTest(wrong=wrong), self.assertRaises(ValueError): self.decode()
        self.raw = [0] * 255
        with self.assertRaises(ValueError): self.decode()

    def test_provenance_required_identity_not_assumed_from_port(self):
        for key in self.ref:
            if key == 'evidence_type': continue
            ref = dict(self.ref); del ref[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                decode_documented_ht20_v1(self.raw, self.meta, self.config, ref)
        self.ref['usb_serial'] = '5C93200689'
        with self.assertRaises(ValueError): self.decode()
        self.ref['receiver_id'] = 'RX-02'
        self.assertEqual(self.decode()['provenance']['receiver_id'], 'RX-02')

    def test_rejects_invalid_line_reference_or_hash(self):
        for key, value in [('source_sha256', 'bad'), ('line_sha256', '0' * 63),
                           ('local_build_elf_sha256', ''), ('byte_offset', -1),
                           ('byte_length', 0), ('byte_offset', False), ('source_file', '')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                decode_documented_ht20_v1(self.raw, self.meta, self.config, dict(self.ref, **{key: value}))

    def test_raw_provenance_clocks_unknown_labels_and_rejections_preserved(self):
        self.meta['quality'] = {'reasons': ['cadence'], 'ok': False}
        before = copy.deepcopy((self.raw, self.meta, self.config, self.ref))
        out = self.decode()
        self.assertEqual((self.raw, self.meta, self.config, self.ref), before)
        self.assertEqual(out['raw_signed_int8'], self.raw)
        self.assertEqual(out['original_metadata'], self.meta)
        self.assertEqual(out['provenance'], self.ref)
        self.assertEqual(out['acquisition'], self.config)
        self.assertIn('conditional', out['interpretation'])
        self.assertIn('unattested', out['firmware_association'])
        self.assertNotIn('training_eligible', out)
        # No alias back to the caller; JSON round trip keeps precise clock text.
        out['original_metadata']['quality']['ok'] = True
        out['raw_signed_int8'][0] = 127
        self.assertEqual((self.raw, self.meta, self.config, self.ref), before)
        self.assertEqual(json.loads(json.dumps(out))['original_metadata']['host_monotonic_ns'],
                         '18014398509481985')


if __name__ == '__main__':
    unittest.main()
