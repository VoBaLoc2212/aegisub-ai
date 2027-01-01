"""Invented local review only; no source recording, lyrics or actual job."""
from uuid import uuid4

TEXT_CANARY="synthetic-private-text-CANARY"
FILENAME_CANARY="synthetic-private-filename-CANARY.wav"
MEDIA_CANARY="synthetic-private-media-CANARY"

def local_review():
    return {
        "schema_version":1,"event_id":uuid4().hex,"idempotency_key":uuid4().hex,
        "created_at":"2027-01-01T00:00:01.000Z","parent_event_ids":[],"supersedes_event_id":None,
        "provenance":{"pairing":"unpaired","job_id":uuid4().hex,"retry_parent_job_id":None,
                      "recording_family":None,"audio_track":0,"time_base":"cs",
                      "model_receipt":"a"*64,"decoder_receipt":None,"source_revision":"b"*64,
                      "edited_revision":"c"*64},
        "event_kind":"explicit_confirmation","operation":"timing","decision":"corrected_timing",
        "relation_status":"unpaired","consent":{"version":1,"destination":"local_only",
                    "scopes":["timing","text","statistics"],"purposes":["local_review"],
                    "granted_at":"2027-01-01T00:00:00.000Z","withdrawn_at":None,"rights_confirmed":False},
        "payload":{
            "timing":{"before":[{"start_cs":100,"end_cs":200,"units":[]}],
                      "after":[{"start_cs":110,"end_cs":220,"units":[]}]},
            "text":{"before":[{"text":TEXT_CANARY,"units":[]}],"after":[{"text":TEXT_CANARY,"units":[]}]},
            "statistics":{"before_lines":1,"after_lines":1,"before_units":0,"after_units":0},
        }
    }
