"""Lifecycle registry and no-test-on-failed-validation tests."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from aegisub_ai.lyrics import v4_pipeline as p


class V4PipelineTests(unittest.TestCase):
    def test_lock_eligibility(self):
        self.assertTrue(p.lock_eligible({"validation_gate":True}))
        self.assertTrue(p.lock_eligible({"selection":{"eligible":True}}))
        self.assertFalse(p.lock_eligible({"eligible":False}))
        self.assertFalse(p.lock_eligible({"threshold":.3}))

    def test_atomic_registry_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/"state.json"
            p.atomic_json(f,{"state":"first"},exclusive=True)
            with self.assertRaises(FileExistsError):p.atomic_json(f,{"state":"second"},exclusive=True)
            self.assertEqual(p.read(f),{"state":"first"})
            p.atomic_json(f,{"state":"second"})
            self.assertEqual(p.read(f),{"state":"second"})

    def test_run_path_rejects_outside_and_reserved(self):
        with self.assertRaises(ValueError):p.run_path(p.PROJECT/"models")
        with self.assertRaises(ValueError):p.run_path(p.ROOT/"registry")
        self.assertEqual(p.run_path(p.ROOT/"sample").name,"sample")

    def test_rejected_validation_never_calls_test(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);run=root/"test-run";run.mkdir()
            (run/"model.pt").write_bytes(b"candidate")
            hashes={"model":p.sha256(run/"model.pt"),"manifest":"synthetic"}
            selection={"eligible":False}
            p.atomic_json(run/"validation.json",{"split":"validation","eligible":False,
                "diagnostic":False,"selection":selection,"calibrator":{},
                "hashes":hashes,"manifest":hashes["manifest"]})
            p.atomic_json(run/"locked.json",{"schema":1,"selected_on":"validation",
                "eligible":False,"diagnostic":False,"selection":selection,"model":{},
                "hashes":hashes,"validation":p.sha256(run/"validation.json")},exclusive=True)
            args=type("Args",(),{"diagnostic_failed_validation":False})()
            with patch.object(p,"ROOT",root),patch.object(p,"current_source_hashes",return_value=hashes),patch.object(p,"call") as call:
                p.evaluate(run,args)
                call.assert_not_called()
                self.assertEqual(p.read(p.registry_path(run))["stage"],"validation_rejected")


if __name__=="__main__":
    unittest.main()
