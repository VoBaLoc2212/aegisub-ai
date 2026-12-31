"""Supplied-lyrics fusion safeguards and immutable lyric/anchor behavior."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch

from aegisub_ai.ass import references
from aegisub_ai.checkpoints import sha256
from aegisub_ai.v2.align import project, within_lines
from aegisub_ai.v2.manual_fusion import BINDINGS, DEPLOYED_CONFIG, align_supplied, apply_installed
from aegisub_ai.v2.manual_fusion_eval import gate
from test_v2 import fake


class ManualFusionTests(unittest.TestCase):
    def test_deployment_bindings_match_existing_release(self):
        lock=json.loads(Path("setup-assets.json").read_text(encoding="utf8"))
        self.assertEqual(BINDINGS,{"timing":lock["models"]["romaji-v2.pt"]["sha256"],
                         "duration":lock["models"]["romaji-duration.json"]["sha256"],
                         "onset":lock["models"]["romaji-onset.pt"]["sha256"]})
        self.assertEqual(DEPLOYED_CONFIG,(.75,1.6,4.,0.))

    def test_unit_evidence_never_changes_text_and_unknown_unit_falls_back(self):
        z=fake();rows=[[" ka","na"]]
        profile={"version":"duration-1","table":{"0":[0.]*6,"1":[0.]*6}}
        # Only known token 'ka' has a lexical column. OOV 'na' is unchanged.
        scores=np.zeros((len(z),1),np.float32)
        a=align_supplied(z,rows,200,"off",(.0,1.,0.,.08),profile,acoustic=(scores,{"ka":0}))
        b=project(z,rows,200,"off")
        self.assertEqual(a,b)
        self.assertEqual([w["text"] for w in a["lines"][0]["words"]],rows[0])

    def test_fixed_windows_preserved(self):
        z=fake();rows=[["ka","na"]];window=[(3,155)]
        from aegisub_ai.v2.duration import Prior
        profile={"version":"duration-1","table":{"0":[-4,-3,-2,-1,-.5,-.25],"1":[-4,-3,-2,-1,-.5,-.25]}}
        r=within_lines(z,rows,200,window,"kf",prior=Prior(profile,4),onset_scale=1.6)
        self.assertEqual(references(r["ass"]),window)
        self.assertEqual([w["text"] for w in r["lines"][0]["words"]],rows[0])
        self.assertTrue(all(3<=w["start"]<w["end"]<=155 for w in r["lines"][0]["words"]))

    def test_unavailable_and_incompatible_binding_do_not_extract(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);timing=root/"timing.pt";duration=root/"duration.json";onset=root/"onset.pt"
            with patch("aegisub_ai.lyrics.encoder.frontend") as encoder:
                result,info=apply_installed(fake(),None,None,[["ka","na"]],200,"off",timing,duration_path=duration,onset_path=onset)
                self.assertIsNone(result);self.assertEqual(info["status"],"unavailable")
                for p in (timing,duration,onset):p.write_bytes(b"test")
                result,info=apply_installed(fake(),None,None,[["ka","na"]],200,"off",timing,duration_path=duration,onset_path=onset)
                self.assertIsNone(result);self.assertEqual(info["status"],"incompatible")
                encoder.assert_not_called()

    def test_bound_model_applies_and_extraction_failure_falls_back(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);timing=root/"timing.pt";duration=root/"duration.json";onset=root/"onset.pt"
            timing.write_bytes(b"timing");onset.write_bytes(b"onset")
            duration.write_text(json.dumps({"version":"duration-1","table":{"0":[0.]*6,"1":[0.]*6}}))
            files={"timing":timing,"duration":duration,"onset":onset}
            binding={k:sha256(p) for k,p in files.items()}
            z=fake();base=np.zeros((len(z),592),np.float32)
            with patch("aegisub_ai.v2.manual_fusion.BINDINGS",binding), \
                 patch("aegisub_ai.v2.onset.load_detector",return_value=(object(),{"duration_sha256":binding["duration"]})), \
                 patch("aegisub_ai.lyrics.encoder.frontend",return_value=object()) as encoder, \
                 patch("aegisub_ai.lyrics.encoder.features",return_value=torch.zeros((len(z),768))), \
                 patch("aegisub_ai.v2.onset.evidence",return_value=z[:,-2:]):
                result,info=apply_installed(z,base,None,[["ka","na"]],200,"off",timing,
                                            [(3,155)],"cpu",duration_path=duration,onset_path=onset)
                self.assertEqual(info["status"],"applied");self.assertTrue(info["anchored"])
                self.assertEqual(references(result["ass"]),[(3,155)])
                encoder.side_effect=RuntimeError("extractor unavailable")
                result,info=apply_installed(z,base,None,[["ka","na"]],200,"off",timing,
                                            duration_path=duration,onset_path=onset)
                self.assertIsNone(result);self.assertEqual(info,{"status":"fallback","reason":"RuntimeError"})


if __name__=="__main__":
    unittest.main()
