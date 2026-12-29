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
    angles: list[str] = Field(default_factory=list,max_length=4)
    clip: str = Field(default="",pattern=r"^(?:[0-9a-f]{32})?$")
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


def store_clip(data):
    from imageio_ffmpeg import get_ffmpeg_exe
    from tempfile import TemporaryDirectory
    import subprocess
    if data[4:8]!=b"ftyp":
        raise ValueError("Choose an MP4.")
    ROOT.mkdir(parents=True,exist_ok=True)
    token=uuid4().hex
    with TemporaryDirectory(dir=ROOT) as temp:
        source=Path(temp)/"source.mp4"
        source.write_bytes(data)
        output=Path(temp)/"clip.mp4"
        try:
            subprocess.run([get_ffmpeg_exe(),"-v","error","-protocol_whitelist","file",
                            "-f","mov","-i",str(source),"-t","30","-an","-sn","-dn",
                            "-map_metadata","-1","-vf","fps=24,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
                            "-pix_fmt","yuv420p","-c:v","libx264","-preset","veryfast","-movflags","+faststart",str(output)],
                           check=True,timeout=100,capture_output=True)
            from moviepy.video.io.ffmpeg_reader import ffmpeg_parse_infos
            if ffmpeg_parse_infos(str(output)).get("duration",0)<1:
                raise ValueError("Choose at least one second of footage.")
        except (subprocess.SubprocessError,OSError,KeyError) as exc:
            raise ValueError("Unable to read MP4.") from exc
        output.replace(ROOT/(token+".mp4"))
    return token


def matches(state, *fields):
    """Prefer declared product tags and veto explicitly excluded names."""
    labels = sorted(state.get("media",{}).get("products",[]), key=lambda p:-len(p["name"]))
    def text(value):
        return " ".join(re.findall(r"\w+", str(value).casefold()))
    tags = [text(tag) for f in fields if isinstance(f,list) for tag in f if isinstance(tag,str)]
    lines = [str(f).casefold() for f in fields if isinstance(f,str)]
    excluded = []
    for line in lines + [state.get("business_details",{}).get("brief","").casefold()]:
        excluded.extend(text(fragment) for fragment in re.findall(
            r"\b(?:without|excluding|exclude|avoid|no|not|instead of|do not include)\s+([^.;!?\n]+)", line))
    subject = " | ".join(tags or [text(line) for line in lines])
    found = []
    for product in labels:
        key = text(product["name"])
        if not key:
            continue
        variants = [key]
        if key.endswith("y") and not key.endswith(("ay","ey","oy")):
            variants.append(key[:-1]+"ies")
        elif not key.endswith("s"):
            variants.append(key+"s")
        pattern = r"(?<!\w)(?:"+"|".join(map(re.escape,variants))+r")(?!\w)"
        subject, count = re.subn(pattern, " ", subject)
        if count and not any(re.search(pattern, phrase) for phrase in excluded):
            found.append(product)
    return found[:3]


def compose(products, size, dest, angle=0):
    """Place real photographs in separate panels without synthesizing the product."""
    width,height = size
    portrait = height > width * 1.5
    result = Image.new("RGB", size, "#faf6ee")
    extent = height if portrait else width
    for i, product in enumerate(products):
        start = i * extent // len(products)
        end = (i+1)*extent//len(products) - (5 if i+1<len(products) else 0)
        box = (width,end-start) if portrait else (end-start,height)
        angles = [product["id"], *product.get("angles",[])]
        with Image.open(path(angles[angle%len(angles)])) as src:
            result.paste(ImageOps.fit(src,box,Image.Resampling.LANCZOS), (0,start) if portrait else (start,0))
    result.save(dest, "PNG")
    return True
