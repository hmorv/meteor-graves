#!/usr/bin/env python3
"""Passive GRAVES meteor echo candidate recorder."""
import argparse, csv, datetime as dt, json, math
import os, platform, shutil, signal, sys, time, uuid
from collections import deque
from pathlib import Path
import numpy as np
from scipy import fft
import scipy
from contextlib import nullcontext
from archive_timing import ArchiveProfiler, stage
from async_archive import AsyncArchive
from acquisition import AcquisitionError, BoundedSampleQueue, CleanupError, Receiver
# Compatibility re-exports for existing callers and regression fixtures.
from airspy_backend import Airspy, Transfer, CB, LibraryVersion
from station_log import log, utc

VERSION = "1.1.1"
RTL_TEST_VERSION = "1.3.0-rtl-dev"
RTL_ENDURANCE_MAX_SECONDS = 21600
RADAR = 143050000
DEFAULTS = dict(center_hz=143040000, half_band_hz=2500, correction_hz=0,
                threshold_db=13, min_hits=2, release_s=0.25, warmup_s=8,
                baseline_s=60, archive_s=30, min_free_gib=2, max_event_s=120,
                gain_mode="fixed", attenuation_step=0, preamp=0,
                station="unspecified", locator="unspecified", antenna="unspecified",
                sample_rate=0, queue_capacity_blocks=512)
