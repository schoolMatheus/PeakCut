"""Portable voice recipes contain synthesis controls, never authentication or text."""
import copy
import json
import math
import re

RECIPE_FIELDS = frozenset(('provider', 'model', 'voice', 'speed', 'direction', 'request_config',
                          'stability', 'similarity_boost', 'style', 'use_speaker_boost'))
_ELEVEN = frozenset(('stability', 'similarity_boost', 'style', 'speed', 'use_speaker_boost'))
_SECRET = re.compile(r'api.?key|authorization|credential|password|secret|access.?token|refresh.?token', re.I)


def _secret_fields(value, depth=0):
    if depth > 8:
        raise ValueError('O JSON da voz tem níveis demais.')
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str) or _SECRET.search(key) or key.lower() in ('key', 'token', 'headers'):
                raise ValueError('Não coloque chaves ou credenciais no JSON da voz.')
            _secret_fields(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _secret_fields(item, depth + 1)


def _pairs(items):
    value = {}
    for key, item in items:
        if key in value:
            raise ValueError('O JSON da voz repete um campo.')
        value[key] = item
    return value


def _object(value, allowed, label):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise ValueError(f'{label}: há campos não aceitos para este serviço de voz.')
    return value


def _number(value, low, high, label, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{label}: informe um número válido.')
    if integer and not isinstance(value, int):
        raise ValueError(f'{label}: informe um número inteiro.')
    if not low <= value <= high:
        raise ValueError(f'{label}: use um valor entre {low:g} e {high:g}.')
    return value if integer else float(value)


def _text(value, maximum, label):
    if not isinstance(value, str) or len(value) > maximum:
        raise ValueError(f'{label}: informe um texto de até {maximum} caracteres.')
    return value.strip()


def _alias(raw, name, value):
    if name in raw and raw[name] != value:
        raise ValueError('O JSON e os campos da voz definem valores diferentes para ' + name + '.')
    raw[name] = value


def clean_recipe(value):
    """Accept a recipe object/JSON; normalize supported aliases and reject extras.

    Incomplete settings may leave model/voice blank. Speech dispatch validates them.
    Authentication, text, URLs, response formats and model/voice overrides cannot
    be embedded in request_config. Output is independent of the caller's object.
    """
    try:
        if isinstance(value, str):
            if len(value) > 20000:
                raise ValueError('O JSON da voz excede 20.000 caracteres.')
            value = json.loads(value, object_pairs_hook=_pairs)
        if len(json.dumps(value, ensure_ascii=False, allow_nan=False)) > 20000:
            raise ValueError('O JSON da voz excede 20.000 caracteres.')
    except (TypeError, OverflowError, RecursionError, json.JSONDecodeError):
        raise ValueError('Informe um objeto JSON válido para a voz.') from None
    _secret_fields(value)
    raw = copy.deepcopy(_object(value, RECIPE_FIELDS, 'Configuração da voz'))
    provider = raw.get('provider', 'elevenlabs')
    if provider not in ('openai', 'elevenlabs', 'gemini'):
        raise ValueError('Escolha OpenAI, ElevenLabs ou Gemini para a voz.')
    controls = raw.get('request_config', {})
    if provider != 'elevenlabs' and (set(raw) & (_ELEVEN - {'speed'})):
        raise ValueError('Os controles ElevenLabs não podem ser aplicados a outro serviço de voz.')
    if provider == 'gemini':
        _object(controls, ('generationConfig',), 'JSON Gemini')
        generation = _object(controls.get('generationConfig', {}), ('temperature', 'topP', 'topK', 'seed'), 'Geração Gemini')
        for key, item in generation.items():
            low, high, integer = {'temperature': (0, 2, False), 'topP': (0, 1, False),
                                  'topK': (1, 2147483647, True), 'seed': (-2147483648, 2147483647, True)}[key]
            generation[key] = _number(item, low, high, key, integer)
        version = re.search(r'gemini-(\d+)\.(\d+)', str(raw.get('model', '')))
        if version and tuple(map(int, version.groups())) >= (3, 6) and set(generation) & {'temperature', 'topP', 'topK'}:
            raise ValueError('Este modelo Gemini não aplica temperature, topP ou topK; remova esses campos do JSON.')
        controls = {'generationConfig': generation} if generation else {}
    elif provider == 'elevenlabs':
        _object(controls, ('voice_settings', 'seed', 'language_code', 'apply_text_normalization'), 'JSON ElevenLabs')
        for key, item in _object(controls.get('voice_settings', {}), _ELEVEN, 'Controles ElevenLabs').items():
            _alias(raw, key, item)
        controls.pop('voice_settings', None)
        if 'seed' in controls:
            controls['seed'] = _number(controls['seed'], 0, 4294967295, 'seed', True)
        if 'language_code' in controls and not re.fullmatch(r'[a-z]{2}', str(controls['language_code'])):
            raise ValueError('language_code: use o código de idioma com duas letras, como pt.')
        if controls.get('apply_text_normalization', 'auto') not in ('auto', 'on', 'off'):
            raise ValueError('apply_text_normalization: escolha auto, on ou off.')
    else:
        _object(controls, ('instructions', 'speed'), 'JSON OpenAI')
        for key, item in controls.items():
            _alias(raw, 'direction' if key == 'instructions' else key, item)
        controls = {}
    result = {'provider': provider}
    for key in ('model', 'voice'):
        item = _text(raw.get(key, ''), 160, key)
        if item and not re.fullmatch(r'[\w.\-:/]+', item):
            raise ValueError('Identificador de modelo ou voz inválido.')
        result[key] = item
    result['speed'] = _number(raw.get('speed', 1), .25, 4, 'speed')
    result['direction'] = _text(raw.get('direction', ''), 4000, 'Direção da voz')
    result['request_config'] = controls
    if provider == 'elevenlabs':
        for key in ('stability', 'similarity_boost', 'style'):
            if key in raw:
                result[key] = _number(raw[key], 0, 1, key)
        if 'use_speaker_boost' in raw:
            if type(raw['use_speaker_boost']) is not bool:
                raise ValueError('use_speaker_boost: escolha verdadeiro ou falso.')
            result['use_speaker_boost'] = raw['use_speaker_boost']
    return result
