"""CL13 aggregate-only explicit local status read; never collects or trains."""
import sqlite3

from .feedback_queue import _schema, FeedbackUnavailable
from .feedback_storage import Budget, queue_usage
from .history_private import _snapshot, HistoryPrivacyError

STATES=("pending","confirmed-local","queued","acknowledged","quarantined","withdrawn","deleted")
SCOPES=("statistics","timing","text")
ACTIVE="state='confirmed-local' AND superseded_by IS NULL"


def _queue(con):
    counts={name:0 for name in STATES}
    by_scope={name:{"records":0,"revisions":0} for name in SCOPES}
    changes={"corrected_timing":0,"corrected_text":0,"confirmed_unchanged":0,"intentional_style":0}
    active=revisions=superseded=0
    if _schema(con,create=False):
        for state,n in con.execute("SELECT state,count(*) FROM feedback_events GROUP BY state"):
            if state not in counts:
                raise ValueError("invalid lifecycle")
            counts[state]=n
        # No raw record bodies, raw identifiers, timing or lyrics are returned.
        # SQLite parses only active consent scopes and decision fields. The
        # unique (job,revision) grouping never leaves the database.
        if con.execute(f"""SELECT COUNT(*) FROM feedback_events WHERE {ACTIVE}
                AND (body IS NULL OR revision IS NULL OR NOT json_valid(CAST(body AS TEXT)))""").fetchone()[0]:
            raise ValueError("invalid active receipt")
        active=con.execute(f"SELECT COUNT(*) FROM feedback_events WHERE {ACTIVE}").fetchone()[0]
        revisions=con.execute(f"""SELECT COUNT(*) FROM (SELECT job_id,revision FROM feedback_events
                                WHERE {ACTIVE} GROUP BY job_id,revision)""").fetchone()[0]
        superseded=con.execute("SELECT COUNT(*) FROM feedback_events WHERE state='confirmed-local' AND superseded_by IS NOT NULL").fetchone()[0]
        for decision,n in con.execute(f"""SELECT json_extract(CAST(body AS TEXT),'$.decision'),COUNT(*)
                                      FROM feedback_events WHERE {ACTIVE} GROUP BY 1"""):
            if decision not in changes:
                raise ValueError("invalid active decision")
            changes[decision]=n
        for scope in SCOPES:
            selected=f"""{ACTIVE} AND EXISTS(SELECT 1 FROM json_each(CAST(body AS TEXT),'$.consent.scopes')
                                             WHERE value=?)"""
            by_scope[scope]={"records":con.execute(f"SELECT COUNT(*) FROM feedback_events WHERE {selected}",(scope,)).fetchone()[0],
                             "revisions":con.execute(f"""SELECT COUNT(*) FROM (SELECT job_id,revision FROM feedback_events
                                                         WHERE {selected} GROUP BY job_id,revision)""",(scope,)).fetchone()[0]}
        if con.execute(f"""SELECT COUNT(*) FROM feedback_events WHERE {ACTIVE}
                         AND (json_type(CAST(body AS TEXT),'$.consent.scopes')!='array' OR
                              NOT EXISTS(SELECT 1 FROM json_each(CAST(body AS TEXT),'$.consent.scopes')) OR
                              EXISTS(SELECT 1 FROM json_each(CAST(body AS TEXT),'$.consent.scopes')
                                     WHERE type!='text' OR value NOT IN ('statistics','timing','text')))""").fetchone()[0]:
            raise ValueError("invalid active scope")
    usage=queue_usage(con)
    budget=None
    try:
        configured=Budget.configured()
        budget={"queue_bytes":configured.queue_bytes,"queue_records":configured.queue_records}
    except ValueError:
        pass
    return {"states":counts,"active_local_records":active,"active_local_revisions":revisions,
            "superseded_records":superseded,"active_decisions":changes,"active_scopes":by_scope,
            "usage":{"records":usage["records"],"charged_bytes":usage["charged_bytes"],"budget":budget}}


def learning_status(store):
    """One read transaction, no lazy schema or file staging; unavailable is null."""
    queue=history=None
    with store.connect() as con:
        con.execute("BEGIN")
        try:
            queue=_queue(con)
        except (sqlite3.Error,FeedbackUnavailable,ValueError,TypeError,KeyError):
            pass
        try:
            source=_snapshot(con)
            history={"enabled":source["enabled"],"projects":source["retained"],"pending_projects":source["pending"],
                     "project_limit":source["limit"],"lines":sum(r["line_count"] for r in source["records"]),
                     "check_lines":sum(r["check_count"] for r in source["records"])}
        except (sqlite3.Error,HistoryPrivacyError,ValueError,TypeError,KeyError):
            pass
    # CL09 real producer is not enabled. Never substitute synthetic fixture
    # counts for a customer's eligibility, fit, proposal or release receipt.
    return {"schema":"cl13-local-status-v1","queue":queue,"history":history,
            "real_admission":{"available":False,"approved_examples":None,"verified_references":None,
                              "community_contributions":None,"trained_receipt":None,"release_receipt":None,
                              "proposal_receipt":None}}
