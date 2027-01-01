# UI hooks other code depends on

Keep these ids and behaviours when the desk (`lgm/web/`) is rebuilt. Each one names what relies on it.

## Voice boundary (lane F, voice session 2)

- `#tab-briefing`: the Briefing tab. The human steps for voice session 2 send the owner there.
- `#record-boundary`, labelled "Say a boundary": the first click starts a MediaRecorder clip and the
  label becomes "Stop recording"; the second click (or 15 s) sends it as `act('voice', {audio, content_type, boundary: true})`.
  The server only reads it back (`voice_boundary` event with `request_id`) and never writes the note.
- The readback shows "Did you mean <path>? Press Mine to keep the agent off it." with a **Mine** button that calls
  `ownerAct('boundary', {path: result.boundary_path, owner: 'mine', request_id: result.request_id})`.
  The `request_id` is required: `scripts/voice_night/session2.py` starts the night only when the
  `voice_boundary_confirmed` event carries the same request id as a spoken readback.
- The spoken refusal `REFUSAL_LINE` (`lgm/integrations.py`) names the button text
  "Approve with a fresh WorkOS sign-in"; `tests/test_owner_note_night.py` checks that both still match.
