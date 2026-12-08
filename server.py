#!/usr/bin/env python3
"""MacDeck: turn any phone browser into a small macOS control deck."""

from __future__ import annotations

import argparse
import json
import secrets
import socket
import subprocess
import sys
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
DEFAULT_CONFIG = ROOT / "config.json"
TOKEN_FILE = ROOT / ".macdeck-token"
ALLOWED_TYPES = {"url", "app", "hotkey", "builtin", "shortcut"}
ALLOWED_MODIFIERS = {"command", "option", "control", "shift"}
ALLOWED_BUILTINS = {
    "screenshot-full",
    "screenshot-clipboard",
    "volume-up",
    "volume-down",
    "mute-toggle",
    "lock-screen",
}


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as config_file:
        config = json.load(config_file)

    actions = config.get("actions")
    if not isinstance(actions, list) or not actions:
        raise ValueError("config.json must contain a non-empty 'actions' list")

    seen_ids: set[str] = set()
    for action in actions:
        if not isinstance(action, dict):
            raise ValueError("each action must be an object")
        required = {"id", "label", "type"}
        if not required.issubset(action):
            raise ValueError(f"action is missing fields: {sorted(required - set(action))}")
        action_id = action["id"]
        if not isinstance(action_id, str) or not action_id.replace("-", "").isalnum():
            raise ValueError(f"invalid action id: {action_id!r}")
        if action_id in seen_ids:
            raise ValueError(f"duplicate action id: {action_id}")
        seen_ids.add(action_id)
        if action["type"] not in ALLOWED_TYPES:
            raise ValueError(f"unsupported action type: {action['type']}")
        if action["type"] == "hotkey":
            key = action.get("key")
            modifiers = action.get("modifiers")
            if not isinstance(key, str) or len(key) != 1:
                raise ValueError(f"hotkey action {action_id!r} needs a one-character key")
            if (
                not isinstance(modifiers, list)
                or not modifiers
                or not all(modifier in ALLOWED_MODIFIERS for modifier in modifiers)
            ):
                raise ValueError(f"hotkey action {action_id!r} has invalid modifiers")
            continue
        target = action.get("target")
        if not isinstance(target, str) or not target.strip():
            raise ValueError(f"action {action_id!r} needs a target")
        if action["type"] == "url":
            scheme = urlparse(target).scheme
            if scheme not in {"http", "https"}:
                raise ValueError(f"URL action {action_id!r} must use http or https")
        if action["type"] == "builtin" and target not in ALLOWED_BUILTINS:
            raise ValueError(f"builtin action {action_id!r} is not supported")
    return config


def get_or_create_token(path: Path) -> str:
    if path.exists():
        token = path.read_text(encoding="utf-8").strip()
        if token:
            return token
    token = secrets.token_urlsafe(24)
    path.write_text(token + "\n", encoding="utf-8")
    path.chmod(0o600)
    return token


def local_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def run_builtin(name: str) -> list[str]:
    if name == "screenshot-full":
        desktop = Path.home() / "Desktop"
        filename = datetime.now().strftime("MacDeck Screenshot %Y-%m-%d at %H.%M.%S.png")
        return ["/usr/sbin/screencapture", "-x", str(desktop / filename)]
    if name == "screenshot-clipboard":
        return ["/usr/sbin/screencapture", "-c", "-x"]
    scripts = {
        "volume-up": "set volume output volume ((output volume of (get volume settings)) + 10)",
        "volume-down": "set volume output volume ((output volume of (get volume settings)) - 10)",
        "mute-toggle": "set volume output muted not (output muted of (get volume settings))",
    }
    if name in scripts:
        return ["/usr/bin/osascript", "-e", scripts[name]]
    if name == "lock-screen":
        return [
            "/System/Library/CoreServices/Menu Extras/User.menu/Contents/Resources/CGSession",
            "-suspend",
        ]
    raise ValueError(f"unknown builtin: {name}")


def run_action(action: dict) -> None:
    if sys.platform != "darwin":
        raise RuntimeError("MacDeck actions can only run on macOS")
    if action["type"] == "url":
        command = ["/usr/bin/open", action["target"]]
    elif action["type"] == "app":
        command = ["/usr/bin/open", "-a", action["target"]]
    elif action["type"] == "shortcut":
        command = ["/usr/bin/shortcuts", "run", action["target"]]
    elif action["type"] == "hotkey":
        modifiers = ", ".join(f"{item} down" for item in action["modifiers"])
        script = (
            'tell application "System Events" to keystroke '
            f'{json.dumps(action["key"])} using {{{modifiers}}}'
        )
        command = ["/usr/bin/osascript", "-e", script]
    else:
        command = run_builtin(action["target"])
    subprocess.run(command, check=True, timeout=10)


def make_handler(config: dict, token: str):
    actions = {action["id"]: action for action in config["actions"]}

    class MacDeckHandler(BaseHTTPRequestHandler):
        server_version = "MacDeck/1.0"

        def log_message(self, fmt: str, *args) -> None:
            sys.stdout.write(f"{self.client_address[0]} - {fmt % args}\n")

        def _send_json(self, status: HTTPStatus, payload: dict) -> None:
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self) -> bool:
            parsed = urlparse(self.path)
            query_token = parse_qs(parsed.query).get("token", [""])[0]
            header_token = self.headers.get("X-MacDeck-Token", "")
            return secrets.compare_digest(query_token or header_token, token)

        def _serve_static(self, name: str, content_type: str) -> None:
            body = (STATIC_DIR / name).read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            static_files = {
                "/": ("index.html", "text/html; charset=utf-8"),
                "/index.html": ("index.html", "text/html; charset=utf-8"),
                "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                "/styles.css": ("styles.css", "text/css; charset=utf-8"),
                "/manifest.json": ("manifest.json", "application/manifest+json"),
            }
            if parsed.path in static_files:
                self._serve_static(*static_files[parsed.path])
                return
            if parsed.path == "/api/config":
                if not self._authorized():
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid pairing token"})
                    return
                public_actions = [
                    {key: action.get(key, "") for key in ("id", "label", "icon", "type")}
                    for action in actions.values()
                ]
                self._send_json(
                    HTTPStatus.OK,
                    {"title": config.get("title", "MacDeck"), "actions": public_actions},
                )
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            prefix = "/api/action/"
            if not parsed.path.startswith(prefix):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return
            if not self._authorized():
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid pairing token"})
                return
            action_id = unquote(parsed.path[len(prefix) :])
            action = actions.get(action_id)
            if action is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown action"})
                return
            try:
                run_action(action)
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, {"ok": True, "label": action["label"]})

    return MacDeckHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Use a phone as a control deck for your Mac")
    parser.add_argument("--host", default="0.0.0.0", help="address to listen on")
    parser.add_argument("--port", default=8765, type=int, help="port to listen on")
    parser.add_argument("--config", default=DEFAULT_CONFIG, type=Path, help="action config file")
    args = parser.parse_args()

    try:
        config = load_config(args.config)
        token = get_or_create_token(TOKEN_FILE)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Configuration error: {exc}") from exc

    server = ThreadingHTTPServer((args.host, args.port), make_handler(config, token))
    phone_url = f"http://{local_ip()}:{args.port}/?token={token}"
    print("\nMacDeck is ready.")
    print(f"On your Samsung phone, open:\n\n  {phone_url}\n")
    print("Keep this Terminal window open. Press Control-C to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping MacDeck.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
