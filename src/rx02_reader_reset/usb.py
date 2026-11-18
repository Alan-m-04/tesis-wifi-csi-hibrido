"""Linux kernel uevent continuity plus sysfs/stat identity; no serial opens.

The monitor is created only after authorization. Any event loss/error is fatal;
there is no polling-only fallback and no reopening when a device returns.
"""
import os
from pathlib import Path
import socket
import stat
import time

from rx02_reader_reset.contract import PORT, SERIAL


def snapshot():
    by_id = Path(PORT)
    node = by_id.resolve(strict=True)
    tty = (Path('/sys/class/tty')/node.name).resolve(strict=True)
    usb = next((p for p in tty.parents if (p/'idVendor').is_file() and (p/'serial').is_file()), None)
    if usb is None:
        raise ValueError('USB parent not found')
    text = lambda name: (usb/name).read_text().strip()
    serials = [(p.read_text().strip(), str(p.parent.resolve())) for p in Path('/sys/bus/usb/devices').glob('*/serial')]
    # sysfs includes interface links but only USB device parents have serial.
    matching = {path for serial, path in serials if serial == SERIAL}
    if len(matching) != 1 or any(serial == '5C93199744' for serial, _ in serials):
        raise ValueError('RX-02 must be unique and RX-01 absent')
    if text('serial') != SERIAL or text('idVendor') != '1a86' or text('idProduct') != '55d3':
        raise ValueError('Fixed USB identity differs')
    st = node.stat()
    if not stat.S_ISCHR(st.st_mode):
        raise ValueError('UART node must be a character device')
    major, minor = (int(x) for x in (tty/'dev').read_text().strip().split(':'))
    if st.st_rdev != os.makedev(major, minor):
        raise ValueError('sysfs and opened-node device numbers differ')
    if not os.access(node, os.R_OK | os.W_OK, effective_ids=True):
        raise PermissionError('UART permissions missing; no chmod attempted')
    identity = dict(by_id=PORT, resolved=str(node), serial=SERIAL, vid='1a86', pid='55d3', bus='usb',
        node_fingerprint=[st.st_dev, st.st_ino, st.st_rdev],
        permissions=dict(mode=oct(st.st_mode & 0o7777), uid=st.st_uid, gid=st.st_gid))
    interface = next((p for p in tty.parents if (p/'bInterfaceNumber').is_file()), None)
    if interface is None or (interface/'driver').resolve().name != 'cdc_acm':
        raise ValueError('Expected cdc_acm USB interface required')
    return dict(identity=identity, usb_devpath=str(usb).removeprefix('/sys'),
                tty_devpath=str(tty).removeprefix('/sys'), busnum=text('busnum'), devnum=text('devnum'),
                driver='cdc_acm', interface=(interface/'bInterfaceNumber').read_text().strip(),
                product=text('product'), bcd_device=text('bcdDevice'))


def relevant_event(event, baseline):
    path = event.get('DEVPATH', '')
    target = baseline['usb_devpath']
    # A parent hub/controller reset is also a loss of target continuity.
    return bool(path and (path == target or path.startswith(target+'/') or target.startswith(path+'/'))) or (
        event.get('SERIAL') == SERIAL or event.get('ID_SERIAL_SHORT') in (SERIAL, '5C93199744'))


def decode_event(data):
    fields = data.rstrip(b'\0').decode('utf-8', 'strict').split('\0')
    if not fields or '@' not in fields[0]:
        raise ValueError('Malformed kernel uevent')
    event = dict(field.split('=', 1) for field in fields[1:] if '=' in field)
    if not event.get('SEQNUM', '').isdigit() or not event.get('DEVPATH') or not event.get('ACTION'):
        raise ValueError('Incomplete kernel uevent')
    return event


class USBMonitor:
    def __init__(self, expected, *, socket_factory=socket.socket, get_snapshot=snapshot):
        self.expected, self.get_snapshot = expected, get_snapshot
        self.socket = None
        self.last_seq = None
        self.total_events = 0
        try:
            self.socket = socket_factory(socket.AF_NETLINK, socket.SOCK_DGRAM, 15)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024*1024)
            self.socket.setblocking(False)
            self.socket.bind((0, 1))
            if self.get_snapshot() != expected:
                raise ValueError('USB changed before monitor activation')
            if not self.poll(check_snapshot=True)['healthy']:
                raise ValueError('USB event during monitor activation')
        except BaseException:
            self.close()
            raise

    def poll(self, *, check_snapshot=False):
        relevant = []
        received = 0
        while True:
            try:
                data, _, flags, address = self.socket.recvmsg(65536)
            except BlockingIOError:
                break
            # ENOBUFS, truncation, a non-kernel sender or any skipped global
            # sequence means continuity cannot be proved: never reconnect.
            if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC) or address[0] != 0:
                raise OSError('Untrusted or truncated USB monitor event')
            event = decode_event(data)
            seq = int(event['SEQNUM'])
            if self.last_seq is not None and seq != self.last_seq+1:
                raise OSError('Kernel uevent sequence gap')
            self.last_seq = seq
            self.total_events += 1
            received += 1
            if relevant_event(event, self.expected):
                relevant.append(dict(event, received_ns=time.monotonic_ns()))
            if received>4096:
                raise OSError('USB monitor resource budget exceeded')
        current = self.get_snapshot() if check_snapshot else None
        healthy = not relevant and (current is None or current == self.expected)
        return dict(healthy=healthy, relevant_events=relevant, received=received,
                    last_seq=self.last_seq, total_events=self.total_events,
                    snapshot=current)

    def close(self):
        if self.socket is not None:
            self.socket.close()
            self.socket = None
