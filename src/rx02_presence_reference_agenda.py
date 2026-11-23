"""Single-window schedule for prospectively prepared RX-02 references."""
from rx02_presence_pilot_capture import PilotPresence


REFERENCE_SCHEDULE_REVISION = 'rx02-cand-ref-fixed-agenda-2'


def reference_schedule(schedule):
    return dict(schedule, request_offsets_ns=schedule['request_offsets_ns'][:1],
                T0_ranges_ns=schedule['T0_ranges_ns'][:1],
                label_due_offsets_ns=schedule['label_due_offsets_ns'][:1])


class ReferencePresence(PilotPresence):
    def _limits(self, now_ns):
        if self.initial_available is None or self.fatal:
            return
        elapsed = now_ns - self.initial_available
        schedule = self.plan['schedule']
        if not self.windows:
            if elapsed > schedule['request_offsets_ns'][0] + schedule['request_lateness_limit_ns']:
                self._admin_fail('missing_scheduled_request', now_ns)
            return

        window, = self.windows
        lo, hi = schedule['T0_ranges_ns'][0]
        t0 = window['T0_ns']
        if t0 is not None and not lo <= t0 - self.initial_available <= hi:
            self._admin_fail('T0_outside_fixed_band', now_ns)
        elif window['label']['status'] == 'pending' and elapsed > schedule['label_due_offsets_ns'][0]:
            self._admin_fail('missing_declaration_by_deadline', now_ns)
        elif self.closing_since is None and elapsed > schedule['close_ceiling_ns']:
            self._admin_fail('close_deadline', now_ns)

    def summary(self):
        state = super().summary()
        state['devrep_schedule'].update(
            revision=REFERENCE_SCHEDULE_REVISION,
            complete=len(self.windows) == 1 and self.windows[0]['label']['status'] == 'declared')
        return state


def capture_presence(plan, *, physical):
    presence = ReferencePresence if plan['schedule_revision'] == REFERENCE_SCHEDULE_REVISION else PilotPresence
    return presence(plan, physical=physical)
