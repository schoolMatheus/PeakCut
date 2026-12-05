"""Check the opening plan without claiming to predict audience behavior."""
from .creation_prompts import Pending


def validate(card, scenes, references):
    def fail():
        raise Pending('A ficha da abertura está incompleta ou cita uma cena/fonte ausente. Retome o roteiro para corrigir.')
    if not isinstance(card, dict):
        fail()
    alternatives = card.get('alternatives')
    if not isinstance(alternatives, list) or len(alternatives) != 3:
        fail()
    for item in alternatives:
        if not isinstance(item, dict) or any(not isinstance(item.get(k), str) or not item[k].strip() or len(item[k]) > 2000 for k in ('speech', 'visual', 'reason')):
            fail()
        refs = item.get('references')
        if not isinstance(refs, list) or not refs or any(not isinstance(r, str) or r not in references for r in refs):
            fail()
    selected = card.get('selected')
    if type(selected) not in (int, float) or selected not in (0, 1, 2):
        fail()
    card['selected'] = int(selected)
    ids = {s['id'] for s in scenes}
    if not isinstance(card.get('payoff_scene_id'), str) or card['payoff_scene_id'] not in ids:
        fail()
    for key in ('selection_reason', 'hypothesis'):
        if not isinstance(card.get(key), str) or not card[key].strip() or len(card[key]) > 2000:
            fail()
    if not isinstance(card.get('cta'), str) or len(card['cta']) > 1000:
        fail()
    if not isinstance(card.get('cta_scene_id'), str) or (card['cta'] and card['cta_scene_id'] not in ids):
        fail()
    return card