def atomic_json(path, value):
    temporary_path = path.with_suffix(".tmp")
    with open(temporary_path, "w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary_path, path)

def atomic_npz(path, *, _timing=None, **kw):
    with stage(_timing, "temp_file_lifetime"):
        with stage(_timing, "open_temp"):
            f = open(path.with_suffix(".tmp"),"wb")
        with f:
            with stage(_timing, "npz_encode_and_write"):
                np.savez_compressed(_timing.wrap_encoder_file(f) if _timing else f, **kw)
            with stage(_timing, "file_flush"):
                f.flush()
            with stage(_timing, "file_fsync"):
                os.fsync(f.fileno())
    with stage(_timing, "atomic_replace"):
        os.replace(path.with_suffix(".tmp"), path)
def qdb(p):
    return np.rint(np.clip(p,-300,100)*10).astype(np.int16)

class Recorder:
    event_fields=["id","utc_start","utc_end","duration_s","peak_bin_snr_db",
                  "doppler_peak_hz","doppler_min_hz","doppler_max_hz","hits",
                  "quality","segment","spectrogram"]
    def __init__(self,cfg,fs,root,simulation=False,source_meta=None, *,
                 profile_writes=False, queue_snapshot=None, async_writes=False,
                 writer_max_jobs=8, writer_max_bytes=32*2**20):
        if async_writes and profile_writes:
            raise ValueError("Synchronous write profiling and async writes are mutually exclusive")
        if async_writes and (type(writer_max_jobs) is not int or writer_max_jobs <= 0 or
                             type(writer_max_bytes) is not int or writer_max_bytes <= 0):
            raise ValueError("Writer budgets must be positive integers")
        self.c=cfg; self.fs=fs; self.sim=simulation
        self.rtl_test = isinstance(source_meta, dict) and source_meta.get("type") == "rtlsdr_experimental"
        if cfg.get("receiver", "airspyhf") == "rtlsdr" and not self.rtl_test:
            raise ValueError("RTL configuration requires explicit experimental RTL source metadata")
        if self.rtl_test and (simulation or fs != 192000 or
                              source_meta.get("controller_loss_counter_supported") is not False):
            raise ValueError("Invalid experimental RTL source capability metadata")
        self.processing_seconds=0.0; self.processed_samples=0
        self.archive_write_seconds=0.0; self.event_write_seconds=0.0
        self.queue_diagnostics={}; self.internal_discarded_samples=0
        self.pending_samples_discarded_at_shutdown=0
        self.unknown_loss_events=0; self.clock_offset=None
        self.n=2**round(math.log2(fs*0.085))
        self.hop=self.n//4; self.step=self.hop/fs
        self.win=np.hanning(self.n).astype(np.float32); self.win_sum=float(self.win.sum())
        self.freq=fft.fftshift(fft.fftfreq(self.n,1/fs))+cfg["center_hz"]-RADAR-cfg["correction_hz"]
        self.mask=np.abs(self.freq)<=cfg["half_band_hz"]
        if not np.any(self.mask) or abs(RADAR+cfg["correction_hz"]-cfg["center_hz"])+cfg["half_band_hz"]>=fs*.4:
            raise ValueError("Frequency band is outside the usable range; check center, sample rate, and correction.")
        self.freq=self.freq[self.mask]
        suffix = "_RTL_TEST" if self.rtl_test else ("_SIM" if simulation else "")
        self.path=Path(root)/(dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:6]+suffix)
        self.path.mkdir(parents=True)
        for d in ["spectra","events"]: (self.path/d).mkdir()
        self.meta=dict(version=VERSION,config=cfg,source=source_meta,simulation=simulation,
                       utc_created=utc(),python=sys.version,platform=platform.platform(),
                       numpy=np.__version__,scipy=scipy.__version__,sample_rate=fs,
                       queue_capacity_blocks=(
                           source_meta.get("queue_capacity_blocks")
                           if isinstance(source_meta,dict)
                           else None
                       ),
                       fft_size=self.n,hop_samples=self.hop,bin_hz=fs/self.n,
                       hop_s=self.step,window="Hann",enbw_hz=float(fs*np.sum(self.win**2)/(self.win.sum()**2)),
                       power="10 log10(abs(FFT(window*x)/sum(window))**2); quantized 0.1 dBFS/bin",
                       nominal_hz=RADAR,clock="host UTC inferred from first callback end minus block duration; sample clock thereafter")
        if async_writes:
            self.meta["version"]="1.2.0-dev"
            self.meta["archive_writer"]=dict(schema_version=1, mode="async_experimental",
                                             max_jobs=writer_max_jobs, max_bytes=writer_max_bytes)
        if self.rtl_test:
            self.meta.update(version=RTL_TEST_VERSION, experimental_test=True,
                             scientific_admission=False,
                             controller_loss_counter_supported=False,
                             unknown_controller_loss_possible=True,
                             clock="host callback end corrected by nominal FIR sample-center grid; inferred sample clock thereafter; ADC continuity and USB latency unverified")
        if profile_writes:
            self.meta["archive_timing"] = {"schema_version": 1, "file": "archive_timing.jsonl",
                                           "clock": "time.monotonic_ns"}
        atomic_json(self.path/"session.json",self.meta)
        self.ef=open(self.path/"events.csv","w",newline="",buffering=1)
        self.ew=csv.DictWriter(self.ef,fieldnames=self.event_fields); self.ew.writeheader()
        self.hf=open(self.path/"health.jsonl","w",buffering=1)
        self.profiler=None
        self._timing=None
        if profile_writes:
            try:
                self.profiler=ArchiveProfiler(self.path/"archive_timing.jsonl", queue_snapshot)
            except Exception:
                self.ef.close()
                self.hf.close()
                raise
        self.chunk=[]; self.chunk_id=0; self.ev_id=0; self.segment=-1; self.total_frames=0
        self.gaps=0; self.drop_total=0; self.event=None; self.history=deque(maxlen=math.ceil(2/self.step))
        self.reset(None)
        self.async_archive=None
        log(f"Session {self.path}; FFT={self.n}, bin={fs/self.n:.2f} Hz, hop={self.step*1000:.1f} ms.")
        if async_writes:
            try:
                self.async_archive=AsyncArchive(self.path, writer_max_jobs, writer_max_bytes,
                                                math.ceil(cfg["min_free_gib"]*2**30),
                                                self._acknowledge_archive)
            except Exception:
                self.ef.close()
                self.hf.close()
                raise
    def health(self,kind,**kw):
        if self.rtl_test:
            kw.update(experimental_test=True, scientific_admission=False,
                      controller_loss_counter_supported=False,
                      unknown_controller_loss_possible=True)
            # Legacy effective-sample counters cannot represent unknown
            # controller losses or rejected/pending raw native IQ pairs.
            for field in ("lost_samples", "controller_reported_lost_samples",
                          "internal_discarded_samples", "pending_samples_discarded_at_shutdown"):
                if field in kw:
                    kw[field] = None
        self.hf.write(json.dumps(dict(utc=utc(),type=kind,**kw))+"\n")
    def observe_queue(self,statistics):
        if statistics:
            self.queue_diagnostics=dict(statistics)
    def record_acquisition_failure(self,error):
        if error.recorded:
            return
        reported=error.controller_reported_samples
        discarded=error.internal_discarded_samples
        self.observe_queue(error.queue_snapshot)
        callback_timing = {}
        if self.profiler is not None:
            callback_timing = dict(callback_failure_monotonic_ns=error.callback_failure_monotonic_ns,
                                   loss_recorded_monotonic_ns=time.monotonic_ns())
        self.health(
            "acquisition_loss",
            reason=error.reason,
            message=str(error),
            controller_reported_samples=reported,
            internal_discarded_samples=discarded,
            estimated_lost_samples=None,
            unknown_loss=error.loss_unknown,
            pending_samples_at_failure=error.pending_samples,
            pending_samples_disposition=error.pending_samples_disposition,
            queue=self.queue_diagnostics,
            **callback_timing,
        )
        if reported is not None:
            self.drop_total+=reported
        if discarded is not None:
            self.internal_discarded_samples+=discarded
        if error.loss_unknown:
            self.unknown_loss_events+=1
        error.recorded=True
    def record_pending_samples_at_shutdown(self,statistics,reason,stop_failed):
        if self.rtl_test:
            if stop_failed:
                self.unknown_loss_events+=1
                self.health("receiver_stop_failure",reason=reason,
                            pending_samples_at_shutdown=None,unknown_loss=True,queue=statistics)
            self.health("rtl_transport_final",reason=reason,stop_failed=stop_failed,
                        queue=statistics)
            return
        pending=statistics["pending_samples"]
        if stop_failed:
            self.unknown_loss_events+=1
            self.health(
                "receiver_stop_failure",
                reason=reason,
                pending_samples_at_shutdown=pending,
                unknown_loss=True,
                queue=statistics,
            )
        if not pending:
            return
        self.pending_samples_discarded_at_shutdown+=pending
        self.health(
            "pending_samples",
            reason=reason,
            pending_samples_at_shutdown=pending,
            pending_samples_disposition="discarded_during_shutdown",
            count_status="exact",
            unknown_loss=stop_failed,
        )
    def observe_clock(self,wall_stamp,monotonic_stamp):
        offset=wall_stamp-monotonic_stamp
        if self.clock_offset is not None:
            change=offset-self.clock_offset
            if abs(change)>=1.0:
                self.health(
                    "clock_discontinuity",
                    offset_change_s=change,
                    wall_utc=utc(wall_stamp),
                    timestamp_basis="unchanged_sample_clock",
                )
        self.clock_offset=offset
    def write_npz(self,path,**arrays):
        started=time.perf_counter()
        if self._timing is None:
            atomic_npz(path,**arrays)
        else:
            atomic_npz(path,_timing=self._timing,**arrays)
        return time.perf_counter()-started
    def reset(self,anchor):
        self.segment+=1; self.anchor=anchor; self.buf=np.empty(0,np.complex64)
        self.pos=0; self.samples=0; self.callback_offset=None; self.warm=[]; self.base=None
        self.history.clear(); self.event=None; self.pending=[]
    def gap(self,dropped,stamp,n):
        self.gaps+=1; self.drop_total+=dropped
        self.health("gap",lost_samples=dropped,
                    controller_reported_samples=dropped,segment=self.segment)
        self.finish_event("gap"); self.flush()
        self.reset(stamp-n/self.fs)
    def feed(self,x,stamp,dropped=0,monotonic_stamp=None):
        if self.rtl_test and dropped is not None:
            raise ValueError("RTL block must not invent a controller loss count")
        if not self.rtl_test and dropped is None:
            raise ValueError("Unreported controller losses require the experimental RTL source")
        started=time.perf_counter()
        try:
            if self.async_archive is not None:
                self.async_archive.reap()
            if monotonic_stamp is not None:
                self.observe_clock(stamp,monotonic_stamp)
            if dropped: self.gap(dropped,stamp,len(x))
            if self.anchor is None: self.anchor=stamp-len(x)/self.fs
            self.samples+=len(x)
            self.callback_offset=stamp-(self.anchor+self.samples/self.fs)
            self.buf=np.concatenate((self.buf,x))
            # Timestamp based on sample position rather than Python processing time.
            while len(self.buf)>=self.n:
                frame=self.buf[:self.n]
                s=fft.fftshift(fft.fft(frame*self.win))/self.win_sum
                p=10*np.log10(np.maximum(np.abs(s[self.mask])**2,1e-30))
                t=self.anchor+(self.pos+self.n/2)/self.fs
                self.process(t,p)
                self.buf=self.buf[self.hop:]; self.pos+=self.hop
            if self.async_archive is not None:
                self.async_archive.reap()
        finally:
            self.processed_samples+=len(x)
            self.processing_seconds+=time.perf_counter()-started
    def process(self,t,p):
        global_noise=float(np.median(p)+1.59)
        valid=self.base is not None
        peak_snr=0.; dop=0.; hit=False; broad=False
        if not valid:
            self.warm.append(p.copy())
            if len(self.warm)>=math.ceil(self.c["warmup_s"]/self.step):
                self.base=np.median(np.stack(self.warm),axis=0)+1.59
                self.warm=[]
        else:
            excess=p-np.maximum(self.base,global_noise)
            k=int(np.argmax(excess)); peak_snr=float(excess[k]); dop=float(self.freq[k])
            broad=bool(np.mean(excess>6)>0.20)
            # Absolute broadband rise relative to previous baseline is an additional veto.
            broad= broad or bool(global_noise>float(np.median(self.base))+6)
            hit=peak_snr>=self.c["threshold_db"] and not broad
            if not hit and not broad:
                # Clipped slow update toward log-power mean proxy. +2.5 corrects mean-log.
                self.base+=min(1,self.step/self.c["baseline_s"])*np.clip(p+2.5-self.base,-4,4)
        row=(t,qdb(p),valid,peak_snr,dop,broad,self.segment,global_noise)
        self.chunk.append(row); self.total_frames+=1
        self.history.append(row)
        if self.event is not None:
            e=self.event; e["rows"].append(row)
            if hit:
                e["last"]=t; e["hits"]+=1; e["dops"].append(dop)
                if peak_snr>e["peak"]: e["peak"]=peak_snr; e["dop"]=dop
            if t-e["start"]>=self.c["max_event_s"]:
                self.finish_event("long_limit"); self.pending=[]
            elif t-e["last"]>=self.c["release_s"]:
                self.finish_event("review_long" if e["last"]-e["start"]>10 else "candidate")
        elif hit:
            if self.pending and t-self.pending[-1][0]>self.step*1.5: self.pending=[]
            self.pending.append(row)
            if len(self.pending)>=self.c["min_hits"]:
                pp=max(self.pending,key=lambda r:r[3])
                self.event=dict(start=self.pending[0][0],last=t,hits=len(self.pending),
                    peak=pp[3],dop=pp[4],dops=[r[4] for r in self.pending],rows=list(self.history))
                self.pending=[]
        else: self.pending=[]
        if len(self.chunk)>=math.ceil(self.c["archive_s"]/self.step): self.flush()
    def arrays(self,rows):
        return dict(utc_unix=np.array([r[0] for r in rows]),doppler_axis_hz=self.freq,
                    power_db_x10=np.stack([r[1] for r in rows]),valid=np.array([r[2] for r in rows]),
                    peak_bin_snr_db=np.array([r[3] for r in rows],np.float32),
                    peak_doppler_hz=np.array([r[4] for r in rows],np.float32),
                    broadband=np.array([r[5] for r in rows]),segment=np.array([r[6] for r in rows]),
                    noise_dbfs=np.array([r[7] for r in rows],np.float32))
    def finish_event(self,quality):
        if not self.event: return
        if self.async_archive is not None:
            return self._finish_event_async(quality)
        if self.profiler is None:
            return self._finish_event(quality)
        with self.profiler.operation("event", f"events/E{self.ev_id+1:06d}.npz") as timing:
            self._timing=timing
            try:
                return self._finish_event(quality)
            finally:
                self._timing=None
    def _finish_event(self,quality):
        e=self.event; self.event=None; self.ev_id+=1
        eid=f"E{self.ev_id:06d}"; rel=f"events/{eid}.npz"
        with stage(self._timing, "array_materialization"):
            arrays=self.arrays(e["rows"])
        write_duration=self.write_npz(self.path/rel,**arrays)
        row=self._event_row(e,quality,eid,rel)
        with stage(self._timing, "event_csv"):
            self.ew.writerow(row)
        self.event_write_seconds+=write_duration
        with stage(self._timing, "health_jsonl"):
            self.health("event_archive",event_id=eid,write_duration_s=write_duration)
        with stage(self._timing, "stdout"):
            log(f"{eid}: {row['duration_s']} s, bin SNR {row['peak_bin_snr_db']} dB, apparent Doppler {row['doppler_peak_hz']} Hz ({quality}).")
    def _event_row(self,e,quality,eid,rel):
        return dict(id=eid,utc_start=utc(e["start"]-self.step/2),utc_end=utc(e["last"]+self.step/2),
                 duration_s=round(e["last"]-e["start"]+self.step,4),peak_bin_snr_db=round(e["peak"],2),
                 doppler_peak_hz=round(e["dop"],2),doppler_min_hz=round(min(e["dops"]),2),
                 doppler_max_hz=round(max(e["dops"]),2),hits=e["hits"],quality=quality,
                 segment=self.segment,spectrogram=rel)
    def _submit_async(self,target,rows,metadata):
        try:
            arrays=self.arrays(rows)
            self.async_archive.submit(target,arrays,metadata)
        except Exception as error:
            self.async_archive.reject(target,len(rows),error)
            raise
    def _finish_event_async(self,quality):
        e=self.event
        eid=f"E{self.ev_id+1:06d}"; rel=f"events/{eid}.npz"
        row=self._event_row(e,quality,eid,rel)
        self._submit_async(rel,e["rows"],dict(frames=len(e["rows"]),row=row))
        self.event=None; self.ev_id+=1
    def _flush_async(self):
        target=f"spectra/S{self.chunk_id+1:06d}.npz"
        valid=sum(r[2] for r in self.chunk)
        broadband=sum(r[5] for r in self.chunk)
        realtime_duration=self.processed_samples/self.fs
        metadata=dict(frames=len(self.chunk),first_utc=utc(self.chunk[0][0]),
            last_utc=utc(self.chunk[-1][0]),valid_frames=int(valid),broadband_frames=int(broadband),
            valid_seconds=float(valid*self.step),gaps=self.gaps,lost_samples=self.drop_total,
            events=self.ev_id,callback_offset_s=self.callback_offset,
            controller_reported_lost_samples=self.drop_total,
            internal_discarded_samples=self.internal_discarded_samples,
            unknown_loss_events=self.unknown_loss_events,queue=dict(self.queue_diagnostics),
            processing_elapsed_s=self.processing_seconds,
            processing_realtime_ratio=(self.processing_seconds/realtime_duration
                                       if realtime_duration else 0.0),
            total_frames=self.total_frames)
        self._submit_async(target,self.chunk,metadata)
        self.chunk_id+=1; self.chunk=[]
    def _acknowledge_archive(self,target,metadata,receipt):
        # Runs only on the acquisition/cleanup thread after worker completion.
        if target.startswith("events/"):
            row=metadata["row"]
            self.ew.writerow(row)
            self.health("event_archive",event_id=row["id"],write_duration_s=receipt["write_duration_s"])
            self.event_write_seconds+=receipt["write_duration_s"]
            log(f"{row['id']}: {row['duration_s']} s, bin SNR {row['peak_bin_snr_db']} dB, apparent Doppler {row['doppler_peak_hz']} Hz ({row['quality']}).")
        else:
            fields={k:v for k,v in metadata.items() if k!="total_frames"}
            self.health("archive",file=Path(target).name,**fields,**receipt)
            self.archive_write_seconds+=receipt["write_duration_s"]
            log(f"{Path(target).name}: {metadata['total_frames']} frames, {metadata['events']} candidates, {metadata['gaps']} reported gaps, {receipt['free_gib_after']:.1f} GiB free.")
    def flush(self):
        if not self.chunk: return
        if self.async_archive is not None:
            return self._flush_async()
        if self.profiler is None:
            return self._flush()
        with self.profiler.operation("spectra", f"spectra/S{self.chunk_id+1:06d}.npz") as timing:
            self._timing=timing
            try:
                return self._flush()
            finally:
                self._timing=None
    def _flush(self):
        with stage(self._timing, "disk_usage_before"):
            free=shutil.disk_usage(self.path).free/2**30
            if free<self.c["min_free_gib"]:
                raise RuntimeError(f"Insufficient free disk space: {free:.2f} GiB.")
        with stage(self._timing, "array_materialization"):
            a=self.arrays(self.chunk)
        self.chunk_id+=1
        path=self.path/"spectra"/f"S{self.chunk_id:06d}.npz"
        write_duration=self.write_npz(path,**a)
        self.archive_write_seconds+=write_duration
        with stage(self._timing, "disk_usage_after"):
            free_after=shutil.disk_usage(self.path).free/2**30
        realtime_duration=self.processed_samples/self.fs
        with stage(self._timing, "health_jsonl"):
            self.health("archive",file=path.name,first_utc=utc(a["utc_unix"][0]),last_utc=utc(a["utc_unix"][-1]),
                frames=len(self.chunk),valid_frames=int(a["valid"].sum()),broadband_frames=int(a["broadband"].sum()),
                valid_seconds=float(a["valid"].sum()*self.step),free_gib=round(free,2),
                gaps=self.gaps,lost_samples=self.drop_total,events=self.ev_id,
                callback_offset_s=self.callback_offset,
                controller_reported_lost_samples=self.drop_total,
                internal_discarded_samples=self.internal_discarded_samples,
                unknown_loss_events=self.unknown_loss_events,
                queue=self.queue_diagnostics,
                write_duration_s=write_duration,
                free_gib_after=round(free_after,2),
                processing_elapsed_s=self.processing_seconds,
                processing_realtime_ratio=(self.processing_seconds/realtime_duration
                                           if realtime_duration else 0.0))
        self.chunk=[]
        with stage(self._timing, "stdout"):
            log(f"{path.name}: {self.total_frames} frames, {self.ev_id} candidates, {self.gaps} reported gaps, {free_after:.1f} GiB free.")
    def close(self,reason="completed"):
        errors=[]
        archive_summary={}
        if self.async_archive is None:
            try:
                self.finish_event("interrupted")
            except Exception as error:
                errors.append(error)
            try:
                self.flush()
            except Exception as error:
                errors.append(error)
        else:
            a=self.async_archive
            try:
                # The receiver has already stopped. Drain to make capacity
                # available for the final event and spectral chunk.
                if a.rejection is None and a.metadata_failure is None:
                    a.idle()
                    self.finish_event("interrupted")
                    a.idle()
                    self.flush()
            except Exception as error:
                errors.append(error)
            try:
                a.close()
            except Exception as error:
                errors.append(error)
            summary=a.snapshot()
            summary["buffered_spectral_frames"]=len(self.chunk)
            summary["buffered_event_frames"]=len(self.event["rows"]) if self.event else 0
            summary["pending_hit_frames"]=len(self.pending)
            archive_summary["async_archive"]=summary
            if (errors or a.rejection is not None or a.metadata_failure is not None
                    or summary["writer"]["failed"] or summary["pending_metadata"]):
                reason="error"
            # Every accepted event normally contributes one acknowledged
            # CSV/health pair; a partial metadata write is explicitly uncertain.
        try:
            realtime_duration=self.processed_samples/self.fs
            self.health(
                "stop",
                reason=reason,
                events=(self.async_archive.indexed_events if self.async_archive is not None else self.ev_id),
                gaps=self.gaps,
                lost_samples=self.drop_total,
                controller_reported_lost_samples=self.drop_total,
                internal_discarded_samples=self.internal_discarded_samples,
                pending_samples_discarded_at_shutdown=self.pending_samples_discarded_at_shutdown,
                estimated_lost_samples=None,
                unknown_loss_events=self.unknown_loss_events,
                queue=self.queue_diagnostics,
                archive_write_seconds=self.archive_write_seconds,
                event_write_seconds=self.event_write_seconds,
                processing_elapsed_s=self.processing_seconds,
                processing_realtime_ratio=(self.processing_seconds/realtime_duration
                                           if realtime_duration else 0.0),
                **archive_summary,
            )
        except Exception as error:
            errors.append(error)
        for stream in (self.ef,self.hf,self.profiler):
            if stream is None: continue
            try:
                stream.close()
            except Exception as error:
                errors.append(error)
        if errors:
            raise CleanupError(errors)

