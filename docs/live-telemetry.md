# Experimental independent station telemetry

The station monitor is separate from the detector, scientific daily reports,
classifier runs and report snapshots. It does not open NPZ or event CSV files,
start or stop services, write observation records, or bind a live session to
a PID. It is not a continuous stream of IQ samples or scientific event rates.

## Sample and publish

The sampler implementation is in `meteor_graves/monitoring/live_telemetry.py`;
the monitor HTML is in `meteor_graves/reporting/live_status.html`. Use the
complete checkout. The root sampler command, service example and HTTP
endpoints are unchanged; the sampler still needs only the standard library.

Provision a separate, local runtime directory writable by the sampler and
readable by the web service. Prefer a verified tmpfs such as Linux /run to
avoid repeated SD-card writes and loss of old telemetry across reboots. Run
the sampler under the station's unprivileged user:

```bash
python3 -B live_telemetry.py --data-dir /path/to/observations \
    --output-dir /path/to/provisioned/runtime
```

The two directories must already exist and must be disjoint. The command
atomically replaces live-status.json; on failure the previous sample remains
and ages. The file is not a report snapshot. The sampler uses only standard
library dependencies via lightweight repository helpers. It enumerates
session directory names, selects the lexicographically latest conventional
non-synthetic name, reads at most 64 KiB of that session's metadata and the
last 64 KiB of its health log. A partial first or trailing record is ignored.
A malformed complete record is disclosed. A new session without health data
does not fall back to an older one. The bounded read can omit older archive
records; missing values are null, not zero. It does not establish a stable
scientific input cut or validate closure. The selected session is not proven
to belong to the systemd MainPID.

The sample obtains systemd ActiveState, SubState, MainPID and NRestarts
from the fixed meteor-graves.service using a bounded subprocess; it queries
filesystem free space and optional Raspberry Pi vcgencmd temperature and
throttling indicators. An unavailable command, hardware field or service
property is explicitly null. Commands have individual three-second timeouts.
The sample UTC timestamp is recorded at the end of sampling; readings are
separate observations, not simultaneous. The browser independently determines
sample and recorded-health freshness with a 120-second threshold; clock
disagreement or absent timestamps produce unknown freshness.

Archive counters come from the newest complete archive record in the bounded
tail, with its own UTC timestamp, and represent cumulative detector-recorded
values. IQ queue counters are recorded at that archive, not instantaneous
measurements. Live archive-writer backlog is not reported. Candidate counts
are not confirmed meteors. The process status can be active even when the
recorded health is stale or absent.

## Optional HTTP view

Configure the existing restricted LAN server with
`--live-status-file /path/to/provisioned/runtime/live-status.json`.
This explicitly enables only /live.html and /live-status.json. The latter is
bounded to 16 KiB, refuses linked files and uses no-store; the web process
does not read observation files. The standalone monitor polls every ten
seconds and clears displayed values if the request fails. Older but
available samples are marked stale. Newly generated report pages offer a
link to the monitor when the optional endpoint responds. Previously generated
HTML need not be regenerated: open /live.html directly.

Keep the endpoint on a trusted LAN; it has no authentication or TLS.
Use the same trusted station user (or appropriate group permissions) for the
sampler and server, since the atomic JSON file is private to the writer.

Example service and timer files under examples/systemd are **not installed**.
Adapt paths and user to the deployment, verify /run is tmpfs, and run a
one-shot test before enabling a timer. The example uses RuntimeDirectoryPreserve=yes
so the last sample remains accessible between one-shot invocations. It has
no dependency on restarting the detector. Timer scheduling at roughly
30-second intervals is provisional, pending Raspberry Pi load validation.
Keep the existing report-generation timer disabled until a consistent
observation-copy workflow is independently implemented and validated.

No scientific parameters, detector outputs, report schemas, archived
exposure calculation or classifier decisions change. Desktop tests establish
software behavior, not hardware performance, zero loss, or campaign validity.
