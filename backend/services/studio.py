"""Re-render or replace one post without changing the original files."""
from pathlib import Path
from uuid import uuid4

from agents.poster import render
from services.image_client import ImageClient
from services.visual_review import review_posters
from services.readiness import media_digest


def candidate(state, post, brief, regenerate=False, issue=None, preview=None, product=None):
    day = post["day"]
    root = Path(state["config"]["paths"]["posts"])
    token = uuid4().hex
    source = post.get("source_path") or post["image_file_path"]
    prompt = post.get("optimized_image_prompt") or post["image_prompt"]
    if product:
        from services.products import path
        source = path(product["id"])
        if preview is None:
            import shutil
            dest = root / "sources" / f"{day}_{token}.jpg"
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(source, dest)
            source = dest
    if regenerate:
        source = root / "sources" / f"{day}_{token}.png"
        source.parent.mkdir(exist_ok=True, parents=True)
        prompt = post["image_prompt"] + ", natural editorial photograph, " + brief["framing"]
        if issue:
            prompt += ", tightly focus on the subject, simple realistic proportions"
            if any(w in issue.lower() for w in ("finger", "hand", "anatom", "face")):
                prompt += ", empty scene without people or hands"
        prompt += ", plain surfaces, no writing, no signs, no letters, no logos"
        if not ImageClient(state["config"]).generate(prompt, (1080, 1350), str(source)):
            raise ValueError("Image generation unavailable. Your existing poster is unchanged.")
    dest = root / f"day_{day}_{token}.png"
    render(source, preview if preview is not None else dest, brief,
           state["business_details"], state.get("brand_logo"), state.get("media"))
    return dict(post, creative_brief=brief, source_path=str(source),
                product_names=[product["name"]] if product else [] if regenerate else post.get("product_names", []),
                image_file_path=str(dest), approved=False, optimized_image_prompt=prompt)


def inspect_posts(state, posts, repair):
    for index, post in enumerate(sorted(state["posts"], key=lambda p: p["day"])):
        post["vision_reviewer"] = "gemini" if index < 3 else "groq"
    brand = state.get("business_details", {})
    style = " · Brand style " + " ".join(str(brand.get(k, ""))[:20]
                                         for k in ("color", "accent", "typography"))
    def inspect(batch):
        return review_posters([dict(post, _style=style) for post in batch] if brand else batch)
    checks = inspect(posts)
    if not repair:
        return checks
    replacements = {}
    for check in checks:
        if check["status"] != "warning":
            continue
        day = check["day"]
        post = next(p for p in posts if p["day"] == day)
        if post.get("product_names") or not post.get("source_path") or post.get("repair") or post.get("approved"):
            continue
        # Replacing the underlying photograph cannot correct overlay typography.
        if any(term in check["note"].lower() for term in
               ("contrast", "font", "glyph", "headline", "clipped", "placeholder artifact")):
            check["note"] += " Edit the overlay in Creative Studio."
            continue
        post["repair"] = dict(issue=check["note"], result="original retained")
        try:
            replacements[day] = candidate(state, post, post["creative_brief"], True, check["note"])
        except (OSError, ValueError, RuntimeError):
            check["note"] += " Replacement failed. Original retained."
    if replacements:
        results = {c.get("day"): c for c in inspect(list(replacements.values()))}
        for check in checks:
            day = check.get("day")
            if day not in replacements:
                continue
            result = results.get(day)
            if result and result["status"] == "pass":
                try:
                    digest = media_digest(replacements[day]["image_file_path"])
                except OSError:
                    check["note"] += " Replacement unavailable. Original retained."
                    continue
                post = next(p for p in posts if p["day"] == day)
                post["repair"]["result"] = "replaced"
                from services.media_checks import fingerprint
                post.update(replacements[day], reviewed_sha256=digest, fingerprint=fingerprint(replacements[day]["image_file_path"]))
                check.clear()
                check.update(result)
                check["note"] = "Regenerated once. " + check["note"]
            else:
                check["note"] += " Replacement did not pass review. Original retained."
    return checks
