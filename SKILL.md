---
name: make-explainer-video
description: Create original narrated animated explainer videos from editable storyboards. Use for visual lessons, concept explanations, comparisons, process tutorials, and code or array walkthroughs that the user wants as an actual video.
---

# Make explainer videos

Produce a playable MP4 with simple narration, synchronized visible captions, and visuals that explain the requested subject. Use the bundled renderer for text, steps, side-by-side comparisons, code highlights, and moving array windows. Adapt the language, pace, and visual style to the user's audience.

## Choose and author a storyboard

Read [README.md](README.md) for the JSON fields and CLI options. Inspect only the relevant template in [storyboards/](storyboards/). Templates include `explanation.json`, `comparison.json`, `steps.json`, `code-walkthrough.json`, and `array-window.json`. `quick-start.json` is a short rendering check.

Write the new storyboard into the user's working directory. Resolve the renderer path relative to this skill's location. Use an explicit output directory outside the installed skill so generated media does not become part of the skill.

Explain the idea with a concrete example before introducing code or terminology. Keep each scene focused on one change. For code lessons, verify the algorithm and its examples before scripting. State assumptions when the source problem leaves them ambiguous.

A code scene displays code as text. It does not execute it. Highlights use one-based line numbers. Array pointers use zero-based positions and include both endpoints. The array renderer computes frequencies from the selected window; optional `k` checks the number of distinct values, not the frequency cap of each value. For a different invariant, author the visuals with text, comparison, or code scenes, or extend the renderer deliberately.

## Preview, render, and check

Full narration currently uses macOS `say`. Python 3, Pillow, and FFmpeg are required. Check the available environment before installing anything. Use an installed voice, or list voices with `python3 <skill-dir>/make_video.py --list-voices`.

Preview before the full render.

```sh
python3 <skill-dir>/make_video.py /absolute/path/storyboard.json --output /absolute/path/video-output --preview
```

Inspect `storyboard.png` and representative individual files in `previews/`. Check text bounds, contrast, pointer positions, highlighted lines, and whether the captions agree with the visuals. Split crowded content into more scenes. The renderer reports text that cannot fit.

Render the approved storyboard with the same command without `--preview`.

```sh
python3 <skill-dir>/make_video.py /absolute/path/storyboard.json --output /absolute/path/video-output
```

The output includes `video.mp4`, `captions.srt`, `chapters.json`, and the source storyboard. Narration is synthetic. Chapters are exported as JSON; selectable MP4 chapters are not currently embedded by this generic renderer.

Verify the final duration and audio/video streams with `ffprobe`, decode the file with FFmpeg, and inspect actual video frames at major transitions. Give the user the playable video using an absolute local path, and include the editable storyboard when reuse matters. Report any concrete rendering or narration limit that affects the result.
