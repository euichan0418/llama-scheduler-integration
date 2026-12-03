"""Offline reporting regressions; no assets, sudo, kernel or inference."""
import tempfile,json
from pathlib import Path
import unittest
import runtime
from caller_state import analysis


class Reporting(unittest.TestCase):
    def test_time_rate_and_descriptive_signs(self):
        values=[-2,-1,0,3]
        time=analysis.paired(values,'lower');rate=analysis.paired(values,'higher');effect=analysis.paired(values,None)
        self.assertEqual((time['wins'],time['ties'],time['losses']),(2,1,1))
        self.assertEqual((rate['wins'],rate['ties'],rate['losses']),(1,1,2))
        self.assertEqual((effect['negative'],effect['zero'],effect['positive']),(2,1,1))
        self.assertEqual((effect['wins'],effect['ties'],effect['losses']),(None,None,None))
        for k in ['by_block','mean','median','ci95','leave_one_out']:
            self.assertEqual(time[k],rate[k]);self.assertEqual(time[k],effect[k])
    def test_metric_dispatch_and_gate_are_independent_of_win_direction(self):
        rows=[]
        waits=['runnable_wait_ns','nonexecution_ns','sleep_block_ns','scheduled_residence_ns','wake_wait_ns','preempt_wait_ns','requeue_wait_ns']
        for b,order in enumerate(analysis.ORDERS,1):
            for pos,c in enumerate(order,1):
                r=dict(block=b,position=pos,condition=c,**{k:100. for k in analysis.METRICS})
                if c.startswith('H'):r['prefill_tps']-=1;r['prefill_ms']+=1
                if c.endswith('ON'):r['caller']={k:1 for k in waits}
                rows.append(r)
        r=analysis.analyze(rows,True)
        for mode in ['ON','OFF']:
            p=r['effects']['prefill_tps']['H-C_'+mode];self.assertEqual(p['by_block'],[-1]*4);self.assertEqual((p['wins'],p['losses']),(0,4))
            self.assertEqual(r['effects']['prefill_ms']['H-C_'+mode]['losses'],4)
        for metric in analysis.METRICS:
            for effect in ['C_ON-OFF','H_ON-OFF','gap_interaction']:self.assertIsNone(r['effects'][metric][effect]['wins'])
        self.assertEqual(r['overhead_gate'],'TIME_ONLY_GATE_MET_IN_THIS_SAMPLE')
        with tempfile.TemporaryDirectory() as d:
            analysis.write(Path(d),rows,True);text=(Path(d)/'analysis.ko.md').read_text()
            self.assertIn('higher is better',text);self.assertIn('정책 승패 아님',text);self.assertIn('호출자 상태 차이',text)
    def test_offline_review_cannot_write_under_raw_or_previous_analysis(self):
        from caller_review import audit
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);ready=root/'ready';ready.mkdir();raw=root/'raw';raw.mkdir();saved=raw/'analysis';saved.mkdir()
            (ready/'amendment.json').write_text(json.dumps(dict(parent=str(raw))))
            output=saved/'new-review'
            with self.assertRaisesRegex(RuntimeError,'outside raw evidence'):audit(ready,saved,output)
            self.assertFalse(output.exists())
    def test_all_positive_negative_and_ties(self):
        for values in [[1]*4,[-1]*4,[0]*4]:
            for direction in ['lower','higher',None]:
                r=analysis.paired(values,direction)
                self.assertEqual(r['negative']+r['zero']+r['positive'],4)
                if direction is not None:self.assertEqual(r['wins']+r['ties']+r['losses'],4)
        with self.assertRaises(RuntimeError):analysis.paired([0]*4,'unknown')


if __name__=='__main__':unittest.main()