def cleanup_resources(receiver,recorder,reason,primary_error=None):
    failures=[]
    if receiver:
        stop_failed=False
        try:
            receiver.stop()
        except Exception as error:
            stop_failed=True
            failures.append(("receiver stop",error))
        if recorder:
            statistics=None
            try:
                statistics=receiver.q.snapshot()
                recorder.observe_queue(statistics)
            except Exception as error:
                failures.append(("receiver diagnostics",error))
            acquisition_error=getattr(receiver,"error",None)
            if isinstance(acquisition_error,AcquisitionError):
                if statistics is not None:
                    acquisition_error.pending_samples_disposition = (
                        "drained"
                        if statistics.get("pending_native_samples", statistics["pending_samples"]) == 0
                        else "not_drained"
                    )
                try:
                    recorder.record_acquisition_failure(acquisition_error)
                except Exception as error:
                    failures.append(("acquisition diagnostics",error))
                if acquisition_error is not primary_error:
                    failures.append(("acquisition",acquisition_error))
            if statistics is not None:
                try:
                    recorder.record_pending_samples_at_shutdown(
                        statistics,reason,stop_failed
                    )
                except Exception as error:
                    failures.append(("receiver diagnostics",error))
        try:
            receiver.close()
        except Exception as error:
            failures.append(("receiver",error))
    if recorder:
        try:
            # Experimental writer sessions must not claim a normal close
            # after a receiver cleanup failure, even when NPZ drain succeeds.
            final_reason=("error" if failures and (getattr(recorder,"async_archive",None) is not None
                          or getattr(recorder,"rtl_test",False)) else reason)
            recorder.close(final_reason)
        except Exception as error:
            failures.append(("recorder",error))
    return failures

