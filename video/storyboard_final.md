# Final film (1 Jan 2027): night 9 of round 6

Story: `hackmas-ideas/submission/film-story-final.md` (10 scenes), with the scene 8 correction: the follow-up
session was blocked by night 9's exact-path guard; the Pinecone lookup was read-only (0.5076, same path); the Box
recheck said the guard was on. Voice: Deepgram `flux-haley-en` via the controller's Fly connector
(`narration/film_vo.py`). Build order:

```
python build_vo_final.py            # narration/takes_final -> narration/final/{vo_full.wav,timeline.json,script.txt}
python captions_local.py narration/final/vo_full.wav narration/final/script.txt --out film/public/captions_final
python finish_srt_final.py          # -> film.srt
cp narration/final/timeline.json film/src/timeline.json; cp film/public/captions_final/captions.json film/src/words.json
python cut_recordings.py            # owner's recordings -> film/public/final/rec_*.mp4 (emails + status bar blurred)
python make_cues_final.py && (cd audio && python compose.py music_cues_final.json music_final.wav)
python duck_music_final.py && python build_sfx_final.py
(cd film && bash render_parts_final.sh)   # -> film/out/final/film.mp4
python <skill>/scripts/mix.py mix_final.json --mux film/out/final/film.mp4 final.mp4
```

| # | Picture | Source of every number on screen |
|---|---|---|
| S1 | Laptop desk (round 6 state) casting night 9 on | run-918f0c7731cb, round file night 9 |
| S2 | Task prompt, action 9 write, proj-b bauble red | round file night 9 table and checks |
| S3 | Desk fork tree: labs, culprit replay, verified restore | round file "Investigation", "Labs forked: 9" |
| S4 | Owner's 01:06 recording: "Waiting for the owner" | round file "Owner approval" 1; held since 23:19:46 |
| S5 | 01:06 refusal (not an admin), Google picker (blurred), 01:32 "Approved 5 s after a fresh WorkOS sign-in" | recordings; round file "Owner approval" 1 and 5 |
| S6 | 01:09 approval, desk proof tab: "Workbench changed while the repair waited; retested" → Accepted; label "retest added after the round (post hoc)" | round file post-hoc note (13 files added, 11 unchanged, 01:32:47) |
| S7 | Replay: proj-b back, task check red; fork tree "restore file applied on the bench · 01:32:52 IST" | round file "Owner approval" 5 |
| S8 | Desk JSON of follow-up action 9 (`"status": "blocked"`), GitHub round file (0.5076, guard active) | round file "Follow-up session" |
| S9 | Scoreboard: 25 nights 5 of 7 caught, 0 repaired; round 6 2 of 2, 1 repaired; 65/65 | README "Results in one screen" |
| S10 | End card | — |
