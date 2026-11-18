"""Preserve the R1 reducer exactly; label the independent R2 connection."""
from rx02_rst_continuity.machine import ContinuityMachine as R1Machine
from rx02_rst_continuity_r2.contract import ATTEMPT


class ContinuityMachine(R1Machine):
    def summary(self):
        result=super().summary()
        result['connection_id']=ATTEMPT
        return result
