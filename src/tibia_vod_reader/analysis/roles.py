"""Vocation of every player from the spells that only one vocation has, and the leader of the party: the knight, else the one that gets
most of the heals with a name, else the party member that is seen most."""
from __future__ import annotations

from collections import Counter

from .data import Reading

VOTES, SURE = 3, .8
HEALED = 10                                                          # heals with a name that show who stands in front


def vocation(words: Counter, spells: dict) -> str | None:
    """``words``: spell -> casts.  Needs three casts of exclusive spells, and 80 % of them must agree."""
    v: Counter = Counter()
    for w, n in words.items():
        if w in spells and len(spells[w].vocations) == 1:
            v[spells[w].vocations[0]] += n
    k, n = v.most_common(1)[0] if v else (None, 0)
    return k if n >= VOTES and n >= SURE * sum(v.values()) else None


def assign(r: Reading, leader: str | None = None, names: bool = True) -> None:
    """Fill ``vocations``, ``leader`` and ``leader_how``.  ``leader``: a name or a vocation that the person gave.  ``names``: the error
    message may name the players."""
    words: dict[str, Counter] = {}
    for c in r.casts:
        words.setdefault(c.who, Counter())[c.words] += 1
    r.vocations = {k: v for k, w in words.items() if (v := vocation(w, r.spells))}
    seen = Counter(n for f in r.frames for n in f.players)
    member = Counter(n for f in r.frames for n in f.party or ())
    everybody = people(r)
    often = lambda n: (n == r.me) * len(r.frames) or seen[n]
    if leader:
        k = leader.lower()
        z = [n for n in everybody if n.lower() == k] or [n for n in everybody if r.vocations.get(n) == k]
        if not z:
            raise ValueError(f"the player {leader!r} is not in the reading" + (f"; there are: {', '.join(everybody) or 'none'}" if names else ''))
        r.leader, r.leader_how = max(z, key=often), 'option'
        return
    healed = Counter(c.target for c in r.casts if c.target and c.target != c.who and c.words in r.spells and r.spells[c.words].group == 'healing')
    most, n = healed.most_common(1)[0] if healed else (None, 0)
    knights = [n for n in everybody if r.vocations.get(n) == 'knight' and (often(n) or n in member)]
    others = [n for n in seen if n != r.me and (not member or n in member)]
    if knights:
        r.leader, r.leader_how = max(knights, key=often), 'knight'
    elif n >= HEALED and n >= .6 * sum(healed.values()) and (often(most) or most in member):
        r.leader, r.leader_how = most, 'healed'
    elif others:
        r.leader, r.leader_how = max(others, key=often), 'seen'
    elif r.frames:
        r.leader, r.leader_how = r.me, 'alone'


def kinds(r: Reading) -> set[str]:
    """Names of which two or more monsters were read in one picture: no player has such a name.  A place that was filled in does not count, because a
    broken track puts one player into a picture twice."""
    if 'kinds' not in r.cache:
        r.cache['kinds'] = {n for f in r.frames if len(f.monsters) > 1 for n, k in Counter(m.name for m in f.monsters if m.seen).items() if k >= 2}
    return r.cache['kinds']


def shown(r: Reading) -> list[str]:
    """The players that the video can show: the own character, the ones that the reader knew, and the ones that were seen."""
    return [n for n in dict.fromkeys([r.me, *r.players, *(n for f in r.frames for n in f.players)]) if n]


def people(r: Reading, casts: int = 1) -> list[str]:
    """Every name that somebody has who can be a player: seen as one, in the party list or the party panel, casting or healed.  First the own character
    and the leader, then the ones that are seen most.  ``casts``: a name that has only spells needs so many.  With more than one it must also not be the
    name of a kind of monster, because a spell can be given to a monster by mistake."""
    seen = Counter(n for f in r.frames for n in f.players)
    said = Counter(n for c in r.casts for n in (c.who, c.target) if n)
    return [n for n in dict.fromkeys([r.me, r.leader, *(n for n, _ in seen.most_common()), *r.players, *(n for f in r.frames for n in f.party or ()), *r.members,
                                      *(n for n, k in said.items() if k >= casts and (casts == 1 or n not in kinds(r)))]) if n]


def labels(r: Reading) -> dict[str, str]:
    """Name -> role for a report without names: ``knight``, ``druid 2``, ``player 3``; ``leader`` when his vocation is not known.

    A player that the reader took for a monster has a name among the monsters.  So a monster keeps its name only when two of this name were
    read in one picture; the others are ``other 1``, ``other 2``."""
    out, count = {}, Counter()

    def role(n: str, k: str) -> None:
        count[k] += 1
        out[n] = k if count[k] == 1 and k not in ('player', 'other') else f'{k} {count[k]}'

    for n in people(r):
        role(n, r.vocations.get(n) or ('leader' if n == r.leader else 'player'))
    for n in dict.fromkeys([*r.monsters, *(m.name for f in r.frames for m in f.monsters)]):
        if n not in out and n not in kinds(r):
            role(n, 'other')
    return out


def species(r: Reading) -> dict[str, str]:
    """Names of the monsters for a table, without the ones that are players.  In a report without names the monsters that can be a player are together."""
    if 'species' not in r.cache:
        players, doubt = set(people(r, 3)), set(people(r)) if r.anonymous else ()
        r.cache['species'] = {n: 'other' if r.anonymous and (n not in kinds(r) or n in doubt) else n
                              for n in dict.fromkeys(m.name for f in r.frames for m in f.monsters) if n not in players}
    return r.cache['species']
