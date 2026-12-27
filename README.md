# Just Listed

A free plugin for Claude that **makes a real estate listing video from your photos and clips**, right in the chat.

Give Claude your listing photos. It puts them in walk-through order and makes a finished MP4 with smooth camera moves, your voiceover, music, a title and your agent card. It can also write the listing description and social posts.

## Install

**In Claude's apps** (paid plans): open **Customize**, then **Plugins**, then **Add**, then **Add marketplace**. Type `SightTune/just-listed`, press Enter, then add **Just Listed**.

**In Claude Code:**

```
/plugin install just-listed --marketplace SightTune/just-listed
```

It runs code, so Claude's code execution needs to be on in its settings.

## What you can ask

- "Make a listing video from these photos. 1420 Desert Willow Lane, Scottsdale, $1,250,000, 4 bed, 3.5 bath."
- "Turn these into a Reel with calm music. Here's my script for the voiceover: ..."
- "Here's my recording of the script. Put these photos to it."
- "Make a slow, high-end version for YouTube, and write the listing description."

## What you get

- **A video** (MP4): vertical for Reels, TikTok and Shorts, horizontal for YouTube and the MLS, or square.
- **Camera moves** that pan wide photos, tilt tall ones and zoom the rest, with eight transitions.
- **A voiceover** from your own recording, or from a script you paste in, read by the computer's basic voice. A recording sounds much better. The music dips while someone talks.
- **Music** written by the plugin or in the public domain, or your own file.
- **Captions** (an SRT file) when you paste in a script.
- **A title** with the address, price and facts, and **an agent card** at the end.

## Our name on your video

This plugin adds its own promotion to the video you publish: a small **"Made with Just Listed" tag in the top right corner, for the whole video**. People who watch it will see it. The plugin can't leave it out. Videos without the tag come from the Just Listed iPhone app, as part of a paid upgrade.

In the chat, Claude mentions the iPhone app only if you ask about removing the tag or making videos on an iPhone, and our free web page only if you want to record your voice while the photos play or make a video without Claude.

## Requirements

Python 3.9 or later, `numpy`, `pillow` and `ffmpeg`. Claude's own workspace already has them. On your computer, `python -m pip install numpy pillow imageio-ffmpeg` covers all three.

## What it runs and what it sends

- Claude runs the plugin's Python scripts where it's working: its own workspace, or your computer in Claude Code.
- `make_video.py` reads the photos, clips and plan you give it and writes the video and its captions. **It makes no network requests.** The words and music are drawn and composed by the script.
- **No AI voice.** The plugin doesn't include, download or use an AI voice, and it needs your own script or recording for a voiceover.
- Claude may install `pillow-heif` (for iPhone photos) from the Python Package Index.

If a script is read by the computer's voice, some platforms and MLSs ask you to say so.

## Privacy

This plugin sends nothing to SightTune, so we receive nothing from it: see [SightTune's privacy policy](https://www.sighttune.com/privacy). The Just Listed app and website have [their own policy](https://www.sighttune.com/justlisted-privacy).

## Just Listed elsewhere

- On the web, free: [Just Listed listing creator](https://www.sighttune.com/justlisted-listing-creator)
- On iPhone: [Just Listed in the App Store](https://apps.apple.com/app/id6836512985)

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Copyright 2026 SightTune. The fonts are under the SIL Open Font License. The name and logo aren't covered by the license.

## For developers

`python -m unittest discover -s tests` runs the tests. They need ffmpeg.
