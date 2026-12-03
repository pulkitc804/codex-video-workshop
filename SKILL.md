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

Prefer `<skill-dir>/.venv/bin/python` when that runtime exists. Otherwise use an available Python environment, or create one and install `requirements-local-neural.txt` for local Kokoro or `requirements-neural.txt` for Microsoft voices. Pillow and FFmpeg are required. Check the available environment before installing anything.

Use `--backend kokoro` for natural local neural narration. Set `voice` to `af_heart` and `kokoro_speed` to `0.95` unless the user chooses otherwise. Install the local neural requirements into the selected runtime. If assets are missing, use the bundled `scripts/download_kokoro.py` helper, which downloads official GitHub release files into the user's cache and validates SHA256 checksums. The setup downloads roughly 140 MB; inference then runs locally without sending narration to a service. Custom locations use `--kokoro-model` and `--kokoro-voices`. State the actual provider, Kokoro, when delivering the result. It loads one model and always runs inference sequentially. Its cache also includes model and voices hashes. Preserve a user's chosen voice and speed.

Use `--backend edge` when the user prefers Microsoft's online neural voice. This is Microsoft's online neural speech service through `edge-tts`. State the actual provider when delivering the video. The narration text is sent to Microsoft when this backend is selected. It needs internet access and no API key. This service may interrupt requests; do not repeatedly retry a failing service when the local backend is available. A provider change must be made explicit. The default neural voice is `en-US-AndrewMultilingualNeural` at `--edge-rate=-15%`. Preserve a user's explicitly chosen voice and rate. For a different provider, use its real integration and credentials rather than labeling another voice as that provider.

Use `--backend say` for an offline macOS voice. Its speed is set in words per minute with `--rate 140`. Microsoft speech uses a percentage with `--edge-rate=-15%`; Kokoro uses `--kokoro-speed .95`. If the selected service fails, report and fix the error. Do not silently substitute a different provider or an offline voice.

List voices with `<python> <skill-dir>/make_video.py --backend edge --list-voices` or `--backend say --list-voices`. For Microsoft and macOS voices, the renderer prepares at most three speech chunks simultaneously and caches decoded chunks by text, backend, voice, rate, provider version, and format. Retrying the same output reuses completed speech. Keep cache files outside the installed skill by using an explicit user output directory.

Preview before the full render.

```sh
<python> <skill-dir>/make_video.py /absolute/path/storyboard.json --output /absolute/path/video-output --preview
```

Inspect `storyboard.png` and representative individual files in `previews/`. Check text bounds, contrast, pointer positions, highlighted lines, and whether the captions agree with the visuals. Split crowded content into more scenes. The renderer reports text that cannot fit.

Render the storyboard with the same command without `--preview`. Use the selected Python runtime and add the intended backend and voice options.

```sh
<python> <skill-dir>/make_video.py /absolute/path/storyboard.json --output /absolute/path/video-output --backend kokoro --kokoro-speed .95
```

The output includes `video.mp4`, `captions.srt`, `chapters.json`, and the source storyboard. Narration is synthetic. Chapters are exported as JSON; selectable MP4 chapters are not currently embedded by this generic renderer.

Verify the final duration and audio/video streams with `ffprobe`, decode the file with FFmpeg, and inspect actual video frames at major transitions. Give the user the playable video using an absolute local path, and include the editable storyboard when reuse matters. Report any concrete rendering or narration limit that affects the result.
