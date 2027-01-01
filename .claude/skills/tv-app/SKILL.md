---
name: tv-app
description: Build, install, change or debug the Anti Scroll app for an Android TV, Google TV or projector, driven by the remote. Also the notes for making a TV app of any web page that embeds YouTube. Use when someone asks to watch their list on a TV or a projector.
---

# The TV app

`tv/` is a small Android app: one Java activity with a full-screen WebView, and plain JavaScript in `tv/android/assets/`. It
reads the same list and the same playlist as the web page, from the computer that runs `./start.sh`. No Gradle, no libraries.

## Before you start, ask

1. **Which TV or projector is it?** It needs Android TV or Google TV with Android 11 or newer. Samsung (Tizen), LG (webOS),
   Roku and Apple TV do not run Android apps. Tested on one device: an Anker Nebula Mars 3 projector with Android 14.
2. **Is the TV on the same home network as the computer, or do both have Tailscale?**
3. **Which languages do they want captions in?** English and Chinese are offered for every video that has captions, translated by
   YouTube if need be, and the video's own ones too. For another language, add it to `ALWAYS` in `captions.js`; `spoken` there
   guesses the language that a video starts with.

## Install it

1. **Start the server so that the TV can reach it.** Same network: `HOST=0.0.0.0 ./start.sh` (there is no password, so only
   on a network you trust). Tailscale: see "Watch away from home" in the README.
2. **Find the address the TV will use**, for example `http://192.168.1.20:8736`, and check it from another device. A computer's
   address at home can change; reserve it in the router, or use Tailscale. With
   Tailscale, take the full name (`http://my-mac.tail1234.ts.net:8736`) or the 100.x address: the app then knows that it may have
   to ask Tailscale to connect. A name the server does not know gets a 403: `ALLOWED_HOSTS=<the name> ./start.sh`. Port 8736 may need to be allowed in the firewall.
3. **Get the tools:** a JDK (17 or newer), Node 22 or newer, and the Android SDK with `platform-tools`, `platforms;android-36` and
   `build-tools;36.1.0`. Android Studio brings the JDK and the SDK.
4. **Build:** `tv/scripts/build.sh http://192.168.1.20:8736`. The address is built in. A new address means a new build.
5. **Let the TV accept apps from the computer. The person does this with the remote:** Settings, System, About, press OK on
   the build number seven times; then Developer options, USB debugging on. The names differ from TV to TV. If port 5555 does
   not answer, look for Wireless debugging there: "Pair with a code" shows an address and a code for `adb pair`, and the
   address on the screen before it is the one to install to.
6. **Install:** `tv/scripts/install.sh <the TV's address>`. The first time, the TV asks whether to allow this computer.
7. **Check on the TV, with the person:** the list is there; a short OK plays; a long OK on a cover adds it to the playlist and
   the web page shows it within 15 seconds; HOME makes it silent.
8. **Tell the person** to switch debugging off again when no more changes are planned.

## The remote

| Key | In the list | While a video plays |
|---|---|---|
| Up, down | move | up: speeds, then left and right choose; down: the progress bar, and down again: caption languages, then left and right choose |
| Left, right | move | 10 seconds; held: faster and faster |
| OK | plays; held on a cover: into the playlist or out of it; held in the playlist: move or remove | pause |
| Back | one step back | back to the list |

The sleep timer is the cat at the top of the list.

## Change it

- Look at every screen without a TV: `uv run --no-project --with playwright==1.63.0 python tests/screens.py` in `tv/`
  (once before: `uv run --no-project --with playwright==1.63.0 playwright install chromium`). The pictures go to `tv/tmp/shots/`.
- What happens when things go wrong is in `tests/behavior.py`, the small rules in `node --test tests/`. Run both after a change.
- `tv/android/assets/playlist.js` and `web/public/playlist.js` are the same file. Change both.
- Real playback on the TV: `ADB=<sdk>/platform-tools/adb node tv/scripts/measure.mjs <tv address>:5555 60 <video id>` prints
  seconds played, dropped frames and the resolution.

## What we ran into

Each of these cost time. Seen on one projector (Anker Nebula Mars 3, Android 14), so check them on yours. Most of them are about any
web page in a TV app, not only this one.

- **YouTube must know who embeds it.** The page needs an https origin that is the app's ID (`https://io.github...`), with a
  referrer. `file://` and `loadData` give error 153. The app answers requests to that origin from its own files.
- **The web engine may decode video on the CPU**, although the TV's own YouTube app uses the video chip. On the projector 1080p
  stalled. YouTube picks the resolution from the size of its frame, so the frame is small and scaled up. Do not go under 200 pixels.
- **720p or 480p:** `FIRST` in `guard.js`. 480p is the default. Measure on the TV first; a faster one can start at 720p, and
  the app changes to 480p when the video stalls.
- **A jump inside the loaded part can still take seconds.** The CPU works through every frame since the last complete one. At
  480p it took about half as long as at 720p. Loading more ahead does not help. That is why a held arrow only moves a bar,
  and the video jumps once, when the key is let go.
- **No JavaScript bridge** (`addJavascriptInterface`): YouTube's frame would get it too. Page and app talk through addresses
  that the app answers itself, and those need a pass that is new at each start: YouTube's frame could ask for them too.
- **Nothing may be drawn over YouTube's player.** Text goes under it, and the player gets smaller meanwhile.
- **Key-up can get lost, and a held OK is only known by its repeats.** A long press is one with repeats after 650 ms.
- **`adb shell input keyevent --longpress` sends one repeat, not a real hold.** `uinput -` over adb makes a keyboard that
  can hold a key.
- **YouTube's own buttons get huge**, because the small frame is scaled up. The player setting `controls: 0` hides most of them.
  On a pause the app shows its own bar under the video. The title and YouTube's logo still show for the first seconds.
- **HOME does not stop a WebView.** Pause the player first, then the WebView, and do not start a video that was still loading.
- **YouTube's list of captions leaves out the automatic ones.** Asked with the exact language code, it gives them. The track YouTube
  picks by itself names them, so the app lets it pick one (`cc_load_policy`), reads that, and clears it at once.
- **YouTube limits how often it translates captions** (429), and it remembers a translation: it asks for it again at the start of
  every later video until a plain track was chosen. The app says when a translation is refused, and ends that memory on Off.
- **English captions come on by themselves**, also when the video is not in English. The app clears them, then asks for
  the chosen language.
- **After a restart, Tailscale on the TV runs but is not connected.** The app asks it to connect when the server's address is a
  Tailscale one and cannot be reached. It does so also when someone has switched Tailscale off.
- **The page is laid out for 960x540**, what Android gives a web page on a 1080p or 4K TV. Another size was not tried.
- **Keep 27 pixels (of 960) free at every edge.** Many TVs cut the picture there.
- **Only the covers near the focus exist in the page.** A creator can have a thousand videos, and a TV has little memory.
