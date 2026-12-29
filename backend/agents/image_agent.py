from services.progress import detail
import os
from PIL import Image
from agents.poster import direct, render, LAYOUTS
from services.products import matches, compose
import logging
from agents.state_model import AgentState
from agents.template_manager import load_template
import agents.llm_helper as llm_helper
from agents.image_generator import get_image_generator, LocalFallbackImageGenerator
from services.image_client import ImageClient
from services.llm_client import LLMClient

logger = logging.getLogger("ContentPilot.ImageAgent")

def run_image_agent(state: AgentState) -> AgentState:
    logger.info("Starting Image Agent...")
    content_plan = state["content_plan"]
    strategy = state["strategy"]
    config = state["config"]
    
    brand_voice = strategy.get("tone", "Cozy and warm")
    biz = state["business_details"]
    issues = []
    import re
    tags = ["#" + re.sub(r"[^\w]", "", item) for item in
            (biz["name"], biz["category"], biz["location"], "BehindTheScenes",
             "DiscoverMore", "Community", "InFocus", "NewIdeas")]
    tags = list(dict.fromkeys(tag for tag in tags if len(tag) > 1))[:5]
    
    days_to_process = [d for d in content_plan.get("days", []) if d.get("format") == "post"]
    posts_results = []
    
    outputs_dir = config.get("paths", {}).get("posts", "outputs/posts")
    os.makedirs(outputs_dir, exist_ok=True)
    
    generator = ImageClient(config)

    creative = state.get("creative_assets") or {"posts": [], "reels": []}
    creative_posts = {p.get("day"): p for p in creative.get("posts", []) if isinstance(p, dict)}
    
    used = set()
    for day_data in days_to_process:
        day_num = day_data["day"]
        detail(state, f"Poster {len(posts_results)+1} of {len(days_to_process)} · Day {day_num}")
        logger.info(f"Generating creative for Day {day_num} (Post)...")
        
        creative_post = creative_posts.get(day_num, {})
        caption = creative_post.get("caption")
        hashtags = creative_post.get("hashtags")
        if not caption or not hashtags or not creative_post.get("image_prompt"):
            issues.append(f"Day {day_num}: incomplete copy, using draft details")
        if not caption:
            caption = f"{day_data['hook']} — {biz['name']} · {biz['usp']}. {day_data['cta']} in the comments or by direct message."
        hashtags = hashtags or tags
        optimized_prompt = creative_post.get("image_prompt") or (
            f"{biz['category']}, {biz['usp']}. {day_data['content_idea']}"
        )
        file_path = os.path.join(outputs_dir, f"day_{day_num}_post.png")
        brief = direct(day_data, creative_post, biz)
        previous = next(iter(state.get("memory", [])), {}).get("posts", [])
        last = previous[len(posts_results)].get("layout") if len(previous)>len(posts_results) else None
        if brief["layout"] in used or brief["layout"] == last:
            alternative = next((style for style in sorted(LAYOUTS, key=lambda layout: sum(p.get("layout")==layout for p in previous))
                                if style not in used and style != last), "split")
            brief = direct(day_data, dict(creative_post, layout=alternative), biz)
        used.add(brief["layout"])
        boosted_prompt = f"{optimized_prompt}, {brand_voice}, editorial photography, natural light, {brief['framing']}, no text"
        sources = os.path.join(outputs_dir, "sources")
        os.makedirs(sources, exist_ok=True)
        source = os.path.join(sources, f"day_{day_num}.png")
        products = matches(state, day_data["topic"], brief["headline"], creative_post.get("products"), optimized_prompt)
        # A tall journal column needs stacked panels instead of a second horizontal crop.
        photo_size = (810, 1347) if brief["layout"] == "journal" and len(products)>1 else (1080, 1350)
        success = (compose(products, photo_size, source, len(posts_results)) if products
                   else generator.generate(boosted_prompt, (1080, 1350), source))
        if success:
            try:
                render(source, file_path, brief, biz, state.get("brand_logo"), state.get("media"))
            except (ValueError, OSError, Image.DecompressionBombError):
                logger.exception("Poster rendering failed")
                issues.append(f"Day {day_num}: poster rendering failed")
                success = False
        
        if not success:
            logger.warning(f"Image generation failed for Day {day_num}. Resorting to local fallback card.")
            issues.append(f"Day {day_num}: local preview " + getattr(generator.generator, "error", ""))
            fallback_gen = LocalFallbackImageGenerator(biz)
            fallback_gen.generate(
                prompt=f"{day_data['topic']} - {day_data['hook']}",
                size=(1080, 1350),
                filepath=file_path
            )
            
        posts_results.append({
            "day": day_num,
            "creative_brief": brief,
            "product_names": [p["name"] for p in products],
            "source_path": source if success else None,
            "optimized_image_prompt": boosted_prompt,
            "image_prompt": optimized_prompt,
            "image_file_path": file_path,
            "caption": caption,
            "hashtags": hashtags
        })
        
        # Log ₹0 tool spend (HF Serverless + Qwen are free tier)
        provider_name = "Product library" if products else type(generator.generator).__name__ if success else "Local preview"
        state["spend_log"] = llm_helper.log_spend(state["spend_log"], "ImageAgent", f"Image Generator ({provider_name})", 0.0)

    state["posts"] = posts_results
    state["execution_logs"].append({
        "agent": "ImageAgent",
        "status": "failed" if issues else "success",
        "message": "; ".join(issues) or f"Generated {len(posts_results)} post creatives successfully."
    })
    return state
