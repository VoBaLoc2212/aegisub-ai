import unittest
from aegisub_ai.v2.wl02_reference import extract, render_caption, readiness, explicit_input

HEADER="[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
def row(start, end, text, style="Song", layer=0, kind="Dialogue"):
    return f"{kind}: {layer},{start},{end},{style},,0,0,0,,{text}\n"

class ReferenceTests(unittest.TestCase):
    def test_rest_and_tag_roundtrip(self):
        cap=r"{\k5}{\kf10}Ka{\k5} {\ko10}na"
        a=extract(HEADER+row("0:00:01.00","0:00:01.40",cap),style="Song",layer=0)
        ref=a["reference_rows"][0]
        self.assertEqual(a["primary_text"],"Ka na")
        self.assertEqual([(u["start_cs"],u["end_cs"],u["rest"]) for u in ref["units"]],
                         [(100,105,True),(105,115,False),(115,120,True),(120,130,False),(130,140,True)])
        self.assertEqual(render_caption(ref),cap)
        self.assertEqual(ref["units"][3]["char_start"],3)
        self.assertEqual(a["aggregate"]["implicit_rests"],1)
    def test_timing_and_unit_partition_never_derive_input(self):
        a=extract(HEADER+row("0:00:01.00","0:00:02.00",r"{\k10}ka{\k10}na"),style="Song",layer=0)
        b=extract(HEADER+row("0:01:00.00","0:01:03.00",r"{\kf30}kana"),style="Song",layer=0)
        self.assertEqual(a["primary_text"],b["primary_text"])
        self.assertNotEqual(a["reference_rows"],b["reference_rows"])
    def test_track_and_exclusion_counts(self):
        source=HEADER+row("0:00:01.00","0:00:02.00",r"{\k20}a")+row("0:00:01.00","0:00:02.00",r"{\k20}translation","Translation")+row("0:00:03.00","0:00:04.00",r"{\k20}a")+row("0:00:04.00","0:00:05.00",r"{\k200}b")+row("0:00:05.00","0:00:06.00",r"{\k10\fad(0,1)}c")+row("0:00:06.00","0:00:07.00","plain",kind="Comment")
        a=extract(source,style="Song",layer=0)
        self.assertIsNone(a["primary_text"])
        self.assertEqual([r["text"] for r in a["reference_rows"]],["a","a"])
        self.assertEqual(a["aggregate"]["events"],6)
        self.assertEqual(a["aggregate"]["reasons"],{"invalid_karaoke_duration":1,"non_dialogue":1,"other_track":1,"selected":2,"unsupported_caption":1})
        self.assertNotEqual(*[r["source_event"] for r in a["reference_rows"]])
    def test_no_grammar_leak_and_unusable_overlap(self):
        a=extract(HEADER+row("0:00:01.00","0:00:02.00",r"{\k20}a|b"),style="Song",layer=0)
        self.assertIsNone(a["primary_text"])
        self.assertEqual(a["aggregate"]["reasons"],{"predictor_grammar_conflict":1})
        b=extract(HEADER+row("0:00:01.00","0:00:02.00",r"{\k20}a")+row("0:00:01.10","0:00:02.00",r"{\k20}b"),style="Song",layer=0)
        self.assertFalse(b["aggregate"]["usable"])
        self.assertIsNone(b["primary_text"])
    def test_rights_do_not_prove_clock(self):
        c=dict(scope="timing_and_recognition",identity_verified=True,artifact_refs=True,permissions={"reference_extraction":"allowed"},track_clock_verified=False)
        self.assertFalse(readiness(c))
        c["track_clock_verified"]=True
        self.assertTrue(readiness(c))
        c["scope"]="recognition_only"
        self.assertFalse(readiness(c))
    def test_explicit_condition_requires_independent_source(self):
        with self.assertRaisesRegex(ValueError,"independent_input_required"):
            explicit_input("ka|na",condition="user_pipes",source_kind="reference")
        p=explicit_input("ka|na",condition="user_pipes",source_kind="independent_user_input")
        self.assertEqual(p["text"],"ka|na")
        with self.assertRaisesRegex(ValueError,"condition_mismatch"):
            explicit_input("ka",condition="user_anchors",source_kind="independent_user_input")
    def test_reordered_format_and_commas(self):
        a=extract("[Events]\nFormat: Text, End, Start, Style, Layer\nDialogue: {\\k20}a,b,0:00:02.00,0:00:01.00,Song,0\n",style="Song",layer=0)
        self.assertEqual(a["primary_text"],"a,b")

class HistoricalTests(unittest.TestCase):
    def test_bound_comment_only_no_reference_separators(self):
        from aegisub_ai.v2.wl02_historical import packet_from_audit
        src=HEADER+row("0:00:01.00","0:00:02.00",r"{\k20}ka{\kf20}na",kind="Comment")+row("0:00:01.00","0:00:02.00",r"{\k20}translation","Subtitle")
        event=dict(disposition="retained",source_line=3,staged_label_indices=[0],flags=["clean_karaoke_tags"],kind="comment",style="Song",layer=0)
        text,ref=packet_from_audit({"events":[event]},src,[{}])
        self.assertEqual(text,"kana")
        self.assertEqual(ref[0]["source_kind"],"comment")
        self.assertEqual(ref[0]["units"][1]["start_cs"],120)
        with self.assertRaisesRegex(ValueError,"staged_label_not_retained"):
            packet_from_audit({"events":[event]},src,[{},{}])
        with self.assertRaisesRegex(ValueError,"noncanonical_caption"):
            packet_from_audit({"events":[dict(event,flags=[])]},src,[{}])

    def test_staged_support_unknown_not_zero(self):
        from aegisub_ai.v2.wl02_historical import staged_label_support, summarize_support
        support=staged_label_support([{"units":[{"kind":"text"},{"kind":"gap"},{"kind":"zero"}]}])
        self.assertEqual(support,(1,1))
        self.assertEqual(summarize_support([("okay",support),("okay",(2,3)),("failed",None),("failed",(4,5))]),
                         {"okay":{"recordings":2,"staged_lines":3,"staged_units":4},
                          "failed":{"recordings":2,"staged_lines":None,"staged_units":None,"unknown_recordings":1}})
        self.assertEqual(summarize_support([("failed",(4,5)),("failed",None)])["failed"]["staged_units"],None)

    def test_predictor_packet_yields_text_only(self):
        from aegisub_ai.v2.wl02_historical import predictor_text
        self.assertEqual(predictor_text([{"id":"synthetic-key","text":"kana"}],"synthetic-key"),"kana")
        with self.assertRaisesRegex(ValueError,"invalid_predictor_packet"):
            predictor_text([{"id":"key","text":"kana","start_cs":25}],"key")
        with self.assertRaisesRegex(ValueError,"invalid_primary_text"):
            predictor_text([{"id":"key","text":"ka|na"}],"key")
