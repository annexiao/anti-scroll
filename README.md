# Anti Scroll

Your own "YouTube" on your phone, smart TV, and projector, but anti-scroll.

English | [中文](README.zh.md)

The only creators on it are the ones you pick.

I want to keep up with what they have to say. I don't want to miss anything. But every time I open YouTube or Instagram, something else catches my eye before I even get to what I came for. Then I keep scrolling.

That's what these apps are designed to make you do.

I tried relying on willpower. That didn't work.

![Anti Scroll screenshot](docs/screenshot.png)

![Anti Scroll on TV](docs/tv.png)

## What it does

- **Only the creators you pick.** You can actually scroll to the end.
- **Creators with new videos move to the top.** The red number tells you how many new videos they have. Tap "Mark all as seen" to clear all the red numbers at once. Once you've opened a creator on one device, the red number goes away on the others too.
- **Search for creators and video titles.** The search box is at the top of the list. Leave out a letter or a character and you can still find what you're looking for. It won't correct wrong or swapped letters.
- **Search and "Most viewed" go beyond what's on the page.** If you've set a creator to show 20 videos, both look through their newest 300 long videos. With `show: all`, they look through the newest 1,000. For Shorts and Instagram Reels, it's always the newest 20.
- **Add any YouTube video to your playlist.** Type in the search box and tap "Search YouTube". You get up to 10 results and no recommendations. Or paste a YouTube link. Either way, tap + to add the video to your playlist.
- **Pin a few favorites at the top.** Mine are rain sounds for white noise, a stretching routine, and a yoga session. Pick your own or leave the space empty.
- **Make a playlist.** New videos you add go to the top. Each video leaves the playlist when it finishes. After the last video, playback goes back to the top if there are any videos left. Once the playlist is empty, playback stops.
- **One playlist for all your devices.** Add a video on your phone and it shows up on your TV within about 15 seconds. It works the other way around, too. If you lose your connection, your changes go through when you're back online.
- **Tap "Recently played" to see what you've played.** It's collapsed by default. You can add videos back to the playlist.
- **Choose how often the list refreshes.** As long as `start.sh` is running, the list refreshes automatically 1 to 12 times a day, once by default. One refresh a day reads each creator's list again, up to the numbers above. The others only check for the newest videos. More frequent refreshes mean more requests to YouTube, and YouTube may block them for a while. You can also refresh manually every 30 minutes, or right away if you've changed your list of creators.
- **Sleep timer.** Tap the sleeping cat to tell it when to stop playing.
- Works on your phone and computer.

### On your TV or projector

There's an app for Android TV, Google TV, and projectors that run either one. You get the same YouTube creators and the same playlist as on your phone. When one video finishes, the next one in the playlist starts by itself.

You can do everything with the remote.

- Hold OK on a video's cover to add it to the playlist.
- Hold Left or Right to rewind or fast-forward. The longer you hold it, the faster it goes.
- Press Up, then Left or Right to change the playback speed from 0.5x to 1.5x.
- Press Down to see how far along the video is. Press it again to choose the language of the captions, or to
  turn them off. YouTube translates them into English or Chinese when the video has none in that language.
- Set a sleep timer.

## Getting started

### Have your AI agent set it up

Copy and paste this into your agent:

```text
Help me install and configure Anti Scroll:
https://github.com/annexiao/anti-scroll

Before you start, ask me five questions:

1. Which creators do I want to watch?
2. Which videos do I want to pin at the top of the page, if any?
3. Do I want to use Tailscale to watch on my phone when I'm away from home?
4. Do I want to watch Instagram Reels?
5. Do I want to watch on a TV or projector? If so, which one do I have?

Based on my answers, install the dependencies, configure my creators and
pinned videos, start the site, and verify that it works.

If I want to watch on a TV or projector, follow .claude/skills/tv-app/SKILL.md
to build and install the TV app.

Then tell me where to open it, how to start it again, and how to change
my list of creators.
```

The repo includes a [TV app skill for coding agents](.claude/skills/tv-app/SKILL.md). It walks your agent through building the app, installing it on your TV, and making changes to it. Claude Code finds the skill automatically. For other agents, tell them to read the file.

