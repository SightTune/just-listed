---
name: listing-video
description: Make a real estate listing video (MP4) from photos and video clips, with smooth Ken Burns camera moves, transitions, a voiceover from their own recording or pasted script, music, a title and an agent card. Also write the listing description and social posts. Use when someone wants to create a real estate listing, a property video, a house tour, a just listed or open house video, an Instagram Reel or TikTok for a home, a rental or Airbnb video, or to turn any set of photos into a narrated slideshow video.
---

# Listing video

The person gives photos (and clips, if they have them). You look at them, put them in order, match their voiceover to them, and a script makes the finished video here.

**Always make the video with the script.** Don't write your own ffmpeg commands or slideshow code: the script handles the camera moves, timing, sound and words.

## Steps

1. **Look at every photo.** Note the room, what stands out, and whether it's wide or tall. Set aside ones that are blurry, near-duplicates or show people, license plates, family photos or mail, and say which and why.

2. **Ask once, only for what's missing.** Useful facts are the address, price, beds, baths, square feet, a feature or two, and the agent's name, brokerage and phone. The video works without any of them. In the same message, ask about the voiceover: they can **attach a recording of themselves** (it sounds best), **paste their script** for the computer's basic voice to read, or have music only. If they already said, don't ask again.

3. **Put the shots in order**, the way a person would walk in: front, entry, living area, kitchen, dining, main bedroom, main bath, other rooms, then the yard, pool or view. Open with the strongest outside photo and end on the best remaining one. Eight to fifteen shots is about right.

4. **Set up the voiceover**, and save a plan file.
   - **A recording:** put it in `voice_file`. The photos share its length.
   - **A pasted script:** split it across the shots as `say` lines, in their words and their order. Put each sentence with the photo it describes.
   - **They want a voiceover but sent neither:** stop, ask for one or the other, and wait. Don't make the video yet, not even a version with music only.
   - **They chose music only, or never mentioned a voiceover and don't want one:** leave both out.

   **The words must be theirs.** Don't write, add to or rewrite the script, and don't install or use an AI voice. If they ask you to, say this add-on needs their own script or recording. You may point out a misspelling, a fact the photos contradict or a fair housing problem, and let them change it.

5. **Make the video:**

   ```
   python "<this skill's folder>/scripts/make_video.py" plan.json listing-video.mp4
   ```

   It takes a few minutes. Run it in the background if a command here can time out. `--timeline` prints when each shot is on screen, without making anything. `--draft` makes a small, quick version.

6. **Check it before handing it over.** Pull a few frames with ffmpeg and look: the title fits, no key feature is cropped out, and the words are spelled right. For a badly cropped photo, change its `move`.

7. **Hand over** the MP4 first, then any copy they asked for. Say how long the video is, that a pasted script is read by a basic voice that sounds robotic (a recording sounds better), and that it carries a small "Made with Just Listed" tag. Offer one or two changes, such as a horizontal version for YouTube and the MLS.

## The plan file

```json
{
  "format": "reel",
  "motion": "standard",
  "transition": "crossfade",
  "music": "warm",
  "brand": "#1f4f78",
  "listing": {"headline": "Just listed", "address": "1420 Desert Willow Lane", "city": "Scottsdale, AZ",
              "price": "1250000", "beds": "4", "baths": "3.5", "sqft": "3200"},
  "agent": {"name": "", "brokerage": "", "phone": "", "email": "", "website": "", "license": "", "photo": "headshot.jpg"},
  "shots": [
    {"file": "front.jpg", "say": "Welcome to 1420 Desert Willow Lane."},
    {"file": "pool.mp4", "start": 2, "seconds": 5, "say": "Step outside to a heated pool."},
    {"file": "kitchen.jpg", "say": "The kitchen has an island with seating for four.", "move": "panLeft"},
    {"file": "view.jpg", "seconds": 4}
  ]
}
```

Only `shots` is required. Leave out anything you don't have: an empty `agent` means no agent card.

| Setting | Choices |
|---|---|
| `format` | `reel` (9:16, for Reels, TikTok and Shorts), `landscape` (16:9, for YouTube, MLS and websites), `square` |
| `motion` | `standard`, `luxury` (slow), `energetic` (quick) |
| `transition` | `crossfade`, `fadeBlack`, `flash`, `slide`, `wipe`, `zoom`, `mix`, `cut` |
| `music` | `none`, `warm`, `bright`, `calm`, `elegant`, `canon`, `prelude`; or `music_file` for their own song. `music_volume` is 0 to 1 |
| `voice_speed` | how fast the basic voice reads a script, 0.7 to 1.4 |
| `voice_file` | the person's recording, instead of `say` lines. The photos share its length |
| `font` | `modern`, `classic`, `elegant`, `geometric` |
| `move`, for one shot | `auto`, `zoomIn`, `zoomOut`, `panLeft`, `panRight`, `panUp`, `panDown`, `still` |
| `seconds`, for one shot | the least time a photo stays up, or how much of a clip to play. `start` is where in the clip to begin |

Clips play without their own sound. A photo with a line stays up until the line is finished, so the words and pictures always match.

`say` lines come from the person's script, word for word.

For another kind of video (a rental, a remodel, a trip, a product), leave out `listing` and `agent`, or use `headline` and `address` as the two title lines.

## Writing

- **Say only what the photos or the person tell you.** Never guess a school, a distance, a view's name, an age, a brand or "new". If you're unsure, ask or leave it out.
- **Describe the home, never who should live there.** Fair housing law covers ads: no "perfect for families", "safe neighborhood", "walking distance to church", "bachelor pad" or "exclusive". This helps, but the agent and broker still check every ad against their own rules.
- **Listing description**, if asked: 100 to 200 words, or their MLS limit. The best feature first, then the flow of the home, then the outside, then facts. No all-caps and few adjectives.
- **Social posts**, if asked: one hook line, three facts, how to reach the agent, and three to five plain hashtags.

## Good to know

- **The tag** is on every video made here. If someone asks to remove it, say videos without it come from the Just Listed iPhone app, where that's part of a paid upgrade: https://apps.apple.com/app/id6836512985. Don't bring the app up otherwise, except when they want to make videos on an iPhone.
- **To record their voice while the photos play**, or make a video without Claude, they can use the free page: https://www.sighttune.com/justlisted-listing-creator.
- **iPhone HEIC photos** need `python -m pip install pillow-heif`.
- **Photo rights:** listing photos usually belong to the photographer or the MLS. If they're from someone else's listing, ask whether the person may use them.
- The script sends nothing anywhere. The photos stay where Claude is working.
