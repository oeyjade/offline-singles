# offline-singles

Add individual Spotify tracks to a downloadable playlist from the command line.

Spotify has no way to download one song. The Download toggle only exists on albums and playlists, so saving a single track for offline listening means pulling down the entire album it came from. This is a small CLI that works around that using the official Web API.

```
$ offline_singles.py never gonna give you up

Results for "never gonna give you up":
  1. Never Gonna Give You Up — Rick Astley  [Whenever You Need Somebody]
  2. Billie Jean — Michael Jackson  [Thriller]
  3. Never Gunna Give You Up — Sekou  [Never Gunna Give You Up]

Which one? [1] 1
  added: Never Gonna Give You Up — Rick Astley  [Whenever You Need Somebody]

Done. 1 track(s) added to "Offline Singles".
```

## How it works

There's no clever hack here — Spotify genuinely won't download a single track, and no API call can force it to. What it *will* download is a playlist, however small.

So the script maintains one playlist called `Offline Singles`. You mark that playlist for download once, in the Spotify app, and leave it that way. Everything the script adds afterward syncs to your device automatically. The CLI just removes the tedium of searching for a song, finding the right playlist, and tapping through the add-to-playlist menu every time.

## Requirements

- Python 3.8 or newer
- A Spotify account with **Premium** — required both for offline downloads and, since the February 2026 API changes, for Development Mode apps to function at all
- No third-party packages. `certifi` is optional and only needed if your Python install has a broken certificate store (see [Troubleshooting](#troubleshooting))

## Setup

You need your own Spotify API credentials. This takes about two minutes and doesn't cost anything.

1. Go to the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) and click **Create app**.
2. Fill in any name and description. Under **Redirect URIs**, enter exactly:

   ```
   http://127.0.0.1:8888/callback
   ```

   Use the numeric loopback address. Spotify rejects `localhost`.
3. Check **Web API** under "Which API/SDKs are you planning to use?", then save.
4. Open the app's settings and copy the **Client ID**.
5. Export it in your shell:

   ```bash
   export SPOTIFY_CLIENT_ID=your_client_id_here          # macOS / Linux
   ```
   ```powershell
   $env:SPOTIFY_CLIENT_ID="your_client_id_here"          # Windows PowerShell
   ```

   To make it permanent, add the `export` line to `~/.zshrc` or `~/.bashrc`, or run `setx SPOTIFY_CLIENT_ID "your_client_id_here"` once on Windows.

On first run a browser tab opens for authorization. Approve it, close the tab, and you're done — the token is cached and refreshed automatically from then on.

## Usage

```bash
# Search by name and pick from the results
python3 offline_singles.py never gonna give you up

# Paste a share link — adds it directly, no prompt
python3 offline_singles.py https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT

# Spotify URIs work too
python3 offline_singles.py spotify:track:4cOdK2wGLETKBW3PvgPWqT

# Several links at once
python3 offline_singles.py https://open.spotify.com/track/AAA https://open.spotify.com/track/BBB

# Target a different playlist
python3 offline_singles.py --playlist "Road Trip" bohemian rhapsody
```

**The one manual step:** open `Offline Singles` in the Spotify app and turn on Download. You only ever do this once. New tracks sync down on their own.

### Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `SPOTIFY_CLIENT_ID` | *(required)* | Client ID from the developer dashboard |
| `OFFLINE_PLAYLIST` | `Offline Singles` | Default playlist name |

Tokens are cached at `~/.offline_singles_token.json` with `0600` permissions. Delete that file to force re-authorization.

### Requested scopes

`playlist-modify-private`, `playlist-modify-public`, `playlist-read-private`, `user-read-private`

Authorization uses the PKCE flow, so there's no client secret to store anywhere.

## Troubleshooting

**`CERTIFICATE_VERIFY_FAILED`**

Your Python can't find a trusted certificate store. Common with the python.org macOS build, which ships its own OpenSSL that doesn't read the system keychain.

```bash
python3 -m pip install certifi
```

The script picks up `certifi`'s bundle automatically. On macOS you can also run the `Install Certificates.command` file inside `/Applications/Python 3.x/`. Don't disable certificate verification — the OAuth authorization code travels over that connection.

**`403 Forbidden`**

Two likely causes. First, the app owner's Premium subscription has lapsed; Development Mode apps stop working until it's active again. Second, your account isn't listed under **User Management** in the app's dashboard settings.

**`INVALID_CLIENT: Invalid redirect URI`**

The dashboard entry must match `http://127.0.0.1:8888/callback` character for character — no trailing slash, numeric IP rather than `localhost`.

**`Port 8888 is busy`**

Something else is bound to it. Close it, or change `PORT` near the top of the script and update the redirect URI in the dashboard to match.

## A note on the February 2026 API migration

If you're adapting this code, note that Spotify restructured the Web API for Development Mode apps, with existing apps migrated on 9 March 2026. Older tutorials and Stack Overflow answers will send you at endpoints that now return a bare `403 Forbidden`. The changes that affected this project:

- `POST /users/{user_id}/playlists` was removed — use `POST /me/playlists`
- `/playlists/{id}/tracks` was renamed to `/playlists/{id}/items`
- In playlist item responses, the `track` field is now `item`
- Batch `GET /tracks?ids=...` was removed — fetch individually via `GET /tracks/{id}`
- Search `limit` dropped from a maximum of 50 to 10, with the default going from 20 to 5

The [official migration guide](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide) has the full list.

## What this is not

This does not download audio files, strip DRM, or rip anything. Tracks stay inside Spotify's offline cache like any other download, and they disappear if your subscription lapses. If you want files you actually own, buy the track from Bandcamp, Qobuz, or Apple's store.

## License

MIT
