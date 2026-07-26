import os
import time
import logging
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger("ContentPilot.ImageGenerator")

class ImageGenerator:
    """Base interface for all Image Generators."""
    def generate(self, prompt: str, size: tuple, filepath: str) -> bool:
        """
        Generate an image and save it to the specified filepath.
        Returns True if successful, False otherwise.
        """
        raise NotImplementedError("Must implement generate method.")


import urllib.parse
import requests

# Appended to every image prompt to suppress hallucinated text / watermarks
NO_TEXT_SUFFIX = ", no text, no letters, no words, no watermark, no logo, no captions, photorealistic"

class PollinationsImageGenerator(ImageGenerator):
    """Generates images using Pollinations AI (free, no key needed)."""
    def generate(self, prompt: str, size: tuple, filepath: str) -> bool:
        import random
        width, height = size
        clean_prompt = prompt + NO_TEXT_SUFFIX
        encoded_prompt = urllib.parse.quote(clean_prompt)
        # Using a random seed forces the model to bypass caching and resolves 429 errors
        seed = random.randint(1, 999999)
        url = f"https://image.pollinations.ai/p/{encoded_prompt}?width={width}&height={height}&nologo=true&seed={seed}"
        
        max_retries = 3
        delay = 3.0
        
        for attempt in range(max_retries):
            try:
                logger.info(
                    f"Attempting image generation via Pollinations AI [Attempt {attempt + 1}/{max_retries}]: "
                    f"{prompt[:50]}..."
                )
                response = requests.get(url, timeout=25)
                if response.status_code == 200:
                    os.makedirs(os.path.dirname(filepath), exist_ok=True)
                    with open(filepath, "wb") as f:
                        f.write(response.content)
                    logger.info(f"Pollinations AI image successfully saved to: {filepath}")
                    return True
                elif response.status_code == 429:
                    logger.warning(f"Pollinations AI returned 429 (Rate Limit). Retrying in {delay}s...")
                else:
                    logger.warning(f"Pollinations AI returned status code {response.status_code}. Retrying in {delay}s...")
            except Exception as e:
                logger.error(f"Pollinations AI request failed: {e}. Retrying in {delay}s...")
            
            time.sleep(delay)
            delay += 2.0
            
        return False


class HuggingFaceImageGenerator(ImageGenerator):
    """Generates images using the Hugging Face Serverless Inference API."""
    def __init__(self, model_id: str = "black-forest-labs/FLUX.1-schnell", provider: str = "fal-ai"):
        self.model_id = model_id
        self.provider = provider
        # Look up API key in environment (loaded from .env)
        self.api_key = os.environ.get("HF_IMAGE_KEY", "").strip() or os.environ.get("HF_API_KEY", "").strip()
        self.api_url = f"https://router.huggingface.co/{self.provider}"

    def generate(self, prompt: str, size: tuple, filepath: str) -> bool:
        if not self.api_key:
            logger.warning("HF_API_KEY is not set. Trying Pollinations AI fallback.")
            return PollinationsImageGenerator().generate(prompt, size, filepath)

        # Handle Hugging Face provider/model loading retry loop.
        max_retries = 3
        delay = 5.0
        
        for attempt in range(max_retries):
            try:
                logger.info(
                    f"Sending prompt to Hugging Face provider {self.provider} "
                    f"({self.model_id}) [Attempt {attempt + 1}/{max_retries}]..."
                )
                from huggingface_hub import InferenceClient

                client = InferenceClient(
                    provider=self.provider,
                    api_key=self.api_key,
                )
                image = client.text_to_image(
                    prompt + NO_TEXT_SUFFIX,
                    model=self.model_id,
                    width=size[0],
                    height=size[1],
                )
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                image.save(filepath, "PNG")
                logger.info(f"Image successfully generated and saved to: {filepath}")
                return True
                
            except Exception as e:
                logger.error(f"Hugging Face request failed: {e}")
                # If payment required, break immediately to save retry time
                if "402" in str(e) or "Payment Required" in str(e):
                    logger.warning("Hugging Face credits depleted (402). Falling back to Pollinations AI immediately.")
                    break
                time.sleep(min(delay, 15.0))
                delay *= 1.6
                
        # If Hugging Face failed, try Pollinations AI
        logger.warning("Hugging Face image generation failed. Trying Pollinations AI fallback.")
        return PollinationsImageGenerator().generate(prompt, size, filepath)


