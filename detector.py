#!/usr/bin/env python3
"""EA6AJT — passive GRAVES meteor echo candidate recorder, v1.0."""
import argparse, csv, ctypes as C, ctypes.util, datetime as dt, json, math
import os, platform, queue, shutil, signal, sys, time, uuid
from collections import deque
from pathlib import Path
import numpy as np
from scipy import fft
import scipy

VERSION = "1.0.0"
RADAR = 143050000
DEFAULTS = dict(center_hz=143040000, half_band_hz=2500, correction_hz=0,
                threshold_db=13, min_hits=2, release_s=0.25, warmup_s=8,
                baseline_s=60, archive_s=30, min_free_gib=2, max_event_s=120,
                gain_mode="fixed", attenuation_step=0, preamp=0,
                station="EA6AJT", locator="JM19HN", antenna="Diamond X-30; RG-213 ~10 m",
                sample_rate=0)
def utc(t=None):
    return dt.datetime.fromtimestamp(time.time() if t is None else t, dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
def log(s):
    print(utc(), s, flush=True)
def atomic_npz(path, **kw):
    with open(path.with_suffix(".tmp"),"wb") as f:
        np.savez_compressed(f, **kw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path.with_suffix(".tmp"), path)
def qdb(p):
    return np.rint(np.clip(p,-300,100)*10).astype(np.int16)

class Transfer(C.Structure):
    _fields_ = [("device", C.c_void_p), ("ctx", C.c_void_p),
                ("samples", C.POINTER(C.c_float)), ("sample_count", C.c_int),
                ("dropped_samples", C.c_uint64)]
CB = C.CFUNCTYPE(C.c_int, C.POINTER(Transfer))
class Airspy:
    def __init__(self, cfg):
        name = ctypes.util.find_library("airspyhf")
        if not name: raise RuntimeError("Instala airspyhf y libairspyhf1")
        self.lib = C.CDLL(name); self.dev = C.c_void_p()
        self.q = queue.Queue(maxsize=64); self.error = None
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
            raise RuntimeError("No se pudo abrir Airspy HF+: revisa USB, permisos y otros procesos")
        try:
            n=C.c_uint32()
            self.call("get_samplerates",C.byref(n),0)
            arr=(C.c_uint32*n.value)()
            self.call("get_samplerates",arr,n.value)
            self.rates=sorted(int(v) for v in arr)
            viable=[r for r in self.rates if r >= 96000]
            self.fs=cfg["sample_rate"] or min(viable)
            if self.fs not in viable: raise RuntimeError(f"Tasa no válida: {self.rates}")
            self.call("set_samplerate",self.fs)
            self.call("set_freq",cfg["center_hz"])
            self.settings={}
            for key, value in [("set_hf_agc",int(cfg["gain_mode"]=="auto")),
                               ("set_hf_att",cfg["attenuation_step"]),
                               ("set_hf_lna",cfg["preamp"])]:
                if cfg["gain_mode"]=="auto" and key!="set_hf_agc": continue
                rc=getattr(self.lib,"airspyhf_"+key)(self.dev,value)
                self.settings[key]={"requested":value,"return_code":rc}
                if rc: log(f"AVISO: control {key} no aceptado ({rc}); ganancia no verificada")
            try:
                fn=self.lib.airspyhf_version_string_read
                fn.argtypes=[C.c_void_p,C.c_char_p,C.c_uint8]; fn.restype=C.c_int
                b=C.create_string_buffer(64)
                self.firmware=b.value.decode(errors="replace") if fn(self.dev,b,64)==0 else "unknown"
            except AttributeError: self.firmware="unknown"
            self.cb=CB(self.callback)
        except BaseException:
            self.close(); raise
    def bind(self,name,args):
        f=getattr(self.lib,"airspyhf_"+name); f.argtypes=args; f.restype=C.c_int
    def call(self,name,*args):
        rc=getattr(self.lib,"airspyhf_"+name)(self.dev,*args)
        if rc != 0: raise RuntimeError(f"airspyhf_{name}: {rc}")
    def callback(self,p):
        try:
            t=p.contents; n=t.sample_count
            if n<=0: return 0
            samples=np.ctypeslib.as_array(t.samples,shape=(2*n,)).view(np.complex64).copy()
            self.q.put_nowait((samples,time.time(),int(t.dropped_samples)))
            return 0
        except Exception as e:
            self.error=f"callback/queue: {e!r}"; return 1
    def start(self):
        self.call("start",self.cb,None); self.started=True
    def blocks(self):
        self.start()
        while True:
            if self.error: raise RuntimeError(self.error)
            try: yield self.q.get(timeout=1)
            except queue.Empty:
                if not self.lib.airspyhf_is_streaming(self.dev):
                    raise RuntimeError("Flujo Airspy detenido")
                raise RuntimeError("Sin muestras durante 1 segundo")
    def close(self):
        if self.dev:
            if self.started: self.lib.airspyhf_stop(self.dev)
            self.lib.airspyhf_close(self.dev); self.dev=C.c_void_p()

class Recorder:
    event_fields=["id","utc_start","utc_end","duration_s","peak_bin_snr_db",
                  "doppler_peak_hz","doppler_min_hz","doppler_max_hz","hits",
                  "quality","segment","spectrogram"]
    def __init__(self,cfg,fs,root,simulation=False,source_meta=None):
        self.c=cfg; self.fs=fs; self.sim=simulation
        self.n=2**round(math.log2(fs*0.085))
        self.hop=self.n//4; self.step=self.hop/fs
        self.win=np.hanning(self.n).astype(np.float32); self.win_sum=float(self.win.sum())
        self.freq=fft.fftshift(fft.fftfreq(self.n,1/fs))+cfg["center_hz"]-RADAR-cfg["correction_hz"]
        self.mask=np.abs(self.freq)<=cfg["half_band_hz"]
        if not np.any(self.mask) or abs(RADAR+cfg["correction_hz"]-cfg["center_hz"])+cfg["half_band_hz"]>=fs*.4:
            raise ValueError("Banda fuera de zona útil; comprueba centro/tasa/corrección")
        self.freq=self.freq[self.mask]
        self.path=Path(root)/(dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:6]+("_SIM" if simulation else ""))
        self.path.mkdir(parents=True)
        for d in ["spectra","events"]: (self.path/d).mkdir()
        self.meta=dict(version=VERSION,config=cfg,source=source_meta,simulation=simulation,
                       utc_created=utc(),python=sys.version,platform=platform.platform(),
                       numpy=np.__version__,scipy=scipy.__version__,sample_rate=fs,
                       fft_size=self.n,hop_samples=self.hop,bin_hz=fs/self.n,
                       hop_s=self.step,window="Hann",enbw_hz=float(fs*np.sum(self.win**2)/(self.win.sum()**2)),
                       power="10 log10(abs(FFT(window*x)/sum(window))**2); quantized 0.1 dBFS/bin",
                       nominal_hz=RADAR,clock="host UTC inferred from first callback end minus block duration; sample clock thereafter")
        (self.path/"session.json").write_text(json.dumps(self.meta,indent=2))
        self.ef=open(self.path/"events.csv","w",newline="",buffering=1)
        self.ew=csv.DictWriter(self.ef,fieldnames=self.event_fields); self.ew.writeheader()
        self.hf=open(self.path/"health.jsonl","w",buffering=1)
        self.chunk=[]; self.chunk_id=0; self.ev_id=0; self.segment=-1; self.total_frames=0
        self.gaps=0; self.drop_total=0; self.event=None; self.history=deque(maxlen=math.ceil(2/self.step))
        self.reset(None)
        log(f"Sesión {self.path}; FFT={self.n}, bin={fs/self.n:.2f} Hz, salto={self.step*1000:.1f} ms")
    def health(self,kind,**kw):
        self.hf.write(json.dumps(dict(utc=utc(),type=kind,**kw))+"\n")
    def reset(self,anchor):
        self.segment+=1; self.anchor=anchor; self.buf=np.empty(0,np.complex64)
        self.pos=0; self.samples=0; self.callback_offset=None; self.warm=[]; self.base=None
        self.history.clear(); self.event=None; self.pending=[]
    def gap(self,dropped,stamp,n):
        self.finish_event("gap"); self.flush()
        self.gaps+=1; self.drop_total+=dropped
        self.health("gap",lost_samples=dropped,segment=self.segment)
        self.reset(stamp-n/self.fs)
    def feed(self,x,stamp,dropped=0):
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
        e=self.event; self.event=None; self.ev_id+=1
        eid=f"E{self.ev_id:06d}"; rel=f"events/{eid}.npz"
        atomic_npz(self.path/rel,**self.arrays(e["rows"]))
        row=dict(id=eid,utc_start=utc(e["start"]-self.step/2),utc_end=utc(e["last"]+self.step/2),
                 duration_s=round(e["last"]-e["start"]+self.step,4),peak_bin_snr_db=round(e["peak"],2),
                 doppler_peak_hz=round(e["dop"],2),doppler_min_hz=round(min(e["dops"]),2),
                 doppler_max_hz=round(max(e["dops"]),2),hits=e["hits"],quality=quality,
                 segment=self.segment,spectrogram=rel)
        self.ew.writerow(row); log(f"{eid} {row['duration_s']} s, SNRbin {row['peak_bin_snr_db']} dB, D {row['doppler_peak_hz']} Hz ({quality})")
    def flush(self):
        if not self.chunk: return
        free=shutil.disk_usage(self.path).free/2**30
        if free<self.c["min_free_gib"]:
            raise RuntimeError(f"Espacio libre insuficiente: {free:.2f} GiB")
        a=self.arrays(self.chunk); self.chunk_id+=1
        path=self.path/"spectra"/f"S{self.chunk_id:06d}.npz"
        atomic_npz(path,**a)
        self.health("archive",file=path.name,first_utc=utc(a["utc_unix"][0]),last_utc=utc(a["utc_unix"][-1]),
            frames=len(self.chunk),valid_frames=int(a["valid"].sum()),broadband_frames=int(a["broadband"].sum()),
            valid_seconds=float(a["valid"].sum()*self.step),free_gib=round(free,2),
            gaps=self.gaps,lost_samples=self.drop_total,events=self.ev_id,
            callback_offset_s=self.callback_offset)
        self.chunk=[]; log(f"{path.name}: {self.total_frames} tramas, {self.ev_id} candidatos, {self.gaps} huecos, {free:.1f} GiB libres")
    def close(self):
        try:
            self.finish_event("interrupted"); self.flush()
        finally:
            self.health("stop",events=self.ev_id,gaps=self.gaps,lost_samples=self.drop_total)
            self.ef.close(); self.hf.close()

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

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config",default=str(Path(__file__).with_name("config.json")))
    ap.add_argument("--out",default="data"); ap.add_argument("--probe",action="store_true")
    ap.add_argument("--simulate",action="store_true"); ap.add_argument("--seconds",type=float,default=0)
    a=ap.parse_args(); cfg=DEFAULTS.copy()
    if Path(a.config).exists():
        extra=json.loads(Path(a.config).read_text())
        if set(extra)-set(cfg): ap.error(f"Configuración desconocida: {set(extra)-set(cfg)}")
        cfg.update(extra)
    if cfg["gain_mode"] not in ("fixed","auto") or not 0<=cfg["attenuation_step"]<=8 or cfg["preamp"] not in (0,1):
        ap.error("Configuración de ganancia incorrecta")
    if min(cfg["threshold_db"],cfg["min_hits"],cfg["warmup_s"],cfg["baseline_s"],cfg["archive_s"],cfg["release_s"],cfg["max_event_s"],cfg["half_band_hz"])<=0:
        ap.error("Parámetros numéricos deben ser positivos")
    rx=None; rec=None; stop=False; error=None
    def halt(*_):
        nonlocal stop; stop=True
    signal.signal(signal.SIGTERM,halt); signal.signal(signal.SIGINT,halt)
    try:
        if a.simulate:
            fs=192000; source={"type":"synthetic","seed":42}
            blocks=synth(fs,a.seconds or 30,cfg["center_hz"])
        else:
            rx=Airspy(cfg); fs=rx.fs
            source=dict(type="airspyhf",rates=rx.rates,firmware=rx.firmware,controls=rx.settings)
            log(json.dumps(source))
            if a.probe: return
            blocks=rx.blocks()
        rec=Recorder(cfg,fs,a.out,a.simulate,source)
        rec.health("start")
        started=time.monotonic()
        for samples,stamp,dropped in blocks:
            if stop: break
            rec.feed(samples,stamp,dropped)
            if not a.simulate and a.seconds and time.monotonic()-started>=a.seconds: break
    except Exception as e:
        error=e; log(f"ERROR: {e}")
        if rec: rec.health("error",message=str(e))
    finally:
        if rx: rx.close()
        if rec:
            try: rec.close()
            except Exception as e: log(f"ERROR al cerrar: {e}"); error=e
    if error: sys.exit(1)
if __name__=="__main__": main()
