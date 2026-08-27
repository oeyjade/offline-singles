#!/usr/bin/env python3
"""
offline_singles.py
------------------
Released under the MIT License.

Spotify only lets you toggle offline download on a whole album or a whole
playlist -- never a single track. This works around that by keeping one
playlist ("Offline Singles") that you download once, and shoving individual
tracks into it from the command line.

Uses the official Spotify Web API. No third-party packages required.

SETUP (once):
  1. Go to https://developer.spotify.com/dashboard -> Create app
     - App name: anything
     - Redirect URI: http://127.0.0.1:8888/callback
     - API used: "Web API"
  2. Copy the Client ID from the app's settings.
  3. export SPOTIFY_CLIENT_ID=your_client_id_here
     (on Windows PowerShell: $env:SPOTIFY_CLIENT_ID="your_client_id_here")

USAGE:
  python offline_singles.py https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT
  python offline_singles.py spotify:track:4cOdK2wGLETKBW3PvgPWqT
  python offline_singles.py never gonna give you up
  python offline_singles.py --playlist "Road Trip" bohemian rhapsody

Then in the Spotify app, flip the download switch on the playlist ONCE.
New tracks you add sync down automatically.
"""

import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

__license__ = "MIT"
__version__ = "1.0.0"

# ---------------------------------------------------------------- config

CLIENT_ID = os.environ.get("SPOTIFY_CLIENT_ID", "").strip()
PORT = 8888
REDIRECT_URI = f"http://127.0.0.1:{PORT}/callback"
DEFAULT_PLAYLIST = os.environ.get("OFFLINE_PLAYLIST", "Offline Singles")
SCOPES = (
    "playlist-modify-private playlist-modify-public "
    "playlist-read-private user-read-private"
)
TOKEN_FILE = Path.home() / ".offline_singles_token.json"
API = "https://api.spotify.com/v1"
ACCOUNTS = "https://accounts.spotify.com"

# ---------------------------------------------------------------- http

def build_ssl_context():
    """
    Some Python installs (notably the python.org macOS build) ship without a
    usable certificate store, which breaks every HTTPS call with
    CERTIFICATE_VERIFY_FAILED. If certifi is installed we use its bundle;
    otherwise we fall back to the system store. Verification stays ON either
    way -- this connection carries your OAuth code.
    """
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


SSL_CONTEXT = build_ssl_context()


def request(method, url, *, token=None, json_body=None, form=None):
    headers = {}
    body = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif json_body is not None:
        body = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, context=SSL_CONTEXT) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        if exc.code == 403:
            die("Spotify refused the request (403).\n"
                "  Development Mode apps now require the app owner to have an\n"
                "  active Premium subscription. Check that, and that your app\n"
                "  lists your account under Settings -> User Management.\n"
                f"  Raw response: {detail}")
        die(f"Spotify returned {exc.code} for {method} {url}\n{detail}")
    except urllib.error.URLError as exc:
        if "CERTIFICATE_VERIFY_FAILED" in str(exc.reason):
            die("Your Python has no usable certificate store.\n"
                "  Fix it with:  python3 -m pip install --upgrade certifi\n"
                "  then run this script again.")
        die(f"Could not reach Spotify: {exc.reason}")


def die(msg):
    print(f"\n error: {msg}", file=sys.stderr)
    sys.exit(1)

# ---------------------------------------------------------------- auth

class CallbackHandler(http.server.BaseHTTPRequestHandler):
    query = None

    def do_GET(self):
        params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if "code" in params or "error" in params:
            CallbackHandler.query = params
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(
            b"<html><body style='font-family:system-ui;padding:3rem'>"
            b"<h2>Authorized.</h2><p>Close this tab and return to your terminal.</p>"
            b"</body></html>"
        )

    def log_message(self, *args):
        pass  # keep the terminal clean


def pkce_pair():
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(64)).decode().rstrip("=")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return verifier, challenge


def save_tokens(payload, previous=None):
    tokens = dict(payload)
    if "refresh_token" not in tokens and previous:
        tokens["refresh_token"] = previous.get("refresh_token")
    tokens["expires_at"] = time.time() + tokens.get("expires_in", 3600) - 60
    TOKEN_FILE.write_text(json.dumps(tokens))
    try:
        os.chmod(TOKEN_FILE, 0o600)
    except OSError:
        pass
    return tokens


def login():
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(16)
    url = f"{ACCOUNTS}/authorize?" + urllib.parse.urlencode({
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "state": state,
        "code_challenge_method": "S256",
        "code_challenge": challenge,
    })

    try:
        server = http.server.HTTPServer(("127.0.0.1", PORT), CallbackHandler)
    except OSError as exc:
        die(f"Port {PORT} is busy ({exc}). Close whatever is using it and retry.")

    print("Opening your browser to authorize with Spotify...")
    print(f"If nothing opens, paste this in manually:\n{url}\n")
    webbrowser.open(url)

    CallbackHandler.query = None
    while CallbackHandler.query is None:
        server.handle_request()
    server.server_close()

    result = CallbackHandler.query
    if "error" in result:
        die(f"Authorization declined: {result['error'][0]}")
    if result.get("state", [None])[0] != state:
        die("State mismatch on the callback. Aborting for safety.")

    payload = request("POST", f"{ACCOUNTS}/api/token", form={
        "grant_type": "authorization_code",
        "code": result["code"][0],
        "redirect_uri": REDIRECT_URI,
        "client_id": CLIENT_ID,
        "code_verifier": verifier,
    })
    return save_tokens(payload)


