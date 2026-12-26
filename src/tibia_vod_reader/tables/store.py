"""Write and read a hunt folder: one file for each table and ``hunt.json``.  CSV needs only the standard library, Parquet needs pyarrow.

In memory a table is a dict of numpy columns.  Null is ``nan`` in a column of numbers and ``''`` in a column of text."""
from __future__ import annotations

import csv
import hashlib
import json
import os

import numpy as np

from .schema import T, VERSION

DTYPE = {'int16': 'i2', 'int32': 'i4', 'float32': 'f4', 'float64': 'f8', 'bool': '?'}
WITH_NULL = {'int16': 'f4', 'int32': 'f8', 'float32': 'f4', 'float64': 'f8', 'bool': 'f4'}          # wide enough for every value of the type
KINDS = 'parquet', 'csv'
KEPT = 'day', 'place', 'patch', 'known_errors'                       # keys of hunt.json that a person fills in: a new version keeps them
Table = dict[str, np.ndarray]


def parquet() -> bool:
    try:
        import pyarrow.parquet  # noqa: F401
    except ImportError:
        return False
    return True


def column(values: list, typ: str, null: int) -> np.ndarray:
    if typ == 'str':
        return np.array(['' if v is None else str(v) for v in values], dtype=object)
    return np.array([np.nan if v is None else v for v in values], WITH_NULL[typ]) if null else np.array(values, DTYPE[typ])


def table(name: str, rows: list[dict]) -> Table:
    """Rows as dicts -> columns.  A column that is not in the schema, or a null where none may be, is an error."""
    if extra := {k for r in rows for k in r} - {c[0] for c in T[name]}:
        raise ValueError(f'{name}: columns that are not in the schema: {", ".join(sorted(extra))}')
    for c, _, _, null, _ in T[name]:
        if not null and any(r.get(c) is None for r in rows):
            raise ValueError(f'{name}.{c} must not be null')
    return {c: column([r.get(c) for r in rows], typ, null) for c, typ, _, null, _ in T[name]}


def size(t: Table) -> int:
    return len(next(iter(t.values())))


def pick(t: Table, which: np.ndarray) -> Table:
    """The rows of a mask or of row numbers."""
    return {c: v[which] for c, v in t.items()}


# -- writing ----------------------------------------------------------------------------------------------------------------

def _arrow(name: str, t: Table):
    import pyarrow as pa
    A, F = [], []
    for c, typ, unit, null, doc in T[name]:
        v, kind = t[c], {'str': pa.string(), 'bool': pa.bool_()}.get(typ) or getattr(pa, typ)()
        if typ == 'str':                                             # plain text: dictionary types become categories in pandas, where simple steps fail
            a = pa.array([None if v_ == '' and null else v_ for v_ in v], kind)
        elif null:
            m = np.isnan(v)
            a = pa.array(np.where(m, 0, v).astype(DTYPE[typ]), kind, mask=m)
        else:
            a = pa.array(v, kind)
        A.append(a)
        F.append(pa.field(c, kind, bool(null), {'unit': unit, 'doc': doc}))
    return pa.Table.from_arrays(A, schema=pa.schema(F, {'format': 'hunt-tables', 'version': VERSION, 'table': name}))


def _text(v: np.ndarray, typ: str) -> list:
    """Cells of a CSV column."""
    if typ == 'str':
        return v.tolist()
    if typ == 'float32':
        return ['' if x != x else f'{x:.6g}' for x in v.tolist()]
    if typ == 'float64':
        return ['' if x != x else str(int(x)) if x == int(x) else repr(x) for x in v.tolist()]
    return ['' if x != x else int(x) for x in v.tolist()]


def _write(path: str, name: str, t: Table) -> None:
    if path.endswith('.parquet'):
        import pyarrow.parquet as pq
        pq.write_table(_arrow(name, t), path, compression='zstd', row_group_size=1 << 17)
        return
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow([c[0] for c in T[name]])
        w.writerows(zip(*(_text(t[c], typ) for c, typ, *_ in T[name])))


def info(folder: str) -> dict:
    """``hunt.json`` of a folder.  Without it the folder is not complete: it is written last."""
    try:
        with open(os.path.join(folder, 'hunt.json'), encoding='utf-8-sig') as f:
            i = json.load(f)
        if i['format'] != 'hunt-tables' or not isinstance(i['tables'], dict):
            raise KeyError
    except FileNotFoundError:
        raise ValueError(f'{folder}: there is no hunt.json, so this is not a complete hunt folder') from None
    except (ValueError, KeyError, TypeError):
        raise ValueError(f'{folder}: hunt.json is not the file of a hunt folder') from None
    if str(i.get('version')).split('.')[0] != VERSION.split('.')[0]:
        raise ValueError(f"{folder}: the tables have version {i.get('version')}, this program reads {VERSION.split('.')[0]}.x")
    return i


