import os
import json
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
    business_name = config.get("business", {}).get("name", "Brew & Bloom Cafe")
    
    days_to_process = [d for d in content_plan.get("days", []) if d.get("format") == "post"]
    posts_results = []
    
    outputs_dir = config.get("paths", {}).get("posts", "outputs/posts")
    os.makedirs(outputs_dir, exist_ok=True)
    
    generator = ImageClient(config)

    creative = state.get("creative_assets") or {"posts": [], "reels": []}
    creative_posts = {p.get("day"): p for p in creative.get("posts", []) if isinstance(p, dict)}
    
    for day_data in days_to_process:
        day_num = day_data["day"]
        logger.info(f"Generating creative for Day {day_num} (Post)...")
        
        creative_post = creative_posts.get(day_num, {})
        caption = creative_post.get("caption", day_data["hook"])
        hashtags = creative_post.get("hashtags", ["#BrewAndBloom", "#PuneCafe", "#MonsoonVibes"])
        optimized_prompt = creative_post.get("image_prompt") or (
            f"{day_data.get('topic', '')}. {day_data.get('content_idea', '')}. "
            "Photorealistic Instagram feed image, cozy cafe mood, warm natural light, no text, no logo."
        )
            
        # 3. Generate Image using the boosted optimized prompt
        file_name = f"day_{day_num}_post.png"
        file_path = os.path.join(outputs_dir, file_name)
        
        # Boost with high-aesthetic coffee house and professional photography keywords
        boosted_prompt = optimized_prompt
        if "photorealistic" not in boosted_prompt.lower():
            boosted_prompt += ", photorealistic, professional food photography, cozy warm cafe lighting, depth of field, high-end commercial shot, 8k resolution"
        else:
            boosted_prompt += ", professional food photography, cozy warm cafe bokeh, depth of field"
            
        success = generator.generate(boosted_prompt, (1080, 1350), file_path)
        
        if not success:
            logger.warning(f"Image generation failed for Day {day_num}. Resorting to local fallback card.")
            fallback_gen = LocalFallbackImageGenerator()
            fallback_gen.generate(
                prompt=f"{day_data['topic']} - {day_data['hook']}",
                size=(1080, 1350),
                filepath=file_path
            )
            
        posts_results.append({
            "day": day_num,
            "optimized_image_prompt": optimized_prompt,
            "image_prompt": optimized_prompt,
            "image_file_path": file_path,
            "caption": caption,
            "hashtags": hashtags
        })
        
        # Log ₹0 tool spend (HF Serverless + Qwen are free tier)
        provider_name = config.get("settings", {}).get("image_provider", "huggingface")
        state["spend_log"] = llm_helper.log_spend(state["spend_log"], "ImageAgent", f"Image Generator ({provider_name})", 0.0)

    state["posts"] = posts_results
    state["execution_logs"].append({
        "agent": "ImageAgent",
        "status": "success",
        "message": f"Generated {len(posts_results)} post creatives successfully."
    })
    return state
