import hashlib
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch, MagicMock

from living_comic.adapters.zonos3 import Zonos3TTS
from living_comic.models import ComicIssue, ComicPanel
from living_comic.providers import build_pipeline
from living_comic.storage import ProjectStore


class ZonosTests(unittest.TestCase):
    def test_pipeline_and_narration_keep_reference_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'ref.wav').write_bytes(b'fixture reference')
            (root/'token').write_text('test-token-' * 4)
            config = {'reference': str(root/'ref.wav'), 'tokenFile': str(root/'token'),
                'referenceSha256': hashlib.sha256(b'fixture reference').hexdigest(),
                'permission': {'status': 'granted', 'source': 'test-permission'}}
            (root/'config.json').write_text(json.dumps(config))
            issue = ComicIssue('i', 'Test', '', '')
            panel = ComicPanel('p', 1, 1, 'Hello from the comic.')
            stream = io.BytesIO()
            with wave.open(stream, 'wb') as wav:
                wav.setparams((1, 2, 44100, 0, 'NONE', 'not compressed'))
                wav.writeframes(b'\x00\x00' * 4410)
            response = MagicMock()
            response.__enter__.return_value.read.return_value = stream.getvalue()
            with patch('urllib.request.OpenerDirector.open', return_value=response) as send:
                tts = Zonos3TTS(root/'config.json')
                out = tts.synthesize_dialogue(issue, panel, root/'out.wav')
                payload = json.loads(send.call_args.args[0].data)
                self.assertEqual(payload['speaker_mode'], 'embedding')
                self.assertEqual(payload['max_tokens'], 450)
                self.assertEqual(out.read_bytes(), stream.getvalue())
                self.assertEqual(issue.metadata['speech']['p']['referenceSha256'], config['referenceSha256'])
                self.assertIsInstance(build_pipeline(ProjectStore(root/'project'), tts_provider='zonos3-mini').tts, Zonos3TTS)
                config['permission']['status'] = 'revoked'
                (root/'config.json').write_text(json.dumps(config))
                with self.assertRaisesRegex(ValueError, 'permission'):
                    tts.synthesize_dialogue(issue, panel, root/'revoked.wav')
                self.assertEqual(send.call_count, 1)
                config['permission']['status'] = 'granted'
                config['referenceSha256'] = 'changed'
                (root/'config.json').write_text(json.dumps(config))
                with self.assertRaisesRegex(ValueError, 'reference changed'):
                    tts.synthesize_dialogue(issue, panel, root/'changed.wav')
                config['url'] = 'https://example.com'
                (root/'config.json').write_text(json.dumps(config))
                with self.assertRaisesRegex(ValueError, 'loopback'):
                    tts.synthesize_dialogue(issue, panel, root/'remote.wav')
                self.assertEqual(send.call_count, 1)

    def test_missing_configuration_does_not_silently_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, 'Configure'):
                Zonos3TTS(Path(tmp)/'missing').synthesize_dialogue(None, None, Path(tmp)/'out.wav')
