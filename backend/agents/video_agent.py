import os
import json
import logging
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy import ImageClip, AudioFileClip, CompositeVideoClip, CompositeAudioClip
from moviepy.video.fx import CrossFadeIn
from agents.state_model import AgentState
from agents.template_manager import load_template
import agents.llm_helper as llm_helper
from agents.image_generator import get_image_generator, LocalFallbackImageGenerator
from services.image_client import ImageClient

logger = logging.getLogger("ContentPilot.VideoAgent")

def sanitize_voiceover(text: str) -> str:
    """
    Remove stage directions, brackets, asterisks, narrator tags,
    and special characters so the TTS engine doesn't read them aloud.
    """
    import re
    # Remove bracketed stuff [like this]
    text = re.sub(r'\[[^\]]*\]', '', text)
    # Remove parenthetical stuff (like this)
    text = re.sub(r'\([^\)]*\)', '', text)
    # Remove asterisks *like this*
    text = re.sub(r'\*[^\*]*\*', '', text)
    # Remove speaker prefix like "Narrator:", "Voiceover:" (case-insensitive)
    text = re.sub(r'(?i)^\s*(voiceover|voice|narration|narrator|host|speaker|barista)\s*:\s*', '', text)
    # Remove quotation marks
    text = text.replace('"', '').replace('“', '').replace('”', '')
    # Condense whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def draw_subtitle_on_frame(frame, text, day_topic):
    """
    Draw subtitle text and topic overlay on a single video frame.
    Uses PIL to avoid ImageMagick/TextClip dependencies.
    """
    pil_img = Image.fromarray(frame)
    width, height = pil_img.size
    draw = ImageDraw.Draw(pil_img)
    
    # Elegant font selection for Windows environment
    try:
        font_title = ImageFont.truetype("arial.ttf", 36)
        font_sub = ImageFont.truetype("arial.ttf", 28)
    except Exception:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()
        
    # 1. Draw top topic banner
    draw.rectangle([0, 0, width, 180], fill=(44, 24, 16, 200)) # Dark brown banner
    draw.text((width // 2, 90), day_topic, fill=(245, 235, 224), font=font_title, anchor="mm", align="center")
    
    # 2. Draw bottom subtitle background box
    draw.rectangle([50, height - 350, width - 50, height - 100], fill=(26, 26, 26, 180)) # Translucent black box
    
    # Draw subtitles (wrap text if too long)
    words = text.split()
    lines = []
    current_line = []
    for word in words:
        current_line.append(word)
        if len(" ".join(current_line)) > 30:
            lines.append(" ".join(current_line))
            current_line = []
    if current_line:
        lines.append(" ".join(current_line))
        
    y_pos = height - 280
    for line in lines:
        draw.text((width // 2, y_pos), line, fill=(245, 235, 224), font=font_sub, anchor="mm", align="center")
        y_pos += 45
        
    return np.array(pil_img)


def apply_zoom(clip, zoom_ratio=0.06):
    """Applies a smooth Ken Burns zoom-in effect over the clip duration."""
    def effect(get_frame, t):
        frame = get_frame(t)
        h, w, c = frame.shape
        # Scale factor increases over time
        scale = 1.0 + (zoom_ratio * (t / clip.duration))
        new_w, new_h = int(w * scale), int(h * scale)
        
        # Resize frame using PIL
        img = Image.fromarray(frame)
        img_resized = img.resize((new_w, new_h), Image.Resampling.BILINEAR)
        
        # Center crop back to original dimensions
        x_offset = (new_w - w) // 2
        y_offset = (new_h - h) // 2
        img_cropped = img_resized.crop((x_offset, y_offset, x_offset + w, y_offset + h))
        return np.array(img_cropped)
        
    return clip.transform(effect)


def run_video_agent(state: AgentState) -> AgentState:
    logger.info("Starting Video Agent...")
    content_plan = state["content_plan"]
    strategy = state["strategy"]
    config = state["config"]
    
    brand_voice = strategy.get("tone", "Cozy and warm")
    biz = state["business_details"]
    issues = []
    
    # Process "reel" formats
    days_to_process = [d for d in content_plan.get("days", []) if d.get("format") == "reel"]
    reels_results = []
    
    outputs_dir = config.get("paths", {}).get("reels", "outputs/reels")
    os.makedirs(outputs_dir, exist_ok=True)
    
    img_generator = ImageClient(config)
    bg_music_path = config.get("settings", {}).get("bg_music_path", "assets/audio/monsoon_lofi.mp3")
    creative_reels = {
        r.get("day"): r
        for r in state.get("creative_assets", {}).get("reels", [])
        if isinstance(r, dict)
    }
    
    for day_data in days_to_process:
        day_num = day_data["day"]
        logger.info(f"Generating creative for Day {day_num} (Reel)...")
        
        script = ""
        scene_plan = []
        voiceover_text = ""
        reel_creative = creative_reels.get(day_num, {})
        script = reel_creative.get("script", day_data["content_idea"])
        scene_plan = reel_creative.get("scene_plan", [])
        voiceover_text = reel_creative.get("voiceover_text", day_data["hook"])
            
        # Fallback values if API fails or returned empty
        audio_duration = 0
        if not scene_plan or not reel_creative.get("voiceover_text"):
            issues.append(f"Day {day_num}: using a draft storyboard")
        if not scene_plan:
            voiceover_text = f"{day_data['hook']} {biz['name']}. {biz['usp']}. {day_data['cta']}."
            scene_plan = [
                {
                    "scene": 1, 
                    "description": f"{biz['category']}, {biz['usp']}, {day_data['topic']}, {brand_voice} mood, cinematic lighting",
                    "duration_sec": 7.0, 
                    "subtitle": day_data.get("hook", biz["name"])
                },
                {
                    "scene": 2, 
                    "description": f"Close up of {day_data.get('content_idea', 'product details')}, photorealistic, vertical format",
                    "duration_sec": 8.0, 
                    "subtitle": day_data.get("content_idea", "Discover more.")
                }
            ]
        if not voiceover_text:
            voiceover_text = day_data["hook"]
            
        voiceover_text = sanitize_voiceover(voiceover_text)
            
        # Define paths
        audio_path = os.path.join(outputs_dir, f"day_{day_num}_voiceover.mp3")
        video_path = os.path.join(outputs_dir, f"day_{day_num}_reel.mp4")
        
        # 2. Synthesize Voiceover Audio using edge-tts
        try:
            logger.info(f"Synthesizing voiceover audio to {audio_path} using edge-tts...")
            import asyncio
            import edge_tts
            
            # NeerjaNeural is an exceptionally warm, natural English-Indian neural voice
            voice = "en-IN-NeerjaNeural"
            
            async def generate_voice():
                communicate = edge_tts.Communicate(voiceover_text, voice)
                await communicate.save(audio_path)
                
            try:
                # Synchronously run async TTS communicate call
                asyncio.run(generate_voice())
            except RuntimeError:
                # Event loop already exists in this background worker thread
                loop = asyncio.new_event_loop()
                loop.run_until_complete(generate_voice())
                loop.close()
            
            # Load audio to get exact duration
            audio_clip = AudioFileClip(audio_path)
            audio_duration = audio_clip.duration
            logger.info(f"Audio synthesized successfully. Duration: {audio_duration:.2f}s")
        except Exception as tts_err:
            logger.error(f"Failed to synthesize voiceover with edge-tts: {tts_err}")
            audio_clip = None
            issues.append(f"Day {day_num}: voiceover unavailable")
            
        # 3. Generate individual images for each scene
        scene_clips = []
        temp_image_paths = []
        
        # Calculate proportional duration scaling to match voiceover duration
        # composite duration = sum(adjusted_durations) - (N-1)*overlap = audio_duration
        num_scenes = len(scene_plan)
        overlap = 0.5 if num_scenes > 1 else 0.0
        total_overlap = (num_scenes - 1) * overlap
        target_duration_sum = max(15.0, audio_duration) + total_overlap
        original_duration_sum = sum(s.get("duration_sec", 5.0) for s in scene_plan)
        if original_duration_sum == 0:
            original_duration_sum = 10.0
            
        for scene in scene_plan:
            scene_num = scene.get("scene", 1)
            raw_prompt = scene.get("image_prompt") or scene.get("description", biz["category"])
            subtitle_text = scene.get("subtitle", scene.get("description", ""))
            
            # Proportional scene duration adjustment
            orig_dur = scene.get("duration_sec", 5.0)
            adjusted_dur = orig_dur * (target_duration_sum / original_duration_sum)
            # Clip duration must be slightly positive
            adjusted_dur = max(2.0, adjusted_dur)
            
            scene_img_path = os.path.join(outputs_dir, f"day_{day_num}_scene_{scene_num}.png")
            temp_image_paths.append(scene_img_path)
            
            boosted_scene_prompt = f"{raw_prompt}, {brand_voice}, vertical cinematic shot, no text"
            # Render visual background using optimized prompt
            success = img_generator.generate(boosted_scene_prompt, (1080, 1920), scene_img_path)
            
            if not success:
                logger.warning(f"Failed to generate background for Day {day_num} Scene {scene_num}. Resorting to local PIL backdrop.")
                issues.append(f"Day {day_num} scene {scene_num}: local preview " + getattr(img_generator.generator, "error", ""))
                fallback = LocalFallbackImageGenerator(biz)
                fallback.generate(subtitle_text or raw_prompt, (1080, 1920), scene_img_path)
                
            # Compile scene clip
            try:
                # Load image and set duration
                clip = ImageClip(scene_img_path).with_duration(adjusted_dur)
                
                # Apply slow Ken Burns zoom
                clip = apply_zoom(clip, zoom_ratio=0.06)
                
                # Overlays (subtitles and banners) are removed for a cleaner, high-end visual look.
                
                scene_clips.append(clip)
            except Exception as clip_err:
                issues.append(f"Scene {scene_num} could not be rendered")
                logger.error(f"Error compiling scene clip {scene_num}: {clip_err}")
                
        # 4. Compile Reel using MoviePy Composite
        if scene_clips:
            try:
                logger.info(f"Compiling multi-scene timeline video to {video_path}...")
                
                # Overlap clips on timeline with crossfades
                timeline_clips = []
                current_time = 0.0
                
                for idx, clip in enumerate(scene_clips):
                    if idx > 0:
                        start_time = current_time - overlap
                        clip = clip.with_start(start_time).with_effects([CrossFadeIn(overlap)])
                        timeline_clips.append(clip)
                        current_time = start_time + clip.duration
                    else:
                        clip = clip.with_start(0.0)
                        timeline_clips.append(clip)
                        current_time = clip.duration
                        
                video_clip = CompositeVideoClip(timeline_clips)
                video_duration = video_clip.duration
                
                # 5. Mix Audio Tracks (Voiceover + Optional Background Music)
                audio_tracks = []
                if audio_clip:
                    audio_tracks.append(audio_clip)
                    
                if os.path.exists(bg_music_path):
                    try:
                        logger.info(f"Blending background music file: {bg_music_path}")
                        bg_music_clip = AudioFileClip(bg_music_path)
                        # Crop background track to match video and scale volume down
                        bg_music_clip = bg_music_clip.with_duration(video_duration).with_volume_scaled(0.12)
                        audio_tracks.append(bg_music_clip)
                    except Exception as bg_audio_err:
                        logger.warning(f"Could not load background music track: {bg_audio_err}")
                        
                if audio_tracks:
                    mixed_audio = CompositeAudioClip(audio_tracks)
                    video_clip = video_clip.with_audio(mixed_audio)
                    
                # 6. Render MP4 file via FFmpeg (high quality 24fps, medium preset)
                video_clip.write_videofile(
                    video_path,
                    fps=24,
                    codec="libx264",
                    audio_codec="aac",
                    preset="medium",
                    ffmpeg_params=["-movflags", "faststart", "-pix_fmt", "yuv420p"],
                    logger=None
                )
                
                # Close all handles to release resources
                video_clip.close()
                for c in scene_clips:
                    c.close()
                if audio_clip:
                    audio_clip.close()
                if 'bg_music_clip' in locals():
                    bg_music_clip.close()
                    
                logger.info(f"Reel video compiled successfully: {video_path}")
                
            except Exception as video_err:
                logger.error(f"MoviePy multi-scene compilation failed: {video_err}")
                issues.append(f"Day {day_num}: rendering failed")
                state["errors"].append(f"VideoAgent MoviePy failure: {str(video_err)}")
                continue
                
        # Clean up temporary scene background images to keep directory clean
        for temp_img in temp_image_paths:
            if os.path.exists(temp_img):
                try:
                    os.remove(temp_img)
                except Exception:
                    pass
                    
        if not scene_clips or not os.path.isfile(video_path):
            issues.append(f"Day {day_num}: video missing")
            continue
        reels_results.append({
            "day": day_num,
            "script": script,
            "scene_plan": scene_plan,
            "voiceover_text": voiceover_text,
            "video_file_path": video_path
        })
        
        # Log ₹0 tool spend (local tools / free API models used)
        state["spend_log"] = llm_helper.log_spend(state["spend_log"], "VideoAgent", "MoviePy Multi-scene Reel (Local)", 0.0)

    state["reels"] = reels_results
    state["execution_logs"].append({
        "agent": "VideoAgent",
        "status": "failed" if issues or len(reels_results) != 2 else "success",
        "message": "; ".join(issues) or f"Generated {len(reels_results)} reels successfully."
    })
    return state
