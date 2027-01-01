"""Tile rendered stills into labelled sheets: python qa/sheet.py DIR OUTPREFIX [per=6]"""
import sys, glob
from PIL import Image, ImageDraw, ImageFont
fs = sorted(glob.glob(sys.argv[1] + "/*.jp*g")); per = int(sys.argv[3]) if len(sys.argv) > 3 else 6
f = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30)
for k in range(0, len(fs), per):
    sh = Image.new("RGB", (1920, 540 * ((per + 1) // 2)), "black")
    for i, p in enumerate(fs[k:k + per]):
        im = Image.open(p).resize((960, 540)); d = ImageDraw.Draw(im)
        fr = int(p.split("-")[-1].split(".")[0]); d.rectangle([0, 0, 150, 38], fill="black"); d.text((6, 2), f"{fr/30:.1f}s", fill="yellow", font=f)
        sh.paste(im, ((i % 2) * 960, (i // 2) * 540))
    sh.save(f"{sys.argv[2]}_{k // per}.jpg", quality=85); print(f"{sys.argv[2]}_{k // per}.jpg")
