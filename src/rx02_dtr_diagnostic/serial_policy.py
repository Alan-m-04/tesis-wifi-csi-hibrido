"""Single experimental change: omit only the explicit opening DTR ioctl.

Clock samples describe software calls, never electrical levels or edges.
"""
import time
from presence_v4_uart import UartEndpoint


def omit_dtr_serial_type(audited_base):
    class DtrOmitSerial(audited_base):
        def __init__(self, **kwargs):
            self.serial_open_trace = []
            super().__init__(**kwargs)

        def open(self):
            item = dict(started_ns=time.monotonic_ns(), outcome='started')
            self.serial_open_trace.append(item)
            try:
                result = super().open()
            except BaseException:
                item['outcome'] = 'error'
                raise
            else:
                item['outcome'] = 'returned'
                return result
            finally:
                item['returned_ns'] = time.monotonic_ns()

        def _update_dtr_state(self):
            if not self._opening_without_flush or self.dtr is not False:
                raise RuntimeError('Only omission of opening DTR=false is permitted')
            self.line_requests.append(dict(line='dtr', requested=False,
                outcome='omitted_by_diagnostic', ioctl_attempted=False,
                started_ns=time.monotonic_ns(), returned_ns=time.monotonic_ns()))

        def _line(self, name, action):
            start = time.monotonic_ns()
            index = len(self.line_requests)
            try:
                return super()._line(name, action)
            finally:
                if len(self.line_requests) > index:
                    self.line_requests[index].update(started_ns=start,
                        returned_ns=time.monotonic_ns(), ioctl_attempted=True)
    return DtrOmitSerial


class DtrOmitEndpoint(UartEndpoint):
    def details(self):
        result = super().details()
        result.update(serial_open_trace=[dict(v) for v in self.serial.serial_open_trace],
            dtr_update_policy='omit_explicit_update_during_open',
            electrical_DTR_state_verified=False)
        return result
