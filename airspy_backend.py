"""Airspy HF+ native adapter (unchanged acquisition and callback policy)."""
import ctypes as C
import ctypes.util
import queue
import time
import numpy as np
from acquisition import AcquisitionError, BoundedSampleQueue, CleanupError, SampleBlock
from station_log import log


class Transfer(C.Structure):
    _fields_ = [("device", C.c_void_p), ("ctx", C.c_void_p),
                ("samples", C.POINTER(C.c_float)), ("sample_count", C.c_int),
                ("dropped_samples", C.c_uint64)]
CB = C.CFUNCTYPE(C.c_int, C.POINTER(Transfer))

class LibraryVersion(C.Structure):
    _fields_ = [("major_version", C.c_uint32), ("minor_version", C.c_uint32),
                ("revision", C.c_uint32)]

class Airspy:
    profile_writes = False

    def __init__(self, cfg):
        name = ctypes.util.find_library("airspyhf")
        if not name: raise RuntimeError("Install airspyhf and libairspyhf1.")
        self.lib = C.CDLL(name); self.dev = C.c_void_p()
        self.q = BoundedSampleQueue(maxsize=cfg["queue_capacity_blocks"]); self.error = None
        self.started = False
        self.bind("open",[C.POINTER(C.c_void_p)])
        for name, args in [
            ("close",[]), ("stop",[]), ("is_streaming",[]),
            ("get_samplerates",[C.POINTER(C.c_uint32),C.c_uint32]),
            ("set_samplerate",[C.c_uint32]),("set_freq",[C.c_uint32]),
            ("set_hf_agc",[C.c_uint8]),("set_hf_att",[C.c_uint8]),("set_hf_lna",[C.c_uint8]),
            ("start",[CB,C.c_void_p])]:
            self.bind(name,[C.c_void_p]+args)
        if self.lib.airspyhf_open(C.byref(self.dev)) != 0:
            raise RuntimeError("Could not open Airspy HF+: check USB, permissions, and other processes.")
        try:
            self.library_version = self.read_library_version()
            n=C.c_uint32()
            self.call("get_samplerates",C.byref(n),0)
            arr=(C.c_uint32*n.value)()
            self.call("get_samplerates",arr,n.value)
            self.rates=sorted(int(v) for v in arr)
            viable=[r for r in self.rates if r >= 96000]
            self.fs=cfg["sample_rate"] or min(viable)
            if self.fs not in viable: raise RuntimeError(f"Unsupported sample rate; available rates: {self.rates}")
            self.call("set_samplerate",self.fs)
            self.call("set_freq",cfg["center_hz"])
            self.settings={}
            for key, value in [("set_hf_agc",int(cfg["gain_mode"]=="auto")),
                               ("set_hf_att",cfg["attenuation_step"]),
                               ("set_hf_lna",cfg["preamp"])]:
                if cfg["gain_mode"]=="auto" and key!="set_hf_agc": continue
                rc=getattr(self.lib,"airspyhf_"+key)(self.dev,value)
                self.settings[key]={"requested":value,"return_code":rc}
                if rc: log(f"WARNING: control {key} was rejected ({rc}); gain is unverified.")
            try:
                fn=self.lib.airspyhf_version_string_read
                fn.argtypes=[C.c_void_p,C.c_char_p,C.c_uint8]; fn.restype=C.c_int
                b=C.create_string_buffer(64)
                self.firmware=b.value.decode(errors="replace") if fn(self.dev,b,64)==0 else "unknown"
            except AttributeError: self.firmware="unknown"
            self.cb=CB(self.callback)
        except BaseException as error:
            try:
                self.close()
            except BaseException as cleanup_error:
                log(f"ERROR while cleaning up failed receiver initialization: {cleanup_error}")
                raise error from cleanup_error
            raise
    def source_metadata(self):
        # Preserve the exact existing live-session source schema.
        return dict(type="airspyhf", rates=self.rates, firmware=self.firmware,
                    library_version=self.library_version, controls=self.settings,
                    queue_capacity_blocks=self.q.maxsize)

    def read_library_version(self):
        try:
            fn = self.lib.airspyhf_lib_version
        except AttributeError:
            return "unknown"
        version = LibraryVersion()
        fn.argtypes = [C.POINTER(LibraryVersion)]
        fn.restype = None
        fn(C.byref(version))
        return f"{version.major_version}.{version.minor_version}.{version.revision}"
    def bind(self,name,args):
        f=getattr(self.lib,"airspyhf_"+name); f.argtypes=args; f.restype=C.c_int
    def call(self,name,*args):
        rc=getattr(self.lib,"airspyhf_"+name)(self.dev,*args)
        if rc != 0: raise RuntimeError(f"airspyhf_{name}: {rc}")
    def callback(self,p):
        sample_count = None
        controller_dropped = None
        try:
            transfer = p.contents
            sample_count = int(transfer.sample_count)
            controller_dropped = int(transfer.dropped_samples)
            if sample_count <= 0:
                return 0
            samples = np.ctypeslib.as_array(
                transfer.samples, shape=(2 * sample_count,)
            ).view(np.complex64).copy()
            wall_stamp = time.time()
            monotonic_stamp = time.monotonic()
            self.q.put_nowait(
                SampleBlock(samples, wall_stamp, controller_dropped, monotonic_stamp)
            )
            return 0
        except queue.Full:
            failure_ns = time.monotonic_ns() if getattr(self, "profile_writes", False) else None
            snapshot = self.q.snapshot()
            self.error = AcquisitionError(
                "queue_overflow",
                "Acquisition queue overflow; the stream was stopped.",
                controller_reported_samples=controller_dropped,
                internal_discarded_samples=sample_count,
                pending_samples=snapshot["pending_samples"],
                queue_snapshot=snapshot,
                callback_failure_monotonic_ns=failure_ns,
            )
            return 1
        except Exception as e:
            failure_ns = time.monotonic_ns() if getattr(self, "profile_writes", False) else None
            snapshot = self.q.snapshot()
            self.error = AcquisitionError(
                "callback_error",
                f"Acquisition callback failed: {e!r}",
                controller_reported_samples=controller_dropped,
                internal_discarded_samples=sample_count,
                pending_samples=snapshot["pending_samples"],
                loss_unknown=sample_count is None or controller_dropped is None,
                queue_snapshot=snapshot,
                callback_failure_monotonic_ns=failure_ns,
            )
            return 1
    def start(self):
        self.call("start",self.cb,None); self.started=True
    def stop(self):
        if self.dev and self.started:
            self.call("stop")
            self.started = False
    def blocks(self, stop_requested=None):
        self.start()
        stop_sent = False
        while True:
            if stop_requested and stop_requested() and not stop_sent:
                self.stop()
                stop_sent = True
            try: yield self.q.get(timeout=1)
            except queue.Empty:
                if self.error:
                    self.error.pending_samples_disposition = "drained"
                    raise self.error
                if stop_requested and stop_requested() and not stop_sent:
                    self.stop()
                    stop_sent = True
                    continue
                if stop_sent:
                    return
                if not self.lib.airspyhf_is_streaming(self.dev):
                    raise AcquisitionError(
                        "stream_stopped",
                        "The Airspy stream stopped unexpectedly.",
                        loss_unknown=True,
                        pending_samples=0,
                        queue_snapshot=self.q.snapshot(),
                    )
                raise AcquisitionError(
                    "stream_timeout",
                    "No samples were received for one second.",
                    loss_unknown=True,
                    pending_samples=0,
                    queue_snapshot=self.q.snapshot(),
                )
    def close(self):
        errors = []
        if self.dev:
            if self.started:
                try:
                    self.call("stop")
                except Exception as error:
                    errors.append(error)
                self.started = False
            try:
                result = self.lib.airspyhf_close(self.dev)
                if result != 0:
                    errors.append(RuntimeError(f"airspyhf_close returned {result}"))
            except Exception as error:
                errors.append(error)
            self.dev=C.c_void_p()
        if errors:
            raise CleanupError(errors)
