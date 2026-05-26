# AirCursor Pro

Production-ready cross-platform desktop application for **global system mouse control** using hand gestures detected through a webcam.

Move the real OS cursor across your entire desktop — browsers, file explorer, games (basic), and any application — not just inside the app window.

## Features

- **Global cursor control** via PyAutoGUI (`moveTo`, clicks, drag, scroll)
- **MediaPipe Hands** tracking with 21 landmarks and live preview
- **Active region / deadzone** mapping for comfortable large-screen movement
- **EMA smoothing** with velocity-aware damping
- **Gesture system**: move, left/right/double click, drag-and-drop, scroll mode
- **Safety**: PyAutoGUI failsafe corner, `Ctrl+Shift+X` hotkey, emergency UI button, auto-disable on hand loss
- **Performance**: frame skipping, CPU saver mode, FPS limiter
- **Multi-threaded** architecture (GUI on main thread, vision on `QThread`)
- **Dark modern UI** with system tray support
- **Settings persistence** (JSON) and calibration

## Requirements

- Python 3.10–3.12 recommended (3.13 may work; test your environment)
- Webcam
- Windows, macOS, or Linux

## Installation

```bash
cd aircursor-pro
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python main.py
```

## Usage

1. Launch the app: `python main.py`
2. Select your camera and resolution
3. Adjust **Sensitivity**, **Smoothing**, and **Deadzone** sliders
4. Click **Start Tracking**
5. Raise your **index finger** to move the cursor
6. Use gestures below for clicks and scrolling

### Gesture Guide

| Gesture | Action |
|---------|--------|
| Index finger up | Move cursor |
| Thumb + index pinch | Left click |
| Thumb + middle pinch | Right click |
| Rapid double pinch (thumb + index) | Double click |
| Pinch and hold thumb + index | Drag (mouse down → move → release) |
| Index + middle fingers up, move hand vertically | Scroll |

### Safety Controls

| Control | Behavior |
|---------|----------|
| Move cursor to **top-left corner** | PyAutoGUI failsafe — stops tracking |
| **Ctrl + Shift + X** | Emergency stop (global hotkey) |
| **Emergency Stop** button | Immediately disables tracking |
| Hand lost ~3s | Auto-pause |

## Troubleshooting

### Webcam not detected
- Close other apps using the camera
- Try another index in the **Camera** dropdown
- On Windows, allow camera permissions in Settings

### Cursor does not move globally
- Ensure tracking is **Started** (not paused)
- Index finger must be up; middle finger down for move mode
- Check that hand confidence is sufficient (good lighting)
- Run the app with permissions to control input (some OS setups require accessibility access on macOS)

### Jittery cursor
- Increase **Smoothing** (0.4–0.6)
- Reduce **Sensitivity**
- Enable **CPU Saver** if CPU is overloaded

### Accidental clicks
- Increase **Click Threshold**
- Avoid pinching during fast movement (built-in motion filter)

### MediaPipe errors
```bash
pip install --upgrade mediapipe opencv-python
```

## Performance Tips

- Use **640×480** for lowest latency
- Enable **CPU Saver Mode** when idle
- Increase frame skip in `config/user_settings.json` (`"frame_skip": 3`)
- Good front lighting improves tracking stability

## Project Structure

```
aircursor-pro/
├── main.py
├── requirements.txt
├── assets/icon.png
├── engine/          # Tracking, gestures, smoothing, worker
├── ui/              # Dashboard, styles, widgets
├── config/          # defaults.json, settings persistence
└── logs/app.log
```

## Packaging (PyInstaller)

```bash
pip install pyinstaller

pyinstaller --noconfirm --windowed --name "AirCursorPro" ^
  --add-data "config;config" ^
  --add-data "assets;assets" ^
  main.py
```

On macOS/Linux, replace `;` with `:` in `--add-data`.

For a single-folder distribution, add hidden imports if needed:

```bash
pyinstaller --hidden-import=mediapipe --hidden-import=cv2 main.py
```

## Configuration

Settings are loaded from `config/defaults.json` and merged with `config/user_settings.json` (created on save).

Key fields:
- `sensitivity`, `smoothing`, `click_threshold`, `scroll_speed`
- `active_region`, `deadzone_margin`
- `camera_index`, `resolution`, `fps_limit`, `frame_skip`

## Logging

Logs are written to `logs/app.log` (startup, gestures, errors, performance warnings).

## Future Roadmap

- AI gesture training and custom macros
- Volume / brightness control gestures
- Gaming mode with reduced smoothing
- Voice feedback
- Multi-hand support
- Virtual drawing mode
- Kalman filter smoothing option

## License

MIT — use at your own risk. Test in a safe environment before relying on gesture control for critical tasks.

## Disclaimer

This software moves your real mouse cursor. Always use emergency stop (`Ctrl+Shift+X`) if behavior becomes unexpected. PyAutoGUI's failsafe (top-left corner) is enabled by default.
