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
from services.usage import post as measured_post, measured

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
                response = measured("Pollinations images", requests.get,url, retry=attempt>0,timeout=25)
                if response.status_code == 200:
                    os.makedirs(os.path.dirname(filepath), exist_ok=True)
                    with open(filepath, "wb") as f:
                        f.write(response.content)
                    logger.info(f"Pollinations AI image successfully saved to: {filepath}")
                    return True
                elif response.status_code in (400, 401, 402, 403, 404):
                    logger.warning("Pollinations refused request (%s)", response.status_code)
                    return False
                elif response.status_code == 429:
                    logger.warning(f"Pollinations AI returned 429 (Rate Limit). Retrying in {delay}s...")
                else:
                    logger.warning(f"Pollinations AI returned status code {response.status_code}. Retrying in {delay}s...")
            except Exception as e:
                logger.error(f"Pollinations AI request failed: {e}. Retrying in {delay}s...")
            
            if attempt + 1 < max_retries:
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
                image = measured('Hugging Face images', client.text_to_image,
                    prompt + NO_TEXT_SUFFIX,
                    retry=attempt>0, model=self.model_id,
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

    def __init__(self, brand=None):
        self.brand = brand or {}

    def generate(self, prompt, size, filepath):
        import textwrap
        import re
        color = self.brand.get("color", "")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            color = "#5c6f59"
        width, height = size
        image = Image.new("RGB", size, "#faf5ea")
        draw = ImageDraw.Draw(image)
        draw.rectangle((60, 60, width-60, height-60), outline=color, width=6)
        draw.ellipse((width//2-60, 155, width//2+60, 275), fill=color)
        for label, y, size_px, lines in [
            (self.brand.get("name", "Content Pilot"), .29, 58, 2),
            (prompt, .54, 43, 6),
            (self.brand.get("location", ""), .78, 32, 2),
            ("D R A F T", .90, 26, 1),
        ]:
            text = "\n".join(textwrap.wrap(label, width=int(1260/size_px),
                                max_lines=lines, placeholder="…"))
            font = self._get_font(size_px)
            while draw.multiline_textbbox((0, 0), text, font=font)[2] > width-180 and size_px > 14:
                size_px -= 2
                font = self._get_font(size_px)
            draw.multiline_text((width//2, int(height*y)), text, anchor="mm",
                                align="center", fill="#392c24", font=font, spacing=12)
        image.save(filepath, "PNG")
        return True


class CloudflareImageGenerator(ImageGenerator):
    def __init__(self):
        self.error = ""

    def generate(self, prompt, size, filepath):
        import base64
        import io
        import re
        import requests
        account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
        token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
        if not re.fullmatch("[a-fA-F0-9]{32}", account) or not token:
            self.error = "Cloudflare credentials incomplete"
            return False
        if self.error:
            return False
        url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-1-schnell"
        try:
            reply = measured_post("Cloudflare images", url, headers={"Authorization": "Bearer " + token},
                                  json={"prompt": prompt[:2000], "steps": 4},
                                  timeout=60, allow_redirects=False)
            if reply.status_code != 200:
                self.error = f"Cloudflare HTTP {reply.status_code}"
                logger.warning(self.error)
                return False
            data = reply.content
            if "json" in reply.headers.get("Content-Type", ""):
                data = base64.b64decode(reply.json()["result"]["image"], validate=True)
            with Image.open(io.BytesIO(data)) as image:
                image.save(filepath, "PNG")
            return True
        except Exception as exc:
            logger.warning("Cloudflare image generation failed (%s)", type(exc).__name__)
            return False


def get_image_generator(config: dict) -> ImageGenerator:
    """Factory function to build image generator based on configuration."""
    settings = config.get("settings", {})
    provider = settings.get("image_provider", "huggingface")
    model_id = settings.get("image_model", "black-forest-labs/FLUX.1-schnell")
    inference_provider = settings.get("hf_image_inference_provider", "fal-ai")
    
    if provider != "local" and (provider == "cloudflare" or os.getenv("CLOUDFLARE_API_TOKEN")):
        return CloudflareImageGenerator()
    if provider == "huggingface":
        return HuggingFaceImageGenerator(model_id=model_id, provider=inference_provider)
    else:
        logger.info("Defaulting to local fallback image generator.")
        return LocalFallbackImageGenerator(config.get("business"))
