from services.progress import detail
import os
import logging
import numpy as np
from PIL import Image
from agents.reel_plan import direction, storyboard
from agents.branding import Media, MUSIC
from services.products import matches, compose
from agents.reel_effects import make_cover, overlays, sentence_times, soundtrack
from moviepy import VideoFileClip, vfx, ImageClip, AudioFileClip, CompositeVideoClip, CompositeAudioClip
from moviepy.video.fx import CrossFadeIn
from agents.state_model import AgentState
import agents.llm_helper as llm_helper
from agents.image_generator import LocalFallbackImageGenerator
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

def apply_zoom(clip, motion=0, zoom_ratio=0.06):
    """Applies a smooth Ken Burns zoom-in effect over the clip duration."""
    def effect(get_frame, t):
        frame = get_frame(t)
        h, w, c = frame.shape
        progress = t / clip.duration
        scale = 1 + zoom_ratio * (progress, 1-progress, 1, 1)[motion]
        new_w, new_h = int(w * scale), int(h * scale)
        
        # Resize frame using PIL
        img = Image.fromarray(frame)
        img_resized = img.resize((new_w, new_h), Image.Resampling.BILINEAR)
        
        # Center crop back to original dimensions
        x_offset = round((new_w - w) * (.5, .5, progress, 1-progress)[motion])
        y_offset = (new_h - h) // 2
        img_cropped = img_resized.crop((x_offset, y_offset, x_offset + w, y_offset + h))
        return np.array(img_cropped)
        
    return clip.transform(effect)


