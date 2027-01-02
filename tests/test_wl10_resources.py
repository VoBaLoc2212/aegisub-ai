"""Synthetic WL10 tests; only explicit temporary owned files are touched."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest

from aegisub_ai.v2.wl10_resources import (
    PHASES, REPETITIONS, TELEMETRY, TrialClock, compare, digest, disk_snapshot,
    register, rules,
)


ROOT = Path(__file__).resolve().parents[1]
ENV = dict(hardware="synthetic", os="synthetic", device="cpu", precision="fp32",
           software="fixture", model_lineage="stable", settings="fixed",
           sampling_interval_ms=100)


def snapshot(n):
    return dict(logical=n, identity_unique=n, unknown_identity=0, file_count=int(n > 0))


ARTIFACTS = {"baseline":"synthetic-stable", "candidate":"synthetic-candidate"}


def trials(manifest, wall=100, arm="baseline"):
    return [
        dict(track=t, mode=m, rep=i, duration_ns=d, environment_digest=digest(ENV),
             artifact_receipt=ARTIFACTS[arm], status="ok", wall_ns=wall, phase_ns={p: 1 for p in PHASES},
             telemetry={k: None for k in TELEMETRY},
             disk=dict(before=snapshot(10), peak=snapshot(20), after=snapshot(10),
                       explained_retained_bytes=0), raw_retained_bytes=0)
        for t,d in manifest["population"].items()
        for m,count in REPETITIONS.items() for i in range(count)
    ]


class ResourceProtocolTests(unittest.TestCase):
    def setUp(self):
        self.manifest = register(ENV, [dict(track="synthetic-a", duration_ns=1000),
                                       dict(track="synthetic-b", duration_ns=2000)], ARTIFACTS)

    def test_exact_threshold_and_public_aggregate(self):
        b, c = trials(self.manifest), trials(self.manifest, 125, "candidate")
        r = compare(self.manifest, b, c)
        self.assertEqual(r["runtime_gate"], "pass")
        self.assertEqual(r["paired"]["warm"]["median_ratio"], [5,4])
        self.assertEqual(r["baseline"]["wall_ns"]["warm"]["count"], 6)
        self.assertEqual(r["baseline"]["wall_ns"]["cold"]["count"], 4)
        self.assertEqual(r["duration_ns"]["median"], 1500)
        self.assertEqual(r["storage_gate"], "pass")
        self.assertFalse(r["resource_recommendation_eligible"])
        self.assertNotIn("synthetic-a", json.dumps(r))
        self.assertEqual(r["candidate"]["telemetry"]["gpu_peak_allocated_bytes"]["count"], 0)
        self.assertIsNone(r["candidate"]["telemetry"]["gpu_peak_allocated_bytes"]["p90"])
        for t in c:
            if t["mode"] == "cold":
                t["wall_ns"] = 126
        self.assertEqual(compare(self.manifest, b, c)["runtime_gate"], "fail")

    def test_pairing_not_ratio_of_pooled_totals(self):
        b, c = trials(self.manifest), trials(self.manifest, arm="candidate")
        for row in b + c:
            if row["track"] == "synthetic-a":
                row["wall_ns"] *= 100
        for row in c:
            if row["track"] == "synthetic-b":
                row["wall_ns"] = 200
        self.assertEqual(compare(self.manifest,b,c)["paired"]["warm"]["median_ratio"],[3,2])
        self.assertEqual(compare(self.manifest,b,c)["runtime_gate"],"fail")

    def test_failure_cancellation_timeout_and_missing_stay_visible(self):
        b, c = trials(self.manifest), trials(self.manifest, arm="candidate")
        for row,status in zip(c, ("failed","cancelled","timeout","invalid")):
            row.update(status=status,wall_ns=None)
        c.pop()
        r=compare(self.manifest,b,c)
        self.assertEqual(r["runtime_gate"],"unavailable")
        self.assertEqual(r["candidate"]["missing"],1)
        for status in ("failed","cancelled","timeout","invalid"):
            self.assertEqual(r["candidate"]["statuses"][status],1)
        self.assertFalse(r["resource_recommendation_eligible"])

    def test_manifest_and_trials_reject_mismatch(self):
        b, c = trials(self.manifest), trials(self.manifest, arm="candidate")
        for key,val in (("duration_ns",999),("rep",99),("environment_digest","bad"),("artifact_receipt","bad")):
            bad=deepcopy(c); bad[0][key]=val
            with self.assertRaises(ValueError): compare(self.manifest,b,bad)
        with self.assertRaises(ValueError): compare(self.manifest,b,c+c[:1])
        bad=deepcopy(self.manifest); bad["rules_digest"]="bad"
        with self.assertRaises(ValueError): compare(bad,b,c)
        reordered=register(ENV,[dict(track=t,duration_ns=d) for t,d in reversed(list(self.manifest["population"].items()))], ARTIFACTS)
        self.assertEqual(digest(reordered),digest(self.manifest))
        self.assertEqual(digest(rules()),self.manifest["rules_digest"])
        bad=deepcopy(self.manifest); bad["population"]["synthetic-a"]=999
        with self.assertRaisesRegex(ValueError,"modified registration"): compare(bad,b,c)
        pinned="241bf0da715a82872187354b97b2e6fa6af39f239fc7ed61c0f41d0f888f6e30"
        self.assertEqual(digest(rules()),pinned)
        self.assertIn(pinned,(ROOT/"docs"/"WL10_RESOURCE_PROTOCOL.md").read_text(encoding="utf8"))
        schema=json.loads((ROOT/"docs"/"wl10-resource-v1.schema.json").read_text(encoding="utf8"))
        report=compare(self.manifest,b,c)
        self.assertEqual(set(schema["required"]),set(report))
        self.assertEqual(set(schema["$defs"]["arm"]["required"]),set(report["baseline"]))

    def test_storage_missing_growth_retention(self):
        b,c=trials(self.manifest),trials(self.manifest, arm="candidate")
        c[0]["disk"]["after"]=snapshot(12)
        c[1]["raw_retained_bytes"]=1
        c[2]["disk"]["peak"]=None
        r=compare(self.manifest,b,c)
        self.assertEqual(r["storage_gate"],"blocked")
        self.assertEqual(r["candidate"]["storage"]["violations"],2)
        self.assertEqual(r["candidate"]["storage"]["unknown"],1)

    def test_hardlink_and_owned_cleanup_for_each_outcome(self):
        output=ROOT/"outputs"; output.mkdir(exist_ok=True)
        # The test owns only the files created under its own temporary root.
        for outcome in ("ok","failed","cancelled"):
            with tempfile.TemporaryDirectory(dir=output) as tmp:
                p=Path(tmp); names=["source","temp","link"]
                (p/"source").write_bytes(b"fixture")
                before=disk_snapshot(p,names)
                try:
                    (p/"temp").write_bytes(b"x"*20)
                    try:
                        os.link(p/"temp",p/"link")
                    except OSError:
                        self.skipTest("hardlinks unavailable on fixture filesystem")
                    peak=disk_snapshot(p,names)
                    self.assertEqual(peak["logical"]-before["logical"],40)
                    self.assertEqual(peak["identity_unique"]-before["identity_unique"],20)
                    if outcome != "ok":
                        raise RuntimeError(outcome)
                except RuntimeError:
                    pass
                finally:
                    for name in ("link","temp"):
                        (p/name).unlink(missing_ok=True)
                self.assertEqual(disk_snapshot(p,names),before)
                with self.assertRaises(ValueError): disk_snapshot(p,["../escape"])
                with self.assertRaises(ValueError): disk_snapshot(p,["source","source"])

    def test_clock_nonoverlap_and_partial_receipt(self):
        times=iter([0,10,20,30,40]); c=TrialClock(lambda:next(times))
        c.begin("upload")
        with self.assertRaises(ValueError): c.begin("decode")
        c.end()
        c.begin("decode")
        receipt=c.receipt()
        self.assertEqual(receipt["wall_ns"],40)
        self.assertEqual(receipt["phase_ns"]["upload"],10)
        self.assertIsNone(receipt["phase_ns"]["decode"])


if __name__ == "__main__":
    unittest.main()
