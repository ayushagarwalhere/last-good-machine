"""Speak film narration lines with Deepgram Flux through the controller's own Fly connector.
usage: python3 film_vo.py lines.json outdir [encoding]
lines.json: [{"id":..,"say":..}]. Prints only ids, sizes and char counts (never settings)."""
import json, sys, os
from pathlib import Path
sys.path.insert(0, "/home/sprite/lgm")
from lgm.platform_gate import load_settings
from lgm.integrations import InSpriteGateway

s = load_settings(Path("/home/sprite/lgm-controller.env"))
gw = InSpriteGateway(None)
conn = s["LGM_DEEPGRAM_CONNECTION_ID"]
lines = json.load(open(sys.argv[1]))
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
enc = sys.argv[3] if len(sys.argv) > 3 else "linear16"
q = "encoding=mp3" if enc == "mp3" else "encoding=linear16&sample_rate=48000&container=wav"
chars = 0
for l in lines:
    r = gw.request("deepgram", conn, "POST",
                   f"/v2/speak?model=flux-haley-en&{q}&mip_opt_out=true&expressivity=1",
                   json.dumps({"text": l["say"]}).encode(), {"Content-Type": "application/json"})
    body = r["body"]
    ext = "mp3" if enc == "mp3" else "wav"
    (out / f"{l['id']}.{ext}").write_bytes(body)
    chars += len(l["say"])
    print(l["id"], len(body), len(l["say"]), flush=True)
print("TOTAL_CHARS", chars)
