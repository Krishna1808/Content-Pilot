import logging

from agents.image_generator import get_image_generator

logger = logging.getLogger("ContentPilot.ImageClient")


class ImageClient:
    """Image generation abstraction used by agents."""

    def __init__(self, config: dict):
        self.generator = get_image_generator(config)

    def generate(self, prompt: str, size: tuple[int, int], filepath: str) -> bool:
        return self.generator.generate(prompt, size, filepath)
