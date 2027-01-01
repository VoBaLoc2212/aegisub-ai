"""CL06 synthetic fixture and actual two-stream local decoder discrimination."""
from copy import deepcopy
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
import wave

from aegisub_ai.feedback import reference_pairing as p
from aegisub_ai.feedback.pairing_fixtures import aggregate,cases,fixture,refresh_timing,sha,uid


class PairingContractTests(unittest.TestCase):
    def test_all_fixed_fixture_dispositions_and_no_consent(self):
        for name,expected,reason,request,authority in cases():
            with self.subTest(case=name):
                before=deepcopy((request,authority))
                result=p.verify_pair(request,authority)
                self.assertEqual((result["status"],result["reason"]),(expected,reason))
                self.assertEqual(result["pairing_receipt"] is not None,expected=="verified")
                self.assertTrue(result["editing_allowed"] and result["export_allowed"])
                self.assertFalse(result["consent_granted"] or result["training_allowed"])
                self.assertEqual((request,authority),before)
        with self.assertRaises(TypeError):
            p.PROTOCOL["max_absolute_residual_cs"]=99
        report=aggregate()
        self.assertEqual(report["dispositions"],{"verified":2,"rejected":13,"unpaired":12,"ambiguous":2})
        self.assertEqual(report["false_accepts"],0)
        self.assertEqual(report["unexpected_outcomes"],0)

    def test_receipt_f5_clock_contract_and_exact_scope(self):
        request,authority=fixture()
        result=p.verify_pair(request,authority);r=result["pairing_receipt"]
        self.assertEqual(set(r["source_clock"]),p.CLOCK_FIELDS)
        self.assertEqual(r["source_clock"],r["reference_clock"])
        self.assertEqual(r["source_clock"]["offset_cs"],0)
        self.assertEqual(r["audio_track"],1)
        self.assertEqual(r["source_revision"],request["source_revision"])
        self.assertEqual(r["edited_revision"],request["edited_revision"])
        self.assertEqual(r["ass_track_receipt"],request["ass_track_receipt"])
        self.assertTrue(p.check_receipt(r,request,authority))
        changed=deepcopy(r);changed["audio_track"]=0
        self.assertFalse(p.check_receipt(changed,request,authority))

    def test_stale_source_reference_track_retry_and_withdrawal_invalidate_receipt(self):
        request,authority=fixture()
        initial=p.verify_pair(request,authority)["pairing_receipt"]
        for key,value in (("source_revision",sha(89)),("edited_revision",sha(90)),("audio_track",0),
                          ("retry_parent_job_id",uid(90)),("ass_track_receipt",sha(91))):
            modified=deepcopy(request);modified[key]=value
            self.assertFalse(p.check_receipt(initial,modified,authority))
        for group,key,field,value in (
            ("sources",request["job_id"],"state","withdrawn"),
            ("sources",request["job_id"],"edited_revision",sha(61)),
            ("media",request["media_evidence_id"],"available",False),
            ("associations",request["association_id"],"state","withdrawn"),
            ("timing",request["timing_evidence_id"],"independent",False)):
            a=deepcopy(authority);a[group][key][field]=value
            self.assertFalse(p.check_receipt(initial,request,a))

    def test_shift_is_preview_only_and_confirmation_bound(self):
        _,_,_,request,authority=next(x for x in cases() if x[0]=="constant_shift")
        before=deepcopy((request,authority))
        result=p.verify_pair(request,authority)
        preview=result["preview"]
        self.assertEqual(preview["observed_reference_minus_source_cs"],10)
        self.assertEqual(preview["proposed_reference_shift_cs"],-10)
        self.assertTrue(preview["requires_explicit_confirmation"])
        self.assertFalse(preview["timestamps_modified"])
        confirmed={"schema":"cl06-shift-confirmation-v1","confirmed":True,"preview_receipt":preview["preview_receipt"]}
        acknowledged=p.confirm_shift(request,authority,confirmed)
        self.assertEqual(acknowledged["reason"],"confirmed_preview_requires_new_revision")
        self.assertIsNone(acknowledged["pairing_receipt"])
        self.assertEqual((request,authority),before)
        self.assertEqual(p.confirm_shift(request,authority,{**confirmed,"confirmed":False})["reason"],"shift_confirmation_missing_or_stale")
        modified=deepcopy(request);modified["edited_revision"]=sha(81)
        self.assertEqual(p.confirm_shift(modified,authority,confirmed)["reason"],"shift_confirmation_missing_or_stale")

    def test_tolerance_edges_and_clock_offset_conflict(self):
        r,a=fixture();t=a["timing"][r["timing_evidence_id"]]
        t["landmarks"]=[[x,y+2] for x,y in t["landmarks"]]
        self.assertEqual(p.verify_pair(r,a)["status"],"verified")
        t["landmarks"]=[[x,y+1] for x,y in t["landmarks"]]
        self.assertEqual(p.verify_pair(r,a)["reason"],"constant_shift_confirmation_required")
        r,a=fixture();a["associations"][r["association_id"]]["reference_clock"]["offset_cs"]=10;refresh_timing(r,a)
        self.assertEqual(p.verify_pair(r,a)["reason"],"clock_offset_conflicts")

    def test_bounded_exact_request_and_no_filename_or_implicit_authority(self):
        r,a=fixture()
        self.assertEqual(p.verify_pair({**r,"filename":"same"},a)["reason"],"invalid_request")
        self.assertEqual(p.verify_pair(r,{**a,"mode":"actual"})["status"],"unpaired")
        a["media"][r["media_evidence_id"]]["clock"]["time_base"]="seconds"
        self.assertNotEqual(p.verify_pair(r,a)["status"],"verified")


