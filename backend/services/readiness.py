"""Derive campaign readiness from current validation and versioned post approvals."""


import hashlib


def media_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def visual_issue(report, day):
    verified = False
    for check in report.get("checks", []):
        item = check.get("item", "")
        if check.get("day") is not None and check["day"] != day:
            continue
        if item.startswith("Day ") and not item.startswith(f"Day {day} "):
            continue
        if check.get("status") in ("warning", "skipped"):
            return check.get("note") or "Visual review requires confirmation."
        if item.endswith("poster review") and check.get("status") == "pass" and (
                check.get("day") == day or item.startswith(f"Day {day} ")):
            verified = True
    return "" if verified else "No recorded visual review for this poster."


def refresh_readiness(state):
    report = state.get("review_report")
    if not report:
        return
    # Older campaigns only stored the combined export decision.
    report.setdefault("validation_passed", report.get("ready_for_export") is True)
    posts = state.get("posts") or []
    failed = (not report["validation_passed"] or bool(report.get("unsupported_claims_flagged"))
              or any(c.get("status") == "flag" for c in report.get("checks", []))
              or len(posts) != 5 or len(state.get("reels") or []) != 2)
    manual = False
    pending = []
    for post in posts:
        day = post["day"]
        issue = visual_issue(report, day)
        post["review_issue"] = issue
        if issue and post.get("accepted_issue") != issue:
            post["approved"] = False
            manual = True
        if not post.get("approved"):
            post["locked"] = False
            pending.append(day)
    pending_reels = [r["day"] for r in state.get("reels") or [] if not r.get("approved")]
    report["pending_reels"] = pending_reels
    needs_integrity_check = any(not asset.get("reviewed_sha256")
                                for asset in posts + (state.get("reels") or []))
    report.update(pending_days=pending, needs_integrity_check=needs_integrity_check,
                  status="failed" if failed else "manual" if manual or needs_integrity_check else
                         "pending" if pending or pending_reels else "verified",
                  ready_for_export=not failed and not pending and not pending_reels and not needs_integrity_check)