def synth(fs,seconds,center,seed=42):
    """Fixed-seed complex IQ: stationary interferer and three injected echoes."""
    rng=np.random.default_rng(seed); block=8192; start=time.time()
    for pos in range(0,int(fs*seconds),block):
        n=min(block,int(fs*seconds)-pos); t=np.arange(pos,pos+n,dtype=np.float64)/fs
        x=(rng.normal(size=n)+1j*rng.normal(size=n))*0.002
        f=RADAR-center
        x+=0.0007*np.exp(2j*np.pi*(f-1300)*t)
        for s,d,df,k,a in [(12,.35,300,0,.002),(17,1.1,-550,130,.002),(23,.12,950,-300,.003)]:
            j=(t>=s)&(t<s+d); u=t[j]-s
            x[j]+=a*np.exp(2j*np.pi*((f+df)*u+0.5*k*u*u))
        yield x.astype(np.complex64),start+(pos+n)/fs,0

def validate_config(config):
    integer_ranges = {
        "center_hz": (1, 0xFFFFFFFF),
        "half_band_hz": (1, None),
        "sample_rate": (0, 0xFFFFFFFF),
        "min_hits": (1, None),
        "attenuation_step": (0, 8),
        "preamp": (0, 1),
        "queue_capacity_blocks": (1, 4096),
    }
    for key, (minimum, maximum) in integer_ranges.items():
        value = config[key]
        if type(value) is not int:
            raise ValueError(f"Configuration field '{key}' must be an integer.")
        if value < minimum or (maximum is not None and value > maximum):
            bounds = (
                f"{minimum} or greater"
                if maximum is None
                else f"{minimum} to {maximum}"
            )
            raise ValueError(f"Configuration field '{key}' must be {bounds}.")
    if config["sample_rate"] and config["sample_rate"] < 96000:
        raise ValueError(
            "Configuration field 'sample_rate' must be 0 or at least 96000."
        )

    numeric_ranges = {
        "correction_hz": (None, None),
        "threshold_db": (0, None),
        "release_s": (0, None),
        "warmup_s": (0, None),
        "baseline_s": (0, None),
        "archive_s": (0, None),
        "min_free_gib": (0, None),
        "max_event_s": (0, None),
    }
    for key, (minimum, maximum) in numeric_ranges.items():
        value = config[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Configuration field '{key}' must be a number.")
        try:
            finite = math.isfinite(value)
        except OverflowError:
            finite = False
        if not finite:
            raise ValueError(f"Configuration field '{key}' must be finite.")
        if minimum is not None:
            violates_minimum = (
                value < minimum if key == "min_free_gib" else value <= minimum
            )
            if violates_minimum:
                operator = (
                    "at least" if key == "min_free_gib" else "greater than"
                )
                raise ValueError(
                    f"Configuration field '{key}' must be {operator} {minimum}."
                )
        if maximum is not None and value > maximum:
            raise ValueError(
                f"Configuration field '{key}' must not exceed {maximum}."
            )

    if config["gain_mode"] not in ("fixed", "auto"):
        raise ValueError(
            "Configuration field 'gain_mode' must be 'fixed' or 'auto'."
        )
    for key in ("station", "locator", "antenna"):
        if not isinstance(config[key], str) or not config[key].strip():
            raise ValueError(
                f"Configuration field '{key}' must be a non-empty string."
            )
    validate_receiver_config(config)


def validate_receiver_config(config):
    receiver = config.get("receiver", "airspyhf")
    if receiver not in ("airspyhf", "rtlsdr"):
        raise ValueError("Configuration field 'receiver' must be 'airspyhf' or 'rtlsdr'.")
    if receiver == "airspyhf":
        if "rtl" in config:
            raise ValueError("RTL options require receiver='rtlsdr'.")
        return
    from rtl_conditioning import OUTPUT_RATE, PASSBAND_HZ
    from rtlsdr_backend import CENTER_HZ
    rtl = config.get("rtl")
    if not isinstance(rtl, dict) or set(rtl) - {"library", "serial", "gain_tenths_db", "driver_build"}:
        raise ValueError("Require an 'rtl' object with valid library, serial and optional gain/build.")
    for key in ("library", "serial"):
        if not isinstance(rtl.get(key), str) or not rtl[key].strip() or "\x00" in rtl[key]:
            raise ValueError(f"RTL '{key}' must be a nonempty string.")
    gain = rtl.get("gain_tenths_db", 280)
    if type(gain) is not int or not 0 <= gain <= 600:
        raise ValueError("RTL gain_tenths_db must be an integer in 0..600.")
    if "driver_build" in rtl and (not isinstance(rtl["driver_build"], str) or not rtl["driver_build"].strip()):
        raise ValueError("RTL driver_build must be a nonempty string.")
    if config["center_hz"] != CENTER_HZ or config["sample_rate"] != OUTPUT_RATE:
        raise ValueError("RTL experimental path requires 143040000 Hz center and 192000 effective sample rate.")
    if config["gain_mode"] != "fixed" or config["attenuation_step"] != 0 or config["preamp"] != 0:
        raise ValueError("RTL requires fixed gain and no Airspy-specific attenuation or preamp.")
    if config["queue_capacity_blocks"] > 128:
        raise ValueError("RTL native queue capacity must be 1..128 blocks.")
    if abs(RADAR + config["correction_hz"] - CENTER_HZ) + config["half_band_hz"] > PASSBAND_HZ:
        raise ValueError("RTL analysis band must lie entirely inside the validated FIR passband.")


def load_config(path):
    config = DEFAULTS.copy()
    path = Path(path)
    if path.exists():
        try:
            extra = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(
                f"Could not read configuration file '{path}': {error}"
            ) from error
        if not isinstance(extra, dict):
            raise ValueError("Configuration file must contain a JSON object.")
        unknown = set(extra) - (set(config) | {"receiver", "rtl"})
        if unknown:
            raise ValueError(
                f"Unknown configuration fields: {', '.join(sorted(unknown))}."
            )
        if extra.get("receiver") == "rtlsdr":
            config.update(sample_rate=192000, queue_capacity_blocks=16)
        config.update(extra)
    validate_config(config)
    return config


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config",default=str(Path(__file__).with_name("config.json")))
    ap.add_argument("--out",default="data"); ap.add_argument("--probe",action="store_true")
    ap.add_argument("--simulate",action="store_true"); ap.add_argument("--seconds",type=float,default=0)
    ap.add_argument("--rtl-test",action="store_true",
                    help="Explicitly allow a finite, non-scientific RTL test session")
    ap.add_argument("--rtl-endurance-test",action="store_true",
                    help="Additional opt-in for a bounded, async, test-only RTL endurance recording")
    ap.add_argument("--profile-writes",action="store_true",
                    help="Experimental monotonic archive timing sidecar (test installation only)")
    ap.add_argument("--async-writes",action="store_true",help="Experimental asynchronous NPZ writer (test installation only)")
    ap.add_argument("--writer-max-jobs",type=int,default=None)
    ap.add_argument("--writer-max-mib",type=int,default=None)
    a=ap.parse_args()
    try:
        if a.async_writes and (a.profile_writes or a.probe):
            raise ValueError("--async-writes cannot be combined with --profile-writes or --probe")
        if not a.async_writes and (a.writer_max_jobs is not None or a.writer_max_mib is not None):
            raise ValueError("Writer budgets require --async-writes")
        if any(v is not None and v<=0 for v in (a.writer_max_jobs,a.writer_max_mib)):
            raise ValueError("Writer budgets must be positive")
        cfg=load_config(a.config)
        if not math.isfinite(a.seconds) or a.seconds < 0:
            raise ValueError("--seconds must be a finite, non-negative number.")
        rtl_test = cfg.get("receiver", "airspyhf") == "rtlsdr"
        if rtl_test != a.rtl_test:
            raise ValueError("RTL requires both receiver='rtlsdr' in config and --rtl-test.")
        if a.rtl_endurance_test and not rtl_test:
            raise ValueError("--rtl-endurance-test requires the explicit experimental RTL receiver and --rtl-test.")
        if rtl_test:
            if a.simulate or a.profile_writes:
                raise ValueError("RTL test is incompatible with simulation and synchronous write profiling.")
            if a.rtl_endurance_test:
                if (a.probe or not a.async_writes or not 60 < a.seconds <= RTL_ENDURANCE_MAX_SECONDS
                        or Path(a.out).resolve().name != "rtl-endurance-test-data"):
                    raise ValueError(f"RTL endurance test requires --async-writes, --seconds >60..{RTL_ENDURANCE_MAX_SECONDS}, "
                                     "no --probe, and a separate --out directory named rtl-endurance-test-data.")
            elif not a.probe and (not 1 <= a.seconds <= 60 or
                                  Path(a.out).resolve().name != "rtl-test-data"):
                raise ValueError("RTL test requires --seconds 1..60 and a separate --out directory named rtl-test-data.")
    except ValueError as error:
        ap.error(str(error))

    rx: Receiver | None = None
    rec=None; stop=False; duration_reached=False
    primary_error=None; primary_traceback=None; cleanup_errors=[]; stop_reason="completed"
    def halt(*_):
        nonlocal stop; stop=True
    signal.signal(signal.SIGTERM,halt); signal.signal(signal.SIGINT,halt)
    try:
        if a.simulate:
            fs=192000; source={"type":"synthetic","seed":42}
            blocks=synth(fs,a.seconds or 30,cfg["center_hz"])
        else:
            if rtl_test:
                from rtl_receiver import RTLReceiver
                rx=RTLReceiver(cfg)
            else:
                rx=Airspy(cfg)
            fs=rx.fs
            source=rx.source_metadata()
            if a.rtl_endurance_test:
                source=dict(source, rtl_endurance_test=dict(schema_version=1,
                            requested_seconds=a.seconds, maximum_seconds=RTL_ENDURANCE_MAX_SECONDS))
            log(json.dumps(source))
            if not a.probe:
                blocks=rx.blocks(lambda: stop or duration_reached)
        if not a.probe:
            if a.profile_writes:
                if rx is not None:
                    rx.profile_writes=True
                rec=Recorder(cfg,fs,a.out,a.simulate,source,profile_writes=True,
                             queue_snapshot=rx.q.snapshot if rx is not None else None)
            elif a.async_writes:
                rec=Recorder(cfg,fs,a.out,a.simulate,source,async_writes=True,
                             writer_max_jobs=a.writer_max_jobs or 8,
                             writer_max_bytes=(a.writer_max_mib or 32)*2**20)
            else:
                rec=Recorder(cfg,fs,a.out,a.simulate,source)
            if rtl_test:
                rec.observe_queue(rx.q.snapshot())
            rec.health("start",reason="acquisition_started")
            started=time.monotonic()
            for block in blocks:
                if a.simulate and stop:
                    stop_reason="requested"
                    break
                samples,stamp,dropped=block[:3]
                monotonic_stamp=block[3] if len(block)>3 else None
                if rtl_test:
                    rec.observe_queue(rx.q.snapshot())
                rec.feed(samples,stamp,dropped,monotonic_stamp)
                if rx:
                    rec.observe_queue(rx.q.snapshot())
                if not a.simulate and a.seconds and not duration_reached:
                    elapsed=time.monotonic()-started
                    if elapsed>=a.seconds:
                        duration_reached=True
                        if a.rtl_endurance_test:
                            rec.health("rtl_endurance_duration_reached",
                                       requested_seconds=a.seconds, elapsed_seconds=elapsed)
            if stop:
                stop_reason="requested"
            elif duration_reached:
                stop_reason="duration_limit"
    except Exception as error:
        primary_error=error
        primary_traceback=error.__traceback__
        stop_reason="error"
        log(f"ERROR: {error}")
        if rec:
            if isinstance(error,AcquisitionError):
                try:
                    rec.record_acquisition_failure(error)
                except Exception as cleanup_error:
                    cleanup_errors.append(("acquisition diagnostics",cleanup_error))
            try:
                rec.health(
                    "error",
                    message=str(error),
                    reason=getattr(error,"reason","processing_error"),
                )
            except Exception as cleanup_error:
                cleanup_errors.append(("failure health log",cleanup_error))
    finally:
        cleanup_errors.extend(
            cleanup_resources(rx,rec,stop_reason,primary_error)
        )
        for component,cleanup_error in cleanup_errors:
            log(f"ERROR while cleaning up {component}: {cleanup_error}")
    if rtl_test and rx is not None and rx.requires_process_exit and __name__ == "__main__":
        # A non-returning native callback cannot be finalized safely by
        # Python. Cleanup/health logging above is attempted first.
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    if primary_error:
        raise primary_error.with_traceback(primary_traceback)
    if cleanup_errors:
        sys.exit(1)
if __name__=="__main__": main()
