#!/usr/bin/env python3
"""Read-only SSH stdio transport for the incremental observation store."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import struct
import subprocess
import sys
import threading
import time
import uuid
import zipfile

# Direct execution by an absolute implementation path (including the SSH
# helper) must resolve the complete checkout just like the root entry point.
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import observation_checkpoint as oc
import observation_sync as sync

PROTOCOL = 1
CONTROL_LIMIT = 64*oc.MIB
REQUEST_LIMIT = 64*1024
CHUNK = 64*1024
HOST = re.compile(r"(?:[A-Za-z0-9][A-Za-z0-9_.-]*@)?[A-Za-z0-9][A-Za-z0-9_.-]*\Z")


def exact(stream, size):
    parts = bytearray()
    while len(parts)<size:
        piece = stream.read(size-len(parts))
        if not piece:
            raise EOFError("Remote stream ended before expected bytes")
        parts.extend(piece)
    return bytes(parts)


def send_frame(stream, data):
    stream.write(struct.pack("!I",len(data)))
    stream.write(data)
    stream.flush()


def frame(stream, limit):
    size, = struct.unpack("!I",exact(stream,4))
    if size>limit:
        raise ValueError("Remote frame exceeds protocol limit")
    return exact(stream,size)


def send_json(stream, obj):
    send_frame(stream,sync.encode(obj))


def receive(stream, limit=CONTROL_LIMIT):
    return oc.json_object(frame(stream,limit))


class Pacer:
    """Bounded chunks, average application-payload pacing, not a network QoS guarantee."""
    def __init__(self, stream, rate):
        self.stream,self.rate = stream,rate
        self.next = time.monotonic()

    def write(self, data):
        for start in range(0,len(data),CHUNK):
            part = data[start:start+CHUNK]
            self.next = max(self.next,time.monotonic())+len(part)/self.rate
            delay = self.next-time.monotonic()
            if delay>0:
                time.sleep(delay)
            self.stream.write(part)
            self.stream.flush()

    def flush(self):
        self.stream.flush()


def positive(value, name):
    if type(value) is not int or value<=0:
        raise ValueError(f"Invalid {name}")
    return value


def session_path(value):
    p = PurePosixPath(value)
    if not p.is_absolute() or ".." in p.parts or not oc.SESSION_ID.fullmatch(p.name):
        raise ValueError("Require absolute original session path")
    return p


def serve(inp, out, *, map_session=None):
    """One capture, selected archive requests, final recheck; no filesystem writes."""
    request = receive(inp,REQUEST_LIMIT)
    if request.get("op")!="capture" or request.get("protocol")!=PROTOCOL:
        raise ValueError("Incompatible remote protocol")
    if type(request.get("allow_simulation")) is not bool:
        raise ValueError("Invalid simulation option")
    logical = session_path(request["session"])
    session = Path(str(logical)) if map_session is None else Path(map_session(logical))
    budget = positive(request.get("max_bytes"),"transfer budget")
    rate = positive(request.get("rate_bytes_s"),"transfer rate")
    out = Pacer(out,rate)
    payload,origin,inventory,cut = sync.capture(session,request["allow_simulation"])
    origin["path"] = str(logical)
    remaining = budget-sum(len(v) for v in payload.values())
    if remaining<0:
        raise ValueError("Metadata exceeds transfer budget")
    header = sync.encode({"ok":True,"protocol":PROTOCOL,"origin":origin,
                          "inventory":inventory,"cut":cut})
    if len(header)>CONTROL_LIMIT:
        raise ValueError("Remote inventory exceeds protocol limit")
    send_frame(out,header)
    for n in sync.META:
        send_frame(out,payload[n])
    sent = set()
    while True:
        request = receive(inp,REQUEST_LIMIT)
        if request.get("op")=="recheck":
            sync.recheck(session,payload,origin,inventory)
            send_json(out,{"ok":True})
            return
        n = request.get("name")
        if request.get("op")!="archive" or not isinstance(n,str) or n not in inventory or n in sent:
            raise ValueError("Unknown or repeated archive request")
        expected = inventory[n]
        if expected[2]>remaining:
            raise ValueError("Remote archive exceeds transfer budget")
        path = oc.safe_file(session,n)
        if sync.ident(path)!=expected:
            raise ValueError("Remote archive changed before transfer")
        send_json(out,{"ok":True,"size":expected[2]})
        h = hashlib.sha256()
        left = expected[2]
        with path.open("rb") as stream:
            while left:
                piece = exact(stream,min(CHUNK,left))
                h.update(piece)
                out.write(piece)
                left -= len(piece)
            if stream.read(1):
                raise ValueError("Remote archive grew")
        if sync.ident(path)!=expected:
            raise ValueError("Remote archive changed during transfer")
        send_json(out,{"ok":True,"sha256":h.hexdigest()})
        remaining -= expected[2]
        sent.add(n)


def validate_capture(header,payload,session,allow_simulation):
    """Check remote metadata and filenames before using them in the local store."""
    if header.get("ok") is not True or header.get("protocol")!=PROTOCOL:
        raise ValueError("Invalid remote capture response")
    origin,inventory,cut = (header.get(n) for n in ("origin","inventory","cut"))
    if not all(isinstance(v,dict) for v in (origin,inventory,cut)):
        raise ValueError("Invalid remote capture inventory")
    if origin.get("path")!=str(session):
        raise ValueError("Remote source path mismatch")
    meta = oc.json_object(payload["session.json"])
    oc.check_meta(meta,session.name,allow_simulation)
    health,events = payload["health.jsonl"],payload["events.csv"]
    if health!=oc.complete(health):
        raise ValueError("Incomplete remote health prefix")
    records,ids,spectra = oc.acknowledgements(health)
    if events!=oc.event_prefix(events,ids):
        raise ValueError("Remote event CSV prefix mismatch")
    names = {f"spectra/{r['file']}" for r in spectra}|{f"events/{n}.npz" for n in ids}
    if set(inventory)!=names:
        raise ValueError("Remote acknowledgement inventory mismatch")
    for v in inventory.values():
        if not isinstance(v,list) or len(v)!=5 or any(type(x) is not int for x in v) or v[2]<=0:
            raise ValueError("Invalid remote archive identity")
    expected = {"schema_version":1,"kind":"open_acknowledged_prefix","session_id":session.name,
                "source_detector_version":meta["version"],"simulation":meta["simulation"],
                "closed_session":False,"manual_reviews_included":False,
                "health_prefix_bytes":len(health),"event_csv_prefix_bytes":len(events),
                "last_health_utc":records[-1]["utc"],"last_spectral_frame_utc":spectra[-1]["last_utc"],
                "health_records":len(records),"acknowledged_events":len(ids),"acknowledged_spectra":len(spectra)}
    for k,v in expected.items():
        if type(cut.get(k)) is not type(v) or cut[k]!=v:
            raise ValueError(f"Invalid remote checkpoint marker: {k}")
    return origin,inventory,cut


class RemoteSource:
    def __init__(self,process,host,session,allow_simulation,max_bytes,rate):
        self.process,self.host = process,host
        self.session = session_path(session)
        self.allow_simulation,self.max_bytes,self.rate = allow_simulation,max_bytes,rate

    def request(self,obj):
        send_json(self.process.stdin,obj)

    def capture(self):
        self.request({"op":"capture","protocol":PROTOCOL,"session":str(self.session),
                      "allow_simulation":self.allow_simulation,"max_bytes":self.max_bytes,
                      "rate_bytes_s":self.rate})
        header = receive(self.process.stdout)
        payload = {n:frame(self.process.stdout,oc.META_LIMIT if n=="session.json" else oc.LOG_LIMIT)
                   for n in sync.META}
        origin,inventory,cut = validate_capture(header,payload,self.session,self.allow_simulation)
        origin = {**origin,"transport":"ssh-stdio-v1","host":self.host}
        return payload,origin,inventory,cut

    def install(self,root,stage,name,expected,reserve):
        self.request({"op":"archive","name":name})
        response = receive(self.process.stdout,REQUEST_LIMIT)
        if response.get("ok") is not True or type(response.get("size")) is not int or response["size"]!=expected[2]:
            raise ValueError("Remote archive size mismatch")
        tmp = stage/("object-"+uuid.uuid4().hex)
        h = hashlib.sha256()
        remaining = expected[2]
        with tmp.open("xb") as stream:
            while remaining:
                n = min(CHUNK,remaining)
                oc.check_space(root,reserve,n)
                piece = exact(self.process.stdout,n)
                stream.write(piece)
                h.update(piece)
                remaining -= n
            stream.flush()
            os.fsync(stream.fileno())
        trailer = receive(self.process.stdout,REQUEST_LIMIT)
        checksum = h.hexdigest()
        if trailer.get("ok") is not True or trailer.get("sha256")!=checksum or oc.digest_file(tmp,expected[2])!=checksum:
            raise ValueError("Remote archive checksum mismatch")
        with zipfile.ZipFile(tmp) as archive:
            members = archive.namelist()
            if len(members)!=len(oc.NPZ_MEMBERS) or set(members)!=oc.NPZ_MEMBERS or archive.testzip() is not None:
                raise ValueError("Invalid remote NPZ members or CRC")
        return sync.install_prepared(root,tmp,checksum,expected)

    def recheck(self,*_):
        self.request({"op":"recheck"})
        if receive(self.process.stdout,REQUEST_LIMIT).get("ok") is not True:
            raise ValueError("Remote source recheck failed")
        self.process.stdin.close()
        if self.process.stdout.read(1) or self.process.wait()!=0:
            raise ValueError("Remote helper did not exit cleanly")


def ssh_command(host, helper, ssh="ssh"):
    if not isinstance(host,str) or not HOST.fullmatch(host) or host.count("@")>1:
        raise ValueError("Require a safe SSH host alias or user@hostname")
    p = PurePosixPath(helper)
    if not p.is_absolute() or ".." in p.parts or p.name!="remote_observation_sync.py":
        raise ValueError("Require absolute remote helper path")
    return [ssh,"-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
            "-o","ConnectTimeout=10","-o","ServerAliveInterval=15",
            "-o","ServerAliveCountMax=3","-o","Compression=no",host,
            "nice -n 15 ionice -c 3 python3 -B -u "+shlex.quote(str(p))+" serve"]


def pull(command,host,session,store,*,allow_simulation=False,max_bytes=1024*oc.MIB,
         reserve_bytes=2048*oc.MIB,rate_bytes_s=1024*1024,timeout_s=3600):
    positive(max_bytes,"transfer budget")
    positive(rate_bytes_s,"transfer rate")
    positive(timeout_s,"timeout")
    session_path(session)
    proc = subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    timer = threading.Timer(timeout_s,proc.kill)
    timer.daemon = True
    timer.start()
    try:
        source = RemoteSource(proc,host,session,allow_simulation,max_bytes,rate_bytes_s)
        return sync.sync_from(store,source.capture,source.install,source.recheck,
                              max_bytes=max_bytes,reserve_bytes=reserve_bytes)
    finally:
        timer.cancel()
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        proc.stdin.close()
        proc.stdout.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    sub.add_parser("serve")
    p = sub.add_parser("pull")
    p.add_argument("--host",required=True)
    p.add_argument("--helper",required=True)
    p.add_argument("--session",required=True)
    p.add_argument("--store",required=True,type=Path)
    p.add_argument("--allow-simulation",action="store_true")
    p.add_argument("--max-mib",type=int,default=1024)
    p.add_argument("--reserve-mib",type=int,default=2048)
    p.add_argument("--rate-kib",type=int,default=1024)
    p.add_argument("--timeout-s",type=int,default=3600)
    args = parser.parse_args()
    try:
        if args.action=="serve":
            serve(sys.stdin.buffer,sys.stdout.buffer)
        else:
            state = pull(ssh_command(args.host,args.helper),args.host,args.session,args.store,
                         allow_simulation=args.allow_simulation,max_bytes=args.max_mib*oc.MIB,
                         reserve_bytes=args.reserve_mib*oc.MIB,rate_bytes_s=args.rate_kib*1024,
                         timeout_s=args.timeout_s)
            print(json.dumps({"checkpoint":state["checkpoint_id"],**state["transfer"]},indent=2))
    except (OSError,ValueError,EOFError,KeyError,TypeError,csv.Error,zipfile.BadZipFile,RuntimeError) as error:
        print(f"Remote observation sync failed: {error}",file=sys.stderr)
        return 1
    return 0


if __name__=="__main__":
    sys.exit(main())
