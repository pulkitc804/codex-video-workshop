"""Regression checks for voice selection, caching, timing, and skill packaging."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import make_video


class NarrationTests(unittest.TestCase):
    def args(self, backend=None):
        return argparse.Namespace(backend=backend, voice=None, rate=None, edge_rate=None)

    def edge_settings(self):
        return make_video.speech_settings(self.args('edge'), {})

    def test_backend_switch_uses_the_matching_default_voice(self):
        neural = make_video.speech_settings(self.args('edge'), {'voice': 'Samantha'})
        self.assertEqual(neural['voice'], 'en-US-AndrewMultilingualNeural')
        offline = make_video.speech_settings(self.args('say'), {
            'backend': 'edge', 'voice': 'en-US-AndrewMultilingualNeural'
        })
        self.assertEqual(offline['voice'], 'Samantha')
        local = make_video.speech_settings(self.args('kokoro'), {
            'backend': 'edge', 'voice': 'en-US-AndrewMultilingualNeural'
        })
        self.assertEqual(local['voice'], 'af_heart')
        self.assertEqual(local['kokoro_speed'], .95)

    def test_local_cache_changes_with_model_voices_and_speed(self):
        settings = make_video.speech_settings(self.args('kokoro'), {})
        settings.update(model_sha256='model-a', voices_sha256='voices-a')
        with patch.object(make_video, 'package_version', return_value='test-version'):
            keys = {make_video.speech_key('Example.', changed) for changed in [
                settings,
                {**settings, 'model_sha256': 'model-b'},
                {**settings, 'voices_sha256': 'voices-b'},
                {**settings, 'kokoro_speed': 1.1},
            ]}
        self.assertEqual(len(keys), 4)

    def test_cache_does_not_reuse_different_voice_rate_or_text(self):
        settings = self.edge_settings()
        with patch.object(make_video, 'package_version', return_value='test-version'):
            original = make_video.speech_key('An example.', settings)
            faster = make_video.speech_key('An example.', {**settings, 'edge_rate': '+0%'})
            other_voice = make_video.speech_key('An example.', {**settings, 'voice': 'another-voice'})
            other_text = make_video.speech_key('Another example.', settings)
        self.assertEqual(len({original, faster, other_voice, other_text}), 4)

    def test_cached_audio_works_without_calling_the_provider(self):
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder)
            audio = b'\x01\x00' * 100
            (cache / 'cached.pcm').write_bytes(audio)
            with patch.object(make_video.subprocess, 'run', side_effect=AssertionError('Provider called')):
                actual = make_video.generate_speech('An example.', self.edge_settings(), cache, 'cached')
            self.assertEqual(actual, audio)

    def test_failed_request_does_not_publish_a_partial_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder)
            failure = subprocess.CalledProcessError(1, ['provider'], stderr='service unavailable')
            with patch.object(make_video.subprocess, 'run', side_effect=failure):
                with self.assertRaisesRegex(ValueError, 'speech generation failed'):
                    make_video.generate_speech('An example.', self.edge_settings(), cache, 'failed')
            self.assertFalse((cache / 'failed.pcm').exists())

    def test_audio_and_frames_stay_aligned_at_every_supported_fps(self):
        settings = self.edge_settings()
        audio = b'\x01\x00' * 12345
        with patch.object(make_video, 'speech_key', return_value='example'):
            for fps in [12, 15, 24, 25, 30]:
                padded, frames = make_video.speech_audio('Example.', settings, {'example': audio}, fps, .6)
                self.assertEqual(len(padded), frames * (24000 // fps) * 2)
                self.assertTrue(padded.startswith(audio))

    def test_fresh_skill_install_includes_neural_dependencies(self):
        root = Path(make_video.__file__).resolve().parent
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / 'installed-skill'
            subprocess.run([sys.executable, str(root / 'scripts' / 'install_skill.py'),
                            '--destination', str(destination)], check=True, capture_output=True)
            self.assertTrue((destination / 'requirements-neural.txt').is_file())
            self.assertTrue((destination / 'requirements-local-neural.txt').is_file())
            self.assertTrue((destination / 'scripts' / 'download_kokoro.py').is_file())
            self.assertTrue((destination / 'requirements.txt').is_file())
            self.assertTrue((destination / 'SKILL.md').is_file())


if __name__ == '__main__':
    unittest.main()
