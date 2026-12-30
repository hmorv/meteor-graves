#!/usr/bin/env python3
"""Incremental, single-session desktop store for open observation checkpoints."""
import argparse
from contextlib import contextmanager
import csv
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tempfile
import uuid
import zipfile

# Direct execution by an absolute implementation path (including the SSH
# helper) must resolve the complete checkout just like the root entry point.
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import observation_checkpoint as oc

ID = re.compile(r"checkpoint-[0-9a-f]{32}\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
META = ("session.json", "health.jsonl", "events.csv")


def absolute(path):
    return Path(os.path.abspath(path))


def separate(a, b):
    if a == b or a in b.parents or b in a.parents:
        raise ValueError("Source, store and export trees must be separate")


def encode(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def ident(path, directory=False):
    return list(oc.path_identity(path, directory))


@contextmanager
def locked(root, create=False):
    oc.check_parents(root)
    if create:
        root.mkdir(exist_ok=True)
    oc.path_identity(root, directory=True)
    lock = root/".sync-lock"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError("Store is locked; check for an active or interrupted operation") from error
    try:
        if set(p.name for p in root.iterdir()) - {"objects", "checkpoints", "current.json", ".sync-lock"}:
            raise ValueError("Unexpected entries in dedicated sync store")
        for name in ("objects", "checkpoints"):
            folder = root/name
            if create:
                folder.mkdir(exist_ok=True)
            oc.path_identity(folder, directory=True)
        yield
    finally:
        lock.rmdir()


def current_id(root):
    path = root/"current.json"
    if not path.exists() and not path.is_symlink():
        if any(ID.fullmatch(p.name) for p in (root/"checkpoints").iterdir()):
            raise ValueError("Missing current pointer in populated store")
        return None
    data = oc.json_object(oc.read_limited(path, oc.META_LIMIT)[0])
    if set(data) != {"schema_version", "checkpoint"} or type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise ValueError("Invalid current pointer")
    if not isinstance(data["checkpoint"], str) or not ID.fullmatch(data["checkpoint"]):
        raise ValueError("Invalid current checkpoint identity")
    return data["checkpoint"]


def selected(root, checkpoint):
    name = checkpoint if checkpoint is not None else current_id(root)
    if not isinstance(name, str) or not ID.fullmatch(name):
        raise ValueError("No valid published checkpoint selected")
    return name


def capture(session, allow_simulation):
    oc.check_parents(session)
    if (not oc.SESSION_ID.fullmatch(session.name)
            or (session/oc.MARKER).exists() or (session/oc.MARKER).is_symlink()):
        raise ValueError("Require original detector session")
    dirs = {n: ident(session/n, True) for n in ("spectra", "events")}
    session_identity = ident(session, True)
    captured = oc.now()
    raw, meta_id = oc.read_limited(oc.safe_file(session, "session.json"), oc.META_LIMIT)
    meta = oc.json_object(raw)
    oc.check_meta(meta, session.name, allow_simulation)
    health_raw, health_id = oc.read_limited(oc.safe_file(session, "health.jsonl"), oc.LOG_LIMIT, prefix=True)
    health_read = oc.now()
    health = oc.complete(health_raw)
    records, ids, spectra = oc.acknowledgements(health)
    event_raw, event_id = oc.read_limited(oc.safe_file(session, "events.csv"), oc.LOG_LIMIT, prefix=True)
    events = oc.event_prefix(event_raw, ids)
    names = [f"spectra/{r['file']}" for r in spectra] + [f"events/{eid}.npz" for eid in ids]
    inventory = {name: ident(oc.safe_file(session, name)) for name in names}
    payload = dict(zip(META, (raw, health, events)))
    origin = {"path": str(session), "session_identity": session_identity,
              "directories": dirs, "metadata_identity": list(meta_id),
              "health_identity": list(health_id[:2]), "events_identity": list(event_id[:2])}
    cut = {"schema_version": 1, "kind": "open_acknowledged_prefix",
           "session_id": session.name, "source_detector_version": meta["version"],
           "simulation": meta["simulation"], "capture_started_utc": captured,
           "health_read_utc": health_read, "last_health_utc": records[-1]["utc"],
           "health_prefix_bytes": len(health), "event_csv_prefix_bytes": len(events),
           "last_spectral_frame_utc": spectra[-1]["last_utc"],
           "health_records": len(records), "acknowledged_events": len(ids),
           "acknowledged_spectra": len(spectra), "manual_reviews_included": False,
           "closed_session": False}
    return payload, origin, inventory, cut


def recheck(session, payload, origin, inventory):
    if (ident(session, True) != origin["session_identity"]
            or any(ident(session/n, True) != v for n, v in origin["directories"].items())
            or ident(oc.safe_file(session, "session.json")) != origin["metadata_identity"]
            or oc.read_limited(session/"session.json", oc.META_LIMIT)[0] != payload["session.json"]):
        raise ValueError("Source session metadata or directory changed")
    for name, key in (("health.jsonl", "health_identity"), ("events.csv", "events_identity")):
        oc.verify_prefix(oc.safe_file(session, name), payload[name], tuple(origin[key]))
    if any(ident(oc.safe_file(session, n)) != v for n, v in inventory.items()):
        raise ValueError("Acknowledged source archive inventory changed")


def object_path(root, checksum):
    if not isinstance(checksum, str) or not SHA.fullmatch(checksum):
        raise ValueError("Invalid object checksum")
    return root/"objects"/(checksum+".npz")


def entry(raw):
    return {"size_bytes": len(raw), "sha256": oc.sha(raw)}


def read_checkpoint(root, name, full=False):
    """Validate metadata and identities. Full mode also rehashes cached objects."""
    if not ID.fullmatch(name):
        raise ValueError("Invalid checkpoint identity")
    path = root/"checkpoints"/name
    oc.path_identity(path, directory=True)
    if {p.name for p in path.iterdir()} != set(META) | {"sync.json"}:
        raise ValueError("Unexpected sync checkpoint entries")
    raw = oc.read_limited(oc.safe_file(path, "sync.json"), oc.LOG_LIMIT)[0]
    state = oc.json_object(raw)
    if type(state.get("schema_version")) is not int or state["schema_version"] != 1 or state.get("checkpoint_id") != name:
        raise ValueError("Invalid sync manifest")
    cut = state.get("checkpoint")
    if not isinstance(cut, dict):
        raise ValueError("Missing observation marker")
    payload = {n: oc.read_limited(oc.safe_file(path,n), oc.META_LIMIT if n=="session.json" else oc.LOG_LIMIT)[0] for n in META}
    meta = oc.json_object(payload["session.json"])
    sid = cut.get("session_id")
    if not isinstance(sid,str) or not oc.SESSION_ID.fullmatch(sid):
        raise ValueError("Invalid checkpoint session")
    oc.check_meta(meta, sid, True)
    health = payload["health.jsonl"]
    events = payload["events.csv"]
    if health != oc.complete(health):
        raise ValueError("Incomplete checkpoint health prefix")
    records, ids, spectra = oc.acknowledgements(health)
    if oc.event_prefix(events,ids) != events:
        raise ValueError("Unexpected checkpoint CSV suffix")
    archives = {f"spectra/{r['file']}" for r in spectra} | {f"events/{eid}.npz" for eid in ids}
    files = cut.get("files")
    source_ids = state.get("source_archives")
    object_ids = state.get("objects")
    if (not isinstance(files,dict) or set(files)!=archives|set(META)
            or not isinstance(source_ids,dict) or set(source_ids)!=archives
            or not isinstance(object_ids,dict) or set(object_ids)!=archives
            or not isinstance(state.get("origin"),dict)):
        raise ValueError("Invalid sync inventory")
    for n in META:
        if files[n] != entry(payload[n]):
            raise ValueError(f"Checkpoint metadata checksum mismatch: {n}")
    checked = {}
    for n in sorted(archives):
        e = files[n]
        if (not isinstance(e,dict) or type(e.get("size_bytes")) is not int or e["size_bytes"]<=0
                or not isinstance(source_ids[n],list) or len(source_ids[n])!=5
                or any(type(v) is not int for v in source_ids[n]) or source_ids[n][2]!=e["size_bytes"]):
            raise ValueError("Invalid source archive fingerprint")
        checksum = e.get("sha256")
        obj = object_path(root,checksum)
        actual = ident(obj)
        if actual != object_ids[n] or actual[2]!=e["size_bytes"]:
            raise ValueError(f"Cached object changed: {n}")
        if full and checksum not in checked:
            if oc.digest_file(obj,e["size_bytes"]) != checksum or ident(obj)!=actual:
                raise ValueError(f"Cached object checksum mismatch: {n}")
            checked[checksum] = actual
    for key,value in {
        "schema_version": 1, "kind": "open_acknowledged_prefix", "closed_session": False,
        "manual_reviews_included": False, "source_detector_version": meta["version"],
        "simulation": meta["simulation"], "health_prefix_bytes": len(health),
        "event_csv_prefix_bytes": len(events), "last_health_utc": records[-1]["utc"],
        "last_spectral_frame_utc": spectra[-1]["last_utc"], "health_records": len(records),
        "acknowledged_events": len(ids), "acknowledged_spectra": len(spectra),
        "payload_bytes": sum(e["size_bytes"] for e in files.values()),
    }.items():
        if type(cut.get(key)) is not type(value) or cut[key]!=value:
            raise ValueError(f"Invalid observation marker: {key}")
    origin = state["origin"]
    transport = origin.get("transport", "local")
    parser = PurePosixPath if transport == "ssh-stdio-v1" else Path
    if (transport not in {"local", "ssh-stdio-v1"}
            or (transport == "ssh-stdio-v1" and not isinstance(origin.get("host"),str))
            or not isinstance(origin.get("path"),str) or not parser(origin["path"]).is_absolute()
            or parser(origin["path"]).name!=sid):
        raise ValueError("Invalid source path")
    return state,payload,raw


def install_object(root, stage, source, expected, reserve):
    tmp = stage/("object-"+uuid.uuid4().hex)
    checksum = oc.copy_archive(source,tmp,tuple(expected),reserve)
    return install_prepared(root,tmp,checksum,expected)


def install_prepared(root,tmp,checksum,expected):
    target = object_path(root,checksum)
    if target.exists() or target.is_symlink():
        # A previous interrupted operation or equal payload can leave an object.
        # Verify it before using it, never replace it.
        old = ident(target)
        if oc.digest_file(target,expected[2])!=checksum or ident(target)!=old:
            raise ValueError("Existing cached object checksum mismatch")
        tmp.unlink()
        added = 0
    else:
        os.rename(tmp,target)
        added = expected[2]
    return {"size_bytes": expected[2], "sha256": checksum}, ident(target), added


def publish_pointer(root, name, stage):
    temp = stage/"pointer.json"
    oc.write_bytes(temp, encode({"schema_version":1,"checkpoint":name}))
    path = root/"current.json"
    if path.exists() or path.is_symlink():
        oc.path_identity(path)
    os.replace(temp,path)


def sync(session, store, *, allow_simulation=False, max_bytes=1024*oc.MIB,
         reserve_bytes=2048*oc.MIB):
    session,root = absolute(session),absolute(store)
    separate(session.parent,root)
    return sync_from(root, lambda: capture(session,allow_simulation),
                     lambda root,stage,n,v,reserve: install_object(
                         root,stage,oc.safe_file(session,n),v,reserve),
                     lambda payload,origin,inventory: recheck(session,payload,origin,inventory),
                     max_bytes=max_bytes,reserve_bytes=reserve_bytes)


def sync_from(store, capture_fn, install_fn, recheck_fn, *,
              max_bytes=1024*oc.MIB,reserve_bytes=2048*oc.MIB):
    """Shared local transaction; transport callbacks must validate their inputs."""
    if type(max_bytes) is not int or max_bytes<=0 or type(reserve_bytes) is not int or reserve_bytes<0:
        raise ValueError("Invalid storage budget")
    root = absolute(store)
    with locked(root,create=True):
        payload,origin,inventory,cut = capture_fn()
        prior = current_id(root)
        old_files, old_objects, old_inventory = {},{},{}
        if prior is not None:
            old,old_payload,_ = read_checkpoint(root,prior)
            if origin!=old["origin"] or cut["session_id"]!=old["checkpoint"]["session_id"]:
                raise ValueError("Source identity changed; require a new store")
            if (payload["session.json"]!=old_payload["session.json"]
                    or any(not payload[n].startswith(old_payload[n]) for n in META[1:])):
                raise ValueError("Previously synchronized log prefix changed or shrank")
            old_inventory = old["source_archives"]
            if any(inventory.get(n)!=v for n,v in old_inventory.items()):
                raise ValueError("Previously synchronized source archive changed or disappeared")
            old_files,old_objects = old["checkpoint"]["files"],old["objects"]
        new = [n for n in inventory if n not in old_inventory]
        new_bytes = sum(inventory[n][2] for n in new)
        work = new_bytes+sum(len(v) for v in payload.values())
        if work>max_bytes:
            raise ValueError("Incremental payload exceeds work budget")
        oc.check_space(root,reserve_bytes,work)
        name = "checkpoint-"+uuid.uuid4().hex
        stage = Path(tempfile.mkdtemp(prefix=".sync-stage-",dir=root/"checkpoints"))
        try:
            dest = stage/"manifest"
            dest.mkdir()
            files,objects = {},{}
            for n,raw in payload.items():
                oc.check_space(root,reserve_bytes,len(raw))
                oc.write_bytes(dest/n,raw)
                files[n] = entry(raw)
            added = 0
            for n,identity in inventory.items():
                if n in old_inventory:
                    files[n],objects[n] = old_files[n],old_objects[n]
                else:
                    files[n],objects[n],size = install_fn(
                        root,stage,n,identity,reserve_bytes)
                    added += size
            recheck_fn(payload,origin,inventory)
            if any(ident(object_path(root,files[n]["sha256"]))!=v for n,v in objects.items()):
                raise ValueError("Cached object changed during synchronization")
            cut["verified_utc"] = oc.now()
            cut["files"] = files
            cut["payload_bytes"] = sum(e["size_bytes"] for e in files.values())
            state = {"schema_version":1,"checkpoint_id":name,"previous_checkpoint":prior,
                     "origin":origin,"checkpoint":cut,"source_archives":inventory,
                     "objects":objects,"transfer":{"new_archives":len(new),
                     "reused_archives":len(old_inventory),"source_archive_bytes":new_bytes,
                     "new_object_bytes":added, "metadata_payload_bytes":sum(len(v) for v in payload.values())}}
            raw = encode(state)
            if len(raw)>oc.LOG_LIMIT:
                raise ValueError("Sync manifest exceeds size limit")
            oc.check_space(root,reserve_bytes,len(raw))
            oc.write_bytes(dest/"sync.json",raw)
            target = root/"checkpoints"/name
            if target.exists() or target.is_symlink():
                raise ValueError("Checkpoint destination already exists")
            os.rename(dest,target)
            # The prior pointer remains intact on all errors before this step.
            try:
                publish_pointer(root,name,stage)
            except Exception:
                # A normally reported pointer failure must leave the store
                # retryable even on its first sync. Never remove a checkpoint
                # that the pointer already references.
                pointer = root/"current.json"
                if prior is None and not pointer.exists() and not pointer.is_symlink():
                    shutil.rmtree(target)
                elif prior is not None and current_id(root)==prior:
                    shutil.rmtree(target)
                raise
            return state
        finally:
            shutil.rmtree(stage)


def verify(store, checkpoint=None):
    root = absolute(store)
    with locked(root):
        return read_checkpoint(root,selected(root,checkpoint),full=True)[0]


def export(store, output_root, *, checkpoint=None, max_bytes=1024*oc.MIB,
           reserve_bytes=2048*oc.MIB):
    if type(max_bytes) is not int or max_bytes<=0 or type(reserve_bytes) is not int or reserve_bytes<0:
        raise ValueError("Invalid export budget")
    root,out = absolute(store),absolute(output_root)
    separate(root,out)
    with locked(root):
        name = selected(root,checkpoint)
        state,payload,raw_state = read_checkpoint(root,name)
        if state["origin"].get("transport","local") == "local":
            separate(absolute(state["origin"]["path"]).parent,out)
        oc.check_parents(out)
        out.mkdir(exist_ok=True)
        oc.path_identity(out,directory=True)
        cut = state["checkpoint"]
        if cut["payload_bytes"]>max_bytes:
            raise ValueError("Export payload exceeds work budget")
        oc.check_space(out,reserve_bytes,cut["payload_bytes"])
        stage = Path(tempfile.mkdtemp(prefix=".checkpoint-stage-",dir=out))
        try:
            dest = stage/"data"/cut["session_id"]
            dest.mkdir(parents=True)
            for n in ("spectra","events"):
                (dest/n).mkdir()
            for n,raw in payload.items():
                oc.check_space(out,reserve_bytes,len(raw))
                oc.write_bytes(dest/n,raw)
            for n,v in state["objects"].items():
                e = cut["files"][n]
                if oc.copy_archive(object_path(root,e["sha256"]),dest/n,tuple(v),reserve_bytes)!=e["sha256"]:
                    raise ValueError("Cached object checksum mismatch during export")
            raw = encode(cut)
            oc.check_space(out,reserve_bytes,len(raw))
            oc.write_bytes(dest/oc.MARKER,raw)
            # Export conforms to the unchanged phase-1 bundle format.
            oc.verify_checkpoint(stage)
            if oc.read_limited(root/"checkpoints"/name/"sync.json",oc.LOG_LIMIT)[0]!=raw_state:
                raise ValueError("Sync manifest changed during export")
            target = out/("checkpoint-"+uuid.uuid4().hex)
            if target.exists() or target.is_symlink():
                raise ValueError("Export destination already exists")
            os.rename(stage,target)
            return target
        finally:
            if stage.exists():
                shutil.rmtree(stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    update = sub.add_parser("sync")
    update.add_argument("--session",required=True,type=Path)
    update.add_argument("--allow-simulation",action="store_true")
    check = sub.add_parser("verify")
    materialize = sub.add_parser("export")
    materialize.add_argument("--output-root",required=True,type=Path)
    for p in (update,check,materialize):
        p.add_argument("--store",required=True,type=Path)
    for p in (check,materialize):
        p.add_argument("--checkpoint")
    for p in (update,materialize):
        p.add_argument("--max-mib",type=int,default=1024)
        p.add_argument("--reserve-mib",type=int,default=2048)
    args = parser.parse_args()
    try:
        if args.command=="sync":
            s = sync(args.session,args.store,allow_simulation=args.allow_simulation,
                     max_bytes=args.max_mib*oc.MIB,reserve_bytes=args.reserve_mib*oc.MIB)
            print(json.dumps({"checkpoint":s["checkpoint_id"],**s["transfer"]},indent=2))
        elif args.command=="verify":
            s = verify(args.store,args.checkpoint)
            print(f"Verified {s['checkpoint_id']}: {s['checkpoint']['acknowledged_spectra']} spectra, "
                  f"{s['checkpoint']['acknowledged_events']} candidates")
        else:
            print(export(args.store,args.output_root,checkpoint=args.checkpoint,
                         max_bytes=args.max_mib*oc.MIB,reserve_bytes=args.reserve_mib*oc.MIB))
    except (OSError,ValueError,csv.Error,zipfile.BadZipFile,RuntimeError) as error:
        print(f"Observation sync failed: {error}",file=sys.stderr)
        return 1
    return 0


if __name__=="__main__":
    sys.exit(main())
