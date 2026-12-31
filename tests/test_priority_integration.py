"""Runtime compatibility tests for the optional phrase-end stage."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
import app

from aegisub_ai.v2.confidence import FEATURES, fit
from aegisub_ai.v2.quality import apply_quality
from aegisub_ai.v2.phrase_end import VERSION, DEFAULT
from aegisub_ai.v2.recovery import DEFAULT as RECOVERY
from aegisub_ai.checkpoints import sha256
from aegisub_ai.v2.automatic import automatic_project
from test_auto import scores,segment

TORCH=importlib.util.find_spec("torch") is not None


@unittest.skipUnless(TORCH,"requires torch")
class PhraseConfidenceIntegration(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root=Path(self.dir.name)
        self.vad=self.root/"vad.pt";self.vad.write_bytes(b"fixture")
        self.profile=self.root/"recovery.json"
        self.phrase=self.root/"phrase.json"
        self.old_conf=self.root/"old.json"
        self.new_conf=self.root/"new.json"
        self.z=scores()
        self.result=automatic_project(self.z,[segment("\u3042\u3044\u3046\u3048\u304a",.4,2.4)],1200,"off")
        self.result["onset_model"]={"status":"applied","mix":.75}
        self.binding=dict(timing="t",lyrics="l",duration="d",onset="o",vad="v")
        self.profile.write_text(json.dumps(dict(version="romaji-recovery-1",config=RECOVERY,
                                                binding=self.binding,enabled_by_default=True)))
        phrase_binding={**self.binding,"recovery":sha256(self.profile)}
        self.phrase.write_text(json.dumps(dict(version=VERSION,config=DEFAULT,binding=phrase_binding,
                                              validated=True)))
        rng=np.random.default_rng(99)
        X=rng.normal(size=(60,len(FEATURES)));y=(X[:,0]>0).astype(float)
        model=fit(X,y,.1)
        self.old_conf.write_text(json.dumps(dict(model,binding=self.binding)))
        self.new_conf.write_text(json.dumps(dict(model,binding={**phrase_binding,"phrase_end":sha256(self.phrase)})))

    def run_quality(self,enabled=True):
        p=np.zeros(len(self.z))
        line=self.result["lines"][0]
        # A short sustained tail beyond existing line, too short to trigger recovery.
        p[line["start"]//2:line["end"]//2+10]=1
        with patch("aegisub_ai.v2.vad.load_vad",return_value=(None,{})), \
             patch("aegisub_ai.v2.vad.probabilities",return_value=p), \
             patch("aegisub_ai.v2.quality.bindings",return_value=self.binding), \
             patch("aegisub_ai.v2.onset.load_detector",return_value=(None,{})), \
             patch("aegisub_ai.v2.onset.evidence",return_value=self.z[:,-2:]), \
             patch("aegisub_ai.v2.onset.fuse",return_value=self.z):
            return apply_quality(self.result,np.zeros((len(self.z),592)),self.z,None,None,None,None,None,"off",
                                 vad_path=self.vad,profile_path=self.profile,confidence_path=self.old_conf,
                                 phrase_path=self.phrase,phrase_confidence_path=self.new_conf,
                                 use_phrase_end=enabled)

    def test_phrase_recalibration_selected(self):
        new=self.run_quality()
        self.assertEqual(new["phrase_end"]["status"],"applied")
        self.assertEqual(new["confidence_model"]["sha256"],sha256(self.new_conf))
        self.assertEqual([(w["text"],w["start"]) for l in new["lines"] for w in l["words"]],
                         [(w["text"],w["start"]) for l in self.result["lines"] for w in l["words"]])

    def test_disable_phrase_restores_previous_calibration(self):
        old=self.run_quality(False)
        self.assertNotIn("phrase_end",old)
        self.assertEqual(old["confidence_model"]["sha256"],sha256(self.old_conf))

    def test_missing_new_confidence_never_uses_old_distribution(self):
        self.new_conf.unlink()
        result=self.run_quality()
        self.assertEqual(result["phrase_end"]["status"],"applied")
        self.assertEqual(result["confidence_model"]["status"],"unavailable_after_phrase_end")
        self.assertTrue(all("confidence" not in l for l in result["lines"]))

    def test_desktop_option_forwarding(self):
        client=TestClient(app.app,base_url="http://localhost")
        with patch("aegisub_ai.v2.automatic.run_auto",return_value=self.result) as call:
            r=client.post("/v2/auto",headers={"X-Aegisub":app.TOKEN},files={"media":("local.wav",b"x")},
                          data={"phrase_end":"false","timing_only":"true"})
        self.assertEqual(r.status_code,200)
        self.assertFalse(call.call_args.kwargs["use_phrase_end"])


if __name__=="__main__":
    unittest.main()
