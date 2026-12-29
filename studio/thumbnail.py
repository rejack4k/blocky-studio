from PIL import Image, ImageDraw, ImageFont

FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]

def add_title(render_path, text, out_path):
    im = Image.open(render_path).convert("RGB").resize((1080, 1920))
    d = ImageDraw.Draw(im)
    words = text.upper().split()[:5]
    lines = [" ".join(words[i:i + 2]) for i in range(0, len(words), 2)]
    size = 170
    font = ImageFont.truetype(FONTS[0], size)
    while size > 60 and max(d.textlength(l, font=font) for l in lines) > 940:
        size -= 8
        font = ImageFont.truetype(FONTS[0], size)
    y = 130
    for i, line in enumerate(lines):
        d.text((540, y), line, font=font, anchor="ma", fill="#FFE500" if i % 2 == 0 else "#FFFFFF",
               stroke_width=16, stroke_fill="#111111")
        y += int(size * 1.15)
    im.save(out_path, quality=90)