def get_token():
    if not CLIENT_ID:
        die("SPOTIFY_CLIENT_ID is not set. See the setup notes at the top of this file.")

    if TOKEN_FILE.exists():
        try:
            tokens = json.loads(TOKEN_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            tokens = None
        if tokens:
            if tokens.get("expires_at", 0) > time.time():
                return tokens["access_token"]
            if tokens.get("refresh_token"):
                refreshed = request("POST", f"{ACCOUNTS}/api/token", form={
                    "grant_type": "refresh_token",
                    "refresh_token": tokens["refresh_token"],
                    "client_id": CLIENT_ID,
                })
                return save_tokens(refreshed, previous=tokens)["access_token"]

    return login()["access_token"]

# ---------------------------------------------------------------- spotify

TRACK_ID = re.compile(r"^[A-Za-z0-9]{22}$")


def parse_track_id(text):
    """Pull a track ID out of a share link or URI. Returns None if it isn't one."""
    text = text.strip()
    if text.startswith("spotify:track:"):
        candidate = text.split(":")[-1]
        return candidate if TRACK_ID.match(candidate) else None
    if "open.spotify.com" in text:
        parts = urllib.parse.urlparse(text).path.strip("/").split("/")
        if "track" in parts:
            idx = parts.index("track")
            if idx + 1 < len(parts) and TRACK_ID.match(parts[idx + 1]):
                return parts[idx + 1]
    return None


def describe(track):
    artists = ", ".join(a["name"] for a in track["artists"])
    return f"{track['name']} — {artists}  [{track['album']['name']}]"


def search_track(token, query):
    url = f"{API}/search?" + urllib.parse.urlencode({
        "q": query, "type": "track", "limit": 5,
    })
    items = request("GET", url, token=token).get("tracks", {}).get("items", [])
    if not items:
        die(f'No tracks found for "{query}".')

    print(f'\nResults for "{query}":')
    for i, track in enumerate(items, 1):
        print(f"  {i}. {describe(track)}")

    choice = input("\nWhich one? [1] ").strip() or "1"
    if not choice.isdigit() or not 1 <= int(choice) <= len(items):
        die("Not a valid choice.")
    return items[int(choice) - 1]


def find_or_create_playlist(token, name):
    me = request("GET", f"{API}/me", token=token)
    user_id = me["id"]

    url = f"{API}/me/playlists?limit=50"
    while url:
        page = request("GET", url, token=token)
        for playlist in page.get("items", []):
            owned = playlist.get("owner", {}).get("id") == user_id
            if owned and playlist["name"].lower() == name.lower():
                return playlist
        url = page.get("next")

    print(f'Creating playlist "{name}"...')
    # Feb 2026 migration: POST /users/{id}/playlists was removed.
    return request("POST", f"{API}/me/playlists", token=token, json_body={
        "name": name,
        "public": False,
        "description": "Individual tracks kept offline without downloading whole albums.",
    })


def already_in_playlist(token, playlist_id, uri):
    # Feb 2026 migration: /playlists/{id}/tracks is now /playlists/{id}/items,
    # and each entry's "track" field was renamed to "item".
    url = (f"{API}/playlists/{playlist_id}/items"
           f"?limit=100&fields=items(item(uri)),next")
    while url:
        page = request("GET", url, token=token)
        for entry in page.get("items", []):
            payload = entry.get("item") or entry.get("track") or {}
            if payload.get("uri") == uri:
                return True
        url = page.get("next")
    return False

# ---------------------------------------------------------------- main

def main(argv):
    args = list(argv)
    playlist_name = DEFAULT_PLAYLIST

    if args and args[0] in ("--playlist", "-p"):
        if len(args) < 2:
            die("--playlist needs a name after it.")
        playlist_name = args[1]
        args = args[2:]

    if not args:
        print(__doc__)
        return

    token = get_token()

    ids = [parse_track_id(a) for a in args]
    if all(ids):
        tracks = [request("GET", f"{API}/tracks/{tid}", token=token) for tid in ids]
    else:
        tracks = [search_track(token, " ".join(args))]

    playlist = find_or_create_playlist(token, playlist_name)

    added = 0
    for track in tracks:
        if already_in_playlist(token, playlist["id"], track["uri"]):
            print(f"  already there: {describe(track)}")
            continue
        request("POST", f"{API}/playlists/{playlist['id']}/items",
                token=token, json_body={"uris": [track["uri"]]})
        print(f"  added: {describe(track)}")
        added += 1

    print(f'\nDone. {added} track(s) added to "{playlist["name"]}".')
    print(f"Open it in Spotify: {playlist['external_urls']['spotify']}")
    print("Flip the Download toggle on that playlist once and it stays synced.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        print("\nCancelled.")
