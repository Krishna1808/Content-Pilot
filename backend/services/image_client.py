import logging
from PIL import Image, ImageOps
from agents.image_generator import get_image_generator, LocalFallbackImageGenerator


class ImageClient:
    def __init__(self, config):
        self.generator = get_image_generator(config)

    def generate(self, prompt, size, filepath):
        if isinstance(self.generator, LocalFallbackImageGenerator):
            return False
        try:
            if not self.generator.generate(prompt, size, filepath):
                return False
            with Image.open(filepath) as source:
                image = ImageOps.fit(source.convert("RGB"), size, method=Image.Resampling.LANCZOS)
            image.save(filepath, "PNG")
            return True
        except Exception as exc:
            logging.warning("Invalid image response: %s", exc)
            return False
