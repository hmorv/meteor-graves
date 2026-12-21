#!/usr/bin/env python3
"""Render spectrogram PNGs and hourly exposure, without modifying original data."""
import argparse, csv, json, datetime as dt
from collections import defaultdict
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
def ts(s): return dt.datetime.fromisoformat(s.replace("Z","+00:00")).timestamp()
def iso(t): return dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat()
def plot(path, out, event, meta):
    with np.load(path,allow_pickle=False) as a:
        t=a["utc_unix"]; f=a["doppler_axis_hz"]; p=a["power_db_x10"]/10
        # Relative to each time slice's robust noise-power estimate.
        sn=p-a["noise_dbfs"][:,None]
        step=meta["hop_s"]; df=meta["bin_hz"]
        fig,ax=plt.subplots(figsize=(10,5),layout="constrained")
        im=ax.imshow(sn.T,origin="lower",aspect="auto",cmap="magma",
            extent=[t[0]-t[0]-step/2,t[-1]-t[0]+step/2,f[0]-df/2,f[-1]+df/2],
            vmin=-5,vmax=max(16,min(45,np.percentile(sn,99.9))))
        ax.axhline(0,color="white",lw=.8,alpha=.55,ls="--")
        if event:
            ax.axvspan(ts(event["utc_start"])-t[0],ts(event["utc_end"])-t[0],
                       facecolor="none",edgecolor="#42e8ef",linewidth=1.1)
        ax.set(xlabel="Segundos desde "+iso(t[0]),ylabel="Desplazamiento respecto a 143,050 MHz (Hz)",
               title=("SIMULACIÓN — " if meta["simulation"] else "")+"EA6AJT · GRAVES · "+path.stem)
        fig.colorbar(im,ax=ax,label="Potencia de bin / ruido local (dB)")
        fig.savefig(out,dpi=130); plt.close(fig)
def review(session,plots=False,archive=None):
    session=Path(session)
    meta=json.loads((session/"session.json").read_text())
    out=session/"review"; out.mkdir(exist_ok=True)
    with open(session/"events.csv") as f: events=list(csv.DictReader(f))
    step=meta["hop_s"]
    sums=defaultdict(lambda:dict(frames=0,valid=0,broad=0,events=0,flagged=0))
    for path in sorted((session/"spectra").glob("S*.npz")):
        with np.load(path,allow_pickle=False) as a:
            hours=np.floor(a["utc_unix"]/3600).astype(np.int64)
            for h in np.unique(hours):
                m=hours==h; d=sums[int(h)]
                d["frames"]+=int(m.sum()); d["valid"]+=int((m&a["valid"]).sum())
                d["broad"]+=int((m&a["valid"]&a["broadband"]).sum())
    for e in events:
        h=int(ts(e["utc_start"])//3600); d=sums[h]
        d["events"]+=1
        if e["quality"]!="candidate": d["flagged"]+=1
        if plots: plot(session/e["spectrogram"],out/(e["id"]+".png"),e,meta)
    if archive:
        path=session/"spectra"/archive
        plot(path,out/(path.stem+".png"),None,meta)
    fields=["hour_utc","recorded_s","valid_s","broadband_veto_s","candidate_count","flagged_count","candidates_per_valid_hour"]
    with open(out/"hourly.csv","w",newline="") as f:
        w=csv.writer(f); w.writerow(fields)
        for h,d in sorted(sums.items()):
            v=d["valid"]*step
            w.writerow([iso(h*3600),round(d["frames"]*step,3),round(v,3),
                        round(d["broad"]*step,3),d["events"],d["flagged"],
                        round(d["events"]*3600/v,3) if v else ""])
    template=out/"manual_review.csv"
    if not template.exists():
        with open(template,"w",newline="") as f:
            w=csv.writer(f); w.writerow(["id","classification","notes"])
            w.writerows([[e["id"],"pending",""] for e in events])
    print(f"{session}: {len(events)} candidatos; salida {out}")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("session"); p.add_argument("--plots",action="store_true")
    p.add_argument("--archive",help="p. ej. S000001.npz")
    a=p.parse_args(); review(a.session,a.plots,a.archive)