class LocalFallbackImageGenerator(ImageGenerator):
    """Local visual backup generator — produces a premium branded card using Pillow only."""

    # Common font paths to try on Windows/Linux
    _FONT_CANDIDATES = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/Georgia.ttf",
        "C:/Windows/Fonts/calibri.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]

    def _get_font(self, size: int) -> ImageFont.ImageFont:
        for path in self._FONT_CANDIDATES:
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, size)
                except Exception:
                    pass
        return ImageFont.load_default()

    def _draw_centered(self, draw: ImageDraw.ImageDraw, y: int, text: str,
                       font: ImageFont.ImageFont, fill: tuple, width: int):
        """Draw text horizontally centered at y using textbbox (no anchor needed)."""
        try:
            bbox = draw.textbbox((0, 0), text, font=font)
            text_w = bbox[2] - bbox[0]
            x = (width - text_w) // 2
        except Exception:
            x = width // 4  # rough fallback
        draw.text((x, y), text, fill=fill, font=font)

    def generate(self, prompt: str, size: tuple, filepath: str) -> bool:
        logger.info(f"Generating local fallback aesthetic card ({size[0]}x{size[1]})...")
        try:
            width, height = size
            cx = width // 2  # horizontal center

            # ── Background ──────────────────────────────────────────────
            img = Image.new("RGB", (width, height), color=(18, 10, 5))
            draw = ImageDraw.Draw(img)

            # Warm layered bands (faux gradient)
            draw.rectangle([0, 0, width, int(height * 0.38)], fill=(34, 17, 8))
            draw.rectangle([0, int(height * 0.62), width, height], fill=(12, 6, 2))

            # ── Gold double border ───────────────────────────────────────
            m = int(width * 0.045)
            draw.rectangle([m, m, width - m, height - m],
                           outline=(185, 145, 75), width=3)
            draw.rectangle([m + 10, m + 10, width - m - 10, height - m - 10],
                           outline=(185, 145, 75), width=1)

            # ── Drawn coffee cup (pure shapes, no emoji) ─────────────────
            cup_y = int(height * 0.12)
            cup_w, cup_h = int(width * 0.18), int(height * 0.14)
            cup_x = cx - cup_w // 2

            # Cup body (rounded rect approximated with ellipse + rect)
            draw.rounded_rectangle(
                [cup_x, cup_y, cup_x + cup_w, cup_y + cup_h],
                radius=int(cup_w * 0.15),
                fill=(185, 145, 75)
            )
            # Cup handle (arc-like oval)
            handle_x = cup_x + cup_w - int(cup_w * 0.08)
            handle_y = cup_y + int(cup_h * 0.2)
            draw.ellipse(
                [handle_x, handle_y,
                 handle_x + int(cup_w * 0.35), handle_y + int(cup_h * 0.55)],
                outline=(185, 145, 75), width=int(width * 0.012), fill=None
            )
            # Saucer
            saucer_y = cup_y + cup_h + int(height * 0.006)
            saucer_w = int(cup_w * 1.3)
            draw.ellipse(
                [cx - saucer_w // 2, saucer_y,
                 cx + saucer_w // 2, saucer_y + int(height * 0.022)],
                fill=(160, 120, 55)
            )
            # Steam wisps (simple vertical strokes)
            steam_h = int(height * 0.055)
            for sx_offset in [-int(cup_w * 0.22), 0, int(cup_w * 0.22)]:
                sx = cx + sx_offset
                sy_bot = cup_y - int(height * 0.008)
                sy_top = sy_bot - steam_h
                draw.line([(sx, sy_bot), (sx, sy_top)],
                          fill=(185, 145, 75), width=int(width * 0.007))

            # ── Fonts ────────────────────────────────────────────────────
            font_brand = self._get_font(int(width * 0.072))
            font_sub   = self._get_font(int(width * 0.040))
            font_tag   = self._get_font(int(width * 0.028))

            # ── Brand name ───────────────────────────────────────────────
            brand_y = int(height * 0.38)
            self._draw_centered(draw, brand_y, "Brew & Bloom Cafe",
                                font_brand, (240, 225, 190), width)

            # ── Gold divider ─────────────────────────────────────────────
            div_y = int(height * 0.52)
            pad = int(width * 0.18)
            draw.line([(pad, div_y), (width - pad, div_y)],
                      fill=(185, 145, 75), width=1)

            # ── Prompt excerpt ───────────────────────────────────────────
            raw = prompt.split(",")[0].strip()
            desc = (raw[:52] + "...") if len(raw) > 52 else raw
            self._draw_centered(draw, int(height * 0.56), desc,
                                font_sub, (195, 160, 105), width)

            # ── Location tagline ─────────────────────────────────────────
            self._draw_centered(draw, int(height * 0.70),
                                "Koregaon Park  |  Pune, Maharashtra",
                                font_tag, (130, 100, 60), width)

            # ── Decorative corner dots ───────────────────────────────────
            dot_r = int(width * 0.012)
            for dx, dy in [(m + 28, m + 28), (width - m - 28, m + 28),
                           (m + 28, height - m - 28), (width - m - 28, height - m - 28)]:
                draw.ellipse([dx - dot_r, dy - dot_r, dx + dot_r, dy + dot_r],
                             fill=(185, 145, 75))

            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            img.save(filepath, "PNG")
            logger.info(f"Local fallback card written to: {filepath}")
            return True
        except Exception as e:
            logger.error(f"Failed to generate local fallback image: {e}")
            return False


def get_image_generator(config: dict) -> ImageGenerator:
    """Factory function to build image generator based on configuration."""
    settings = config.get("settings", {})
    provider = settings.get("image_provider", "huggingface")
    model_id = settings.get("image_model", "black-forest-labs/FLUX.1-schnell")
    inference_provider = settings.get("hf_image_inference_provider", "fal-ai")
    
    if provider == "huggingface":
        return HuggingFaceImageGenerator(model_id=model_id, provider=inference_provider)
    else:
        logger.info("Defaulting to local fallback image generator.")
        return LocalFallbackImageGenerator()