class SelectedTrackSyntheticMediaTests(unittest.TestCase):
    def test_two_stream_container_identity_does_not_verify_manual_waveform(self):
        # Construct non-musical, one-sample impulses only, inside this checkout.
        # Real Generate and Manual waveform decoder entry points are exercised
        # without model loading, upload, external data or network.
        from aegisub_ai import recognize
        from aegisub_ai.backend import manual_waveform as wf
        import numpy as np
        from fastapi import HTTPException
        try:
            ff=wf.ffmpeg_executable()
        except HTTPException:
            self.skipTest("offline FFmpeg unavailable")
        root=Path(__file__).resolve().parents[1]/"outputs"
        root.mkdir(exist_ok=True)
        with TemporaryDirectory(prefix="cl06-synthetic-",dir=root) as temp:
            folder=Path(temp)
            duration=400;rate=16000
            def impulse_file(name,points):
                path=folder/name
                pcm=bytearray(duration*(rate//100)*2)
                for cs in points:
                    i=cs*(rate//100)*2
                    pcm[i:i+2]=(16384).to_bytes(2,"little",signed=True)
                with wave.open(str(path),"wb") as out:
                    out.setnchannels(1);out.setsampwidth(2);out.setframerate(rate);out.writeframes(pcm)
                return path
            left=impulse_file("ordinal0.wav",[20,110,260])
            right=impulse_file("ordinal1.wav",[50,160,300])
            container=folder/"two-streams.mka"
            command=[ff,"-hide_banner","-nostdin","-loglevel","error","-i",str(left),"-i",str(right),
                     "-map","0:a:0","-map","1:a:0","-c:a","pcm_s16le","-y",str(container)]
            subprocess.run(command,check=True,capture_output=True,timeout=20,cwd=folder)
            file_digest=hashlib.sha256(container.read_bytes()).hexdigest()
            # Rename does not change bytes. No file name is admitted into
            # identity/provenance; selected ordinal is still independently needed.
            renamed=folder/"renamed-fixture.mka";container.rename(renamed)
            self.assertEqual(hashlib.sha256(renamed.read_bytes()).hexdigest(),file_digest)
            selected=recognize.decode(renamed,track=1)
            default=recognize.decode(renamed,track=0)
            self.assertEqual((len(selected),len(default)),(64000,64000))
            selected_cs=np.flatnonzero(np.abs(selected)>.4)//160
            default_cs=np.flatnonzero(np.abs(default)>.4)//160
            self.assertEqual(selected_cs.tolist(),[50,160,300])
            self.assertEqual(default_cs.tolist(),[20,110,260])
            decoded=hashlib.sha256(selected.astype("<f4").tobytes()).hexdigest()
            wrong_decoded=hashlib.sha256(default.astype("<f4").tobytes()).hexdigest()
            self.assertNotEqual(decoded,wrong_decoded)
            actual_wave=wf.decode(renamed,"matroska")
            self.assertEqual(actual_wave["duration_cs"],duration)
            self.assertEqual([i for i,x in enumerate(actual_wave["peaks"]) if x>.4],[20,110,260])
            argv=wf.decoder_command(renamed,"matroska",ff)
            self.assertEqual(argv[argv.index("-map")+1],"0:a:0")
            r,a=fixture(track=1,container=file_digest,decoded=decoded,duration=duration,method="explicit_reselection")
            self.assertEqual(p.verify_pair(r,a)["status"],"verified")
            # Matching container bytes plus a default-track waveform: blocked.
            evidence=a["media"][r["media_evidence_id"]]
            evidence.update(method="manual_waveform",observed_track=0,independent_decoder=False,clock=None)
            result=p.verify_pair(r,a)
            self.assertEqual((result["status"],result["reason"]),("rejected","wrong_audio_track"))
            self.assertIsNone(result["pairing_receipt"])
            evidence.update(method="browser_audition",observed_track=None)
            self.assertEqual(p.verify_pair(r,a)["reason"],"browser_track_unverified")
        self.assertFalse(folder.exists())


if __name__=="__main__":
    unittest.main()
