#!/usr/bin/env python3
"""Render JSON storyboards as local narrated videos with captions."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib.metadata import version as package_version, PackageNotFoundError
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import wave

from PIL import Image, ImageColor, ImageDraw, ImageFont

BASE_WIDTH, BASE_HEIGHT = 1440, 810
ROOT = Path(__file__).resolve().parent
KINDS = {'text', 'steps', 'compare', 'code', 'array'}
PALETTE = ['#7ebfff', '#f4d37a', '#f184a3', '#b8a0ee', '#62d7ab', '#f5a869']
DEFAULT_COLORS = {
    'background': '#0b1019', 'text': '#edf2fa', 'muted': '#9aa9bf',
    'accent': '#7ebfff', 'good': '#62d7ab', 'bad': '#f184a3',
    'panel': '#151f30', 'line': '#34445e', 'captions': '#111b29'
}
FONT_PATHS = {
    'regular': ['/System/Library/Fonts/Supplemental/Arial.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'],
    'bold': ['/System/Library/Fonts/Supplemental/Arial Bold.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'],
    'mono': ['/System/Library/Fonts/Menlo.ttc', '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf']
}
FONTS = {}


def fail(message):
    raise ValueError(message)


def font(size, role='regular'):
    key = (size, role)
    if key not in FONTS:
        path = next((p for p in FONT_PATHS[role] if Path(p).exists()), None)
        if path is None:
            fail(f'No {role} font found. Add an installed font path to FONT_PATHS in make_video.py.')
        FONTS[key] = ImageFont.truetype(path, size)
    return FONTS[key]


def wrap(draw, words, size, width, role='regular'):
    lines, line = [], ''
    for word in str(words).split():
        if draw.textlength(word, font=font(size, role)) > width:
            fail(f'A word is too wide for this scene: {word[:40]}. Split it or use shorter text.')
        candidate = (line + ' ' + word).strip()
        if line and draw.textlength(candidate, font=font(size, role)) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines


def text(draw, xy, words, size=28, color='#edf2fa', role='regular', anchor=None):
    draw.text(xy, str(words), font=font(size, role), fill=color, anchor=anchor)


def paragraph(draw, box, words, color, start_size=34, min_size=22, role='regular'):
    x, y, width, height = box
    for size in range(start_size, min_size - 1, -1):
        lines = wrap(draw, words, size, width, role)
        if len(lines) * (size + 10) <= height:
            for line in lines:
                text(draw, (x, y), line, size, color, role)
                y += size + 10
            return y
    fail('Too much text for one scene. Split it into two scenes or shorten the text.')


def string(value, field, allow_empty=False):
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        fail(f'{field} must be a nonempty string.')


def validate(data):
    if not isinstance(data, dict):
        fail('The storyboard must be a JSON object.')
    string(data.get('title'), 'title')
    if 'subtitle' in data:
        string(data['subtitle'], 'subtitle', allow_empty=True)
    if data.get('version', 1) != 1:
        fail('This renderer supports storyboard version 1.')
    scenes = data.get('scenes')
    if not isinstance(scenes, list) or not scenes:
        fail('scenes must be a nonempty list.')
    for i, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict):
            fail(f'Scene {i} must be an object.')
        string(scene.get('title'), f'Scene {i} title')
        string(scene.get('narration'), f'Scene {i} narration')
        kind = scene.get('kind', 'text')
        if not isinstance(kind, str) or kind not in KINDS:
            fail(f'Scene {i} has unknown kind {kind}. Choose from {sorted(KINDS)}.')
        for optional in ['note', 'explanation']:
            if optional in scene:
                string(scene[optional], f'Scene {i} {optional}', allow_empty=True)
        hold = scene.get('hold', 0.6)
        if not isinstance(hold, (int, float)) or not math.isfinite(hold) or not 0 <= hold <= 30:
            fail(f'Scene {i} hold must be from 0 through 30 seconds.')
        if kind == 'text':
            string(scene.get('body'), f'Scene {i} body')
        if kind == 'steps':
            items = scene.get('items')
            if not isinstance(items, list) or not 1 <= len(items) <= 5 or not all(isinstance(x, str) and x.strip() for x in items):
                fail(f'Scene {i} needs 1 to 5 nonempty step strings.')
        if kind == 'compare':
            for side in ['left', 'right']:
                column = scene.get(side)
                if not isinstance(column, dict):
                    fail(f'Scene {i} needs a {side} object.')
                string(column.get('title'), f'Scene {i} {side} title')
                string(column.get('body'), f'Scene {i} {side} body')
        if kind == 'code':
            code = scene.get('code')
            string(code, f'Scene {i} code')
            lines = code.splitlines()
            if len(lines) > 26:
                fail(f'Scene {i} has more than 26 code lines. Split it into smaller scenes.')
            highlights = scene.get('highlight', [])
            if not isinstance(highlights, list) or not all(type(x) is int and 1 <= x <= len(lines) for x in highlights):
                fail(f'Scene {i} highlight entries must be one-based code line numbers.')
        if kind == 'array':
            values = scene.get('values')
            if not isinstance(values, list) or not 1 <= len(values) <= 8:
                fail(f'Scene {i} needs 1 to 8 array values.')
            if not all(type(x) in (str, int) and len(str(x)) <= 6 for x in values):
                fail(f'Scene {i} array values must be integers or strings of at most six characters.')
            left, right = scene.get('left', 0), scene.get('right', len(values) - 1)
            if type(left) is not int or type(right) is not int or not 0 <= left < len(values) or not left - 1 <= right < len(values):
                fail(f'Scene {i} array bounds are invalid. Use right = left - 1 for an empty window.')
            if 'k' in scene and (type(scene['k']) is not int or scene['k'] < 0):
                fail(f'Scene {i} k must be a nonnegative integer.')
    colors = data.get('colors', {})
    if not isinstance(colors, dict):
        fail('colors must be an object with named color values.')
    for name, value in colors.items():
        if name not in DEFAULT_COLORS:
            fail(f'Unknown color name {name}.')
        string(value, f'Color {name}')
        try:
            ImageColor.getrgb(value)
        except (ValueError, TypeError):
            fail(f'Invalid color {name} = {value}.')
    return data


class Renderer:
    def __init__(self, data):
        self.data = data
        self.colors = {**DEFAULT_COLORS, **data.get('colors', {})}
        self.header = data.get('subtitle', data['title'])

    def value_color(self, value):
        digest = hashlib.sha256(str(value).encode()).digest()
        return PALETTE[digest[0] % len(PALETTE)]

    def base(self, scene):
        c = self.colors
        image = Image.new('RGB', (BASE_WIDTH, BASE_HEIGHT), c['background'])
        draw = ImageDraw.Draw(image)
        paragraph(draw, (60, 26, 1320, 40), self.header, c['muted'], 21, 16)
        paragraph(draw, (60, 78, 1320, 55), scene['title'], c['text'], 43, 29, 'bold')
        draw.line((60, 143, 1380, 143), fill=c['line'], width=1)
        kind = scene.get('kind', 'text')
        if kind == 'text':
            paragraph(draw, (100, 205, 1210, 345), scene['body'], c['text'], 48, 26)
        elif kind == 'steps':
            for i, item in enumerate(scene['items']):
                y = 187 + i * 92
                draw.ellipse((100, y, 148, y + 48), fill=c['panel'], outline=c['accent'], width=2)
                text(draw, (124, y + 24), i + 1, 25, c['accent'], 'bold', 'mm')
                paragraph(draw, (177, y + 4, 1110, 75), item, c['text'], 31, 23)
        elif kind == 'compare':
            for x, side, accent in [(70, 'left', c['accent']), (745, 'right', c['good'])]:
                draw.rounded_rectangle((x, 190, x + 625, 605), radius=14, fill=c['panel'])
                paragraph(draw, (x + 30, 220, 565, 85), scene[side]['title'], accent, 34, 26, 'bold')
                paragraph(draw, (x + 30, 323, 565, 245), scene[side]['body'], c['text'], 29, 23)
        elif kind == 'code':
            lines = scene['code'].splitlines()
            spacing = min(29, 520 // max(1, len(lines)))
            size = min(24, spacing - 4)
            while size > 14 and max(draw.textlength(line, font=font(size, 'mono')) for line in lines) > 930:
                size -= 1
            if max(draw.textlength(line, font=font(size, 'mono')) for line in lines) > 930:
                fail('A code line is too wide. Split the line in the storyboard.')
            for i, line in enumerate(lines):
                y = 170 + i * spacing
                if i + 1 in scene.get('highlight', []):
                    draw.rounded_rectangle((49, y - 2, 1030, y + spacing), radius=4, fill='#203a4b')
                    draw.rectangle((49, y - 2, 53, y + spacing), fill=c['good'])
                text(draw, (79, y + 1), i + 1, max(13, size - 3), c['muted'], 'mono', 'ra')
                text(draw, (95, y), line, size, c['text'], 'mono')
            explanation = scene.get('explanation') or scene.get('note')
            if explanation:
                paragraph(draw, (1070, 215, 305, 365), explanation, c['good'], 29, 22, 'bold')
        elif kind == 'array':
            self.array(draw, scene)
        if scene.get('note') and kind != 'code':
            paragraph(draw, (100, 638, 1240, 59), scene['note'], c['good'], 27, 21)
        return image

    def array(self, draw, scene):
        c = self.colors
        values = scene['values']
        left, right = scene.get('left', 0), scene.get('right', len(values) - 1)
        window = values[left:right + 1]
        if 'k' in scene:
            text(draw, (100, 185), f'k = {scene["k"]}', 31, c['accent'], 'bold')
        cell = min(91, 730 / len(values))
        for i, value in enumerate(values):
            x = 100 + i * cell
            active = left <= i <= right
            draw.rounded_rectangle((x, 290, x + cell - 10, 381), radius=8, fill=c['panel'], outline=c['line'])
            text(draw, (x + (cell - 10) / 2, 335), value, 39 if len(str(value)) <= 3 else 24, self.value_color(value) if active else c['muted'], 'bold', 'mm')
            text(draw, (x + (cell - 10) / 2, 414), i, 17, c['muted'], anchor='mm')
        text(draw, (100, 520), 'Window length', 25, c['muted'])
        text(draw, (100, 561), len(window), 43, c['text'], 'bold')
        if 'best' in scene:
            text(draw, (430, 520), 'Best length', 25, c['muted'])
            text(draw, (430, 561), scene['best'], 43, c['good'], 'bold')
        if scene.get('show_counts', True):
            counts = {}
            for value in window:
                counts[value] = counts.get(value, 0) + 1
            if len(counts) > 5:
                fail('A frequency-map scene can show at most five distinct values. Hide counts or split the scene.')
            text(draw, (960, 185), 'Frequency map', 31, c['text'], 'bold')
            text(draw, (960, 232), 'value       copies', 22, c['muted'])
            for i, (value, count) in enumerate(counts.items()):
                y = 279 + i * 53
                text(draw, (990, y), value, 31, self.value_color(value), 'bold')
                text(draw, (1100, y), '→', 28, c['muted'])
                text(draw, (1230, y), count, 31, c['text'], 'bold')
            text(draw, (960, 575), f'{len(counts)} different values', 25, c['accent'])

    def frame(self, scene, base, elapsed, duration, caption, previous=None):
        image = base.copy()
        draw = ImageDraw.Draw(image)
        c = self.colors
        if scene.get('kind') == 'array':
            values = scene['values']
            cell = min(91, 730 / len(values))
            left, right = scene.get('left', 0), scene.get('right', len(values) - 1)
            x_left, x_right = 100 + left * cell, 100 + right * cell
            if previous and previous.get('kind') == 'array' and previous['values'] == values:
                t = min(1, elapsed / .7)
                t = t * t * (3 - 2 * t)
                old_left = previous.get('left', 0)
                old_right = previous.get('right', len(values) - 1)
                x_left = 100 + (old_left + (left - old_left) * t) * cell
                x_right = 100 + (old_right + (right - old_right) * t) * cell
            if right >= left:
                valid = len(set(values[left:right + 1])) <= scene.get('k', len(values))
                draw.rounded_rectangle((x_left - 9, 280, x_right + cell - 1, 392), radius=13, outline=c['good'] if valid else c['bad'], width=3)
                for x, label, color, y in [(x_left, 'left', c['accent'], 461), (x_right, 'right', c['accent'], 240)]:
                    center = x + (cell - 10) / 2
                    text(draw, (center, y), label, 23, color, 'bold', 'mm')
        draw.rectangle((0, 713, 1440, 810), fill=c['captions'])
        for i, line in enumerate(wrap(draw, caption, 25, 1300)):
            text(draw, (720, 734 + i * 32), line, 25, c['text'], anchor='mt')
        draw.rectangle((0, 806, int(1440 * min(1, elapsed / duration)), 810), fill=c['accent'])
        return image


def caption_chunks(narration):
    draw = ImageDraw.Draw(Image.new('RGB', (1, 1)))
    result = []
    for sentence in re.split(r'(?<=[.!?])\s+', narration.strip()):
        current = ''
        for word in sentence.split():
            candidate = (current + ' ' + word).strip()
            if current and len(wrap(draw, candidate, 25, 1300)) > 2:
                result.append(current)
                current = word
            else:
                current = candidate
        if current:
            result.append(current)
    return result


def srt_time(seconds):
    ms = round(seconds * 1000)
    hours, ms = divmod(ms, 3600000)
    minutes, ms = divmod(ms, 60000)
    seconds, ms = divmod(ms, 1000)
    return f'{hours:02}:{minutes:02}:{seconds:02},{ms:03}'


def speech_settings(args, data):
    backend = args.backend or data.get('backend', 'say')
    if not isinstance(backend, str) or backend not in {'say', 'edge', 'kokoro'}:
        fail('backend must be say, edge, or kokoro.')
    default_voice = {'edge': 'en-US-AndrewMultilingualNeural', 'say': 'Samantha', 'kokoro': 'af_heart'}[backend]
    same_backend = backend == data.get('backend', 'say')
    voice = args.voice or (data.get('voice') if same_backend else None) or default_voice
    string(voice, 'voice')
    rate = args.rate if args.rate is not None else data.get('rate', 150)
    if type(rate) is not int or not 80 <= rate <= 260:
        fail('rate must be an integer from 80 through 260.')
    edge_rate = args.edge_rate or data.get('edge_rate', '-15%')
    if not isinstance(edge_rate, str) or not re.fullmatch(r'[+-]\d+%', edge_rate):
        fail('edge_rate must be a signed percentage such as -15% or +0%.')
    if not -80 <= int(edge_rate[:-1]) <= 100:
        fail('edge_rate must be between -80% and +100%.')
    if backend != 'say' and args.rate is not None:
        fail('Use --edge-rate for edge or --kokoro-speed for kokoro instead of --rate.')
    settings = {'backend': backend, 'voice': voice, 'rate': rate, 'edge_rate': edge_rate}
    if backend == 'kokoro':
        speed = getattr(args, 'kokoro_speed', None)
        speed = speed if speed is not None else data.get('kokoro_speed', .95)
        if type(speed) not in {int, float} or not .5 <= speed <= 2:
            fail('kokoro_speed must be a number from 0.5 through 2.')
        assets = Path.home() / '.cache' / 'codex-video-workshop' / 'kokoro'
        settings.update(kokoro_speed=speed,
                        kokoro_model=str(getattr(args, 'kokoro_model', None) or data.get('kokoro_model') or assets / 'kokoro-v1.0.int8.onnx'),
                        kokoro_voices=str(getattr(args, 'kokoro_voices', None) or data.get('kokoro_voices') or assets / 'voices-v1.0.bin'))
    return settings


def speech_key(caption, settings):
    provider_version = 'macos-say'
    if settings['backend'] in {'edge', 'kokoro'}:
        package = 'kokoro-onnx' if settings['backend'] == 'kokoro' else 'edge-tts'
        try:
            provider_version = package_version(package)
        except PackageNotFoundError:
            fail(f'Missing {package}. Install the matching neural requirements with this Python interpreter.')
    payload = {'format': 'pcm-s16le-mono-24000-v1', 'provider_version': provider_version,
               'caption': caption, 'backend': settings['backend'], 'voice': settings['voice'],
               'rate': settings['edge_rate'] if settings['backend'] == 'edge' else settings['rate']}
    if settings['backend'] == 'kokoro':
        payload.update(rate=settings['kokoro_speed'], language='en-us',
                       model_sha256=settings.get('model_sha256'), voices_sha256=settings.get('voices_sha256'))
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def generate_speech(caption, settings, cache, key, model=None):
    destination = cache / f'{key}.pcm'
    if destination.exists():
        pcm = destination.read_bytes()
        if pcm and len(pcm) % 2 == 0:
            return pcm
    with tempfile.TemporaryDirectory(prefix='speech-', dir=cache) as temp:
        temp = Path(temp)
        source = temp / 'caption.txt'
        source.write_text(caption)
        audio = temp / ('speech.mp3' if settings['backend'] == 'edge' else 'speech.aiff')
        if settings['backend'] == 'kokoro':
            import soundfile
            try:
                samples, sample_rate = model.create(caption, voice=settings['voice'],
                                                    speed=settings['kokoro_speed'], lang='en-us')
                soundfile.write(str(audio), samples, sample_rate, format='WAV')
            except Exception as error:
                fail(f'kokoro speech generation failed: {error}')
            command = None
        elif settings['backend'] == 'edge':
            command = [sys.executable, '-m', 'edge_tts', '--voice', settings['voice'],
                       '--rate=' + settings['edge_rate'], '--file', str(source), '--write-media', str(audio)]
        else:
            command = ['say', '-v', settings['voice'], '-r', str(settings['rate']), '-f', str(source), '-o', str(audio)]
        try:
            if command is not None:
                subprocess.run(command, check=True, timeout=75, capture_output=True, text=True)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            detail = getattr(error, 'stderr', '') or str(error)
            if isinstance(detail, bytes):
                detail = detail.decode(errors='replace')
            fail(f'{settings["backend"]} speech generation failed: {detail[-1200:]}')
        raw = temp / 'speech.pcm'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(audio), '-ar', '24000',
                        '-ac', '1', '-f', 's16le', str(raw)], check=True, timeout=30)
        pcm = raw.read_bytes()
        if not pcm or len(pcm) % 2:
            fail('The speech provider returned empty or invalid audio.')
        # Only fully decoded audio becomes reusable cache data.
        raw.replace(destination)
        return pcm


def prepare_speech(data, settings, cache, workers):
    cache.mkdir(parents=True, exist_ok=True)
    model = None
    if settings['backend'] == 'kokoro':
        for label, field in [('model', 'kokoro_model'), ('voices', 'kokoro_voices')]:
            path = Path(settings[field]).expanduser()
            if not path.is_file():
                fail(f'Missing Kokoro {label}: {path}. Run scripts/download_kokoro.py first.')
            settings[field] = str(path)
            with path.open('rb') as source:
                settings[label + '_sha256'] = hashlib.file_digest(source, 'sha256').hexdigest()
        try:
            from kokoro_onnx import Kokoro
            from kokoro_onnx.config import EspeakConfig
            import espeakng_loader
            model = Kokoro(settings['kokoro_model'], settings['kokoro_voices'],
                           espeak_config=EspeakConfig(lib_path=espeakng_loader.get_library_path(),
                                                      data_path=espeakng_loader.get_data_path()))
        except Exception as error:
            fail(f'Cannot load local Kokoro speech: {error}. Install requirements-local-neural.txt.')
    jobs = {}
    for scene in data['scenes']:
        for caption in caption_chunks(scene['narration']):
            jobs[speech_key(caption, settings)] = caption
    prepared = {}
    display_rate = str(settings['rate']) + ' WPM'
    if settings['backend'] == 'edge':
        display_rate = settings['edge_rate']
    elif settings['backend'] == 'kokoro':
        display_rate = str(settings['kokoro_speed']) + ' speed'
    print(f'Preparing {len(jobs)} speech chunks using {settings["backend"]}, '
          f'{settings["voice"]}, {display_rate}.', flush=True)
    if model is not None:
        # One shared model, with sequential inference to bound memory and CPU use.
        for key, caption in jobs.items():
            prepared[key] = generate_speech(caption, settings, cache, key, model)
            print(f'Speech ready: {len(prepared)}/{len(jobs)}', flush=True)
        return prepared
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(generate_speech, caption, settings, cache, key): key for key, caption in jobs.items()}
        try:
            for future in as_completed(futures):
                key = futures[future]
                prepared[key] = future.result()
                print(f'Speech ready: {len(prepared)}/{len(jobs)}', flush=True)
        except BaseException:
            for future in futures:
                future.cancel()
            raise
    return prepared


def speech_audio(caption, settings, prepared, fps, pause):
    pcm = prepared[speech_key(caption, settings)]
    frames = math.ceil((len(pcm) / 48000 + pause) * fps)
    samples = frames * (24000 // fps)
    return pcm + b'\0' * (samples * 2 - len(pcm)), frames


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('storyboard', type=Path, nargs='?')
    parser.add_argument('--output', type=Path, help='Output directory; default output/<storyboard-name>.')
    parser.add_argument('--preview', action='store_true', help='Render scene PNGs and a contact sheet, without speech.')
    parser.add_argument('--backend', choices=['say', 'edge', 'kokoro'], help='Local Kokoro neural, offline macOS say, or online Microsoft speech.')
    parser.add_argument('--edge-rate', help='Neural speed as a signed percentage, for example --edge-rate=-15%%.')
    parser.add_argument('--kokoro-model', type=Path, help='Local ONNX model file.')
    parser.add_argument('--kokoro-voices', type=Path, help='Local Kokoro voices file.')
    parser.add_argument('--kokoro-speed', type=float, help='Local neural speed from 0.5 to 2; default 0.95.')
    parser.add_argument('--workers', type=int, choices=[1, 2, 3], default=3, help='Maximum simultaneous speech requests.')
    parser.add_argument('--cache', type=Path, help='Reusable speech-cache directory.')
    parser.add_argument('--voice', help='Override the storyboard voice; list voices with --list-voices.')
    parser.add_argument('--rate', type=int, help='Narration speed in words per minute, 80 to 260.')
    parser.add_argument('--fps', type=int, choices=[12, 15, 24, 25, 30], default=24)
    parser.add_argument('--size', choices=['720p', '810p', '1080p'], default='810p')
    parser.add_argument('--list-voices', action='store_true')
    args = parser.parse_args()
    if args.list_voices:
        if args.backend == 'edge':
            speech_key('voice listing', {'backend':'edge','voice':'unused','edge_rate':'+0%'})
            subprocess.run([sys.executable, '-m', 'edge_tts', '--list-voices'], check=True, timeout=45)
        elif args.backend == 'kokoro':
            fail('Kokoro voices are listed at https://github.com/thewh1teagle/kokoro-onnx; default: af_heart.')
        else:
            if not shutil.which('say'):
                fail('Offline voice listing requires macOS say.')
            subprocess.run(['say', '-v', '?'], check=True, timeout=30)
        return
    if args.storyboard is None:
        parser.error('provide a storyboard JSON file')
    data = validate(json.loads(args.storyboard.read_text()))
    settings = speech_settings(args, data)
    output = (args.output or ROOT / 'output' / args.storyboard.stem).resolve()
    output.mkdir(parents=True, exist_ok=True)
    renderer = Renderer(data)
    scene_count = len(data['scenes'])
    previews = output / 'previews'
    previews.mkdir(exist_ok=True)
    for i, scene in enumerate(data['scenes']):
        base = renderer.base(scene)
        preview = renderer.frame(scene, base, 2, 10, caption_chunks(scene['narration'])[0])
        preview.save(previews / f'{i + 1:02}.png')
    rows = math.ceil(scene_count / 3)
    sheet = Image.new('RGB', (1440, rows * 270), renderer.colors['background'])
    for i in range(scene_count):
        with Image.open(previews / f'{i + 1:02}.png') as frame:
            sheet.paste(frame.resize((480, 270)), ((i % 3) * 480, (i // 3) * 270))
    sheet.save(output / 'storyboard.png')
    if args.preview:
        print(f'Preview ready: {output / "storyboard.png"}')
        return
    for command in (['say', 'ffmpeg'] if settings['backend'] == 'say' else ['ffmpeg']):
        if not shutil.which(command):
            fail(f'{command} is required. See README.md for setup.')
    if settings['backend'] == 'edge':
        print('Narration provider: Microsoft online neural speech through edge-tts.', flush=True)
    if settings['backend'] == 'kokoro':
        print('Narration provider: local Kokoro neural speech; inference stays on this computer.', flush=True)
    cache = (args.cache or output.parent / '.speech-cache').resolve()
    prepared = prepare_speech(data, settings, cache, args.workers)
    scenes, subtitles, chapters = [], [], []
    audio_path = output / 'narration.wav'
    elapsed = 0
    temporary_audio = output / 'narration.rendering.wav'
    with wave.open(str(temporary_audio), 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        for i, scene in enumerate(data['scenes']):
            start = elapsed
            chunks = caption_chunks(scene['narration'])
            segments = []
            for j, caption in enumerate(chunks):
                pause = scene.get('hold', .6) if j == len(chunks) - 1 else .2
                pcm, frames = speech_audio(caption, settings, prepared, args.fps, pause)
                wav.writeframes(pcm)
                duration = frames / args.fps
                subtitles.append(f'{len(subtitles) + 1}\n{srt_time(elapsed)} --> {srt_time(elapsed + duration)}\n{caption}\n')
                elapsed += duration
                segments.append({'caption': caption, 'frames': frames})
            scenes.append(segments)
            chapters.append({'title': scene['title'], 'start': round(start, 3), 'end': round(elapsed, 3)})
            print(f'Narration {i + 1}/{scene_count} ready', flush=True)
    temporary_audio.replace(audio_path)
    (output / 'captions.srt').write_text('\n'.join(subtitles))
    (output / 'chapters.json').write_text(json.dumps(chapters, indent=2))
    rendered_storyboard = {**data, **settings}
    (output / 'storyboard.json').write_text(json.dumps(rendered_storyboard, indent=2))
    width, height = {'720p': (1280, 720), '810p': (1440, 810), '1080p': (1920, 1080)}[args.size]
    filename = output / 'video.mp4'
    temporary_video = output / 'video.rendering.mp4'
    command = ['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{width}x{height}', '-r', str(args.fps), '-i', 'pipe:0', '-i', str(audio_path), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', '-shortest', str(temporary_video)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    try:
        previous = None
        for i, scene in enumerate(data['scenes']):
            base = renderer.base(scene)
            duration = sum(segment['frames'] for segment in scenes[i]) / args.fps
            scene_frame = 0
            for segment in scenes[i]:
                for _ in range(segment['frames']):
                    frame = renderer.frame(scene, base, scene_frame / args.fps, duration, segment['caption'], previous)
                    if (width, height) != (BASE_WIDTH, BASE_HEIGHT):
                        frame = frame.resize((width, height), Image.Resampling.BICUBIC)
                    process.stdin.write(frame.tobytes())
                    scene_frame += 1
            previous = scene
            print(f'Animation {i + 1}/{scene_count} ready', flush=True)
        process.stdin.close()
        if process.wait(timeout=120) != 0:
            fail('ffmpeg could not finish the video.')
    except BaseException:
        process.kill()
        process.wait()
        raise
    temporary_video.replace(filename)
    print(f'Video ready: {filename}\nDuration: {elapsed:.1f} seconds', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, json.JSONDecodeError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        print(f'Cannot render: {error}', file=sys.stderr)
        sys.exit(1)
