# Video Workshop

Make original narrated explainer videos on your computer by editing a JSON storyboard. The renderer creates the visuals, speech, captions, and MP4. Choose local Kokoro neural narration, online Microsoft speech, or offline macOS voices.

Watch the complete [longest-subarray lesson](examples/longest-subarray/video.mp4). Its editable source is [storyboards/longest-subarray.json](storyboards/longest-subarray.json).

## Make your next video

Open Terminal and run these commands.

```sh
cd codex-video-workshop
cp storyboards/quick-start.json storyboards/my-video.json
```

Edit `storyboards/my-video.json`. Change its title and the text in each scene. `narration` is what the voice says. The other fields control what appears on screen.

Preview every scene before making the full video.

```sh
python3 make_video.py storyboards/my-video.json --preview
```

Open `output/my-video/storyboard.png` to review the scenes. Then render the video.

```sh
python3 make_video.py storyboards/my-video.json
```

The result is `output/my-video/video.mp4`.

## Templates

| Storyboard | Purpose |
| --- | --- |
| `quick-start.json` | A short first video to copy |
| `explanation.json` | Explain one idea with an example |
| `comparison.json` | Compare two choices side by side |
| `steps.json` | Teach a process with up to five steps |
| `code-walkthrough.json` | Show code and highlight lines |
| `array-window.json` | Animate a window over array values |

Combine different scene kinds in one storyboard. Add scenes by copying a complete scene object inside the `scenes` list. Keep the JSON commas and quotation marks valid.

## Voice and render settings

The `kokoro` backend generates natural neural speech locally. After the initial model download, narration stays on your computer and works offline. It defaults to `af_heart` at speed `0.95`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-local-neural.txt
.venv/bin/python scripts/download_kokoro.py
.venv/bin/python make_video.py storyboards/quick-start.json --backend kokoro --kokoro-speed .95
```

The helper downloads the model and voices from the official Kokoro ONNX GitHub release, checks their SHA256 hashes, and stores them under `~/.cache/codex-video-workshop/kokoro`. These assets are kept outside the repository. Use `--directory` with the helper and `--kokoro-model` / `--kokoro-voices` with the renderer for custom locations. Model files total roughly 140 MB. Local inference loads the model once and processes one chunk at a time, regardless of `--workers`.

```json
{
  "backend": "kokoro",
  "voice": "af_heart",
  "kokoro_speed": 0.95
}
```

Add those fields to a complete storyboard. Kokoro uses a speed multiplier from `0.5` to `2`. Its cache keys include the model and voices file hashes, package version, text, voice, and speed. The local model is documented at [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx).

The `edge` backend uses Microsoft's online neural speech service through `edge-tts`. It is a Microsoft voice provider. The tool does not integrate ElevenLabs. Narration text is sent to that service when `edge` is selected. It requires an internet connection but no API key.

Create a Python environment with the neural dependency once.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-neural.txt
.venv/bin/python make_video.py storyboards/quick-start.json --backend edge --edge-rate=-15%
```

Selecting `edge` defaults to `en-US-AndrewMultilingualNeural`. Negative percentages must use the equals sign so they are parsed correctly. A rate of `-15%` is slower than the provider's default. The Microsoft service can reject or interrupt requests; long renders may need a resume. Use Kokoro for a local, service-independent render. Speech errors stop the render explicitly. The renderer never silently switches the voice provider.

Set the same options in JSON when a video should always use that voice.

```json
{
  "backend": "edge",
  "voice": "en-US-AndrewMultilingualNeural",
  "edge_rate": "-15%"
}
```

Add these fields to the top level of a complete storyboard. Command-line options override the storyboard. When changing backend with `--backend`, its default voice is used unless `--voice` is supplied.

The `say` backend uses macOS's built-in voices and works offline. Its `--rate` setting is words per minute. Use `--edge-rate` for Microsoft speech and `--kokoro-speed` for local neural speech.

```sh
python3 make_video.py storyboards/my-video.json --backend say --voice Samantha --rate 140
.venv/bin/python make_video.py --backend edge --list-voices
python3 make_video.py --backend say --list-voices
.venv/bin/python make_video.py storyboards/my-video.json --backend edge --voice en-US-AndrewMultilingualNeural --edge-rate=-10%
python3 make_video.py storyboards/my-video.json --size 1080p --fps 24
python3 make_video.py storyboards/my-video.json --output output/my-custom-folder
```

