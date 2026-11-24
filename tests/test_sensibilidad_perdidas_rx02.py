"""Synthetic checks for actual deletion gaps and OR decision margins."""
import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from sensibilidad_perdidas_rx02 import decision,features,perturbations


class SensitivityTests(unittest.TestCase):
    def test_irregular_timestamps_edges_and_no_mutation(self):
        times=[100,300,700,900,1100,1300]
        rows=[dict(host_returned_ns=t*1_000_000,rx_timestamp_us=t*1000,
                   lltf52_row_mean=i,rssi_dbm=-50+i,source_reference={'id':i}) for i,t in enumerate(times)]
        original=copy.deepcopy(rows)
        variants=list(perturbations(rows,0,1_500_000_000))
        self.assertEqual(len(variants),20)
        interior=next(v for v in variants if v['deleted_rows']==2 and v['start_index_0based']==1)
        self.assertEqual(interior['created_gap_host_ns'],800_000_000)
        self.assertEqual(interior['created_gap_rx_us'],800_000)
        self.assertEqual(interior['kept_indices'],[0,3,4,5])
        edge=next(v for v in variants if v['deleted_rows']==2 and v['start_index_0based']==0)
        self.assertEqual(edge['created_gap_host_ns'],700_000_000)
        self.assertIsNone(edge['created_gap_rx_us'])
        self.assertEqual(rows,original)

    def test_population_variance_and_wrong_but_stable_prediction(self):
        rows=[dict(lltf52_row_mean=x,rssi_dbm=-50+x) for x in [0,2]]
        value=features(rows)
        self.assertEqual(value['variance'],1)
        self.assertEqual(value['rssi_variance'],1)
        model=dict(parameters=dict(threshold=2,occupied_var=3,empty_mean=0,mean_dist_threshold=.5),
                   rssi=dict(threshold=-49,occupied_direction=1))
        before=decision(model,value)
        after=decision(model,dict(value,mean=1.1))
        self.assertEqual(before['LLTF52'],after['LLTF52'])
        self.assertEqual(before['LLTF52'],'S')  # Wrong if the inherited declaration was E.
        self.assertLess(before['variance_margin'],0)
        self.assertGreater(before['mean_distance_margin'],0)
        self.assertEqual(before['RSSI'],'abstain')


if __name__=='__main__':unittest.main()