def run_video_agent(state: AgentState, reuse=None, replace_scene=None) -> AgentState:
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
    options = Media(**state.get("media", {}))
    logo = state.get("brand_logo")
    creative_reels = {
        r.get("day"): r
        for r in state.get("creative_assets", {}).get("reels", [])
        if isinstance(r, dict)
    }
    
    for day_data in days_to_process:
        day_num = day_data["day"]
        stage = f"Reel {len(reels_results)+1} of {len(days_to_process)} · Day {day_num}"
        detail(state, stage+" · Recording narration")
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
        words = []
        bg_music_clip = video_clip = None
        visual = direction(reel_creative, biz, brand_voice)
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
                communicate = edge_tts.Communicate(voiceover_text, voice, rate=f"{options.rate:+d}%", boundary="WordBoundary")
                words.clear()
                with open(audio_path, "wb") as output:
                    async for event in communicate.stream():
                        if event["type"] == "audio":
                            output.write(event["data"])
                        elif event["type"] == "WordBoundary":
                            start = event["offset"] / 10_000_000
                            words.append((start, event["text"], start + event["duration"]/10_000_000))
                
            try:
                # Synchronously run async TTS communicate call
                from services.usage import measured
                measured("Edge narration",asyncio.run,generate_voice())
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
        scene_files = []
        
        scene_plan = storyboard(scene_plan, day_data, audio_duration if scene_plan[0].get("manual_timing") else max(options.duration,audio_duration),
                                sentence_times(voiceover_text, words))
        cover_path = os.path.join(outputs_dir, f"day_{day_num}_cover.png")
        overlap = 0.5
        for scene in scene_plan:
            scene_num = scene["scene"]
            detail(state, f"{stage} · Shot {scene_num} of {len(scene_plan)}")
            raw_prompt = scene.get("image_prompt") or scene.get("description") or day_data["content_idea"]
            subtitle_text = scene["subtitle"]
            adjusted_dur = scene["duration_sec"] + (overlap if scene_num < len(scene_plan) else 0)

            scene_img_path = os.path.join(outputs_dir, f"day_{day_num}_scene_{scene_num}.png")
            if reuse and scene_num != replace_scene:
                scene_img_path = reuse[scene_num - 1]
            scene_files.append(scene_img_path)
            
            boosted_scene_prompt = f"{visual}. {raw_prompt}. No text, signage or logos."
            # Render visual background using optimized prompt
            if reuse and scene_num != replace_scene:
                success = True
            else:
                products = matches(state, raw_prompt, scene.get("description"), scene.get("products"))
                scene["product_names"] = [p["name"] for p in products]
                if len(products)==1 and products[0].get("clip"):
                    import shutil
                    from services.products import path
                    scene_img_path = scene_files[-1] = scene_img_path[:-4]+".mp4"
                    shutil.copyfile(path(products[0]["clip"]).with_suffix(".mp4"),scene_img_path)
                    success = True
                else:
                    success = (compose(products, (1080,1920), scene_img_path,scene_num-1) if products else
                               img_generator.generate(boosted_scene_prompt, (1080, 1920), scene_img_path))
            
            if not success:
                logger.warning(f"Failed to generate background for Day {day_num} Scene {scene_num}. Resorting to local PIL backdrop.")
                issues.append(f"Day {day_num} scene {scene_num}: local preview " + getattr(img_generator.generator, "error", ""))
                fallback = LocalFallbackImageGenerator(biz)
                fallback.generate(subtitle_text or raw_prompt, (1080, 1920), scene_img_path)
                
            # Compile scene clip
            try:
                if scene_img_path.endswith(".mp4"):
                    clip = VideoFileClip(scene_img_path,audio=False).with_effects([vfx.Loop(duration=adjusted_dur)])
                else:
                    clip = ImageClip(scene_img_path).with_duration(adjusted_dur)
                    clip = apply_zoom(clip, (scene_num-1) % 4)
                scene_clips.append(clip)
            except Exception as clip_err:
                issues.append(f"Scene {scene_num} could not be rendered")
                logger.error(f"Error compiling scene clip {scene_num}: {clip_err}")
                
        # 4. Compile Reel using MoviePy Composite
        scene_clips_failed = False
        if scene_clips:
            try:
                logger.info(f"Compiling multi-scene timeline video to {video_path}...")
                
                # Overlap clips on timeline with crossfades
                timeline_clips = []
                if len(scene_clips) != len(scene_plan):
                    raise ValueError("Incomplete scene timeline")
                for idx, (clip, scene) in enumerate(zip(scene_clips, scene_plan)):
                    if idx:
                        if options.transition == "Slide":
                            clip = clip.with_position(lambda t: (int(1080*max(0, 1-t/overlap)**2), 0))
                        else:
                            clip = clip.with_effects([CrossFadeIn(overlap)])
                    timeline_clips.append(clip.with_start(scene["start_sec"]))

                video_duration = scene_plan[-1]["start_sec"] + scene_plan[-1]["duration_sec"]
                timeline_clips.extend(overlays(scene_plan, biz, words, options, logo, video_duration))
                video_clip = CompositeVideoClip(timeline_clips, size=(1080, 1920), bg_color=(0,0,0))
                pick = 0 if options.cover == "Opening" else -1
                make_cover(scene_clips[pick].get_frame(0), scene_plan[pick], biz, options, logo, cover_path)
                audio_tracks = []
                if audio_clip:
                    audio_tracks.append(audio_clip.with_volume_scaled(options.voice/100))
                if options.track and options.volume:
                    bg_music_clip = AudioFileClip(str(MUSIC / options.track))
                    audio_tracks.append(soundtrack(bg_music_clip, video_duration, audio_duration, options.volume))
                if audio_tracks:
                    mixed_audio = CompositeAudioClip(audio_tracks)
                    video_clip = video_clip.with_audio(mixed_audio)
                    
                # 6. Render MP4 file via FFmpeg (high quality 24fps, medium preset)
                detail(state, stage+" · Encoding MP4")
                video_clip.write_videofile(
                    video_path,
                    fps=24,
                    codec="libx264",
                    audio_codec="aac",
                    temp_audiofile=os.path.join(outputs_dir, f"day_{day_num}_mix.m4a"),
                    preset="veryfast",
                    ffmpeg_params=["-movflags", "faststart", "-pix_fmt", "yuv420p"],
                    logger=None
                )
                
                logger.info(f"Reel video compiled successfully: {video_path}")
                
            except Exception as video_err:
                logger.error(f"MoviePy multi-scene compilation failed: {video_err}")
                issues.append(f"Day {day_num}: rendering failed")
                state["errors"].append(f"VideoAgent MoviePy failure: {str(video_err)}")
                scene_clips_failed = True
            finally:
                for resource in [video_clip, *scene_clips, audio_clip, bg_music_clip]:
                    if resource:
                        resource.close()

        if scene_clips_failed or not scene_clips or not os.path.isfile(video_path):
            issues.append(f"Day {day_num}: video missing")
            continue
        reels_results.append({
            "day": day_num,
            "script": script,
            "visual_direction": visual,
            "scene_plan": scene_plan,
            "voiceover_text": voiceover_text,
            "scene_files": scene_files,
            "thumbnail_file_path": cover_path,
            "video_file_path": video_path
        })
        
        # Log ₹0 tool spend (local tools / free API models used)
        state["spend_log"] = llm_helper.log_spend(state["spend_log"], "VideoAgent", "MoviePy Multi-scene Reel (Local)", 0.0)

    state["reels"] = reels_results
    state["execution_logs"].append({
        "agent": "VideoAgent",
        "status": "failed" if issues or len(reels_results) != (1 if reuse else 2) else "success",
        "message": "; ".join(issues) or f"Generated {len(reels_results)} reels successfully."
    })
    return state
