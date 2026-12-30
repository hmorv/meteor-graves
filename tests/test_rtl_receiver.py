"""Hardware-free tests of the recorder-facing experimental RTL path."""
import datetime as dt
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
import sys
import signal

import numpy as np

import detector
from acquisition import AcquisitionError
from rtl_receiver import RTLReceiver
from rtl_conditioning import DECIMATION, INPUT_RATE, OUTPUT_RATE, FILTER_LENGTH
from rtlsdr_backend import RawBlock
from tests.test_rtlsdr_backend import FakeAsync
from experimental_session import is_experimental_test
import daily_report
import status
import campaign_report
import review
from audit_rtl_test import audit, endurance_duration


def configuration(**kwargs):
    return dict(detector.DEFAULTS, receiver="rtlsdr", sample_rate=OUTPUT_RATE,
                queue_capacity_blocks=16, rtl={"library": "/test/library.so", "serial": "00000002"},
                min_free_gib=0, archive_s=.4, warmup_s=.1, **kwargs)


def health(path):
    return [json.loads(line) for line in (path/"health.jsonl").read_text().splitlines()]


class ConfigTests(unittest.TestCase):
    def test_old_defaults_are_exact_and_rtl_has_separate_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"config.json"
            self.assertEqual(detector.load_config(p), detector.DEFAULTS)
            p.write_text(json.dumps({"receiver": "rtlsdr", "rtl": {"library": "lib.so", "serial": "001"}}))
            c = detector.load_config(p)
            self.assertEqual(c["receiver"], "rtlsdr")
            self.assertEqual(c["sample_rate"], OUTPUT_RATE)
            self.assertEqual(c["queue_capacity_blocks"], 16)
            self.assertEqual(c["rtl"]["serial"], "001")

    def test_strict_rtl_configuration(self):
        c = configuration()
        detector.validate_config(c)
        for changes in ({"receiver":"other"}, {"receiver":"airspyhf"},
                        {"rtl":{}}, {"rtl":{"library":"lib", "serial":"", "gain_tenths_db": 280}},
                        {"rtl":{"library":"lib", "serial":"01", "gain_tenths_db": True}},
                        {"rtl":{"library":"lib", "serial":"01", "unexpected": 1}},
                        {"sample_rate": INPUT_RATE}, {"center_hz":143050000},
                        {"gain_mode":"auto"}, {"preamp":1}, {"queue_capacity_blocks":512},
                        {"half_band_hz":40000}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                detector.validate_config(dict(c, **changes))

    def test_cli_opt_in_and_output_isolation_before_hardware(self):
        c = configuration()
        for flags in ([], ["--rtl-test"], ["--rtl-test","--seconds","70","--out","rtl-test-data"],
                      ["--rtl-test","--seconds","10","--out","./data"],
                      ["--rtl-test","--seconds","10","--out","rtl-test-data","--simulate"]):
            with self.subTest(flags=flags), patch("detector.load_config",return_value=c),                     patch("rtl_receiver.NativeRTL") as native, patch.object(sys,"argv",["detector.py",*flags]),                     self.assertRaises(SystemExit) as exc:
                detector.main()
            self.assertEqual(exc.exception.code, 2)
            native.assert_not_called()


    def test_endurance_cli_guards_before_hardware(self):
        base = ["--rtl-test", "--rtl-endurance-test", "--async-writes",
                "--seconds", "21600", "--out", "rtl-endurance-test-data"]
        invalid = [
            base[:4] + [n] + base[5:] for n in ("0", "60", "21601", "nan", "inf")
        ] + [
            [flag for flag in base if flag != f]
            for f in ("--rtl-test", "--async-writes", "--rtl-endurance-test")
        ] + [
            base[:-1] + ["rtl-test-data"],
            base + ["--probe"],
            base + ["--simulate"],
            base + ["--profile-writes"],
        ]
        for flags in invalid:
            with self.subTest(flags=flags), patch("detector.load_config", return_value=configuration()), \
                    patch("rtl_receiver.NativeRTL") as native, patch.object(sys, "argv", ["detector.py", *flags]), \
                    self.assertRaises(SystemExit) as exc:
                detector.main()
            self.assertEqual(exc.exception.code, 2)
            native.assert_not_called()
        with patch("detector.load_config", return_value=detector.DEFAULTS), \
                patch("detector.Airspy") as airspy, \
                patch.object(sys, "argv", ["detector.py", "--rtl-endurance-test"]), \
                self.assertRaises(SystemExit) as exc:
            detector.main()
        self.assertEqual(exc.exception.code, 2)
        airspy.assert_not_called()

    def test_endurance_valid_bounds_reach_receiver(self):
        for seconds in ("61", "1800", "1801", "21600"):
            argv = ["detector.py", "--rtl-test", "--rtl-endurance-test", "--async-writes",
                    "--seconds", seconds, "--out", "rtl-endurance-test-data"]
            with self.subTest(seconds=seconds), patch("detector.load_config", return_value=configuration()), \
                    patch("rtl_receiver.RTLReceiver", side_effect=RuntimeError("test sentinel")) as receiver, \
                    patch.object(sys, "argv", argv), patch.object(signal, "signal"), \
                    self.assertRaisesRegex(RuntimeError, "test sentinel"):
                detector.main()
            receiver.assert_called_once()


class EnduranceAuditTests(unittest.TestCase):
    def setUp(self):
        self.mode = dict(schema_version=1, maximum_seconds=1800, requested_seconds=1800.0)
        self.meta = dict(source=dict(rtl_endurance_test=self.mode),
                         archive_writer=dict(mode="async_experimental"))
        self.marker = dict(type="rtl_endurance_duration_reached", requested_seconds=1800.0,
                           elapsed_seconds=1800.06)
        self.n = 1800 * INPUT_RATE

    def test_nominal_duration_audit(self):
        result = endurance_duration(self.meta, [self.marker], self.n)
        self.assertEqual(result["nominal_native_seconds"], 1800)
        self.assertEqual(result["nominal_duration_tolerance_seconds"], 1.8)
        self.assertEqual(result["duration_limit_elapsed_seconds"], 1800.06)
        self.assertIsNone(endurance_duration({"source": {}}, [], self.n))

    def test_six_hour_duration_and_backward_compatible_metadata(self):
        for requested in (61, 1800, 1801, 21600):
            mode = dict(self.mode, maximum_seconds=21600, requested_seconds=requested)
            meta = dict(self.meta, source={"rtl_endurance_test": mode})
            marker = dict(self.marker, requested_seconds=requested,
                          elapsed_seconds=requested + .06)
            result = endurance_duration(meta, [marker], requested * INPUT_RATE)
            self.assertEqual(result["nominal_native_seconds"], requested)
            self.assertEqual(result["nominal_duration_tolerance_seconds"],
                             max(.5, requested * .001))
        mode = dict(self.mode, maximum_seconds=21600, requested_seconds=21600)
        meta = dict(self.meta, source={"rtl_endurance_test": mode})
        marker = dict(self.marker, requested_seconds=21600, elapsed_seconds=21600.06)
        with self.assertRaisesRegex(ValueError, "nominal native duration"):
            endurance_duration(meta, [marker], (21600-22)*INPUT_RATE)
        with self.assertRaisesRegex(ValueError, "Invalid requested endurance duration"):
            endurance_duration(dict(meta, source={"rtl_endurance_test":
                               dict(mode, maximum_seconds=1800)}),
                               [marker], 21600*INPUT_RATE)

    def test_invalid_duration_evidence(self):
        for records, n in (
            ([], self.n), ([self.marker, self.marker], self.n),
            ([dict(self.marker, requested_seconds=61)], self.n),
            ([dict(self.marker, elapsed_seconds=1799.99)], self.n),
            ([dict(self.marker, elapsed_seconds=1802.01)], self.n),
            ([dict(self.marker, elapsed_seconds=float("nan"))], self.n),
            ([self.marker], self.n - 2*INPUT_RATE),
            ([self.marker], self.n + 2*INPUT_RATE),
        ):
            with self.subTest(records=records, n=n), self.assertRaises(ValueError):
                endurance_duration(self.meta, records, n)
        for mode in (None, dict(self.mode, schema_version=True), dict(self.mode, maximum_seconds=3600),
                     dict(self.mode, requested_seconds=60), dict(self.mode, requested_seconds=1801)):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                endurance_duration(dict(self.meta, source={"rtl_endurance_test": mode}), [self.marker], self.n)
        with self.assertRaises(ValueError):
            endurance_duration({"source": {}}, [self.marker], self.n)
        with self.assertRaises(ValueError):
            endurance_duration({"source": self.meta["source"]}, [self.marker], self.n)


class ReceiverTests(unittest.TestCase):
    def test_conditioned_timestamps_native_accounting_and_controlled_stop(self):
        native = FakeAsync(behavior="poststop")
        r = RTLReceiver(configuration(),native=native)
        count = 0

        def stop():
            return count >= 1

        for b in r.blocks(stop):
            count += 1
            self.assertIsNone(b.controller_dropped_samples)
            self.assertEqual(b.samples.dtype,np.complex64)
            s = r.snapshot()
            t = s["native_transport"]
            offset = s["effective_end_offset_min_s"]
            self.assertAlmostEqual(b.wall_stamp,t["first_accepted_callback_wall_unix_s"]+offset,places=7)
            self.assertAlmostEqual(b.monotonic_stamp,t["first_accepted_callback_monotonic_s"]+offset,places=7)
            self.assertEqual(len(b.samples),(65536-FILTER_LENGTH)//DECIMATION+1)
        r.close()
        s = r.snapshot()
        self.assertEqual(count,1)
        self.assertEqual(s["conditioning_native_samples"],65536)
        self.assertIsNone(s["pending_samples"])
        self.assertEqual(s["pending_native_samples"],0)
        self.assertEqual(s["native_transport"]["post_stop_unaccepted_native_samples"],65536)
        self.assertEqual(native.closed,1)

    def test_observed_transport_failure_never_supplies_false_zero(self):
        native = FakeAsync(behavior="short")
        r = RTLReceiver(configuration(),native=native)
        with self.assertRaises(AcquisitionError) as exc:
            next(r.blocks())
        r.stop()
        r.close()
        self.assertIs(exc.exception,r.error)
        self.assertEqual(r.error.reason,"malformed_callback")
        self.assertIsNone(r.error.controller_reported_samples)
        self.assertIsNone(r.error.internal_discarded_samples)
        self.assertTrue(r.error.loss_unknown)
        self.assertGreater(r.snapshot()["native_transport"]["rejected_native_samples"],0)

    def test_wall_clock_step_aborts_without_conditioning_new_block(self):
        native=FakeAsync()
        r=RTLReceiver(configuration(),native=native)
        raw=bytes([128])*131072
        r._condition(RawBlock(raw,1000,10,65536))
        with self.assertRaises(AcquisitionError) as e:
            r._condition(RawBlock(raw,1002,10.06,131072))
        self.assertEqual(e.exception.reason,"clock_discontinuity")
        self.assertEqual(r.native_processed,65536)
        r.stop()
        r.close()

    def test_cannot_pass_null_loss_to_airspy(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=dict(detector.DEFAULTS,min_free_gib=0)
            r=detector.Recorder(c,OUTPUT_RATE,tmp,simulation=True)
            with self.assertRaisesRegex(ValueError,"experimental RTL"):
                r.feed(np.empty(0,np.complex64),1,None)
            r.close()


class MainTests(unittest.TestCase):
    def run_main(self, root, native, async_writes=False):
        c=configuration()
        argv=["detector.py","--rtl-test","--seconds","1","--out",str(root)]
        if async_writes:
            argv.append("--async-writes")
        with patch("detector.load_config",return_value=c), patch("rtl_receiver.NativeRTL",return_value=native),                 patch.object(sys,"argv",argv), patch.object(signal,"signal"),                 patch("detector.Airspy") as airspy:
            detector.main()
            airspy.assert_not_called()
        return next(root.iterdir())

    def test_sync_and_async_test_sessions_npz_and_scientific_quarantine(self):
        for async_writes in (False,True):
            with self.subTest(async_writes=async_writes), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)/"rtl-test-data"
                path=self.run_main(root,FakeAsync(interval=.11),async_writes)
                meta=json.loads((path/"session.json").read_text())
                self.assertTrue(path.name.endswith("_RTL_TEST"))
                self.assertFalse(meta["simulation"])
                self.assertTrue(meta["experimental_test"])
                self.assertFalse(meta["scientific_admission"])
                self.assertEqual(meta["version"],detector.RTL_TEST_VERSION)
                self.assertEqual(meta["sample_rate"],192000)
                self.assertEqual(meta["fft_size"],16384)
                self.assertEqual(meta["hop_samples"],4096)
                records=health(path)
                self.assertEqual(records[0]["type"],"start")
                stop=records[-1]
                self.assertEqual(stop["type"],"stop")
                self.assertEqual(stop["reason"],"duration_limit")
                for r in records:
                    self.assertFalse(r["scientific_admission"])
                    self.assertFalse(r["controller_loss_counter_supported"])
                    if r["type"] in ("archive","stop"):
                        self.assertIsNone(r["lost_samples"])
                        self.assertIsNone(r["controller_reported_lost_samples"])
                        self.assertIsNone(r["internal_discarded_samples"])
                q=stop["queue"]
                native=q["native_transport"]
                self.assertTrue(native["read_returned"])
                self.assertEqual(native["native_read_rc"],0)
                self.assertEqual(native["native_cancel_rc"],0)
                self.assertEqual(native["pending_native_samples"],0)
                self.assertEqual(native["rejected_native_samples"],0)
                self.assertEqual(q["conditioning_native_samples"],native["accepted_native_samples"])
                self.assertEqual(q["conditioned_output_samples"],(native["accepted_native_samples"]-FILTER_LENGTH)//DECIMATION+1)
                if async_writes:
                    self.assertEqual(stop["async_archive"]["writer"]["state"],"closed")
                    self.assertEqual(stop["async_archive"]["writer"]["failed"],0)
                times=[]
                for p in sorted((path/"spectra").glob("*.npz")):
                    with np.load(p,allow_pickle=False) as a:
                        times.extend(a["utc_unix"])
                        self.assertEqual(a["power_db_x10"].shape[0],len(a["utc_unix"]))
                        self.assertTrue(np.all(a["segment"]==0))
                self.assertGreater(len(times),0)
                np.testing.assert_allclose(np.diff(times),meta["hop_s"],atol=1e-6,rtol=0)
                expected=(q["conditioned_output_samples"]-meta["fft_size"])//meta["hop_samples"]+1
                self.assertEqual(len(times),expected)
                audited=audit(path)
                self.assertEqual(audited["status"],"rtl_test_integrity_ok")
                self.assertNotIn("endurance", audited)
                self.assertNotIn("rtl_endurance_test", meta["source"])
                self.assertEqual(audited["frames"],len(times))
                self.assertIsNone(audited["controller_reported_lost_native_samples"])
                first_stamp=native["first_accepted_callback_wall_unix_s"]
                first_expected=first_stamp-(native["native_buffer_bytes"]//2-54)/INPUT_RATE+meta["fft_size"]/2/OUTPUT_RATE
                self.assertAlmostEqual(times[0],first_expected,places=5)
                self.assertTrue(is_experimental_test(path,meta))
                date=dt.datetime.fromisoformat(meta["utc_created"].replace("Z","+00:00")).date()
                report=daily_report.build_report(root,date)
                self.assertEqual(report["sessions"],[])
                self.assertTrue(any("excluded experimental test" in w for w in report["warnings"]))
                self.assertIsNone(status.session_status(path,dt.datetime.now(dt.timezone.utc),120))
                with self.assertRaises(ValueError):
                    campaign_report.inspect_session(path)
                with self.assertRaises(ValueError):
                    review.review(path)
                # The read-only audit refuses silently fabricated loss counts.
                records[-1]["controller_reported_lost_samples"]=0
                (path/"health.jsonl").write_text("".join(json.dumps(r)+"\n" for r in records))
                with self.assertRaisesRegex(ValueError,"not null"):
                    audit(path)

    def test_endurance_marker_and_quarantine_with_mocked_timer(self):
        # Accelerate only the recorder's duration clock. The deliberately
        # short native prefix must fail the real duration audit.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/"rtl-endurance-test-data"
            argv = ["detector.py", "--rtl-test", "--rtl-endurance-test", "--async-writes",
                    "--seconds", "61", "--out", str(root)]
            clock = SimpleNamespace(monotonic=Mock(side_effect=[100.0, 100.1, 161.0]),
                                    perf_counter=time.perf_counter)
            with patch("detector.load_config", return_value=configuration()), \
                    patch("rtl_receiver.NativeRTL", return_value=FakeAsync(interval=.11)), \
                    patch.object(sys, "argv", argv), patch.object(signal, "signal"), \
                    patch.object(detector, "time", clock):
                detector.main()
            path = next(root.iterdir())
            meta = json.loads((path/"session.json").read_text())
            self.assertTrue(path.name.endswith("_RTL_TEST"))
            self.assertTrue(meta["experimental_test"])
            self.assertFalse(meta["scientific_admission"])
            self.assertEqual(meta["source"]["rtl_endurance_test"],
                             dict(schema_version=1, requested_seconds=61.0, maximum_seconds=21600))
            records = health(path)
            markers = [r for r in records if r["type"] == "rtl_endurance_duration_reached"]
            self.assertEqual(len(markers), 1)
            self.assertEqual(markers[0]["elapsed_seconds"], 61.0)
            self.assertEqual(records[-1]["reason"], "duration_limit")
            with self.assertRaisesRegex(ValueError, "nominal native duration"):
                audit(path)
            # Exercise the extra metrics on the real mock-native archive,
            # bypassing only the physical duration plausibility check.
            with patch("audit_rtl_test.endurance_duration", return_value={"requested_seconds": 61}):
                audited = audit(path)
            self.assertFalse(audited["scientific_admission"])
            self.assertEqual(audited["endurance"]["writer_peak_jobs"], 1)
            self.assertLessEqual(audited["endurance"]["archive_sampled_queue_depth_max"], 16)
            self.assertIn("max_callback_grid_residual_s", audited["endurance"])

    def test_failed_live_session_stays_test_only_and_raw_rejection_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"rtl-test-data"
            native=FakeAsync(behavior="short")
            with self.assertRaises(AcquisitionError):
                self.run_main(root,native)
            path=next(root.iterdir())
            records=health(path)
            failure=next(r for r in records if r["type"]=="acquisition_loss")
            self.assertTrue(failure["unknown_loss"])
            self.assertIsNone(failure["controller_reported_samples"])
            self.assertIsNone(failure["internal_discarded_samples"])
            stop=records[-1]
            self.assertEqual(stop["reason"],"error")
            self.assertGreater(stop["queue"]["native_transport"]["rejected_native_samples"],0)
            self.assertEqual(native.closed,1)
