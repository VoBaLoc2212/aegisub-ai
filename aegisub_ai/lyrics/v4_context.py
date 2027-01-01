"""Explicit candidate corpus receipt shared by training and evaluation.

Only identity checks read frozen holdout bytes; no test feature cache is read.
"""
import json
from pathlib import Path

from ..checkpoints import sha256
from ..workspace_guard import PROJECT, inside
from .v4_expanded import verify_expanded, verify_feature_index, PARENT


def context_receipt(root, index, lineage, identities):
    root, index = inside(PROJECT, root), inside(PROJECT, index)
    entries=json.loads(index.read_text(encoding="utf-8-sig"))
    expected={str(r["id"]):(r["mixed"],r["foreground"]) for r in entries}
    actual={str(r["id"]):(r["mixed"],r["foreground"]) for r in identities}
    if actual!=expected or len(identities)!=len(entries):
        raise ValueError("Feature identity differs from receipt")
    return dict(schema=1, root=root.relative_to(PROJECT).as_posix(),
                feature_index=index.relative_to(PROJECT).as_posix(),
                feature_index_sha256=sha256(index),lineage=lineage,identities=identities)


def verified_context(meta, root, index, *, parent=PARENT):
    if not isinstance(meta.get("expanded_context"),dict) or root is None or index is None:
        raise ValueError("Expanded evaluation requires explicit root and receipt")
    rows,snapshot,weak,lineage=verify_expanded(root,parent)
    current=verify_feature_index(rows,weak,index)
    entries=json.loads(inside(PROJECT,index).read_text(encoding="utf-8-sig"))
    lookup={str(r["id"]):r for r in entries}
    identities=[dict(id=str(r["id"]),split=r["split"],
                     mixed=lookup[str(r["id"])]["mixed"],
                     foreground=lookup[str(r["id"])]["foreground"])
                for r in [*rows,*weak] if r["split"]!="test"]
    receipt=context_receipt(root,index,lineage,identities)
    weak_id={str(r["id"]):dict(audio=r["sha256"],group=str(r["group"]),
                              transcript=r["transcript_sha256"]) for r in weak}
    if (current!=receipt["feature_index_sha256"] or meta["expanded_context"]!=receipt
            or meta.get("parent_sha256")!=lineage["parent_sha256"]
            or meta.get("provenance")!=snapshot
            or meta.get("feature_sha256")!=identities
            or meta.get("recognition_only")!=weak_id
            or meta.get("used")!=[r["sha256"] for r in rows if r["split"]!="test"]+[r["sha256"] for r in weak]
            or meta.get("groups")!=[str(r["group"]) for r in rows if r["split"]!="test"]+[str(r["group"]) for r in weak]
            or meta.get("actual_optimizer_updates")!=meta.get("fixed_update_budget")
            or not isinstance(meta.get("fixed_update_budget"),dict)
            or set(meta["fixed_update_budget"])!={"A","B","C"}
            or any(type(v) is not int or v<1 for v in meta["fixed_update_budget"].values())):
        raise ValueError("Expanded checkpoint context or training lineage changed")
    return rows,snapshot,receipt
