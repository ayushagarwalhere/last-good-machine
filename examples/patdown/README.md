# Secrets pat-down, recorded 2 Jan 2027

`lgm cloud pat-down --sprite lgm-controller-main --sprite lgm-bench` was run from the laptop at 11:51 IST, after owner night 4, with the bench free.
It counts key-shaped strings (`lgm/probes/patdown.py`: `sk_`, `sk-`, `sk-or-`, `pcsk_`, `AKIA`, `ghp_`, `Bearer`, `PRIVATE KEY`)
in `/home/sprite` and in the process environment on each Sprite. It records counts only and never the matched text.
Result: 0 hits on both Sprites. `patdown-2027-01-02.json` is the file byte for byte. The same file is at
`/home/sprite/lgm-controller-state/patdown.json`, where the desk serves it at `GET /api/public/patdown`.
A clean count means none of these shapes was found. It does not prove no secret is present, and labs were not scanned.
