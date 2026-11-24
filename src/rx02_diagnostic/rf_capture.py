"""Passive dumpcap capture and local clock references for the paired diagnostic."""
import ctypes
from ctypes.util import find_library
import os
from pathlib import Path
import re
import signal
import struct
import subprocess
import time


LINKTYPE = 127
TX_MAC = '1a:00:00:00:00:00'
FILTER = f'wlan addr2 {TX_MAC}'
DUMPCAP = '/usr/bin/dumpcap'
PCAP_MAGIC = {
    b'\xd4\xc3\xb2\xa1': ('<', 1000),
    b'\xa1\xb2\xc3\xd4': ('>', 1000),
    b'\x4d\x3c\xb2\xa1': ('<', 1),
    b'\xa1\xb2\x3c\x4d': ('>', 1),
}


def verify_filter():
    """Compile against an offline radiotap handle, without a packet socket."""
    lib = ctypes.CDLL(find_library('pcap') or 'libpcap.so.1')

    class Program(ctypes.Structure):
        _fields_ = [('length', ctypes.c_uint), ('instructions', ctypes.c_void_p)]

    lib.pcap_open_dead.argtypes = [ctypes.c_int, ctypes.c_int]
    lib.pcap_open_dead.restype = ctypes.c_void_p
    lib.pcap_compile.argtypes = [ctypes.c_void_p, ctypes.POINTER(Program),
                                ctypes.c_char_p, ctypes.c_int, ctypes.c_uint32]
    lib.pcap_freecode.argtypes = [ctypes.POINTER(Program)]
    lib.pcap_close.argtypes = [ctypes.c_void_p]
    handle = lib.pcap_open_dead(LINKTYPE, 65535)
    if not handle:
        raise OSError('No se pudo abrir el compilador BPF offline de libpcap')
    try:
        program = Program()
        if lib.pcap_compile(handle, ctypes.byref(program), FILTER.encode(), 1, 0xffffffff) != 0:
            raise ValueError('El filtro RF no compila para radiotap')
        lib.pcap_freecode(ctypes.byref(program))
    finally:
        lib.pcap_close(handle)


def pcap_header(stream):
    header = stream.read(24)
    if len(header) != 24 or header[:4] not in PCAP_MAGIC:
        raise ValueError('Encabezado PCAP ausente o inválido')
    endian, scale = PCAP_MAGIC[header[:4]]
    major, minor, _, _, snaplen, linktype = struct.unpack(endian + 'HHIIII', header[4:])
    if (major, minor) != (2, 4) or linktype & 0xffff != LINKTYPE or not 0 < snaplen <= 262144:
        raise ValueError('Se requiere PCAP clásico con radiotap')
    return endian, scale, snaplen


def read_frames(path):
    """Inventory original packet wall times without inferring lost emissions."""
    frames = []
    with Path(path).open('rb') as stream:
        endian, scale, snaplen = pcap_header(stream)
        while header := stream.read(16):
            if len(header) != 16:
                raise ValueError('Registro PCAP incompleto')
            sec, fraction, included, original = struct.unpack(endian + 'IIII', header)
            if included > min(snaplen, original) or fraction * scale >= 1_000_000_000:
                raise ValueError('Longitud o timestamp PCAP inválido')
            data = stream.read(included)
            if len(data) != included:
                raise ValueError('Trama PCAP incompleta')
            radiotap_len = int.from_bytes(data[2:4], 'little')
            body = data[radiotap_len:] if 8 <= radiotap_len <= included else b''
            source_matches = len(body) >= 16 and body[10:16].hex(':') == TX_MAC
            vendor_action = (source_matches and len(body) >= 28 and body[0] & 0xfc == 0xd0
                             and body[24:28] == b'\x7f\x18\xfe\x34')
            frames.append(dict(index=len(frames) + 1, realtime_ns=sec * 1_000_000_000 + fraction * scale,
                               captured_bytes=included, original_bytes=original,
                               matches_addr2=source_matches, espnow_vendor_action=vendor_action))
    return dict(timestamp_resolution_ns=scale, frame_count=len(frames),
                matched_addr2_count=sum(f['matches_addr2'] for f in frames),
                espnow_vendor_action_count=sum(f['espnow_vendor_action'] for f in frames), frames=frames)


def dumpcap_command(interface, output):
    return [DUMPCAP, '-i', interface, '-y', 'IEEE802_11_RADIO', '--time-stamp-type', 'host',
            '-f', FILTER, '-F', 'pcap', '-q', '-a', 'duration:210', '-a', 'filesize:65536',
            '-w', str(output)]


def capture_statistics(path):
    text = Path(path).read_text(errors='replace') if Path(path).is_file() else ''
    count = re.findall(r'Packets captured: (\d+)', text)
    detail = re.findall(r'Packets received/dropped on interface .*?: (\d+)/(\d+) '
                        r'\(pcap:(\d+)/dumpcap:(\d+)/flushed:(\d+)/ps_ifdrop:(\d+)\)', text)
    labels = ('received', 'dropped', 'pcap_drops', 'dumpcap_drops', 'flushed', 'ps_ifdrop')
    return dict(captured=int(count[-1]) if count else None,
                interface=dict(zip(labels, map(int, detail[-1]), strict=True)) if detail else None)


class ClockReferences:
    def __init__(self):
        self.samples = []

    def record(self, phase):
        start = time.monotonic_ns()
        realtime = time.time_ns()
        boottime = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        end = time.monotonic_ns()
        self.samples.append(dict(phase=phase, monotonic_before_ns=start, realtime_ns=realtime,
                                 boottime_ns=boottime, monotonic_after_ns=end))

    def periodic(self):
        if time.monotonic_ns() - self.samples[-1]['monotonic_after_ns'] >= 1_000_000_000:
            self.record('during_uart')


class RfCapture:
    def __init__(self, root, interface):
        self.path = root / 'tx01.pcap'
        self.log = root / 'dumpcap.stderr'
        self.command = dumpcap_command(interface, self.path)
        self.process = None
        self.stop_method = None

    def start(self):
        with self.log.open('xb') as log:
            self.process = subprocess.Popen(self.command, stdin=subprocess.DEVNULL,
                                            stdout=subprocess.DEVNULL, stderr=log,
                                            start_new_session=True, env=dict(os.environ, LC_ALL='C'))
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            self.require_running()
            if self.path.is_file() and self.path.stat().st_size >= 24 and b'File:' in self.log.read_bytes():
                with self.path.open('rb') as stream:
                    pcap_header(stream)
                self.require_running()
                return
            time.sleep(.02)
        raise TimeoutError('Dumpcap no confirmó que el PCAP estuviera listo')

    def require_running(self):
        if self.process.poll() is not None:
            raise RuntimeError(f'Dumpcap dejó de capturar ({self.process.returncode})')

    def stop(self):
        if self.process is None:
            return
        if self.process.poll() is not None:
            self.stop_method = 'already_exited'
            return
        for sig, timeout in ((signal.SIGINT, 6), (signal.SIGTERM, 2), (signal.SIGKILL, 2)):
            try:
                self.process.send_signal(sig)
                self.process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                continue
            self.stop_method = sig.name
            return
        raise TimeoutError('El proceso dumpcap sigue activo tras solicitar su detención')
