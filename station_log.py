"""Shared station log timestamp formatting."""
import datetime as dt
import time

def utc(t=None):
    return dt.datetime.fromtimestamp(time.time() if t is None else t, dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
def log(s):
    print(utc(), s, flush=True)
