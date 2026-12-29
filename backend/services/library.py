"""Only app-owned UUID folders are eligible for storage operations."""
import json
import os
from pathlib import Path
import re
import shutil
from uuid import uuid4
from contextlib import closing
import sqlite3

from fastapi import HTTPException
from agents import planner_agent as db

ROOT = Path("outputs/campaigns")


def folder(cid):
    if not re.fullmatch("[0-9a-f]{32}",cid):
        return None
    path = ROOT/cid
    if path.is_symlink() or path.resolve().parent!=ROOT.resolve():
        return None
    return path


def describe(row):
    path=folder(row["id"])
    try:
        row["bytes"]=sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink()) if path else 0
    except OSError:
        row["bytes"]=None
    return row


def purge(state):
    cid=state["campaign_id"]
    source=folder(cid)
    if not state.get("trashed") or not source:
        raise HTTPException(409,"Only trashed campaigns with dedicated storage can be purged.")
    staging=ROOT/(".purge-"+uuid4().hex)
    moved=False
    try:
        with closing(sqlite3.connect(db.DB_PATH)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row=conn.execute("SELECT state_json FROM workflow_state WHERE id=?",("campaign:"+cid,)).fetchone()
            if not row or json.loads(row[0]).get("revision")!=state["revision"]:
                raise HTTPException(409,"Campaign changed.")
            if source.exists():
                source.rename(staging)
                moved=True
            conn.execute("DELETE FROM workflow_state WHERE json_extract(state_json,'$.campaign_id')=?",(cid,))
    except Exception:
        if moved:
            staging.rename(source)
        raise
    if moved:
        shutil.rmtree(staging)


def duplicate(state):
    from datetime import datetime,timezone
    from copy import deepcopy
    src=folder(state["campaign_id"])
    if not src or not src.is_dir() or state.get("resume_stage") or not state.get("review_report"):
        raise HTTPException(409,"Only completed campaigns with dedicated folders can be duplicated.")
    cid=uuid4().hex
    dest=folder(cid)
    copied=deepcopy(state)
    def relocate(value):
        if isinstance(value,dict):
            return {key:relocate(v) for key,v in value.items()}
        if isinstance(value,list):
            return [relocate(v) for v in value]
        if isinstance(value,str):
            normalized=value.replace(chr(92),"/")
            if normalized.startswith(src.as_posix()+"/") or normalized==src.as_posix():
                return dest.as_posix()+normalized[len(src.as_posix()):]
        return value
    copied=relocate(copied)
    copied.update(campaign_id=cid,campaign_name=state["campaign_name"]+" (copy)",revision=0,
                  created_at=datetime.now(timezone.utc).isoformat(),api_usage={},spend_log=[],billing={})
    for asset in copied["posts"]+copied["reels"]:
        asset.update(approved=False,locked=False,accepted_issue="")
        for key in ("source_path","image_file_path","video_file_path","thumbnail_file_path"):
            if asset.get(key) and not Path(asset[key]).resolve().is_relative_to(dest.resolve()):
                raise HTTPException(409,"Legacy media cannot be copied independently.")
    if any(p.is_symlink() or not p.resolve().is_relative_to(src.resolve()) for p in src.rglob("*")):
        raise HTTPException(409,"Unexpected link in campaign.")
    shutil.copytree(src,dest)
    db.save_state_to_db("campaign:"+cid,copied)
    return cid


def media():
    db.init_db()
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        rows=conn.execute("SELECT state_json FROM workflow_state WHERE id LIKE 'campaign:%' ORDER BY json_extract(state_json,'$.created_at') DESC")
        for row in rows:
            state=json.loads(row[0])
            if state.get("trashed"):
                continue
            for group,field in (("posts","image_file_path"),("reels","video_file_path")):
                for item in state.get(group) or []:
                    if item.get(field):
                        yield dict(campaign=state["campaign_name"],cid=state["campaign_id"],
                                   brand=state["business_details"]["name"],day=item["day"],kind=group,
                                   path=item[field],cover=item.get("thumbnail_file_path"),
                                   text=item.get("caption") or item.get("voiceover_text",""))
