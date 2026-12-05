"""Audio cuts keep the same times while temporary memory stays small."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tracemalloc
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import transcribe


def previous_chunks(audio, lo=12., hi=24.):
    sr, hop = 16000, 800
    n = len(audio)
    frames = n // hop
    if not frames:
        return []
    x = audio[:frames * hop].reshape(frames, hop).astype(np.float32)
    rms = np.sqrt((x ** 2).mean(axis=1))
    result = []
    pos = 0
    while pos < n:
        if n - pos <= hi * sr:
            result.append((pos, n))
            break
        a, b = (pos + int(lo * sr)) // hop, (pos + int(hi * sr)) // hop
        cut = (a + int(np.argmin(rms[a:b]))) * hop + hop // 2
        result.append((pos, cut))
        pos = cut
    return result


class AudioEconomy(unittest.TestCase):
    def test_cuts_match_previous_method_across_blocks_and_partial_frames(self):
        rng = np.random.default_rng(42)
        for length in [0, 100, 799, 800, 16000 * 13 + 77, 16000 * 73 + 123, 16000 * 605 + 333]:
            with self.subTest(length=length):
                audio = rng.integers(-3000, 3000, size=length, dtype=np.int16)
                self.assertEqual(list(transcribe._chunks(audio)), previous_chunks(audio))
        audio = np.zeros(16000 * 605 + 17, dtype=np.int16)
        self.assertEqual(list(transcribe._chunks(audio)), previous_chunks(audio))

    def test_one_hour_needs_less_than_100_mib_of_temporary_memory(self):
        audio = np.full(16000 * 3600, 1000, dtype=np.int16)
        tracemalloc.start()
        try:
            chunks = list(transcribe._chunks(audio))
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual(chunks[0][0], 0)
        self.assertEqual(chunks[-1][1], len(audio))
        self.assertLess(peak, 100 * 1024 ** 2, f'{peak / 1024 ** 2:.1f} MiB')

    def settings(self, economy, copies='', threads='', provider='cpu', cpus=8):
        with tempfile.TemporaryDirectory(prefix='pc-economy-') as data:
            env = {**os.environ, 'PEAKCUT_DATA': data, 'PEAKCUT_ASR_ECONOMY': economy,
                   'PEAKCUT_ASR_COPIES': copies, 'PEAKCUT_ASR_THREADS': threads,
                   'PEAKCUT_ASR_PROVIDER': provider}
            code = ('import os,json; os.cpu_count=lambda: '+str(cpus)+'; '
                    'from studio import transcribe as t; print(json.dumps([t.COPIES,t.THREADS]))')
            result = subprocess.run([sys.executable, '-c', code], env=env, capture_output=True, text=True, check=True)
            return json.loads(result.stdout)

    def test_economy_uses_one_copy_without_cutting_threads(self):
        self.assertEqual(self.settings('1'), [1, 4])

    def test_normal_mode_and_explicit_overrides_are_preserved(self):
        self.assertEqual(self.settings('0'), [2, 4])
        self.assertEqual(self.settings('1', copies='3', threads='2'), [3, 2])
        self.assertEqual(self.settings('1', threads='2'), [1, 2])
        self.assertEqual(self.settings('0', provider='cuda'), [1, 4])
        self.assertEqual(self.settings('1', cpus=4), [1, 2])


if __name__ == '__main__':
    unittest.main(verbosity=2)
