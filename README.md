# MacDeck


MacDeck turns an old Android phone into a wireless shortcut deck for macOS. A
button can open an app or website, send a keyboard shortcut, take a screenshot,
control volume, lock the Mac, or run a workflow from Apple's Shortcuts app. It
has no third-party dependencies: the Mac runs a small Python server and the
phone uses its web browser.

## Start it

1. Connect the Mac and Samsung phone to the same private Wi-Fi network.
2. On the Mac, open Terminal and run:

   ```bash
   cd /path/to/macdeck
   python3 server.py
   ```

3. macOS may ask whether Terminal should accept incoming network connections;
   choose **Allow**.
4. Open the printed `http://...:8765/?token=...` link on the Samsung phone.
5. In Chrome on the phone, use **⋮ → Add to Home screen** for an app-like icon.

Keep Terminal and the server running while using the deck. Stop it with
Control-C.

## Customize buttons

Edit `config.json`, then restart the server. URL buttons look like this:

```json
{
  "id": "gmail",
  "label": "Gmail",
  "icon": "✉️",
  "type": "url",
  "target": "https://mail.google.com"
}
```

Mac app buttons use the exact application name:

```json
{
  "id": "spotify",
  "label": "Spotify",
  "icon": "🎵",
  "type": "app",
  "target": "Spotify"
}
```

Keyboard shortcuts can use `command`, `option`, `control`, and `shift`:

```json
{
  "id": "undo",
  "label": "Undo",
  "icon": "↶",
  "type": "hotkey",
  "key": "z",
  "modifiers": ["command"]
}
```

Built-in actions currently include `screenshot-full`, `screenshot-clipboard`,
`volume-up`, `volume-down`, `mute-toggle`, and `lock-screen`:

```json
{
  "id": "screenshot",
  "label": "Screenshot",
  "icon": "📷",
  "type": "builtin",
  "target": "screenshot-full"
}
```

To go beyond the built-ins, make a workflow in the macOS **Shortcuts** app and
add its exact name to MacDeck:

```json
{
  "id": "focus",
  "label": "Start Focus",
  "icon": "🎯",
  "type": "shortcut",
  "target": "Start Focus"
}
```

The first time a keyboard or screenshot action runs, macOS may request access.
Allow Terminal in **System Settings → Privacy & Security → Accessibility** for
keyboard shortcuts, and in **Screen & System Audio Recording** for screenshots.
The full-screen screenshot button saves a timestamped PNG on the Desktop.

Every action is allowlisted in `config.json`. The pairing link contains a secret
token stored in `.macdeck-token`; do not share the full link. This is intended
for a trusted home network, not public Wi-Fi or exposure to the internet.

## Test

```bash
cd macdeck
python3 -m unittest discover -s tests -v
```
