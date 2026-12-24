# Open WebUI Extras — extra patches

Optional Open WebUI patches served to the `open_webui` app. They are **not**
baked into the image: the app downloads a patch when its ID is listed in the
`extras_patches` option and runs it inside the container at app start.

The app's `patches_url` option defaults to this folder's raw URL:

    https://raw.githubusercontent.com/rpruden/hassio-addons/main/open_webui/extra_patches

so adding an ID like `threads-disabled` to `extras_patches` is enough. Point
`patches_url` at any other HTTP(S) folder that follows the contract below to
use your own patches.

## Included patches

| ID | What it changes |
| --- | --- |
| `threads-disabled` | Channels whose metadata has `threads_disabled: true` force new messages to the top level — no thread replies or quote-replies, also for model replies. |
| `tool-gate` | After 32 tool-call rounds in one reply, tool use pauses and the model summarises progress and asks whether to continue (state in `/app/backend/data/tool_gate.json`, once per chat). |
| `thread-guard` | Browser-side guard for `threads_disabled` channels: hides Reply in Thread / Reply / "N Replies" buttons, blocks swipe-to-reply and strips `?thread=` from the URL. |

`thread-guard` is the UI half of `threads-disabled`; enable it alone only if
you want the buttons hidden without enforcing it in the backend.

## Contract for your own patches

- A patch is a single file `<id>.py` at `<patches_url>/<id>.py` (the ID is the
  file name without `.py`). It is downloaded on every app start (cached in the
  app data folder and reused if the download fails) and run as `python3 <id>.py`
  inside the app container, as root, with `OWUI_ROOT` (default `/app`)
  pointing at the Open WebUI install.
- Make it idempotent: check for a marker before editing; skip when present.
- Exit code 0 means applied or already applied; anything else is logged as
  `WARNING: patch <id> did not apply cleanly` and the app keeps starting.
- The scripts are written against a pinned Open WebUI version — when upstream
  changes the patched code, return a failure instead of guessing.
- Only point `patches_url` at a source you trust: the scripts run with the
  app's privileges.
