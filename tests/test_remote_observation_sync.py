"""Remote protocol tests with a hardware-free subprocess (no SSH connection)."""
import io
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

import observation_checkpoint as oc
import observation_sync as sync
import remote_observation_sync as remote
from tests import test_observation_sync as fixtures


# The subprocess uses the same server protocol and capture/recheck implementation.
# Map a Linux logical session path to a local test fixture on both Linux/Windows.
SERVER = """
import sys
import remote_observation_sync as r
r.serve(sys.stdin.buffer,sys.stdout.buffer,map_session=lambda p:sys.argv[1])
"""


class RemoteSyncTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.IncrementalSyncTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.source = self.fixture.source
        self.store = self.fixture.store
        self.logical = "/home/pi/meteor-graves/data/"+self.source.name
        self.command = [sys.executable,"-B","-u","-c",SERVER,str(self.source)]

    def pull(self, command=None, **kw):
        return remote.pull(command or self.command,"pi@fixture",self.logical,self.store,
                           reserve_bytes=0,rate_bytes_s=100*oc.MIB,**kw)

    def test_two_remote_cuts_and_export(self):
        before = self.fixture.fixture.snapshot()
        first = self.pull()
        self.assertEqual(self.fixture.fixture.snapshot(),before)
        self.assertEqual(first["transfer"]["new_archives"],2)
        self.assertEqual(first["origin"]["transport"],"ssh-stdio-v1")
        self.fixture.append(2)
        second = self.pull()
        self.assertEqual(second["transfer"]["new_archives"],2)
        self.assertEqual(second["transfer"]["reused_archives"],2)
        self.assertEqual(self.pull()["transfer"]["source_archive_bytes"],0)
        self.assertEqual(sync.verify(self.store)["checkpoint"]["acknowledged_events"],2)
        bundle = sync.export(self.store,self.fixture.exports,checkpoint=first["checkpoint_id"],reserve_bytes=0)
        self.assertEqual(oc.verify_checkpoint(bundle)["acknowledged_events"],1)

    def test_interrupted_transfer_preserves_prior(self):
        first = self.pull()
        self.fixture.append(2)
        source = """
import os,sys,remote_observation_sync as r
original=r.Pacer.write
def interrupt(self,data):
    if data.startswith(b"PK"):
        self.stream.write(data[:12]); self.stream.flush(); os._exit(7)
    return original(self,data)
r.Pacer.write=interrupt
r.serve(sys.stdin.buffer,sys.stdout.buffer,map_session=lambda p:sys.argv[1])
"""
        with self.assertRaises((EOFError,ValueError)):
            self.pull([sys.executable,"-B","-u","-c",source,str(self.source)])
        self.assertEqual(sync.verify(self.store)["checkpoint_id"],first["checkpoint_id"])
        self.assertEqual(self.pull()["checkpoint"]["acknowledged_events"],2)

    def test_bad_wire_digest_rejected(self):
        first = self.pull()
        self.fixture.append(2)
        source = """
import sys,remote_observation_sync as r
original=r.send_json
def corrupt(stream,obj):
    if "sha256" in obj: obj=dict(obj,sha256="0"*64)
    original(stream,obj)
r.send_json=corrupt
r.serve(sys.stdin.buffer,sys.stdout.buffer,map_session=lambda p:sys.argv[1])
"""
        with self.assertRaisesRegex(ValueError,"checksum mismatch"):
            self.pull([sys.executable,"-B","-u","-c",source,str(self.source)])
        self.assertEqual(sync.verify(self.store)["checkpoint_id"],first["checkpoint_id"])

    def test_remote_recheck_failure_preserves_prior(self):
        first = self.pull()
        self.fixture.append(2)
        source = """
import sys,remote_observation_sync as r
def fail(*args): raise ValueError("injected final recheck failure")
r.sync.recheck=fail
r.serve(sys.stdin.buffer,sys.stdout.buffer,map_session=lambda p:sys.argv[1])
"""
        with self.assertRaises(EOFError):
            self.pull([sys.executable,"-B","-u","-c",source,str(self.source)])
        self.assertEqual(sync.verify(self.store)["checkpoint_id"],first["checkpoint_id"])

    def test_unclean_remote_exit_after_recheck_rejected(self):
        first = self.pull()
        self.fixture.append(2)
        with self.assertRaisesRegex(ValueError,"did not exit cleanly"):
            self.pull([sys.executable,"-B","-u","-c",SERVER+"\nsys.exit(9)",str(self.source)])
        self.assertEqual(sync.verify(self.store)["checkpoint_id"],first["checkpoint_id"])

    def test_source_identity_for_remote_host(self):
        first = self.pull()
        with self.assertRaisesRegex(ValueError,"Source identity changed"):
            remote.pull(self.command,"other-host",self.logical,self.store,
                        reserve_bytes=0,rate_bytes_s=100*oc.MIB)
        self.assertEqual(sync.verify(self.store)["checkpoint_id"],first["checkpoint_id"])

    def test_frame_limits_and_early_eof(self):
        with self.assertRaisesRegex(ValueError,"exceeds"):
            remote.frame(io.BytesIO(struct.pack("!I",100)),99)
        with self.assertRaises(EOFError):
            remote.frame(io.BytesIO(struct.pack("!I",5)+b"12"),10)

    def test_request_paths_and_ssh_options(self):
        args = remote.ssh_command("pi@192.168.0.87","/home/pi/meteor-graves-web/remote_observation_sync.py")
        for value in ("BatchMode=yes","StrictHostKeyChecking=yes","Compression=no","-T"):
            self.assertIn(value,args)
        self.assertIn("nice -n 15 ionice -c 3 python3 -B -u",args[-1])
        for bad in ("-oProxyCommand=bad","host name","host;echo"):
            with self.assertRaises(ValueError):
                remote.ssh_command(bad,"/home/pi/remote_observation_sync.py")
        with self.assertRaises(ValueError):
            remote.session_path("/home/pi/../"+self.source.name)
        with self.assertRaises(ValueError):
            remote.ssh_command("pi@host","relative/remote_observation_sync.py")

    def test_server_rejects_archive_not_in_capture(self):
        inp = io.BytesIO()
        remote.send_json(inp,{"op":"capture","protocol":1,"session":self.logical,
                            "allow_simulation":False,"max_bytes":oc.MIB,"rate_bytes_s":100*oc.MIB})
        remote.send_json(inp,{"op":"archive","name":"../../session.json"})
        inp.seek(0)
        with self.assertRaisesRegex(ValueError,"Unknown or repeated"):
            remote.serve(inp,io.BytesIO(),map_session=lambda p:self.source)

    def test_rate_pacer_chunk_and_elapsed(self):
        class Clock:
            value = 0.
            def now(self):
                return self.value
            def sleep(self, amount):
                self.value += amount
        class Sink(io.BytesIO):
            def __init__(self):
                super().__init__()
                self.sizes = []
            def write(self, data):
                self.sizes.append(len(data))
                return super().write(data)
        clock,sink = Clock(),Sink()
        with patch.object(remote.time,"monotonic",side_effect=clock.now), \
                patch.object(remote.time,"sleep",side_effect=clock.sleep):
            limiter = remote.Pacer(sink,remote.CHUNK)
            limiter.write(b"x"*(2*remote.CHUNK+remote.CHUNK//2))
        self.assertAlmostEqual(clock.value,2.5)
        self.assertEqual(sink.sizes,[remote.CHUNK,remote.CHUNK,remote.CHUNK//2])

    def test_timeout_does_not_publish(self):
        with self.assertRaises((EOFError,OSError)):
            self.pull([sys.executable,"-u","-c","import time; time.sleep(20)"],timeout_s=1)
        self.assertIsNone(sync.current_id(self.store))


if __name__=="__main__":
    unittest.main()
