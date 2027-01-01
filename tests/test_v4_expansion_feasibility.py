import unittest

from aegisub_ai.lyrics import v4_expansion_feasibility as audit


def proposal(ass="synthetic.ass",media="synthetic.mp4",status="distinct candidate needs independent sync",**extra):
    return dict(ass=ass,media=media,status=status,**extra)


def sync_row(ass,media,status,lag=0):
    return proposal(ass,media,status,sync_base={"lag_ms":lag},sync_small={"lag_ms":lag})


def timing_fixture(**kwargs):
    b=dict(lag_ms=120,strength=.48,nearby=.42)
    row=dict(sync_base=b.copy(),sync_small=b.copy(),
             anchors=[[{"lag_ms":160} for _ in range(3)] for _ in range(2)],
             lines=5,units=75)
    row.update(kwargs)
    return row


class ExpansionFeasibilityTests(unittest.TestCase):
    def test_alias_duplicates_unicode_and_case(self):
        first=proposal("synthetic é.ASS","folder/song.mp4")
        second=proposal("synthetic e\u0301.ass","FOLDER\\SONG.MP4")
        with self.assertRaises(ValueError):
            audit.unique([first,second],audit.pairkey)
        self.assertNotEqual(audit.pairkey(first),audit.pairkey(proposal(
            "synthetic é.ass","other/song.mp4")))

    def test_media_path_is_historical_key_only(self):
        for bad in ("G:/external/source.mp4","../source.mp4","folder/../../source.mp4"):
            with self.assertRaises(ValueError):
                audit.relmedia(bad)

    def test_prior_dispositions_and_shifted_recording(self):
        a=proposal("a.ass","a.mp4")
        b=proposal("b.ass","b.mp4")
        c=proposal("c.ass","c.mp4","heldout lyric-group collision")
        e=proposal("e.ass","e.mp4","near-duplicate recording")
        sync=[sync_row("a.ass","a.mp4","sync review; exclude timing",140),
              sync_row("b.ass","b.mp4","timing candidate passed sync; requires final provenance review")]
        final=[dict(ass="b.ass",media="b.mp4",
                    comparisons=[{"windows":[{"corr":.95,"offset_s":.3} for _ in range(5)]}])]
        report=audit.prior_screen([a,b,c,e],sync,final)
        self.assertEqual(report["proposals"],4)
        self.assertEqual(report["verified_new_pairs"],0)
        self.assertEqual(report["dispositions"]["timing_outside_gate"],1)
        self.assertEqual(report["dispositions"]["sync_pass_but_duplicate"],1)
        self.assertEqual(report["dispositions"]["heldout_collision"],1)
        with self.assertRaises(ValueError):
            audit.prior_screen([a,b,c,e],sync[:-1],final)

    def test_false_duplicate_or_incomplete_shift_evidence_rejected(self):
        first=[proposal()]
        sync=[sync_row("synthetic.ass","synthetic.mp4",
                       "timing candidate passed sync; requires final provenance review")]
        final=[dict(ass="synthetic.ass",media="synthetic.mp4",
                    comparisons=[{"windows":[{"corr":.95,"offset_s":i*.1} for i in range(5)]}])]
        with self.assertRaises(ValueError):
            audit.prior_screen(first,sync,final)
        with self.assertRaises(ValueError):
            audit.prior_screen(first,[sync_row("synthetic.ass","synthetic.mp4",
                       "sync review; exclude timing",120)],[])

    def test_timing_gate_exact_thresholds_and_regional_drift(self):
        self.assertTrue(audit.timing_ok(timing_fixture()))
        row=timing_fixture()
        row["sync_small"]["lag_ms"]=121
        self.assertFalse(audit.timing_ok(row))
        row=timing_fixture()
        row["anchors"][0][1]["lag_ms"]=-161
        self.assertFalse(audit.timing_ok(row))
        row=timing_fixture()
        row["anchors"][1].pop()
        self.assertFalse(audit.timing_ok(row))

    def test_owner_existing_group_and_exact_staging_binding(self):
        mapping=[["synthetic","media"]]
        loc=[dict(ass="synthetic.ass",ass_exists=True,requested_media="media",
                  matches=["x/media.mp4"],group="g2",existing_refs=[])]
        screen=[dict(timing_fixture(),ass="synthetic.ass",media="x/media.mp4",
                     group="g2",id="2",status="timing_and_recognition",
                     pcm_sha256="pcm",sha256="wav",ass_sha256="ass",label_sha256="label",
                     audio_seconds=100)]
        old=[dict(id="1",group="g1",split="train",ass_source="used.ass")]
        new=dict(id="2",group="g2",split="train",scope="timing_and_recognition",
                 ass_source="synthetic.ass",amv_basename="media.mp4",wav_sha256="wav",
                 ass_sha256="ass",label_sha256="label",lines="5",units="75")
        keys,report=audit.owner_reconcile(mapping,loc,screen,[*old,new],old)
        self.assertEqual(keys,{"synthetic.ass"})
        self.assertEqual(report["verified_new_now"],0)
        self.assertEqual(report["dispositions"]["verified_timed_in_existing_pool"],1)
        with self.assertRaises(ValueError):
            audit.owner_reconcile(mapping,loc,screen,[*old,dict(new,label_sha256="wrong")],old)
        conflicting=[dict(old[0],group="g2",split="validation")]
        with self.assertRaises(ValueError):
            audit.owner_reconcile(mapping,loc,screen,[*conflicting,new],conflicting)

    def test_archive_reconciliation_keeps_historical_partition(self):
        old=[dict(ass_source="used.ass")]
        archive=[dict(filename=x) for x in ("used.ass","new.ass","no.ass")]
        current={"used.ass","new.ass","no.ass"}
        staged=[*old,dict(ass_source="new.ass")]
        unverified=[dict(ass_file=x,status="no_direct_verified_media",group_status="new_group_lead")
                    for x in ("new.ass","no.ass")]
        report,private=audit.remaining_archive(current,archive,old,staged,unverified,{"new.ass"})
        self.assertEqual(report["remaining_ass"],1)
        self.assertEqual(report["additional_verified_pairs"],0)
        self.assertEqual(report["remaining_prior_reasons"],{"no_direct_verified_media":1})
        self.assertEqual(private[0]["current_disposition"],"not_admitted")
        with self.assertRaises(ValueError):
            audit.remaining_archive(current|{"added.ass"},archive,old,staged,unverified,{"new.ass"})


if __name__=="__main__":
    unittest.main()
