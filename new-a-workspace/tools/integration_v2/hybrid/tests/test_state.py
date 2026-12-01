# SPDX-License-Identifier: GPL-2.0
import ctypes as C
from pathlib import Path
import os
import re
import unittest
import threading
H=Path(__file__).resolve().parents[1]
BUILD=Path(os.environ['NEWA_H_TEST_BUILD'])
source=(H/'native/h_state.h').read_text()
body=source.split('struct h_state {',1)[1].split('};',1)[0]
fields=[name.strip()for decl in re.findall(r'__u64\s+([^;]+);',body)for name in decl.split(',')]
class State(C.Structure):
    _fields_=[(name.split('[')[0],C.c_ulonglong*int(name.split('[')[1].split(']')[0])if '['in name else C.c_ulonglong)for name in fields]
class Actor(C.Structure):_fields_=[(name,C.c_ulonglong)for name in ['tgid','tid','task_cookie','process_cookie']]
lib=C.CDLL(str(BUILD/'state-api.so'))
lib.step.argtypes=[C.POINTER(State),C.c_int,Actor,C.c_ulonglong]
lib.gate.argtypes=[C.POINTER(State),C.c_ulonglong];lib.gate.restype=C.c_ulonglong


class StateTests(unittest.TestCase):
    def setUp(self):
        self.s=State();self.a=Actor(42,43,100,200)
        self.assertEqual(lib.state_size(),C.sizeof(State))
        self.step(1,42);self.step(2,1)
    def step(self,op,value,actor=None,ok=True):
        ret=lib.step(C.byref(self.s),op,actor or self.a,value)
        if ok:self.assertEqual(ret,0)
        else:self.assertLess(ret,0);self.assertTrue(self.s.first_error);self.assertEqual(lib.gate(C.byref(self.s),42),0)
        return ret
    def finish(self):
        self.step(3,2);self.step(4,4096);self.step(5,0);self.step(6,self.s.generation)
    def prefill(self):self.step(3,1);self.step(4,4096)
    def test_repeated_prefill_without_duplicate_marker(self):
        self.prefill();self.assertEqual(lib.gate(C.byref(self.s),42),3)
        self.step(5,0);self.assertEqual(self.s.gate,0)
        self.step(4,4096);self.step(5,0);self.finish();self.step(7,1)
        self.assertEqual(self.s.prefill_enters,2)
    def test_first_decode_closes_x(self):
        self.prefill();self.step(5,0);self.step(3,2)
        self.step(4,4096);self.assertEqual(self.s.gate,0);self.step(5,0)
        self.step(3,1,ok=False)
    def test_stale_prefill_new_generation_not_accepted(self):
        self.prefill();self.step(5,0);self.finish();self.step(2,2)
        self.assertEqual(self.s.phase,0);self.assertEqual(self.s.gate,0)
        self.step(4,4096,ok=False)
    def test_stale_decode_new_generation_not_accepted(self):
        self.prefill();self.step(5,0);self.finish();self.step(2,2);self.step(3,2,ok=False)
    def test_unknown_and_mixed(self):
        for phase in [0,3,4,2**32]:
            self.s=State();self.step(1,42);self.step(2,1);self.step(3,phase,ok=False)
    def test_nested_call_fails_closed(self):self.prefill();self.step(4,4096,ok=False)
    def test_duplicate_marker_fails_closed(self):self.step(3,1);self.step(3,1,ok=False)
    def test_missing_entry_return_rejected(self):self.step(5,0,ok=False)
    def test_marker_during_call_rejected(self):self.prefill();self.step(3,2,ok=False)
    def test_error_return_closes_gate(self):
        self.prefill();self.step(5,1,ok=False);self.assertEqual(self.s.call_depth,0)
    def test_cancel_leaves_failure_and_preserves_return_tracking(self):
        self.prefill();self.step(6,1,ok=False);error=self.s.first_error
        self.step(5,0);self.assertEqual(self.s.call_depth,0);self.assertEqual(self.s.first_error,error)
    def test_tid_reuse(self):self.step(3,1);self.step(4,4096,Actor(42,43,101,200),ok=False)
    def test_pid_reuse(self):self.step(3,1);self.step(4,4096,Actor(42,43,100,201),ok=False)
    def test_wrong_tgid(self):self.step(3,1,Actor(99,43,100,200),ok=False)
    def test_wrong_tid(self):self.step(3,1);self.step(4,4096,Actor(42,44,100,200),ok=False)
    def test_wrong_context(self):
        self.prefill();self.step(5,0);self.step(4,8192,ok=False)
    def test_duplicate_arm_and_generation_replay(self):self.step(2,1,ok=False)
    def test_stop_requires_disarm_and_complete_calls(self):self.step(7,1,ok=False)
    def test_inactive_startup_call_is_d_only(self):
        self.prefill();self.step(5,0);self.finish()
        self.step(4,8192,Actor(42,55,300,200));self.assertEqual(self.s.gate,0);self.step(5,0,Actor(42,55,300,200))
        self.step(2,2)
    def test_arm_during_inactive_call_rejected(self):
        self.prefill();self.step(5,0);self.finish();self.step(4,4096);self.step(2,2,ok=False)
    def test_lock_contention_poison_is_sticky(self):
        self.s.lock=1;self.step(3,1,ok=False);first=self.s.first_error
        self.s.lock=0;self.step(8,0,ok=False);self.assertEqual(self.s.first_error,first)
        self.assertEqual(self.s.error_count,2)
    def test_non_target_never_uses_x(self):
        self.prefill();self.assertEqual(lib.gate(C.byref(self.s),99),0)
    def test_concurrent_readers_and_phase_transitions(self):self.assertEqual(lib.concurrent_gate_test(),0)

    def test_actual_selector_during_concurrent_phase_transitions(self):
        class Topology(C.Structure):
            _fields_=[('magic',C.c_uint),('enabled',C.c_uint),('count',C.c_uint*3),('cpus',(C.c_uint*1024)*3)]
        class Result(C.Structure):
            _fields_=[('cpu',C.c_int)]+[(n,C.c_uint)for n in ['tier','claims','fallback','inserts','gets','puts','prev_attempts']]+[('fallback_prev',C.c_int),('fallback_flags',C.c_ulonglong)]
        sel=C.CDLL(str(BUILD/'selector-H/select.so'))
        sel.state_address.restype=C.c_void_p
        pointer=C.cast(sel.state_address(),C.POINTER(State));C.memset(pointer,0,C.sizeof(State))
        sel.run_select.restype=Result
        sel.run_select.argtypes=[C.POINTER(Topology),C.POINTER(C.c_uint),C.POINTER(C.c_uint),C.POINTER(C.c_uint),*[C.c_uint]*3,C.c_int,*[C.c_uint]*3,C.c_int,C.c_uint,C.c_ulonglong]
        a=Actor(42,43,100,200);self.assertEqual(lib.step(pointer,1,a,42),0)
        errors=[]
        def producer():
            for generation in range(1,2001):
                for op,value in [(2,generation),(3,1),(4,4096),(5,0),(3,2),(4,4096),(5,0),(6,generation)]:
                    if lib.step(pointer,op,a,value):errors.append((generation,op))
        t=Topology();t.magic=0x4e455741;t.enabled=1;t.count[0]=t.count[1]=1;t.cpus[0][0]=0;t.cpus[1][0]=8
        cpus=(C.c_uint*2)(0,8);thread=threading.Thread(target=producer);thread.start();reads=0
        while thread.is_alive()or reads<2000:
            r=sel.run_select(C.byref(t),cpus,cpus,cpus,2,2,2,8,3,0,0,0,0,0)
            self.assertIn(r.cpu,[0,8]);self.assertEqual(r.claims,1);self.assertEqual(r.inserts,1);self.assertEqual(r.gets,r.puts);reads+=1
        thread.join();self.assertFalse(errors);self.assertEqual(pointer.contents.first_error,0)

    def test_completed_stop_target_exit_race_is_terminal_only(self):
        self.prefill();self.step(5,0);self.finish();self.step(7,1)
        self.assertEqual(lib.step(C.byref(self.s),9,self.a,1),1)
        self.assertEqual(lib.step(C.byref(self.s),9,self.a,0),0)
        self.s.stopped=0;self.assertEqual(lib.step(C.byref(self.s),9,self.a,1),0)
        self.s.stopped=1;self.s.armed=1;self.assertEqual(lib.step(C.byref(self.s),9,self.a,1),0)
        self.s.armed=0;self.s.call_depth=1;self.assertEqual(lib.step(C.byref(self.s),9,self.a,1),0)
