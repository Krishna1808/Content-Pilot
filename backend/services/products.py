"""Keep product originals local, normalized and independent of campaign versions."""
from io import BytesIO
from pathlib import Path
import re
from uuid import uuid4

from PIL import Image, ImageOps
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1] / "memory" / "products"


class Product(BaseModel):
    name: str = Field(min_length=2, max_length=60, pattern=r"^\S(?:[^\r\n]*\S)$")
    id: str = Field(pattern=r"^[0-9a-f]{32}$")


def store_photo(data):
    with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as source:
        if source.width * source.height > 16000000 or min(source.size) < 300 or source.is_animated:
            raise ValueError("Use a still image between 300px per side and 16 megapixels.")
        photo = ImageOps.exif_transpose(source).convert("RGBA")
        photo.thumbnail((3000,3000), Image.Resampling.LANCZOS)
        clean = Image.new("RGB", photo.size, "#faf6ee")
        clean.paste(photo, mask=photo.getchannel("A"))
    ROOT.mkdir(parents=True, exist_ok=True)
    token = uuid4().hex
    clean.save(ROOT / (token+".jpg"),quality=95)
    return token


def path(token):
    if not isinstance(token,str) or not re.fullmatch("[0-9a-f]{32}", token):
        raise ValueError("Invalid product ID")
    return ROOT / (token+".jpg")


def matches(state, *fields):
    text = " ".join(str(v) for v in fields if v).casefold()
    labels = sorted(state.get("media",{}).get("products",[]), key=lambda p:-len(p["name"]))
    found = []
    for product in labels:
        pattern = r"(?<!\w)" + re.escape(product["name"].casefold()) + r"(?!\w)"
        text, count = re.subn(pattern," ",text)
        if count:
            found.append(product)
    return found[:3]


def compose(products, size, dest):
    """Place real photographs in separate panels without synthesizing the product."""
    width,height = size
    portrait = height > width * 1.5
    result = Image.new("RGB", size, "#faf6ee")
    extent = height if portrait else width
    for i, product in enumerate(products):
        start = i * extent // len(products)
        end = (i+1)*extent//len(products) - (5 if i+1<len(products) else 0)
        box = (width,end-start) if portrait else (end-start,height)
        with Image.open(path(product["id"])) as src:
            result.paste(ImageOps.fit(src,box,Image.Resampling.LANCZOS), (0,start) if portrait else (start,0))
    result.save(dest, "PNG")
    return True
