# SPDX-License-Identifier: GPL-2.0
"""Fixed owner control protocol; never launches sudo or a server."""
import json
import os
from pathlib import Path
import socket
import struct
import sys
import time

def save(path, value):
    with Path(path).open('x') as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write('\n')


def save_preserving(path, value, primary=None):
    try:
        save(path, value)
    except BaseException as error:
        if primary is None:
            raise
        note = 'H evidence write also failed: ' + repr(error)
        if callable(getattr(primary, 'add_note', None)):
            primary.add_note(note)
        else:
            # Python 3.10 has no BaseException.add_note().
            primary.__notes__ = getattr(primary, '__notes__', []) + [note]
            print(note, file=sys.stderr)


class Client:
    def __init__(self, address, server, path, deadline, clock=time.monotonic, expected_peer_uid=0):
        self.path, self.server = Path(path), dict(server)
        self.clock, self.deadline = clock, deadline
        self.generation = 0
        self.sequence = 0
        self.roles = []
        self.armed = False
        self.stopped = False
        self.failed = False
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.socket.settimeout(self.remaining())
        try:
            self.socket.connect('\0' + address[1:] if address.startswith('@') else address)
            pid, uid, gid = struct.unpack('iII', self.socket.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            self.peer = dict(pid=pid, uid=uid, gid=gid)
            if uid != expected_peer_uid:
                raise ValueError('H control peer UID differs from required privileged loader')
        except BaseException as error:
            self.failed = True
            self.socket.close()
            save_preserving(self.path/'h-control-connect-error.json',dict(error=type(error).__name__+': '+str(error)), error)
            raise

    def remaining(self):
        left = self.deadline - self.clock()
        if left <= 0:
            raise TimeoutError('H control cannot extend the existing session deadline')
        return min(1.0, left)

    def exchange(self, action, generation, message=None):
        self.sequence += 1
        record = dict(action=action, generation=generation, before_monotonic_ns=time.monotonic_ns())
        primary = None
        try:
            self.socket.settimeout(self.remaining())
            payload = message or f'H1 {action} {generation}'
            self.socket.sendall(payload.encode())
            raw, _, flags, _ = self.socket.recvmsg(8192)
            if not raw or flags & socket.MSG_TRUNC:
                raise ValueError('H ACK missing, truncated or channel EOF')
            value = json.loads(raw)
            record['ack'] = value
            if not (value['protocol'] == 1 and value['action'] == action and
                    value['generation'] == generation and value['status'] == 0):
                raise ValueError('H command rejected: ' + str(value))
            state = value['state']
            if state['target_tgid'] != self.server['pid'] or state['generation'] != generation:
                raise ValueError('H ACK registered identity/generation differs')
            if 'starttime'in self.server and state['registered_starttime_ticks']!=int(self.server['starttime']):
                raise ValueError('H registered starttime differs from runner process identity')
            if 'exe'in self.server:
                executable=Path(self.server['exe']).stat()
                if(state['registered_exe_device'],state['registered_exe_inode'])!=(executable.st_dev,executable.st_ino):
                    raise ValueError('H registered executable identity differs from runner')
            if state['first_error'] or state['gate'] & (1 << 63):
                raise ValueError('H state poisoned; fallback is not a valid H sample')
            record['status'] = 'PASS'
            return state
        except BaseException as error:
            self.failed = True
            primary = error
            record.update(status='FAILED', error=type(error).__name__ + ': ' + str(error))
            raise
        finally:
            record['after_monotonic_ns'] = time.monotonic_ns()
            save_preserving(self.path / f'h-control-{self.sequence:03d}-{action.lower()}.json', record, primary)

    def arm(self, role):
        if self.armed or self.stopped or self.failed:
            raise ValueError('H ARM outside safe request boundary')
        self.generation += 1
        state = self.exchange('ARM', self.generation)
        if state['armed'] != 1 or state['call_depth'] or state['gate']:
            raise ValueError('H ARM ACK not quiescent')
        self.armed = True
        self.roles.append(role)

    def disarm(self):
        state = self.exchange('DISARM', self.generation)
        self.armed = False
        if state['armed'] or state['call_depth'] or state['gate']:
            raise ValueError('H DISARM left an active call or gate')
        if not (state['request_prefill_enters'] == state['request_prefill_returns'] > 0 and
                state['request_decode_enters'] == state['request_decode_returns'] > 0):
            raise ValueError('H request call evidence incomplete')

    def stop(self):
        state = self.exchange('STOP', self.generation)
        if not state['stopped'] or state['armed'] or state['call_depth'] or state['gate']:
            raise ValueError('H STOP ACK incomplete')
        self.stopped = True
        save(self.path / 'h-control-complete.json', dict(status='PASS', roles=self.roles,
             server=self.server, control_peer=self.peer, terminal=state, external_observer='OFF',
             control_probe_cost='PART_OF_H_POLICY_NOT_MEASURED_SEPARATELY'))

    def close(self):
        self.socket.close()


def run_request(client, role, request, before=lambda: None, after=lambda: None):
    """Keep ARM/DISARM outside the existing request CPU clock bracket."""
    primary = None
    try:
        client.arm(role)
        before()
        try:
            value=request()
        except BaseException as request_error:
            try:after()
            except BaseException as after_error:
                save_preserving(client.path/f'h-request-{client.generation:03d}-after-error.json',dict(
                    primary=type(request_error).__name__+': '+str(request_error),
                    after=type(after_error).__name__+': '+str(after_error)), request_error)
            raise
        after()
        return value
    except BaseException as error:
        client.failed = True
        primary = error
        raise
    finally:
        if client.armed:
            try:
                client.disarm()
            except BaseException as cleanup_error:
                client.failed = True
                save_preserving(client.path / f'h-request-{client.generation:03d}-errors.json', dict(
                    primary=None if primary is None else type(primary).__name__ + ': ' + str(primary),
                    cleanup=type(cleanup_error).__name__ + ': ' + str(cleanup_error)), primary or cleanup_error)
                if primary is None:
                    raise
