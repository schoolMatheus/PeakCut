"""Actual speech alignment and short previews using PeakCut's existing caption styles."""
import copy
import hashlib
import json
import math
from pathlib import Path
import shutil
import tempfile
import unicodedata
import uuid
import wave

import numpy as np

from . import creation_remotion as renderer
from . import creation_timeline as contract
from . import render as captions

STYLES = tuple(captions.STYLES)


def _sha(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            result.update(block)
    return result.hexdigest()


def _recognize(path, lang, check_cancel=None):
    from . import transcribe
    if check_cancel:
        check_cancel()
    with tempfile.TemporaryDirectory(prefix='pc-cap-') as temporary:
        work = Path(temporary)
        source = Path(path)
        if len(str(source)) > 180:
            short = work / ('voice' + source.suffix)
            shutil.copyfile(source, short)
            source = short
        wav = work / 'speech.wav'
        renderer._ffmpeg(['-protocol_whitelist', 'file,pipe', '-i', source, '-vn', '-ar', '16000',
                          '-ac', '1', '-c:a', 'pcm_s16le', wav], check_cancel)
        with wave.open(str(wav), 'rb') as audio:
            samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype='<i2').copy()
        result = transcribe.transcribe(samples, lang=lang,
                  on_progress=(lambda *_: check_cancel()) if check_cancel else None)
    if check_cancel:
        check_cancel()
    return result


def _words(raw, duration):
    result = []
    for item in raw:
        text, a, b = str(item['w']).strip(), float(item['s']), float(item['e'])
        if not text or len(text) > 100 or not math.isfinite(a) or not math.isfinite(b) or a < 0 or b <= a:
            raise ValueError('O alinhamento da legenda contém palavras ou tempos inválidos.')
        if a >= duration:
            continue
        b = min(b, duration)
        if result:
            if a < result[-1]['s']:
                raise ValueError('As palavras da legenda estão fora de ordem.')
            result[-1]['e'] = min(result[-1]['e'], a)
            if result[-1]['e'] <= result[-1]['s']:
                raise ValueError('O reconhecimento trouxe palavras sobrepostas sem intervalo válido.')
        result.append({'w': text, 's': a, 'e': b})
    if not result:
        raise ValueError('Nenhuma palavra pôde ser alinhada à narração. Confira o áudio antes de gerar a legenda.')
    return result


def _key(word):
    text = unicodedata.normalize('NFKD', word.casefold())
    return ''.join(c for c in text if c.isalnum())


