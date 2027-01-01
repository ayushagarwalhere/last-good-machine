# Can the controller Sprite drive other Sprites over /.sprite/api.sock?

Checked 1 Jan 2027, 02:20–02:40 IST, from `lgm-controller-main`, with the guest CLI `sprite-env`
(which talks to `/.sprite/api.sock`). No Fly token on the Sprite. Asked after round 6, because
Fly refuses a Custom API connector aimed at the Sprites API ("base URL targets the Sprites API
itself"), so round 6 ran from the laptop.

| Call (over the socket) | Result |
|---|---|
| `GET /v1/sprites` (public API path) | 404 not_found |
| `GET /v1/sprites/lgm-controller-main` | 500 invalid_group_path |
| `sprite-env sprite create '{"id":"lgm-sock-probe",...,"start":true}'` | 403 forbidden |
| `sprite-env sprite exec / checkpoint / destroy lgm-sock-probe` | 404 (nothing was created) |
| `sprite-env sprite exec lgm-controller-main -- /bin/echo` (itself, by name) | 403 forbidden |
| `sprite-env policy privileges get` | `{}` |
| `sprite-env policy privileges set {}` | 501 not_implemented |
| `sprite-env info`, `discover`, `checkpoint list` (own Sprite) | work |

`fly sprites grants` manages **service grants** only: which Sprites may reach which service on
another Sprite over `*.sprite.internal`. The only grant in the org is the controller's managed
public-URL grant. Nothing in `fly sprites config update` sets lifecycle privileges.

**Conclusion (superseded for the lifecycle calls, see the update below):** on this account and date, a Sprite can checkpoint and restore only itself; it
cannot create, exec in, checkpoint, fork or destroy another Sprite. So LGM's controller cannot
run a night (workbench + labs) from inside a Sprite, and `SocketSprites` (lgm/sprites.py) stays
opt-in and unverified. No Sprite was created; `fly sprites list` after the probe showed only
`lgm-controller-main`. The nights keep running from the laptop driver, labelled as such.

**Update, 1 Jan 2027 15:56 IST:** the socket route stays closed, but service grants named `sprite.*`
(by label, no token) do let the controller create, exec in, checkpoint, restore and destroy a lab Sprite:
[`../connector-probes/sprite-grants-probe.md`](../connector-probes/sprite-grants-probe.md).
