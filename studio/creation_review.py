"""Real observations for reviewers that accept text and pictures instead of audio."""
import io
from pathlib import Path
import shutil
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw

from . import media


def evidence(path):
    from . import transcribe
    source = Path(path)
    with tempfile.TemporaryDirectory(prefix='pc-review-') as temporary:
        root = Path(temporary)
        short = root / ('source' + source.suffix)
        shutil.copyfile(source, short)
        wav = root / 'audio.wav'
        media.run(['ffmpeg', '-y', '-loglevel', 'error', '-protocol_whitelist', 'file,pipe',
                   '-i', str(short), '-vn', '-ar', '16000', '-ac', '1', '-c:a', 'pcm_s16le', str(wav)], timeout=120)
        with wave.open(str(wav), 'rb') as audio:
            duration = audio.getnframes() / audio.getframerate()
            samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype='<i2').copy()
        if not len(samples) or duration > 30:
            raise ValueError('A revisão precisa de trechos de áudio de até 30 segundos.')
        words = transcribe.transcribe(samples, lang='pt')
        if not words or not all(isinstance(w, dict) and isinstance(w.get('w'), str) and w['w'].strip() for w in words):
            raise ValueError('Não foi possível reconhecer a fala do áudio real.')
        normalized = samples.astype(np.float64) / 32768
        # One measurement per tenth of a second, including silence between words.
        windows = [normalized[i:i+1600] for i in range(0, len(normalized), 1600)]
        levels = [float(np.sqrt(np.mean(window ** 2))) for window in windows]
        pauses, start = [], None
        for index, level in enumerate(levels + [1.]):
            if level < .01 and start is None:
                start = index / 10
            elif level >= .01 and start is not None:
                end = min(index / 10, duration)
                if end - start >= .3:
                    pauses.append({'start': round(start, 2), 'end': round(end, 2)})
                start = None
        observations = {'duration': round(duration, 3), 'language': 'pt', 'words': words,
            'transcript': ' '.join(w['w'] for w in words), 'measurements': {
                'peak': round(float(np.max(np.abs(normalized))), 5),
                'rms': round(float(np.sqrt(np.mean(normalized ** 2))), 5),
                'clipped_fraction': round(float(np.mean(np.abs(normalized) >= .999)), 6),
                'quiet_intervals': pauses}}
        image = None
        if source.suffix.lower() == '.mp4':
            # Nine labeled stills describe the samples actually shown, not continuous video.
            sheet = Image.new('RGB', (960, 3 * 600), 'white')
            draw = ImageDraw.Draw(sheet)
            times = [max(0., duration - .1) * i / 8 for i in range(9)]
            for index, moment in enumerate(times):
                frame = root / f'frame-{index}.jpg'
                media.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', str(moment), '-i', str(short),
                           '-frames:v', '1', '-vf', 'scale=320:568:force_original_aspect_ratio=decrease', str(frame)], timeout=60)
                with Image.open(frame) as still:
                    x, y = (index % 3) * 320, (index // 3) * 600
                    sheet.paste(still, (x, y + 24))
                    draw.text((x + 8, y + 4), f'{moment:.2f} s', fill='black')
            buffer = io.BytesIO()
            sheet.save(buffer, format='JPEG', quality=85)
            image = buffer.getvalue()
            observations['sampled_frames_seconds'] = [round(t, 3) for t in times]
        return observations, image
