import unittest
from aegisub_ai.feedback import acoustic_evidence as a


class AcousticTests(unittest.TestCase):
    def setUp(self):
        self.s=a.SyntheticStore()
        self.p="a"*32
        self.other="b"*32

    def allow(self, name="transients", now=1, **kwargs):
        opts=dict(explicit=True,rights=True,scope=a.SCOPE,purpose=a.PURPOSE,destination="local_only")
        opts.update(kwargs)
        return self.s.opt_in(self.p,name,now,**opts)

    def capture(self, token=None, name="transients", **kwargs):
        opts=dict(token=token,start=2,now=3)
        opts.update(kwargs)
        return a.synthetic_generate(self.s,self.p,name,a.WINDOWS,**opts)

    def dep(self,key,name="transients",now=3,**kwargs):
        opts=dict(pairing_verified=True,source=a.source_receipt(name),track=0,frame_cs=a.FRAME_CS)
        opts.update(kwargs)
        return self.s.dependent(key,self.p,name,now,**opts)

    def test_off_zero_and_cleanup(self):
        for outcome in ("success","failure","cancel","crash"):
            x=self.capture(outcome=outcome)
            self.assertIsNone(x["capture"]["artifact"])
            self.assertEqual(x["temporary_bytes_after"],0)
            self.assertEqual(self.s.usage()["bytes"],0)
        self.assertFalse(self.s.eligible("missing",self.p,"transients",3))

    def test_pre_generate_explicit_scopes(self):
        for opts in (dict(explicit=False),dict(rights=False),dict(scope="timing"),
                     dict(purpose="train"),dict(destination="authorized_share"),dict(ttl=a.TTL_SECONDS+1)):
            self.assertIsNone(self.allow(**opts))
        token=self.allow(now=2)
        x=self.capture(token)
        self.assertEqual(x["capture"]["status"],"off-or-unapproved")

    def test_artifact_scope_pairing_and_replay(self):
        token=self.allow()
        x=self.capture(token)
        key=x["capture"]["artifact"]
        obj=self.s.read(key,self.p,"transients",3)
        self.assertEqual(obj["extractor"],a.EXTRACTOR)
        self.assertEqual(obj["clock"]["frame_cs"],2)
        self.assertEqual(obj["coverage"],[list(w) for w in a.WINDOWS])
        self.assertEqual(len(obj["rows"]),90)
        self.assertIsNone(self.s.read(key,self.other,"transients",3))
        self.assertIsNone(self.s.read(key,self.p,"steady",3))
        self.assertIsNone(self.dep(key,pairing_verified=False))
        self.assertIsNone(self.dep(key,source="wrong"))
        self.assertIsNone(self.dep(key,track=1))
        self.assertIsNone(self.dep(key,frame_cs=1))
        dep=self.dep(key)
        self.assertTrue(self.s.eligible(dep,self.p,"transients",3))
        self.assertFalse(self.s.eligible(dep,self.other,"transients",3))
        self.assertEqual(self.capture(token)["capture"]["status"],"off-or-unapproved")
        self.assertEqual(self.s.usage()["artifacts"],1)

    def test_no_support_sparse_or_quiet(self):
        for name in ("sparse","quiet"):
            self.s=a.SyntheticStore()
            key=self.capture(self.allow(name),name)["capture"]["artifact"]
            self.assertIsNotNone(self.s.read(key,self.p,name,3))
            self.assertIsNone(self.dep(key,name))

    def test_quota_independent_and_no_fallback(self):
        for limits in (dict(max_store_bytes=1),dict(max_project_bytes=1),dict(free_bytes=a.MIN_FREE_BYTES)):
            self.s=a.SyntheticStore(**limits)
            x=self.capture(self.allow())
            self.assertEqual(x["generation"],"success")
            self.assertEqual(x["capture"]["status"],"quota")
            self.assertEqual(x["temporary_bytes_after"],0)
            self.assertEqual(self.s.usage()["artifacts"],0)

    def test_invalid_window_limits(self):
        for ws in ((),((0,202),),((1,20),),((0,20),(10,30)),((0,602),),((0,2),)*5):
            self.s=a.SyntheticStore()
            r=self.s.capture(self.p,"transients",ws,token=self.allow(),start=2,now=3)
            self.assertEqual(r["status"],"invalid-coverage")
            self.assertEqual(self.s.usage()["bytes"],0)

    def test_crash_pending_and_cleanup(self):
        x=self.capture(self.allow(),outcome="crash")
        self.assertIsNone(x["capture"]["artifact"])
        self.assertEqual(x["temporary_bytes_after"],0)
        self.assertEqual(self.s.usage()["pending"],1)
        self.s.recover(4)
        self.assertEqual(self.s.usage()["bytes"],0)

    def test_failure_cancel_no_features(self):
        for outcome in ("failure","cancel"):
            self.s=a.SyntheticStore()
            x=self.capture(self.allow(),outcome=outcome)
            self.assertEqual(x["capture"]["status"],"generation-not-complete")
            self.assertEqual(x["temporary_bytes_after"],0)
            self.assertEqual(self.s.usage()["bytes"],0)

    def test_integrity_and_expiry(self):
        key=self.capture(self.allow(ttl=4))["capture"]["artifact"]
        dep=self.dep(key)
        self.assertTrue(self.s.eligible(dep,self.p,"transients",4))
        self.assertFalse(self.s.eligible(dep,self.p,"transients",5))
        self.s.recover(5)
        self.assertEqual(self.s.usage()["bytes"],0)
        self.assertEqual(self.s.usage()["dependencies"],0)
        self.s=a.SyntheticStore()
        key=self.capture(self.allow())["capture"]["artifact"]
        dep=self.dep(key)
        self.s.artifacts[key].body+=b" "
        self.assertFalse(self.s.eligible(dep,self.p,"transients",4))
        self.s.recover(4)
        self.assertEqual(self.s.usage()["artifacts"],0)

    def test_withdraw_and_confirmed_delete(self):
        token=self.allow()
        key=self.capture(token)["capture"]["artifact"]
        dep=self.dep(key)
        self.assertFalse(self.s.withdraw(token,self.other))
        self.assertFalse(self.s.delete(self.p))
        self.assertTrue(self.s.eligible(dep,self.p,"transients",3))
        self.assertTrue(self.s.withdraw(token,self.p))
        self.assertEqual(self.s.usage()["bytes"],0)
        self.assertFalse(self.s.eligible(dep,self.p,"transients",3))
        token=self.allow(now=4)
        key=self.capture(token,start=5,now=6)["capture"]["artifact"]
        self.assertTrue(self.s.delete(self.p,confirmed=True))
        self.assertIsNone(self.s.read(key,self.p,"transients",6))

    def test_reselection_and_real_input_rejected(self):
        self.assertIsNone(a.on_demand("transients",explicit_reselection=False,verified_source=a.source_receipt("transients"),track=0))
        self.assertIsNone(a.on_demand("transients",explicit_reselection=True,verified_source="wrong",track=0))
        self.assertEqual(len(a.on_demand("transients",explicit_reselection=True,verified_source=a.source_receipt("transients"),track=0)["rows"]),300)
        with self.assertRaises(ValueError):
            a.source_receipt("actual-media.wav")

    def test_actual_cleanup_terminal_dummy_bytes(self):
        # Existing backend entry point, isolated disposable nonmedia bytes.
        # Do not open a real project store, decoder or uploaded file.
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from aegisub_ai.backend.store import Store

        with TemporaryDirectory() as tmp:
            store=Store(Path(tmp) / "service")
            jobs={}
            for state in ("succeeded","failed","cancelled","running","queued"):
                job,path=store.allocate()
                store.enqueue(job,"subtitles",{"temporary_video":True,"media_file":"media.mp4"})
                dummy=path / "inputs" / "media.mp4"
                dummy.write_bytes(b"synthetic not video")
                with store.connect() as con:
                    con.execute("UPDATE jobs SET status=? WHERE id=?",(state,job))
                jobs[state]=(job,dummy)
            store.cleanup_videos()
            for state,(job,path) in jobs.items():
                with store.connect() as con:
                    row=con.execute("SELECT 1 FROM temporary_videos WHERE job_id=?",(job,)).fetchone()
                terminal=state in ("succeeded","failed","cancelled")
                self.assertEqual(path.exists(),not terminal)
                self.assertEqual(row is None,terminal)
                self.assertIsNotNone(store.get(job))
            self.assertFalse(list(Path(tmp).rglob("*.features")))

    def test_experiment(self):
        result=a.experiment()
        self.assertEqual(result["off"]["stored_bytes"],0)
        self.assertEqual(result["on-demand"]["stored_bytes"],0)
        self.assertEqual(result["off"]["matched"],0)
        self.assertGreater(result["on-demand"]["matched"],result["bounded"]["matched"])
        self.assertFalse(result["bounded"]["support_pass"])


if __name__=="__main__":
    unittest.main()
