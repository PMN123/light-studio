# Light Studio

An LED palette editor and Python controller for a Feit FETAPE192/CONT strip. The strip has 40 pixels, but its drawing mode exposes 20 sections. Light Studio can send individual frames from a Mac or encode a scene that the controller plays on its own.

## Try it without lights

[Open the palette editor](https://pmn123.github.io/light-studio/) or open [docs/index.html](docs/index.html) from a local copy. Pick a pattern, change its colors and speed, then export the design or its RGB frames. The editor works offline. Try the [Sundown palette](designs/sundown.json) or [Double Orbit](designs/double-orbit.json).

![Double Orbit on a blue and gold glass loop with the color and motion editor beside it.](preview.png)

The loop, halo and straight strip display the same 60 samples in different layouts. Drag a shape to rotate it, or focus it and use the arrow keys. Home restores the camera. Scrub the strip below the preview to stop at a specific moment. Expand fills the window and Escape returns to the editor.

The 3D preview illustrates light passing through glass. Bloom and reflections stay in the preview. The RGB download contains the original 20 frames per second of brightness-adjusted samples without visual effects added by the renderer. The separate design file preserves the editable colors, brightness, duration and motion. Both formats can be imported.

## Browser checks

Serve [docs](docs/) as static files or open [index.html](docs/index.html) from disk. No build step, browser network access or paired lights are needed. [The renderer](docs/sculpture.js) uses WebGL 2 with a Canvas 2D projection when a GPU context is unavailable. Reduced motion starts the preview paused. [Archivo](docs/assets/Archivo-LICENSE.txt) and [Geist](docs/assets/Geist-LICENSE.txt) are bundled under the SIL Open Font License.

With Node 20 or newer, run the optional browser checks.

```sh
npm install --no-save --package-lock=false playwright@1.66.1
npx playwright install chromium
node tests/browser.cjs
```

The checks exercise four viewports, the software fallback, the three views, all presets, scrubbing, import, editing and export. They compare the RGB bytes of all seven effects with the original editor on the Double Orbit palette.

## Python checks

To inspect exactly what the whole-strip player would send, use Python 3.12.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python player.py preview designs/sundown.json
.venv/bin/python -m unittest -q
```

The 57 tests use simulated lights and a local HTTP server. They check scheduling, palette conversion, recovery after failed commands and access to the control panel. A passing test run does not establish compatibility with a different controller.

## Live operation on macOS

Use a strip you own on a trusted local network. The web controls in [Stick.html](Stick.html) talk to a loopback server launched by [studio.py](studio.py). The standalone editor and the live panel have different export formats.

- **Whole strip.** Set `FEIT_IP`, `FEIT_ID` and `FEIT_LAN_VERSION` in your environment, then run `./lights run designs/sundown.json`. The command asks for the local key in the terminal. Keep keys and account data outside this repository.
- **Sections and motion.** You need Python with Tk support and an authorized [Tuya device sharing](https://github.com/tuya/tuya-device-sharing-sdk) integration. Supply its client ID and schema as `TUYA_CLIENT_ID` and `TUYA_SCHEMA` in the process environment. No account or app identifiers ship with this project. Run `./lights live "Smart Color Strip Light"` with your strip's exact name.
- **Authorization.** Review the QR approval in the Tuya app. The grant may cover other devices in your account. Cancel if that scope is unsuitable. The program looks up the named strip, requests a sign-out and uses a LAN session for playback. Check the app to confirm access has ended.
- **Motion.** Choose on-strip playback for continuous chases, rebounds and fades. The Mac can instead compute custom frames at up to eight updates per second. Wi-Fi delays can make frame timing uneven. Pause motion before calibrating or disconnecting.

[Scene encoding](motion.py) · [Section mapping](stick.py) · [Calibration](calibration.py) · [Example shows](afterburn.py)

This independent project targets one controller model. Use its original power supply. Some presets include rapid changes in brightness.