def digest(path: str) -> str:
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def write(folder: str, tables: dict[str, Table], about: dict, kind: str | None = None) -> dict:
    """Write all tables.  ``kind``: ``parquet`` or ``csv``; without it Parquet when pyarrow is installed.  -> the content of hunt.json.

    A folder that already has this hunt gets the next revision, and what a person wrote into hunt.json (day, place, ...) stays."""
    kind = kind or ('parquet' if parquet() else 'csv')
    if kind not in KINDS or kind == 'parquet' and not parquet():
        raise ValueError(f'{kind} files can not be written' + (' without pyarrow (pip install pyarrow)' if kind == 'parquet' else ''))
    if missing := [n for n in T if n not in tables]:
        raise ValueError(f'tables that are missing: {", ".join(missing)}')
    os.makedirs(folder, exist_ok=True)
    main = os.path.join(folder, 'hunt.json')
    about = {'format': 'hunt-tables', 'version': VERSION, 'revision': 1, 'changes': [], **about}
    if os.path.exists(main):
        old = info(folder)
        if old.get('hunt') != about.get('hunt'):
            raise ValueError(f'{folder} holds another hunt; give another folder')
        about['revision'] = int(old.get('revision', 1)) + 1
        if not about.get('anonymous'):                               # there only what was searched for names may stay
            about |= {k: old[k] for k in KEPT if old.get(k)}
            about['changes'] = [*old.get('changes', []), {'revision': about['revision'], 'what': 'written again'}]
    files = [p for n in T for k in KINDS if os.path.exists(p := os.path.join(folder, f'{n}.{k}'))]
    if files and not os.path.exists(main):
        raise ValueError(f'{files[0]} is there, but no hunt.json: these can be files of something else; give another folder')
    for p in [main] * os.path.exists(main) + files:                  # never two kinds of file of one table: the old one would be read
        os.remove(p)
    done = {}
    for n in T:
        _write(p := os.path.join(folder, f'{n}.{kind}'), n, tables[n])
        done[n] = {'rows': size(tables[n]), 'sha256': digest(p)}
    about['tables'] = done
    with open(main + '.part', 'w', encoding='utf-8', newline='\n') as f:
        json.dump(about, f, ensure_ascii=False, indent=1)
    os.replace(main + '.part', main)
    return about


# -- reading ----------------------------------------------------------------------------------------------------------------

def _from_arrow(a, typ: str, null: int) -> np.ndarray:
    a = a.combine_chunks()
    if typ == 'str':
        a = a.combine_chunks() if hasattr(a, 'combine_chunks') else a
        words = np.array([w or '' for w in a.dictionary.to_pylist()] + [''], object)
        return words[a.indices.fill_null(len(words) - 1).to_numpy(zero_copy_only=False)]
    v = a.to_numpy(zero_copy_only=False)
    return v.astype(WITH_NULL[typ] if null else DTYPE[typ])


def read(folder: str, name: str, columns: tuple[str, ...] | None = None) -> Table:
    """One table of a folder, or some columns of it.  Columns that a later version added are left out."""
    S = [c for c in T[name] if columns is None or c[0] in columns]
    p = os.path.join(folder, name)
    if os.path.exists(p + '.parquet'):
        if not parquet():
            raise ValueError(f'{p}.parquet: reading it needs pyarrow (pip install pyarrow)')
        import pyarrow.parquet as pq
        t = pq.read_table(p + '.parquet', columns=[c[0] for c in S], read_dictionary=[c[0] for c in S if c[1] == 'str'])
        return {c: _from_arrow(t[c], typ, null) for c, typ, _, null, _ in S}
    with open(p + '.csv', encoding='utf-8-sig', newline='') as f:
        R = csv.reader(f)
        head = next(R, [])
        L = [(i, r) for i, r in enumerate(R, 2) if r]                # row 1 has the names of the columns; an empty line is no row
    if wrong := next(((i, r) for i, r in L if len(r) != len(head)), None):
        raise ValueError(f'{name}.csv, row {wrong[0]}: {len(wrong[1])} cells, but the table has {len(head)} columns')
    C = dict(zip(head, zip(*(r for _, r in L)))) or dict.fromkeys(head, ())
    if absent := [c[0] for c in S if c[0] not in C]:
        raise ValueError(f'{p}.csv: there is no column {", ".join(absent)}')

    def cells(c: str, typ: str, null: int) -> np.ndarray:
        f = str if typ == 'str' else float if typ.startswith('float') else int
        out = []
        for (i, _), v in zip(L, C[c]):
            try:
                out.append(None if v == '' and null else f(v))
            except ValueError:
                raise ValueError(f"{name}.csv, column {c}, row {i}: {v!r} is not a {'whole ' * (f is int)}number") from None
        try:
            return column(out, typ, null)
        except OverflowError:
            raise ValueError(f'{name}.csv, column {c}: a number is too large for the type {typ}') from None
    return {c: cells(c, typ, null) for c, typ, _, null, _ in S}


def read_all(folder: str) -> dict[str, Table]:
    return {n: read(folder, n) for n in T}