Microsoft and macOS speech is prepared with up to three simultaneous workers. Kokoro always uses one shared model with sequential inference. Use `--workers 1` or `--workers 2` to lower concurrency. Successfully generated and decoded speech is cached by caption text, backend, voice, speed, provider version, and PCM format. Re-running after an interruption reuses completed chunks. Cache files are written atomically, so unfinished speech is regenerated. By default the cache is `.speech-cache` beside the output directory. Use `--cache /path/to/cache` to choose another location. Deleting the cache forces new speech generation.

Sizes are `720p`, `810p`, and `1080p`. Frame rates are `12`, `15`, `24`, `25`, and `30`. A scene's optional `hold` adds up to 30 seconds after its narration for reading or practice. Re-running a storyboard replaces the files in its output folder. Use a new `--output` directory to keep another version. The final MP4 is replaced only when encoding succeeds.

## Scene fields

Every scene needs `title`, `narration`, and a `kind`. An optional `note` adds a short takeaway.

| Kind | Extra fields |
| --- | --- |
| `text` | `body` |
| `steps` | `items`, a list of 1–5 short strings |
| `compare` | `left` and `right`, each with `title` and `body` |
| `code` | `code`, optional `highlight` and `explanation` |
| `array` | `values`, `left`, `right`, optional `k`, `best`, `show_counts` |

Code `highlight` values are **one-based line numbers**. Put `\n` inside the JSON code string to start a new line. Use at most 26 short lines per scene. The renderer displays code as text and does not execute it. Put longer explanations into several scenes.

Array `left` and `right` are **zero-based positions** and include both endpoints. Use `right = left - 1` for an empty window. Each array can show 1–8 short values. Consecutive scenes with the same array animate the window edges between their positions. The frequency map is calculated from that window. `k` colors a window according to its number of different values. Set `show_counts` to `false` for other uses.

For optional colors, add a top-level `colors` object with any of `background`, `text`, `muted`, `accent`, `good`, `bad`, `panel`, `line`, and `captions`. Values are CSS-style colors such as `"#7ebfff"`.

## Output files

Each render produces an MP4 with narration and visible captions, a separate `captions.srt`, `chapters.json` with scene times, `narration.wav`, a copy of the storyboard, and a PNG preview for every scene. Decoded speech chunks are stored in the reusable speech cache beside the output directory.

Captions are timed to individually generated speech chunks. Chapter times are exported as JSON. The current MP4 does not embed a selectable chapter track.

## Requirements and limits

This version uses Python 3, Pillow, and FFmpeg. Offline voices require macOS `say`. Local neural voices require `requirements-local-neural.txt` plus the model assets; Microsoft voices require `edge-tts` from `requirements-neural.txt`. Python 3.11 or newer is required. Install the dependencies into the Python environment that will run the renderer.

```sh
python3 -m pip install pillow
```

The renderer checks the storyboard before starting. If it reports too much text or a line that is too wide, split the content into more scenes. It uses installed Arial and Menlo fonts on macOS, with DejaVu fallbacks for previews on Linux. The online neural backend works wherever its Python dependencies and FFmpeg work. The offline backend requires macOS. It creates scripted 2D explanations; complex illustrations and arbitrary motion require extending the Python renderer.

## Use as a Codex skill

Clone this repository, install its Python dependency, and install the skill locally.

```sh
git clone https://github.com/pulkitc804/codex-video-workshop.git
cd codex-video-workshop
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-local-neural.txt
.venv/bin/python scripts/download_kokoro.py
python3 scripts/install_skill.py
```

The installer uses `$CODEX_HOME/skills/make-explainer-video`, or `~/.codex/skills/make-explainer-video` when `CODEX_HOME` is unset. To update an existing installation after pulling changes, use `python3 scripts/install_skill.py --replace`.

Ask Codex to use `$make-explainer-video` and describe the topic, audience, and preferred length. The skill directs Codex to write a storyboard, inspect previews, render the video, and check its streams and frames.

The complete first lesson is editable in `storyboards/longest-subarray.json`.

The neural provider is documented at [edge-tts](https://github.com/rany2/edge-tts).
