"""What a line of the Server Log means: who loses or gets how much, from whom.

The client writes only a few kinds of sentences.  The words of the sentence are found by likeness, because a soft video changes letters
("httpoints", "foses"), and the names are matched with the names that are known from the rest of the screen."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .names import known_name

ARTICLE = re.compile(r'^(?:an?|the) ', re.I)
NOTE = re.compile(r'[({<]([^(){}<>]{4,90})[)}>]')                      # a soft video changes brackets too
OWN = 'you', 'your'
SELF = 'himself', 'herself', 'itself', 'yourself', 'themselves'
NOTES = ('damage reflection', 'critical', 'life leech', 'mana leech', 'active prey bonus', 'increased damage by expose weakness', 'animus mastery',
         'shared conservation')


def like(word: str, model: str, least: float = .7) -> bool:
    w = word.lower().strip('.,;:')
    if w == model:
        return True
    return any(abs(len(w) - len(m)) < 3 and SequenceMatcher(None, w, m, autojunk=False).ratio() >= least
               for m in dict.fromkeys((model, model.replace('in', 'm'))))                  # "hitpomts"


def _note(text: str) -> str | None:
    """What stands in brackets at the end, in known words when they look alike."""
    m = NOTE.search(text)
    parts = [p.strip().lower() for p in m[1].split(',')] if m else []
    best = lambda p: max((SequenceMatcher(None, k, p, autojunk=False).ratio(), k) for k in NOTES)
    return ', '.join(b[1] if b[0] > .8 else p for p in parts if p for b in [best(p)]) or None


def _find(words: list[str], models, start: int = 0, least: float = .7) -> int | None:
    return next((i for i in range(start, len(words)) if any(like(words[i], m, least) for m in models)), None)


def _name(words: list[str], known: dict[str, str], me: str | None) -> str | None:
    """Name from the words of the sentence: known name, own character for "You", or the words themselves."""
    t = ' '.join(words).strip(' .,:')
    if t.lower() in OWN or (len(t) == 3 and like(t, 'you', .66)):
        return me or 'You'
    t = ARTICLE.sub('', t)
    if not t:
        return None
    k = known_name(t.lower(), list(known))
    return known.get(k, t)


def _number(t: str) -> int | None:
    t = t.strip('.')
    return int(t.replace(',', '')) if re.fullmatch(r'\d{1,3}(,\d{3})+|\d{1,9}', t) else None


def meaning(text: str, names=(), me: str | None = None) -> dict | None:
    """``text``: line without its clock.  ``names``: known players and creatures.
    -> {kind, who, by, value, unit, what}, or None for a line without a meaning here or with an unreadable number."""
    known = {n.lower(): n for n in names}
    out = lambda kind, who=None, by=None, value=None, unit=None, what=None: {'kind': kind, 'who': who, 'by': by, 'value': value, 'unit': unit, 'what': what}
    W = text.split()
    if len(W) < 3:
        return None
    if like(W[0], 'loot', .74) and W[1][:1] in 'o0' and len(W[1]) < 4 and ':' in text:
        a, items = text.split(':', 1)
        items = items.strip(' .')
        return out('loot', None, _name(a.split()[2:], known, me), what='nothing' if like(items, 'nothing', .6) else items or None)
    if like(W[0], 'using') and len(W) > 3:
        if like(W[1], 'one', .6) and W[2][:1] in 'o0':
            n = _number(W[3])
            return out('use', me or 'You', value=n, what=' '.join(W[4:]).rstrip('. ') or None) if n is not None and len(W) > 4 else None
        if like(W[1], 'the', .6) and like(W[2], 'last'):
            return out('use', me or 'You', value=0, what=' '.join(W[3:]).rstrip('. '))
        return None
    note = _note(text)
    W = re.split(r'[.]\s|[({<>]', text + ' ')[0].split()
    u = _find(W, ('hitpoints', 'hitpoint', 'mana', 'experience'), 2)
    if u is None:
        return None
    value = _number(W[u - 1])
    if value is None:
        return None
    unit = 'mana' if like(W[u], 'mana') else 'xp' if like(W[u], 'experience') else 'hp'
    lose, heal, gain = (_find(W[:u], k, 1) for k in (('loses', 'lose'), ('healed', 'heal'), ('gained', 'gain')))
    if lose is not None and unit != 'xp':
        rest = W[u + 1:]
        b = _find(rest, ('attack',))                                 # the word after "attack" is always "by"
        b = b + 1 if b is not None and b + 1 < len(rest) and len(rest[b + 1]) < 5 else _find(rest, ('by',), 0, .5)
        if b is not None:
            by = _name(rest[b + 1:], known, me)
        else:
            by = (me or 'You') if _find(rest, ('your',), 0, .75) is not None else None
        what = ', '.join(k for k in ('critical' if _find(rest, ('critical',)) is not None else None, note) if k) or None
        return out('hit', _name(W[:lose], known, me), by, value, unit, what)
    if heal is not None and unit != 'xp':
        who = _name([w for w in W[:heal] if not (like(w, 'was', .6) or like(w, 'were'))], known, me)
        mid = W[heal + 1:u - 1]
        mid = mid[:-1] if mid and like(mid[-1], 'for', .6) else mid
        if not mid:
            return out('heal', who, None, value, unit, note)
        if _find(mid[:1], SELF) is not None:
            return out('heal', who, who, value, unit, note)
        by = mid[0].lower() in ('by', 'dy', 'tiy', 'hy', 'oy')
        other = _name(mid[1:] if by else mid, known, me)
        return out('heal', who, other, value, unit, note) if by else out('heal', other, who, value, unit, note)
    if gain is not None and unit in ('mana', 'xp'):
        return out(unit, _name(W[:gain], known, me), None, value, unit, note)
    return None