The skill also includes notes from making the app. If you have another web page that embeds YouTube videos and want to turn it into a TV app, those notes may come in handy.

### Install it yourself

You'll need macOS or Linux and [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/annexiao/anti-scroll.git && cd anti-scroll && ./start.sh
```

Open [http://localhost:8736](http://localhost:8736).

The first refresh takes a few minutes. Anti Scroll waits 20 to 29 seconds between YouTube channels. Go too fast and YouTube may flag you as a bot and block your requests.

### Make it yours

Edit [web/creators.yaml](web/creators.yaml). It comes with examples.

- `creators` lists the creators you want to watch.
- `pinned` lists the YouTube videos at the top of the page. Delete the whole `pinned` list if you don't want any.
- `refreshes_per_day` sets how many times a day the list refreshes automatically. Pick a number from 1 to 12. The default is 1.

Save the file and click the refresh button on the page.

To change how the site looks, edit [web/public/index.html](web/public/index.html).

## Optional

### Watch on a TV or projector

You'll need the Android SDK and a JDK on your computer. On your TV or projector, turn on USB debugging in Developer options.

From the project directory, start the site with:

```bash
HOST=0.0.0.0 ./start.sh
```

Open another terminal in the project directory. Replace `<computer-IP>` and `<TV-IP>` with the IP addresses of your computer and TV or projector, then run:

```bash
tv/scripts/build.sh http://<computer-IP>:8736 && tv/scripts/install.sh <TV-IP>
```

See the [TV app skill](.claude/skills/tv-app/SKILL.md) for details.

### Watch away from home

I use [Tailscale](https://tailscale.com) to access the site running on my home computer from my phone.

1. Install Tailscale on both devices and sign in with the same account.
2. Leave Anti Scroll running. Open another terminal on your computer and run:

   ```bash
   tailscale serve --bg --http=8736 8736
   ```

3. On your phone, open `http://<computer-name>:8736` in your browser. Replace `<computer-name>` with your computer's name in Tailscale.

Your home computer needs to stay on.

### Watch on the same Wi-Fi

From the project directory, start the site with:

```bash
HOST=0.0.0.0 ./start.sh
```

Connect your phone to the same Wi-Fi and open `http://<computer-IP>:8736`.

**There's no password.** Use this only on a network you trust. Don't expose the site to the public internet.

### Instagram

You'll need an access token from Meta to watch Instagram Reels.

[Instagram setup guide](docs/instagram.md)

## Limitations

- **To keep listening with your screen locked, use your phone's browser.** I've tested this with YouTube on an iPhone. It works. I also tried turning Anti Scroll into an iPhone app twice. Both times, playback stopped as soon as I locked the screen. I haven't tested background playback on Android or with Instagram.
- **Some videos have to be watched on the original site.** Some Instagram Reels play right on the page. Others open in Instagram. Some YouTube videos won't play here either. Follow the link to watch them on YouTube.
- **The playlist and sleep timer only work with YouTube.**
- No downloads or offline viewing.
- **The TV app requires Android TV or Google TV running Android 11 or newer.** It's been tested on one device, an Anker Nebula Mars 3 projector. Samsung and LG TVs, Roku, and Apple TV can't run it.
- **Videos on the TV start at 480p.** That projector stalls at higher resolutions. You can change the starting resolution by editing one number in the code.
- **The TV app only shows YouTube videos.** There's no Instagram, no section for pinned videos, and no search.
- **Everyone who can open the site sees and can change the same playlist.** If you update from a version where each browser had its own, those playlists are merged the first time each browser opens the new page.
- YouTube provides exact publication dates for only the latest 15 videos on each channel through its RSS feed. Dates for older videos are approximate unless Anti Scroll saved the exact date earlier.
- **For personal use.** Anti Scroll uses [yt-dlp](https://github.com/yt-dlp/yt-dlp) to read public YouTube pages without signing in. [YouTube's Terms of Service](https://www.youtube.com/t/terms) prohibit unauthorized automated access. If YouTube shows a bot check or reports too many requests, Anti Scroll pauses refreshes for three days.

## License

[MIT](LICENSE)

Anti Scroll is a personal project. It's not affiliated with YouTube or Instagram.
