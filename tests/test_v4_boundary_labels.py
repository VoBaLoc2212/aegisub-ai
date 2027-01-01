import copy
import unittest
from unittest.mock import patch
from aegisub_ai.ass import read_time
from aegisub_ai.lyrics.v4_boundary_labels import (
    audit_pair, build_manifest, canonical_bytes, digest, verify_partition, verify_train_files,
)


def event(start, end, body, *, style="Romaji", kind="Comment", layer=0, actor="", effect=""):
    return f"{kind}: {layer},{start},{end},{style},{actor},0,0,0,{effect},{body}"


def stage(n, start, units):
    out=[]
    cursor=start
    for length,text in units:
        out.append(dict(start_cs=cursor,end_cs=cursor+length,
                        kind="text" if text else "gap" if length else "zero",label=text))
        cursor+=length
    row=dict(song_id="p",group="g",split="train",start_cs=start,end_cs=cursor,units=out)
    if n is not None: row["ass_line"]=n
    return row


def audit(lines, labels, *, scope="timing_and_recognition", audio=2000, split="train"):
    return audit_pair(split=split,pair_id="p",group="g",scope=scope,source_sha256="synthetic",
                      ass_text="\n".join(lines),audio_cs=audio,staged_labels=labels)


class BoundaryLabelTests(unittest.TestCase):
    def test_centiseconds_and_leading_trailing_nontext(self):
        self.assertEqual(read_time("1:02:03.04"),372304)
        row=event("0:00:01.00","0:00:02.50",r"{\k10}{\kf120}la{\k20}")
        p=audit([row],[stage(1,100,[(10,""),(120,"la"),(20,"")])])
        e=p["events"][0]
        self.assertEqual((e["event_start_cs"],e["event_end_cs"],e["first_text_cs"],e["last_text_cs"]),(100,250,110,230))
        self.assertEqual((e["leading_nontext_cs"],e["trailing_nontext_cs"],e["tag_offset_cs"]),(10,20,0))
        self.assertIn("sustained_unit",e["flags"])
        self.assertTrue(e["start_eligible"] and e["end_eligible"])
        self.assertFalse(e["gap_eligible"])

    def test_duplicate_layer_keeps_only_authorized_event(self):
        a=event("0:00:00.00","0:00:00.10",r"{\k10}la")
        b=event("0:00:00.00","0:00:00.10",r"{\k10}la",kind="Dialogue",layer=1)
        p=audit([a,b],[stage(1,0,[(10,"la")])])
        self.assertEqual([e["primary_reason"] for e in p["events"]],["verified_lyric_event","duplicate_source_event"])
        self.assertEqual(p["events"][1]["units"],[])
        self.assertIn("rapid_unit",p["events"][0]["flags"])

    def test_unindexed_duplicate_is_ambiguous_not_remapped(self):
        a=event("0:00:00.00","0:00:00.10",r"{\k10}la")
        p=audit([a,a],[stage(None,0,[(10,"la")])])
        self.assertEqual(p["unbound_staged_label_rows"],1)
        self.assertTrue(all(e["primary_reason"]=="ambiguous_source_event" for e in p["events"]))

    def test_unindexed_unique_binding(self):
        a=event("0:00:00.00","0:00:00.10",r"{\k10}la")
        p=audit([a],[stage(None,0,[(10,"la")])])
        self.assertEqual(p["retained_label_rows"],1)

    def test_malformed_zero_duration_out_of_audio_missing_text(self):
        lines=[ "Dialogue: broken",
            event("0:00:00.00","0:00:00.00",r"{\k10}la"),
            event("0:00:00.00","0:00:21.00",r"{\k2100}la"),
            event("0:00:00.10","0:00:00.20",r"{\k10}"),
            event("0:00:00.20","0:00:00.30",r"{\k0}la{\k10}"),
            event("0:00:00.30","0:00:00.40",r"{\k10}a")]
        labels=[stage(i,0,[(10,"a")]) for i in range(1,6)]+[stage(6,30,[(10,"a")])]
        p=audit(lines,labels)
        self.assertEqual([e["primary_reason"] for e in p["events"]],
            ["malformed_event","nonpositive_event_duration","out_of_audio","no_timed_lyric_text","invalid_text_unit","verified_lyric_event"])
        self.assertEqual(p["quarantined_staged_label_rows"],5)

    def test_display_tag_mismatch_and_no_silent_repair(self):
        a=event("0:00:00.10","0:00:00.30",r"{\k15}la")
        p=audit([a],[stage(1,10,[(15,"la")])])
        e=p["events"][0]
        self.assertEqual(e["disposition"],"retained")
        self.assertEqual((e["event_end_cs"],e["tag_end_cs"],e["tag_offset_cs"]),(30,25,-5))
        # If a historical label clipped or extended the timed unit, do not
        # synthesize a repair or replace the original display interval.
        p=audit([a],[stage(1,10,[(20,"la")])])
        self.assertEqual(p["events"][0]["primary_reason"],"verified_label_differs_from_source")
        self.assertFalse(p["events"][0]["start_eligible"])

    def test_indexed_override_syntax_from_actual_parser(self):
        a=event("0:00:00.00","0:00:00.10",r"{\kf10\bord1}la{\i0}")
        p=audit([a],[stage(1,0,[(10,"la")])])
        self.assertIn("indexed_override_tags",p["events"][0]["flags"])
        self.assertEqual(p["retained_label_rows"],1)

    def test_overlapping_vocals_and_signed_gap(self):
        lines=[event("0:00:00.00","0:00:01.00",r"{\k100}la"),
               event("0:00:00.50","0:00:01.50",r"{\k100}do",actor="voice2"),
               event("0:00:01.50","0:00:01.60",r"{\k10}la"),
               event("0:00:04.00","0:00:04.10",r"{\k10}fa")]
        p=audit(lines,[stage(1,0,[(100,"la")]),stage(2,50,[(100,"do")]),
                       stage(3,150,[(10,"la")]),stage(4,400,[(10,"fa")])])
        a,b,c,d=p["events"]
        self.assertEqual((b["display_gap_cs"],b["lyric_gap_cs"],b["lyric_overlap_cs"]),(-50,-50,50))
        self.assertIn("possible_overlapping_vocals",a["flags"])
        self.assertFalse(b["gap_eligible"])
        self.assertTrue(b["start_eligible"] and b["end_eligible"])
        self.assertTrue(c["gap_eligible"])
        self.assertIn("rapid_transition",c["flags"])
        self.assertIn("repeated_lyric_text",c["flags"])
        self.assertEqual(d["lyric_gap_cs"],240)
        self.assertIn("long_annotated_pause",d["flags"])

    def test_other_active_vocal_blocks_gap_even_when_previous_ends(self):
        lines=[event("0:00:00.00","0:00:01.00",r"{\k100}la"),
               event("0:00:00.10","0:00:00.20",r"{\k10}do"),
               event("0:00:00.30","0:00:00.40",r"{\k10}fa")]
        p=audit(lines,[stage(1,0,[(100,"la")]),stage(2,10,[(10,"do")]),stage(3,30,[(10,"fa")])])
        self.assertEqual(p["events"][2]["lyric_gap_cs"],10)
        self.assertFalse(p["events"][2]["gap_eligible"])

    def test_translation_effect_unverified_track_and_weak(self):
        a=event("0:00:00.00","0:00:00.10",r"{\k10}la")
        translation=event("0:00:00.00","0:00:00.10","translation",style="English",kind="Dialogue")
        fx=event("0:00:00.10","0:00:00.20",r"{\k10}do",style="Effect",effect="fx")
        extra=event("0:00:00.15","0:00:00.18",r"{\k3}mi")
        b=event("0:00:00.20","0:00:00.30",r"{\k10}fa")
        p=audit([a,translation,fx,extra,b],[stage(1,0,[(10,"la")]),stage(5,20,[(10,"fa")])])
        self.assertEqual([r["disposition"] for r in p["events"]],["retained","excluded","excluded","excluded","retained"])
        self.assertFalse(p["events"][-1]["gap_eligible"])
        weak=audit([a,translation],[],scope="recognition_only")
        self.assertTrue(all(r["primary_reason"]=="recognition_only_pair" and not r["units"] for r in weak["events"]))
        with self.assertRaisesRegex(ValueError,"Recognition-only"):
            audit([a],[stage(1,0,[(10,"la")])],scope="recognition_only")

    def test_empty_and_canonical_digest(self):
        p=audit([],[])
        out,h=build_manifest([p],{"approved":True})
        out2,h2=build_manifest([copy.deepcopy(p)],{"approved":True})
        self.assertEqual(canonical_bytes(out),canonical_bytes(out2))
        self.assertEqual(h,h2)
        self.assertIsNone(out["aggregate"]["distributions_cs"]["lyric_gap_cs"]["median"])
        self.assertIsNone(out["aggregate"]["acoustic_onset_accuracy"])

    def test_split_guard_precedes_data_access(self):
        class Bomb:
            def __bool__(self): raise AssertionError("access")
            def __iter__(self): raise AssertionError("access")
        with self.assertRaisesRegex(ValueError,"train only"):
            audit_pair(split="test",pair_id="x",group="g",scope="timing_and_recognition",
                       source_sha256="x",ass_text=Bomb(),audio_cs=1,staged_labels=Bomb())
        with self.assertRaisesRegex(ValueError,"train only"):
            verify_train_files([{"split":"test"}],Bomb())

    def test_partition_receipts_and_group_isolation(self):
        rows=[]
        snap={"splits":{"train":[],"validation":[],"test":[]}}
        for split,count in (("train",107),("validation",12),("test",12)):
            for i in range(count):
                sid=f"{split}{i}"
                group=f"{split}{i if split!='train' or i<103 else i-103}"
                rows.append(dict(id=sid,group=group,sha256=sid,split=split))
                snap["splits"][split].append(dict(id=sid,group=group,audio=sid,labels="synthetic"))
        weak=[dict(id="weak",group="weak",sha256="weak",split="train",scope="recognition_only")]
        old=copy.deepcopy(snap)
        lineage=dict(legacy_snapshot=old,expanded_snapshot=snap,lineage_sha256="synthetic")
        receipt=verify_partition(rows,weak,snap,lineage,copy.deepcopy(lineage))
        self.assertEqual(receipt["train_pairs"],108)
        self.assertEqual(receipt["train_groups"],104)
        bad=copy.deepcopy(weak);bad[0]["group"]="test0"
        with self.assertRaisesRegex(ValueError,"group conflict"):
            verify_partition(rows,bad,snap,lineage,lineage)
        bad_lineage=copy.deepcopy(lineage)
        bad_lineage["legacy_snapshot"]["splits"]["test"][0]["group"]="changed"
        with self.assertRaisesRegex(ValueError,"Frozen holdout"):
            verify_partition(rows,weak,snap,bad_lineage,bad_lineage)



    def test_hash_bound_numeric_song_id_alias_does_not_change_pair_group_split(self):
        a=event("0:00:00.00","0:00:00.10",r"{\k10}la")
        label=stage(1,0,[(10,"la")])
        label["song_id"]="001"
        kwargs=dict(split="train",pair_id="1",group="g",scope="timing_and_recognition",
                    source_sha256="synthetic",ass_text=a,audio_cs=100,staged_labels=[label])
        result=audit_pair(**kwargs)
        self.assertEqual(result["numeric_id_alias_rows"],1)
        self.assertEqual(result["pair_id"],"1")
        self.assertEqual(result["retained_label_rows"],1)
        for key,wrong in (("song_id","2"),("song_id"," +1"),("group","other"),("split","test")):
            with self.subTest(key=key,wrong=wrong):
                bad=copy.deepcopy(label)
                bad[key]=wrong
                with self.assertRaisesRegex(ValueError,"identity mismatch"):
                    audit_pair(**dict(kwargs,staged_labels=[bad]))


    def test_repeat_verifies_existing_output_without_writing(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from aegisub_ai.workspace_guard import PROJECT
        from aegisub_ai.lyrics.v4_boundary_labels import run
        manifest,checksum=build_manifest([audit([],[])],{"approved":True})
        with TemporaryDirectory(dir=PROJECT) as name:
            base=Path(name)
            out=base/"run"
            with patch("aegisub_ai.lyrics.v4_boundary_labels.OUTPUT_ROOT",base), patch(
                "aegisub_ai.lyrics.v4_boundary_labels.collect_audit",
                return_value=(manifest,checksum,{"approved":True})
            ):
                run("unused","unused",out)
                before={p.name:p.read_bytes() for p in out.iterdir()}
                report=run("unused","unused",out,verify_repeat=True)
                self.assertTrue(report["repeat_verified"])
                self.assertEqual(before,{p.name:p.read_bytes() for p in out.iterdir()})
                with self.assertRaises(ValueError):
                    run("unused","unused",out)
                (out/"manifest.json").write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError,"digest differs"):
                    run("unused","unused",out,verify_repeat=True)
