"""Creation uses one caption layer and a short title, without extra comment boxes."""
import copy


def clean_text_layers(timeline):
    """Keep audio, captions and media intact; discard generated commentary layers."""
    cleaned = copy.deepcopy(timeline)
    for scene in cleaned.get('scenes', []):
        scene.pop('overlays', None)
        if scene.get('text'):
            scene['template_id'] = 'title_pop_v1'
    for track in cleaned.get('tracks', []):
        if track.get('type') == 'text':
            track['clips'] = [clip for clip in track.get('clips', [])
                              if str(clip.get('id', '')).startswith('TITLE-')]
            for clip in track['clips']:
                clip['templateId'] = 'title_pop_v1'
    return cleaned
