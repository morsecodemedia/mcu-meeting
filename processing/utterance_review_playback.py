"""Local, bounded PCM16 playback through mpv. No source writes or network."""
from __future__ import annotations

import io
import shutil
import subprocess
import threading
import wave

from processing.utterance_review_local_adapter import audio_window


def pcm_wav_bytes(clip):
    """Wrap validated adapter PCM in a WAV container entirely in memory."""
    if (clip.get('channels') != 1 or clip.get('sample_width_bytes') != 2
            or type(clip.get('sample_rate')) is not int or not 1 <= clip['sample_rate'] <= 192000
            or not isinstance(clip.get('pcm_bytes'), bytes)):
        raise ValueError('Invalid PCM16 clip')
    frames = clip['end_frame'] - clip['start_frame']
    if type(frames) is not int or frames <= 0 or len(clip['pcm_bytes']) != frames * 2:
        raise ValueError('Invalid PCM frame count')
    out = io.BytesIO()
    with wave.open(out, 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(clip['sample_rate'])
        wav.writeframes(clip['pcm_bytes'])
    return out.getvalue()


class LocalPlayback:
    """Single active local mpv process; playback never changes review state."""

    def __init__(self):
        self._process = None
        self._thread = None

    def play(self, session_dir, track, start_seconds, end_seconds):
        if shutil.which('mpv') is None:
            raise RuntimeError('mpv not installed (brew install mpv)')
        clip = audio_window(session_dir, track, start_seconds, end_seconds)
        payload = pcm_wav_bytes(clip)
        self.stop()
        process = subprocess.Popen(
            ['mpv', '--no-config', '--no-terminal', '--no-video', '--audio-display=no',
             '--force-window=no', '--', '-'],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self._process = process

        def feed():
            try:
                if process.stdin is not None:
                    process.stdin.write(payload)
                    process.stdin.close()
                process.wait()
            except (BrokenPipeError, OSError):
                pass

        self._thread = threading.Thread(target=feed, daemon=True)
        self._thread.start()
        return {'track': track, 'start_seconds': start_seconds, 'end_seconds': end_seconds}

    def stop(self):
        process = self._process
        self._process = None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=1)

    def close(self):
        self.stop()
