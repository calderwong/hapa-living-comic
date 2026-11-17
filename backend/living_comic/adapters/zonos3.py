"""Bounded local Zonos narration; references and credentials stay server-side."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
from pathlib import Path
import urllib.parse
import urllib.request
import wave

from .tts import panel_dialogue_text


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Zonos3TTS:
    def __init__(self, config_path=None):
        self.config_path = Path(config_path or os.environ.get(
            'LIVING_COMIC_ZONOS3_CONFIG', 'runtime/private/zonos3.json'))

    def synthesize_dialogue(self, issue, panel, out_path):
        # Reread each panel so a changed/revoked permission is not cached.
        if not self.config_path.is_file():
            raise RuntimeError('Configure a permitted Zonos reference in LIVING_COMIC_ZONOS3_CONFIG.')
        config = json.loads(self.config_path.read_text())
        if config.get('permission', {}).get('status') != 'granted' or not config['permission'].get('source'):
            raise ValueError('Zonos requires an active permission record for the reference.')
        url = config.get('url', 'http://127.0.0.1:1919')
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != 'http' or parsed.hostname != '127.0.0.1' or parsed.path or parsed.username or parsed.query or parsed.fragment:
            raise ValueError('Zonos must use a loopback service URL.')
        reference = Path(config['reference'])
        with reference.open('rb') as source:
            reference_bytes = source.read(15 * 1024 * 1024 + 1)
        if not reference_bytes or len(reference_bytes) > 15 * 1024 * 1024:
            raise ValueError('Reference must be nonempty and at most 15 MiB.')
        digest = hashlib.sha256(reference_bytes).hexdigest()
        if digest != config.get('referenceSha256'):
            raise ValueError('Saved reference changed; recheck its permission and digest.')
        token = Path(config['tokenFile']).read_text().strip()
        if len(token) < 24:
            raise ValueError('Missing Zonos service credential.')
        text = panel_dialogue_text(panel)
        if not text.strip() or len(text) > 4000:
            raise ValueError('Zonos panel narration must contain 1–4000 characters.')
        payload = {'text': text, 'speaker_audio_base64': base64.b64encode(reference_bytes).decode(),
                   'speaker_mode': 'embedding', 'language': config.get('language', 'en_us'),
                   'format': 'wav', 'stream': False, 'max_tokens': 450}
        request = urllib.request.Request(url + '/v2/generate', data=json.dumps(payload).encode(),
            headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        with opener.open(request, timeout=180) as response:
            audio = response.read(3 * 1024 * 1024 + 1)
        if len(audio) > 3 * 1024 * 1024:
            raise ValueError('Zonos audio exceeds the panel limit.')
        with wave.open(io.BytesIO(audio)) as wav:
            duration = wav.getnframes() / wav.getframerate()
            if wav.getframerate() != 44100 or wav.getnchannels() != 1 or not 0 < duration <= 31:
                raise ValueError('Unexpected Zonos audio format or duration.')
        path = Path(out_path).with_suffix('.wav')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        issue.metadata.setdefault('speech', {})[panel.id] = {
            'engine': 'zonos3-mini', 'model': 'Zyphra/ZONOS3-Mini', 'synthetic': True,
            'referenceSha256': digest, 'permissionSource': config['permission']['source'],
            'audioSha256': hashlib.sha256(audio).hexdigest(), 'durationSeconds': duration,
            'upstream': 'https://github.com/Zyphra/ZONOS3-Mini'}
        return path
