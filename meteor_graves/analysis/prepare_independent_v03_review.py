#!/usr/bin/env python3
"""Prepare a frozen independent v0.3 blinded morphology review."""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
from pathlib import Path
import random
import secrets
from collections import Counter
import re
import shutil
import tempfile
import zipfile

SID = "20261223T061620Z_2814e0"
EXPECTED = {"meteor_like": 125, "unknown": 230, "other": 11}
TARGET = {"meteor_like": 40, "unknown": 40, "other": 20}
MANIFEST_SHA = "6f6e233861c1b7042111d96c47ec64b5c3cac90e09daa394e2991cda761e0baa"
TABLE_SHA = "894d91f2bbdeed8c3c756aa0131549a5f36344b4f1c8e49c02b9ef24222896e9"

def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_csv(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def timestamp(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def read_runs(base, scratch):
    import classify_v3
    source = base / "independent-v03-sessions" / SID
    run = base / "analysis-independent-v03-run01" / SID
    metabytes = (source / "session.json").read_bytes()
    eventbytes = (source / "events.csv").read_bytes()
    meta = json.loads(metabytes)
    originals = read_csv(eventbytes)
    orig = {r["id"]: r for r in originals}
    manifest_bytes = (run / "v03/manifest.json").read_bytes()
    table = (run / "v03/comparison_v03.csv").read_bytes()
    manifest = json.loads(manifest_bytes)
    if (sha(manifest_bytes) != MANIFEST_SHA or sha(table) != TABLE_SHA
            or manifest["session_id"] != SID or manifest["simulation"] is not False
            or manifest["refinement_version"] != "0.3.0"
            or manifest["input_sha256"] != {"session.json": sha(metabytes),
                                             "events.csv": sha(eventbytes)}
            or len(originals) != 366 or len(orig) != 366):
        raise ValueError("Frozen independent run or source does not match the reviewed ZIP")
    for filename, digest in manifest["code_sha256"].items():
        if sha((Path(classify_v3.__file__).parent / filename).read_bytes()) != digest:
            raise ValueError("Frozen classifier code differs: " + filename)
    print("Replaying frozen v0.3 against the closed source copy...", flush=True)
    replay = classify_v3.run(source, run/"morphology", run/"context",
                             run/"refinement", scratch/"replay")
    if (sha((scratch/"replay/comparison_v03.csv").read_bytes()) != TABLE_SHA
            or replay["diagnostic_table_sha256"] != manifest["diagnostic_table_sha256"]):
        raise ValueError("Independent source replay differs from the frozen result")
    combined_raw = (run/"combined/combined.csv").read_bytes()
    combined_manifest = json.loads((run/"combined/manifest.json").read_bytes())
    frozen_manifest = json.loads((run/"refinement/manifest.json").read_bytes())
    if (sha(combined_raw) != frozen_manifest["baseline_combined_sha256"]
            or sha(combined_raw) != combined_manifest["output_sha256"]["combined.csv"]):
        raise ValueError("Combined checksum mismatch")
    combined_rows = read_csv(combined_raw)
    combined = {r["id"]:r for r in combined_rows}
    rows = read_csv(table)
    if (len(rows) != 366 or len(combined_rows) != 366 or set(combined) != set(orig)
            or {r["id"] for r in rows} != set(orig)):
        raise ValueError("Candidate inventory mismatch")
    result = []
    for r in rows:
        ident = r["id"]
        e = orig[ident]
        c = combined[ident]
        if (not re.fullmatch(r"E[0-9]+", ident) or r["session_id"] != SID
                or r["utc_start"] != e["utc_start"] or r["archive_status"] != "ok"
                or r["archive_sha256"] != c["archive_sha256"]
                or r["v1_suggestion"] != c["combined_suggestion"]):
            raise ValueError("Candidate provenance mismatch: " + ident)
        result.append(dict(session_id=SID, event=e, combined=c, meta=meta,
                           source=source, refined=r))
    return result


def select(rows, seed):
    groups = {k: [] for k in TARGET}
    for row in rows:
        label = row["refined"]["v3_suggestion"]
        if label not in ("meteor_like", "unknown", "carrier_like",
                         "broadband_like", "drifting_track_like"):
            raise ValueError("Unexpected v0.3 label")
        groups[label if label in ("meteor_like", "unknown") else "other"].append(row)
    if {k: len(v) for k,v in groups.items()} != EXPECTED:
        raise ValueError("Frozen population differs")
    allocations = {k:min(TARGET[k],len(v)) for k,v in groups.items()}
    for k in ("unknown", "meteor_like"):
        allocations[k] += min(100-sum(allocations.values()),len(groups[k])-allocations[k])
    if sum(allocations.values()) != 100:
        raise ValueError("Insufficient sample")
    rng = random.Random(seed)
    selection = []
    for k, group in groups.items():
        group.sort(key=lambda r:r["event"]["id"])
        for row in rng.sample(group, allocations[k]):
            selection.append(dict(row, stratum=k, population=len(group), sample_size=allocations[k]))
    rng.shuffle(selection)
    return selection, allocations


def plot_blind(row, blind_id, destination):
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    e, meta = row["event"], row["meta"]
    ident = e["id"]
    path = row["source"]/"events"/(ident+".npz")
    raw = path.read_bytes()
    if sha(raw) != row["combined"]["archive_sha256"]:
        raise ValueError(f"{row['session_id']}/{ident}: event archive hash mismatch")
    with np.load(io.BytesIO(raw),allow_pickle=False) as a:
        t = a["utc_unix"]; f = a["doppler_axis_hz"]
        sn = a["power_db_x10"]/10-a["noise_dbfs"][:,None]
        valid = a["valid"]
    step, df = meta["hop_s"],meta["bin_hz"]
    # Preserve the report's frequency axis and color scaling, but remove absolute time and ID.
    fig,ax = plt.subplots(figsize=(10,5),layout="constrained")
    try:
        display = np.ma.masked_where(np.broadcast_to(~valid[:,None],sn.shape),sn)
        im = ax.imshow(display.T,origin="lower",aspect="auto",cmap="magma",
                       extent=[-step/2,t[-1]-t[0]+step/2,f[0]-df/2,f[-1]+df/2],
                       vmin=-5,vmax=max(16,min(45,np.percentile(sn,99.9))))
        ax.axhline(0,color="white",lw=.8,alpha=.55,ls="--")
        ax.axvspan(timestamp(e["utc_start"])-t[0],timestamp(e["utc_end"])-t[0],
                   facecolor="none",edgecolor="#42e8ef",linewidth=1.1)
        ax.set(xlabel="Relative time (s)",ylabel="Offset from 143.050 MHz (Hz)",
               title="GRAVES - "+blind_id)
        fig.colorbar(im,ax=ax,label="Spectral-bin power above archived global noise (dB)")
        fig.savefig(destination,dpi=130)
    finally:
        plt.close(fig)


def write_csv(path, rows):
    with path.open("w",encoding="utf-8",newline="") as s:
        w=csv.DictWriter(s,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)


HTML = r'''<!doctype html>
<html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Revisión espectral ciega</title>
<style>
*{box-sizing:border-box}body{font:16px/1.5 system-ui;background:#eef2f6;color:#182a3c;margin:0}main{max-width:1100px;margin:auto;padding:16px}section{background:white;border:1px solid #c8d3df;border-radius:12px;padding:16px}img{width:100%;height:auto;max-height:58vh;object-fit:contain;display:block}button,select,textarea,input{font:inherit;padding:9px;border:1px solid #aebaca;border-radius:6px;background:white;color:inherit}button{cursor:pointer}button:disabled{opacity:.5}button.primary{background:#075b86;color:white}label{display:block;margin:10px 0}textarea{width:100%}.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}h1{font-size:1.5rem;margin:0}p{margin:8px 0}.muted{color:#46576a}#status{font-weight:600}select{max-width:100%}@media(max-width:600px){main{padding:8px}section{padding:10px}}
</style>
<main><section><h1>Revisión espectral ciega</h1>
<p>Clasifica la morfología, no el origen confirmado. Usa «Indeterminado» si la evidencia no es suficiente.</p>
<div class="row"><button id="prev">Anterior</button><button id="next">Siguiente</button><button id="pending">Siguiente pendiente</button><label>Ir a <select id="jump"></select></label></div>
<p id="status"></p><img id="image" alt="Espectrograma del candidato">
<label>Clasificación <select id="classification"><option value="">Pendiente</option><option value="meteor_probable">Compatible con eco meteórico</option><option value="carrier">Portadora/señal persistente probable</option><option value="aircraft">Reflexión por aeronave probable</option><option value="broadband_rfi">Interferencia de banda ancha probable</option><option value="unknown">Indeterminado</option><option value="unreadable">Imagen no evaluable</option></select></label>
<label>Motivo o dudas<textarea id="notes" rows="2"></textarea></label>
<div class="row"><button class="primary" id="export">Exportar revisión CSV</button><label>Continuar revisión CSV <input id="import" type="file" accept=".csv,text/csv"></label></div>
<p class="muted" id="notice">Exporta el CSV antes de cerrar. Las decisiones no modifican el detector ni las observaciones.</p>
</section></main>
<script>
"use strict";
const ids=Array.from({length:100},(_,i)=>"B"+String(i+1).padStart(3,"0"));
const $=id=>document.getElementById(id);let index=0,dirty=false;
const rows=Object.fromEntries(ids.map(id=>[id,{blind_id:id,classification:"",notes:""}]));
const labels=new Set(["","meteor_probable","carrier","aircraft","broadband_rfi","unknown","unreadable"]);
ids.forEach(id=>{const x=document.createElement("option");x.value=id;x.textContent=id;$("jump").append(x);});
function status(){const n=ids.filter(id=>rows[id].classification!=="").length;
 $("status").textContent=ids[index]+" · "+(index+1)+"/"+ids.length+" · "+n+" revisados";}
function show(i){if(i<0||i>=ids.length)return;index=i;const r=rows[ids[i]];
 $("image").src="images/"+r.blind_id+".png";$("jump").value=r.blind_id;
 $("classification").value=r.classification;$("notes").value=r.notes;
 $("prev").disabled=i===0;$("next").disabled=i===ids.length-1;status();}
function save(){const r=rows[ids[index]];r.classification=$("classification").value;r.notes=$("notes").value;dirty=true;status();}
$("classification").onchange=save;$("notes").oninput=save;
$("prev").onclick=()=>show(index-1);$("next").onclick=()=>show(index+1);
$("jump").onchange=()=>show(ids.indexOf($("jump").value));
$("pending").onclick=()=>{for(let n=1;n<=ids.length;n++){const i=(index+n)%ids.length;if(!rows[ids[i]].classification){show(i);return;}}$("notice").textContent="Revisión completa. Exporta el CSV."};
const escapeCSV=v=>'"'+String(v).replaceAll('"','""')+'"';
$("export").onclick=()=>{const csv=["blind_id,classification,notes",...ids.map(id=>[id,rows[id].classification,rows[id].notes].map(escapeCSV).join(","))].join("\r\n")+"\r\n";
 const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
 const a=document.createElement("a");a.href=url;a.download="blind-independent-v03-review.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
 $("notice").textContent="Comprueba que se ha descargado blind-independent-v03-review.csv antes de cerrar.";};
function parseCSV(text){const out=[];let row=[],cell="",quote=false;for(let i=0;i<text.length;i++){const c=text[i];
 if(quote){if(c==='"'&&text[i+1]==='"'){cell+='"';i++;}else if(c==='"'){quote=false;}else cell+=c;}
 else if(c==='"'&&cell==="")quote=true;else if(c===","){row.push(cell);cell="";}
 else if(c==="\n"){row.push(cell);out.push(row);row=[];cell="";}else if(c!=="\r")cell+=c;}
 if(quote)throw Error("CSV incompleto");if(cell||row.length){row.push(cell);out.push(row);}return out;}
$("import").onchange=async e=>{try{const entries=parseCSV((await e.target.files[0].text()).replace(/^\uFEFF/,""));
 if(entries.shift().join(",")!=="blind_id,classification,notes"||entries.length!==ids.length)throw Error("Formato incompatible");
 const seen=new Set();for(const r of entries){if(r.length!==3||!ids.includes(r[0])||seen.has(r[0])||!labels.has(r[1]))throw Error("Identidad o etiqueta inválida");seen.add(r[0]);}
 if(dirty&&!confirm("¿Sustituir las decisiones actuales por el CSV?"))return;
 for(const r of entries)rows[r[0]]={blind_id:r[0],classification:r[1],notes:r[2]};dirty=false;show(index);$("notice").textContent="Revisión importada.";
 }catch(err){$("notice").textContent="No se ha importado: "+err.message;}finally{e.target.value="";}};
window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue="";}});
show(0);
</script>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=Path)
    args = parser.parse_args()
    base = args.base.resolve()
    name = "blind-independent-v03-run01"
    output = base / name
    private = base / (name+"-key.csv")
    audit = base / (name+"-sampling.json")
    package = base / (name+".zip")
    if any(p.exists() for p in (output,private,audit,package)):
        raise ValueError("Review outputs already exist; do not overwrite or resample")
    with tempfile.TemporaryDirectory(prefix="blind-independent-",dir=base) as temp:
        temp = Path(temp)
        rows = read_runs(base,temp)
        seed = secrets.randbits(128)
        sample, allocations = select(rows,seed)
        public = temp/"review"
        (public/"images").mkdir(parents=True)
        keys = []
        for i,row in enumerate(sample,1):
            blind_id = f"B{i:03d}"
            image = public/"images"/(blind_id+".png")
            plot_blind(row,blind_id,image)
            v = row["refined"]
            keys.append(dict(blind_id=blind_id,session_id=SID,event_id=row["event"]["id"],
                v1_suggestion=v["v1_suggestion"],v2_suggestion=v["v2_suggestion"],
                v3_suggestion=v["v3_suggestion"],stratum=row["stratum"],
                population=row["population"],sample_size=row["sample_size"],
                inclusion_probability=row["sample_size"]/row["population"],
                v03_manifest_sha256=MANIFEST_SHA,archive_sha256=v["archive_sha256"],
                image_sha256=sha(image.read_bytes())))
            print(f"{i}/{len(sample)}",flush=True)
        (public/"review.html").write_text(HTML,encoding="utf-8")
        write_csv(temp/"key.csv",keys)
        (temp/"sampling.json").write_text(json.dumps({
            "seed":seed,"population":366,"sample":100,"target":TARGET,
            "allocations":allocations,"stratum_sizes":EXPECTED,
            "session":SID,"manifest_sha256":MANIFEST_SHA,"table_sha256":TABLE_SHA,
            "key_sha256":sha((temp/"key.csv").read_bytes()),
            "script_sha256":sha(Path(__file__).read_bytes()),
            "scope":"blinded event-archive morphology; not physical confirmation"
        },indent=2)+"\n",encoding="utf-8")
        with zipfile.ZipFile(temp/"review.zip","w",zipfile.ZIP_DEFLATED) as z:
            for p in sorted(public.rglob("*")):
                if p.is_file(): z.write(p,p.relative_to(public).as_posix())
        with zipfile.ZipFile(temp/"review.zip") as z:
            if z.testzip() is not None or len(z.namelist()) != 101:
                raise ValueError("Invalid public review ZIP")
        if any(p.exists() for p in (output,private,audit,package)):
            raise ValueError("Review outputs appeared during generation")
        shutil.move(str(public),str(output))
        shutil.move(str(temp/"key.csv"),str(private))
        shutil.move(str(temp/"sampling.json"),str(audit))
        shutil.move(str(temp/"review.zip"),str(package))
    print("Review:",output/"review.html")
    print("Share only:",package)
    print("Keep key and sampling manifest private until review is frozen.")


if __name__ == "__main__":
    main()
