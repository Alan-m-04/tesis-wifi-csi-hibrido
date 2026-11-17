"""Opt-in OFFLINE candidate for 19 ESP-IDF v5.4 startup log false positives.

No physical entry imports this module. Historical classification, journals and
sources remain frozen. Lifecycle/startup exceptions and preamble rejection stay
unchanged; only complete, known I-level logs before READY are recognized as info.
Formats inspected in IDF 67c1de1eebe095d554d281952fde63c16ee2dca0 (Apache-2.0)
and esp32-wifi-lib a29b11bf0fe019ca0ade5459714b0b2426dfe020 (bundled LICENSE).
"""
import re
from persistent_presence_v4 import _StartupSequenceFramer, POLICY
from rx02_link_diagnostic.contract import LinkPresence

REVISION = 'rx02-idf54-startup-log-recognition-offline-2'
# Full bytes, exact spacing/ASCII/LF. No wildcard body, new error exemption or CSI repair.
FORMATS = (
    ('boot_spi_speed', rb'boot\.esp32s3: Boot SPI Speed : (?:20|26\.7|40|80)MHz'),
    ('boot_spi_mode', rb'boot\.esp32s3: SPI Mode       : (?:QIO|QOUT|DIO|DOUT|FAST READ|SLOW READ)'),
    ('boot_flash_size', rb'boot\.esp32s3: SPI Flash Size : (?:1|2|4|8|16|32|64|128)MB'),
    ('wifi_driver_task', rb'wifi:wifi driver task: [0-9a-f]+, prio:[0-9]+, stack:[0-9]+, core=[01]'),
    ('wifi_firmware_version', rb'wifi:wifi firmware version: [0-9a-f]{9}'),
    ('wifi_certification', rb'wifi:wifi certification version: v[0-9]+\.[0-9]+'),
    ('wifi_nvs', rb'wifi:config NVS flash: (?:enabled|disabled)'),
    ('wifi_nano', rb'wifi:config nano formatting: (?:enabled|disabled)'),
    ('wifi_dynamic_data_rx', rb'wifi:Init data frame dynamic rx buffer num: [0-9]+'),
    ('wifi_static_mgmt_rx', rb'wifi:Init static rx mgmt buffer num: [0-9]+'),
    ('wifi_short_mgmt', rb'wifi:Init management short buffer num: [0-9]+'),
    ('wifi_dynamic_tx', rb'wifi:Init dynamic tx buffer num: [0-9]+'),
    ('wifi_static_tx_fg', rb'wifi:Init static tx FG buffer num: [0-9]+'),
    ('wifi_static_rx_size', rb'wifi:Init static rx buffer size: [0-9]+'),
    ('wifi_static_rx', rb'wifi:Init static rx buffer num: [0-9]+'),
    ('wifi_dynamic_rx', rb'wifi:Init dynamic rx buffer num: [0-9]+'),
    ('wifi_sta_mode', rb'wifi:mode : sta \([0-9a-f]{2}(?::[0-9a-f]{2}){5}\)'),
    ('wifi_tsf', rb'wifi:enable tsf'),
    ('wifi_power_save', rb'wifi:Set ps type: [0-9]+, coexist: [0-9]+'),
)
COMPILED = tuple((name, re.compile(rb'I \([0-9]+\) '+body+rb'\r?\n')) for name,body in FORMATS)


def known_format(data):
    """Identify a complete known log; never normalize or discard original bytes."""
    return next((name for name,pattern in COMPILED if pattern.fullmatch(data)),None)


class CandidateFramer(_StartupSequenceFramer):
    def __init__(self, receiver):
        super().__init__(receiver)
        self.ready_seen=False
        self.allow_before_ready=True

    def feed(self, chunk, read_index, event):
        prefix=bytes(self.prefix);parts=chunk.split(b'\n')
        lines=super().feed(chunk,read_index,event)
        for index,line in enumerate(lines):
            data=(prefix if index==0 else b'')+parts[index]+b'\n'
            if (self.allow_before_ready and not self.ready_seen and line['kind']=='invalid' and
                    line.get('reason')=='unrecognized_bytes'):
                name=known_format(data)
                if name is not None:
                    line.update(kind='info',original_parser_kind='invalid',
                        original_parser_reason=line.pop('reason'),candidate_format_id=name,
                        classification_candidate=REVISION)
            # State advances within each batch; a later line cannot borrow pre-READY status.
            if line['kind']=='ready':self.ready_seen=True
        return lines


class OfflineCandidatePresence(LinkPresence):
    """Derived replay only; never used as a physical capture or a native audit.

    Keep lifecycle v1 to preserve its finite sniffer/return rules. The separate
    classification revision is explicit in each changed line and derived state.
    """
    def __init__(self, plan, *, evidence_type='synthetic_fixture'):
        super().__init__(plan,allow_physical=True,evidence_type=evidence_type)
        self.framers={rx:CandidateFramer(rx) for rx in self.states}

    def feed(self, receiver, chunk, started_ns, returned_ns):
        self.framers[receiver].allow_before_ready=bool(
            self.fatal is None and not self.close_requested and self.closing_since is None and
            self.initial_available is None and self.now<self.a+POLICY['availability_wait_ns'])
        return super().feed(receiver,chunk,started_ns,returned_ns)

    def summary(self):
        result=super().summary()
        result['classification_candidate']=REVISION
        result['derived_offline_only']=True
        return result
