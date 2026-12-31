"""Contact sheet: python tile.py out.jpg cols width img1 img2 ... (labels each tile with its file name)."""
import sys
from PIL import Image, ImageDraw
out, cols, w = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
ims = [Image.open(p).convert("RGB") for p in sys.argv[4:]]
h = int(w * ims[0].height / ims[0].width)
rows = (len(ims) + cols - 1) // cols
sheet = Image.new("RGB", (cols * w, rows * h), "black")
for i, (p, im) in enumerate(zip(sys.argv[4:], ims)):
    x, y = (i % cols) * w, (i // cols) * h
    sheet.paste(im.resize((w, h)), (x, y))
    d = ImageDraw.Draw(sheet); d.rectangle([x, y, x + 150, y + 22], fill="black"); d.text((x + 4, y + 4), p.replace("\\", "/").split("/")[-1], fill="yellow")
sheet.save(out, quality=88)
