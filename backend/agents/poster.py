"""Turn the writer's art direction into reproducible portrait posters."""
import base64
import io
import re
from PIL import Image, ImageDraw, ImageFont, ImageOps


LAYOUTS = ("cover", "split", "arch", "frame", "banner", "circle", "journal", "postcard", "triptych", "ticket")


def direct(day, post, brand):
    def copy(key, fallback, limit):
        value = post.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            value = fallback
        return " ".join(value.split())

    layout = post.get("layout")
    if layout not in LAYOUTS:
        layout = "cover" if day["day"] % 2 else "split"
    return dict(layout=layout, headline=copy("headline", day["hook"], 48),
                cta=copy("cta", day["cta"], 28),
                framing="subject above center, quiet lower third" if layout == "cover"
                else "centered subject with generous space above and below",
                typography=brand.get("typography", "Editorial"))


def ink(hex_color):
    rgb = [int(hex_color[i:i+2], 16) / 255 for i in (1, 3, 5)]
    light = sum(w * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055)**2.4)
                for w, v in zip((.2126, .7152, .0722), rgb))
    return "black" if light > .179 else "white"


def font(size, serif):
    for name in (("georgia.ttf", "DejaVuSerif.ttf") if serif else
                 ("arialbd.ttf", "DejaVuSans-Bold.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def label(draw, text, box, size, color, serif=False, lines=1):
    # Georgia and Arial on Windows may lack the nonbreaking hyphen glyph.
    text = text.replace("\u2011", "-").replace("\u2010", "-")
    x, y, width, height = box
    for pts in range(size, 15, -2):
        face = font(pts, serif)
        rows = [""]
        for word in text.split():
            candidate = (rows[-1] + " " + word).strip()
            if face.getlength(candidate) > width:
                rows.append(word)
            else:
                rows[-1] = candidate
        if len(rows) > lines:
            continue
        value = "\n".join(rows)
        left, top, right, bottom = draw.multiline_textbbox((0, 0), value, font=face, spacing=12)
        if right-left <= width and bottom-top <= height:
            draw.multiline_text((x-left, y-top+(height-bottom+top)//2), value,
                                fill=color, font=face, spacing=12)
            return
    raise ValueError("Poster text does not fit")


def render(source, destination, brief, brand, logo=None, media=None):
    def palette(key, default):
        value = brief.get(key, brand.get(key, ""))
        return value if re.fullmatch("#[a-fA-F0-9]{6}", value) else default

    primary = palette("color", "#37473a")
    accent = palette("accent", "#ebd5ac")
    style = brief["layout"]
    cover = style == "cover"
    if style in ("banner", "circle"):
        primary, accent = accent, primary
    anchor = (brief.get("focus_x",50)/100,brief.get("focus_y",50)/100)
    def crop(photo,size):
        return ImageOps.fit(photo,size,Image.Resampling.LANCZOS,centering=anchor)
    with Image.open(source) as photo:
        canvas = Image.new("RGB", (1080, 1350), primary)
        if style in ("journal","postcard"):
            draw = ImageDraw.Draw(canvas)
            journal = style == "journal"
            box = (540, 898) if journal else (974, 620)
            origin = (52, 164) if journal else (53, 437)
            canvas.paste(crop(photo, box), origin)
            headline_box = (630, 204, 396, 765) if journal else (53, 134, 974, 264)
            label(draw, brief["headline"], headline_box, 100, ink(primary),
                  brief["typography"]=="Editorial", 7 if journal else 2)
            draw.line((53, 1098, 1026, 1098), fill=accent, width=5)
            label(draw, brief["cta"], (54, 1134, 968, 155), 53, ink(primary), lines=2)
            x = 53
            if logo and media:
                from agents.branding import Media, watermark
                options = Media(**media)
                if options.posters:
                    tile, (tx, ty) = watermark(logo,options,origin[1]+12,1045)
                    if journal and options.corner.endswith("right"):
                        tx = 575-tile.width
                    canvas.paste(tile,(tx,ty),tile)
            elif logo:
                from agents.branding import Media, watermark
                tile,_ = watermark(logo,Media(size=7,opacity=100))
                canvas.paste(tile,(50,22),tile)
                x = 160
            label(draw, brand["name"], (x,32,1027-x,76),42,ink(primary))
            canvas.save(destination,"PNG")
            return
        if style == "triptych":
            strip = crop(photo, (960, 660))
            for i in range(3):
                canvas.paste(strip.crop((320*i,0,320*i+320,660)), (40+340*i,154))
        elif style == "ticket":
            mask = Image.new("L", (1000,664), 255)
            cut = ImageDraw.Draw(mask)
            for x in (0, 1000):
                cut.ellipse((x-64,268,x+64,396), fill=0)
            canvas.paste(crop(photo, mask.size),(40,146),mask)
            for x in range(48,1030,32):
                ImageDraw.Draw(canvas).line((x,835,x+16,835),fill=accent,width=4)
        elif cover:
            canvas.paste(crop(photo, canvas.size))
        elif style in ("arch", "circle", "frame", "banner"):
            width, height, top = {"arch": (890, 690, 150), "circle": (706, 706, 146),
                                  "frame": (960, 666, 152), "banner": (1080, 650, 425)}[style]
            mask = Image.new("L", (width, height), 255)
            shape = ImageDraw.Draw(mask)
            if style in ("arch", "circle"):
                shape.rectangle((0, 0, width, height), fill=0)
                shape.ellipse((0, 0, width-1, height-1), fill=255)
                if style == "arch":
                    shape.rectangle((0, height//2, width, height), fill=255)
            if style == "frame":
                ImageDraw.Draw(canvas).rectangle((46, 138, 1033, 831), outline=accent, width=4)
            if style == "circle":
                ImageDraw.Draw(canvas).ellipse((175,134,905,864), fill=accent)
            canvas.paste(crop(photo, mask.size), ((1080-width)//2, top), mask)
        else:
            canvas.paste(crop(photo, (1080, 670)), (0, 150))
    draw = ImageDraw.Draw(canvas)
    margin = 48 if cover else 0
    if style in ("cover", "split"):
        draw.rectangle((margin, 804, 1080-margin, 1350-margin), fill=primary)
        draw.rectangle((margin, 804, 1080-margin, 815), fill=accent)
    if style == "arch":
        draw.line((96, 840, 984, 840), fill=accent, width=6)
    x = margin + 56
    if cover:
        draw.rounded_rectangle((48, 48, 1032, 166), 18, fill=primary)
    center = 107 if cover else 75
    if logo and media:
        from agents.branding import Media, watermark
        options = Media(**media)
        if options.posters:
            tile, position = watermark(logo, options, 455 if style == "banner" else 190,
                                       1070 if style == "banner" else 780)
            canvas.paste(tile, position, tile)
    elif logo:
        data = base64.b64decode(logo.partition(",")[2], validate=True)
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG"]) as mark:
            if mark.width * mark.height > 16000000:
                raise ValueError("Logo too large")
            icon = ImageOps.exif_transpose(mark).convert("RGBA")
            icon.thumbnail((84, 84), Image.Resampling.LANCZOS)
            draw.rounded_rectangle((x, center-46, x+92, center+46), 14, fill="white")
            canvas.paste(icon, (x+46-icon.width//2, center-icon.height//2), icon)
        x += 116
    label(draw, brand["name"], (x, center-32, 1024-margin-x, 64), 42, ink(primary))
    x = margin + 56
    width = 1080-2*x
    label(draw, brief["headline"], (x, {"banner": 148, "circle": 875}.get(style, 851), width, 242), 100,
          ink(primary), brief["typography"] == "Editorial", 2)
    draw.rounded_rectangle((x, 1140, x+width, 1242), 4 if style in ("frame", "banner") else 51, fill=accent)
    label(draw, brief["cta"], (x+44, 1156, width-160, 70), 40, ink(accent))
    end = x+width-44
    draw.line([(end-48,1191),(end,1191)], fill=ink(accent), width=5)
    draw.line([(end-19,1172),(end,1191),(end-19,1210)], fill=ink(accent), width=5)
    canvas.save(destination, "PNG")