def recognized(folder, source, duration, lang, check_cancel=None):
    root = Path(folder).resolve()
    cache = root / '.caption-cache'
    if not cache.resolve().is_relative_to(root):
        raise ValueError('O cache de legendas precisa pertencer ao projeto.')
    cache.mkdir(parents=True, exist_ok=True)
    audio_hash = _sha(source)
    receipt = cache / (audio_hash[:24] + '-' + lang + '.json')
    try:
        saved = json.loads(receipt.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        saved = {}
    if saved.get('audio_sha256') != audio_hash or saved.get('language') != lang or saved.get('schema') != 1:
        words = _words(_recognize(source, lang, check_cancel), duration)
        saved = {'schema': 1, 'method': 'speech-recognition', 'audio_sha256': audio_hash,
                 'language': lang, 'words': words}
        pending = receipt.with_name(uuid.uuid4().hex + '.tmp')
        try:
            pending.write_text(json.dumps(saved, ensure_ascii=False, allow_nan=False), encoding='utf-8')
            pending.replace(receipt)
        finally:
            pending.unlink(missing_ok=True)
    return _words(saved['words'], duration)


def prepare(timeline, folder, style, check_cancel=None):
    if style not in STYLES:
        raise ValueError('Escolha um estilo de legenda existente: Bounce, Hype ou Clean.')
    root = Path(folder).resolve()
    result = copy.deepcopy(timeline)
    if result.get('aspect') != '9:16' or not result.get('scenes'):
        raise ValueError('A prévia exige uma timeline vertical com cenas narradas.')
    result['caption_style'] = style
    lang = str(result.get('caption_language') or 'pt').lower().replace('pt-br', 'pt')
    from . import fetch_model
    if not fetch_model.known(lang):
        raise ValueError('O idioma da legenda não tem um modelo de reconhecimento disponível.')
    master = renderer._local(root, result['narration_audio']) if result.get('narration_audio') else None
    from .creation_render import audio_duration
    master_words = recognized(root, master, audio_duration(master), lang, check_cancel) if master else None
    for scene in result['scenes']:
        if check_cancel:
            check_cancel()
        source = master or renderer._local(root, scene.get('audio', ''))
        duration = float(scene['duration'])
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError('A cena narrada precisa ter uma duração válida.')
        audio_hash = _sha(source)
        if master_words is not None:
            start = float(scene.get('timeline_start', 0))
            words = _words([{'w': w['w'], 's': max(0., w['s']-start), 'e': min(duration, w['e']-start)}
                            for w in master_words if start <= (w['s']+w['e'])/2 < start+duration], duration)
        else:
            words = recognized(root, source, duration, lang, check_cancel)
        script = str(scene.get('caption') or ' '.join(v.get('text', '') for v in scene.get('captions', [])))
        script_words = script.split()
        matches = len(words) == len(script_words) and all(_key(a['w']) == _key(b) for a, b in zip(words, script_words))
        if matches:
            for word, written in zip(words, script_words):
                word['w'] = written
        scene['caption_words'] = words
        scene['caption_alignment'] = {'method': 'speech-recognition', 'audio_sha256': audio_hash,
            'language': lang, 'script_matches': matches,
            'warnings': [] if matches else ['O texto reconhecido difere da narração escrita. Confira as palavras na prévia antes de aprovar.']}
    return result


def preview(timeline, folder, output, style, check_cancel=None):
    root = Path(folder).resolve()
    output = Path(output).resolve()
    image = output.with_suffix('.jpg')
    if output.suffix.lower() != '.mp4' or not output.is_relative_to(root) or not image.resolve().is_relative_to(root):
        raise ValueError('A prévia deve ser salva dentro do projeto.')
    prepared = prepare(timeline, root, style, check_cancel)
    first = copy.deepcopy(prepared['scenes'][0])
    duration = min(6., float(first['duration']))
    first.update(duration=duration, timeline_start=0, transition='cut', transition_duration=0)
    first['caption_words'] = _words([w for w in first['caption_words'] if w['s'] < duration], duration)
    # Narration audio is the only track in this short style review; no invented music cues.
    first['captions'] = [{'text': ' '.join(w['w'] for w in first['caption_words']), 'start': 0, 'end': duration}]
    first['overlays'] = [o for o in first.get('overlays', []) if float(o.get('at', 0)) < duration]
    for overlay in first['overlays']:
        overlay['duration'] = min(float(overlay.get('duration', duration)), duration-float(overlay.get('at', 0)))
    sample = {'aspect': '9:16', 'caption_style': style, 'scenes': [first], 'tracks': []}
    if prepared.get('narration_audio'):
        sample['narration_audio'] = prepared['narration_audio']
    canonical = contract.validate(sample, root, check_cancel=check_cancel)
    rendered = renderer.render(canonical, root, output, height=960, check_cancel=check_cancel)
    moment = min(duration-.04, max(.04, first['caption_words'][0]['s']+.12))
    renderer._ffmpeg(['-ss', str(moment), '-i', output, '-frames:v', '1', image], check_cancel)
    identity = hashlib.sha256((_sha(output)+_sha(image)+style).encode()).hexdigest()
    return {'video': output.relative_to(root).as_posix(), 'image': image.relative_to(root).as_posix(),
            'style': style, 'sha256': identity,
            'timeline_sha256': rendered['manifest']['timeline_sha256'],
            'warnings': [w for scene in prepared['scenes'] for w in scene['caption_alignment']['warnings']]}
