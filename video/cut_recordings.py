"""Cut the owner's screen recordings (1 Jan 2027) into the film's clips, with every email blurred and the
browser status bar (sign-in URLs) blurred. python cut_recordings.py -> film/public/final/rec_*.mp4
Source files stay on the owner's machine (not committed)."""
import subprocess
R = "C:/Users/daksh/Videos/Screen Recordings/Screen Recording 2027-01-01 {}.mp4"
BAR = "[0:v]split[a][b];[b]crop=iw:46:0:ih-46,gblur=sigma=10[bar];[a][bar]overlay=0:H-46"
# (name, recording, start, length, extra blur boxes x,y,w,h)
CLIPS = [("rec_waiting", "010628", 0.0, 7.0, []), ("rec_signin", "010628", 7.0, 4.0, []),
         ("rec_refused", "010628", 25.3, 5.6, []), ("rec_chooser", "013258", 11.6, 2.0, [(960, 330, 700, 110)]),
         ("rec_approved", "013258", 24.5, 4.7, []), ("rec_first_ok", "010930", 21.3, 7.6, [])]
for name, rec, ss, t, boxes in CLIPS:
    f = BAR + "[v0]"
    for i, (x, y, w, h) in enumerate(boxes):
        f += f";[v{i}]split[p{i}][q{i}];[q{i}]crop={w}:{h}:{x}:{y},gblur=sigma=18[bl{i}];[p{i}][bl{i}]overlay={x}:{y}[v{i+1}]"
    last = f"[v{len(boxes)}]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(ss), "-t", str(t), "-i", R.format(rec), "-filter_complex", f + f";{last}format=yuv420p[o]",
                    "-map", "[o]", "-an", "-c:v", "libx264", "-crf", "14", "-r", "30", f"film/public/final/{name}.mp4"], check=True)
    print(name)
