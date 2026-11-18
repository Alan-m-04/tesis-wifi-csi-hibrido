"""Replayable software timestamps; no inference about the electrical reset time."""
from rx02_reader_reset.contract import ARM_WAIT
from rx02_rst_continuity.machine import ContinuityMachine as FrozenMachine
from rx02_rst_continuity_r3.contract import ATTEMPT,REPORT,REPORT_WAIT,WAIT


class ContinuityMachine(FrozenMachine):
    def __init__(self):
        super().__init__()
        self.notice_displayed_ns=self.report_processed_ns=None

    @property
    def report_deadline(self):
        return None if self.notice_displayed_ns is None else self.notice_displayed_ns+REPORT_WAIT

    @property
    def notice_delivery_deadline(self):
        return None if self.opened_ns is None else self.opened_ns+ARM_WAIT

    @property
    def deadline(self):
        return self.report_deadline if self.report_ns is None else self.report_ns+WAIT

    def tick(self):
        if self.fatal or self.closing_ns is not None or self.window_elapsed:return
        if self.notice_displayed_ns is None:
            if self.opened_ns is not None and self.now>=self.notice_delivery_deadline:
                self.fail('reader_arm_or_notice_delivery_timeout')
        elif self.report_ns is None:
            if self.now>=self.report_deadline:self.fail('RST_report_timeout')
        elif self.now>=self.deadline:
            self.window_elapsed=True
            self.emit('post_report_observation_complete',deadline_ns=self.deadline)

    def apply(self,op,now_ns,**data):
        if op not in ('notice_displayed','reset_action_reported'):
            return super().apply(op,now_ns,**data)
        if type(now_ns) is not int or now_ns<0 or (self.now is not None and now_ns<self.now):
            raise ValueError('Monotonic integer decision clock required')
        self.now=now_ns
        if self.fatal or self.closing_ns is not None or self.window_elapsed:
            raise ValueError('No operator events after termination')
        if op=='notice_displayed':
            stamp=data.get('displayed_ns')
            if (self.notice_ns is None or self.notice_displayed_ns is not None or
                type(stamp) is not int or not self.notice_ns<=stamp<=self.now or
                stamp>=self.notice_delivery_deadline):
                self.fail('notice_display_nonconforming')
            else:self.notice_displayed_ns=stamp
        else:
            stamp=data.get('received_ns')
            # Check the receipt timestamp before tick: persistence/queue latency
            # must not turn an on-time report into a late one or extend its window.
            if (self.notice_displayed_ns is None or self.report_ns is not None or
                type(stamp) is not int or not self.notice_displayed_ns<=stamp<=self.now or
                stamp>=self.report_deadline or data.get('conform') is not True or
                data.get('statement')!=REPORT):
                self.fail('RST_press_nonconforming_or_late')
            else:
                self.report_ns=stamp
                self.report_processed_ns=self.now
                self.reason('controlled_RST_press_in_connection')
        self.emit(op,**data)
        self.tick()

    def summary(self):
        state=super().summary()
        state.update(connection_id=ATTEMPT,last_read_returned_ns=self.last_read_returned,
            notice_displayed_ns=self.notice_displayed_ns,
            notice_delivery_deadline_ns=self.notice_delivery_deadline,
            RST_report_deadline_ns=self.report_deadline,RST_report_wait_ns=REPORT_WAIT,
            RST_press_report_received_ns=self.report_ns,RST_press_report_processed_ns=self.report_processed_ns,
            post_report_deadline_ns=None if self.report_ns is None else self.deadline,
            observation_ns=WAIT,observation_anchor='REPORTO_RST_received',
            report_wait_anchor='RST_notice_displayed',electrical_reset_time_observed=False)
        return state
