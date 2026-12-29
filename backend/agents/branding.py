import base64
import io
from pathlib import Path
from typing import Literal
from PIL import Image, ImageOps, ImageFilter, ImageStat
from pydantic import BaseModel, Field
from services.products import Product

MUSIC = Path(__file__).resolve().parents[1] / "memory" / "music"


class Media(BaseModel):
    products: list[Product] = Field(default_factory=list, max_length=12)
    posters: bool = True
    reels: bool = True
    covers: bool = True
    corner: Literal["Top left", "Top right", "Bottom left", "Bottom right"] = "Top right"
    size: int = Field(14, ge=6, le=20)
    opacity: int = Field(85, ge=10, le=100)
    duration: Literal[15, 30, 60] = 15
    captions: Literal["Highlight", "Classic", "Off"] = "Highlight"
    transition: Literal["Crossfade", "Slide"] = "Crossfade"
    cover: Literal["Opening", "Closing"] = "Opening"
    rate: int = Field(0, ge=-20, le=20)
    voice: int = Field(100, ge=10, le=120)
    volume: int = Field(20, ge=0, le=60)
    track: str = Field("", pattern=r"^(?:[a-f0-9]{32}[.](?:mp3|wav))?$")


def watermark(data, options, top=200, bottom=1200):
    with Image.open(io.BytesIO(base64.b64decode(data.partition(",")[2], validate=True)),
                    formats=["PNG", "JPEG"]) as src:
        if src.width * src.height > 16000000:
            raise ValueError("Logo too large")
        icon = ImageOps.exif_transpose(src).convert("RGBA")
    limit = round(10.8 * options.size)
    scale = limit / max(icon.size)
    icon = icon.resize(tuple(max(1, round(d * scale)) for d in icon.size), Image.Resampling.LANCZOS)
    mask = icon.getchannel("A")
    light = ImageStat.Stat(icon.convert("L"), mask).mean[0] > 135 if mask.getbbox() else False
    # Outline follows the visible silhouette, keeping transparent corners clear.
    tile = Image.new("RGBA", (icon.width + 16, icon.height + 16), "black" if light else "white")
    alpha = Image.new("L", tile.size)
    alpha.paste(mask, (8, 8))
    tile.putalpha(alpha.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(2)))
    tile.alpha_composite(icon, (8, 8))
    tile.putalpha(tile.getchannel("A").point(lambda a: a * options.opacity / 100))
    x = 60 if options.corner.endswith("left") else 960 - tile.width
    y = top if options.corner.startswith("Top") else bottom - tile.height
    return tile, (x, y)
