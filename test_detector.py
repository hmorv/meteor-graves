#!/usr/bin/env python3
"""Deterministic end-to-end software verification; no RF hardware needed."""
import csv, json, tempfile, time
from pathlib import Path
import numpy as np
from detector import DEFAULTS, Recorder, synth

with tempfile.TemporaryDirectory() as tmp:
    cfg=DEFAULTS.copy(); cfg["min_free_gib"]=0
    fs=192000; rec=Recorder(cfg,fs,tmp,True,{"test":True})
    for x,t,d in synth(fs,30,cfg["center_hz"]): rec.feed(x,t,d)
    rec.close()
    with open(rec.path/"events.csv") as f: rows=list(csv.DictReader(f))
    assert len(rows)==3, rows
    for row, expected, tolerance in zip(rows,[300,-500,950],[25,100,50]):
        assert abs(float(row["doppler_peak_hz"])-expected)<tolerance, row
        assert row["quality"]=="candidate"
    for row, d in zip(rows,[.35,1.1,.12]):
        assert abs(float(row["duration_s"])-d)<.12, row
        with np.load(rec.path/row["spectrogram"]) as a:
            assert len(a["utc_unix"])==len(a["power_db_x10"])
            assert np.all(np.diff(a["utc_unix"])>0)
    with np.load(next((rec.path/"spectra").glob("*.npz"))) as a:
        assert len(a["valid"])>1000
        assert a["valid"].sum()<len(a["valid"])

    # Gap and reinitialisation: no frame crossing a sample discontinuity.
    rec=Recorder(cfg,fs,tmp,True,{"test":"gap"})
    z=np.zeros(32768,np.complex64); t=time.time()
    rec.feed(z,t,0); rec.feed(z,t+1,96000); rec.close()
    assert rec.gaps==1 and rec.drop_total==96000
    files=list((rec.path/"spectra").glob("*.npz")); assert len(files)==2
    segs=[]
    for f in files:
        with np.load(f) as a: segs.extend(np.unique(a["segment"]).tolist())
    assert len(set(segs))==2
print("PASS: tres ecos, duración y Doppler, portadora fija, archivo y hueco de adquisición")
