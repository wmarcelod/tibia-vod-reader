"""Find the game window: the 15 x 11 tile rectangle where the picture moves while the border around it stays still."""
from __future__ import annotations

import cv2
import numpy as np

COLS, ROWS_T = 15, 11
ASPECT = COLS / ROWS_T


def steady(quads: list[np.ndarray]) -> list[int]:
    """Indices of the frames that share the most common screen layout (cuts, zooms, menus and intros are left out).

    Frames are compared in small size: two frames share a layout when a large part of the picture is equal.  The largest
    group around one frame wins."""
    S = [cv2.resize(cv2.cvtColor(q, cv2.COLOR_BGR2GRAY), (240, 135), interpolation=cv2.INTER_AREA).astype(np.int16) for q in quads]
    n = len(S)
    E = np.zeros((n, n), np.float32)
    for i in range(n):
        for j in range(i, n):
            E[i, j] = E[j, i] = float((np.abs(S[i] - S[j]) < 9).mean())
    top = np.sort(E, 1)[:, ::-1][:, 1:max(2, n // 3)].mean(1)          # similarity to its closest third
    c = int(top.argmax())
    ref = float(np.median(np.sort(E[c])[::-1][1:max(2, n // 3)]))
    return [i for i in range(n) if E[c, i] >= .72 * ref]


def activity(quads: list[np.ndarray], thr: float = 9.0, full: float = .2) -> np.ndarray:
    """Per pixel, 0..1: how often it differs from its own median (``full`` of the frames or more = 1)."""
    G = np.stack([cv2.cvtColor(q, cv2.COLOR_BGR2GRAY) for q in quads])
    H = G.shape[1]
    A = np.empty(G.shape[1:], np.float32)
    for y in range(0, H, 64):                                           # in strips: less memory
        g = G[:, y:y + 64].astype(np.int16)
        A[y:y + 64] = (np.abs(g - np.median(g, axis=0)) > thr).mean(0)
    return np.minimum(A / full, 1.0)


def _side(A: np.ndarray, axis: int, inside_after: bool, band: int = 3) -> np.ndarray:
    """1 where the band just inside is active and the band just outside is still. ``axis`` 1: vertical edges."""
    B = A if axis == 1 else A.T
    k = np.ones((1, band), np.float32) / band
    after = cv2.filter2D(B, -1, k, anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)      # mean of x .. x+band-1
    before = np.zeros_like(after)
    before[:, band + 1:] = after[:, :-band - 1]                                        # mean of x-band-1 .. x-2
    if inside_after:
        r = after - before
    else:                                                                              # x = last column inside
        ins = np.zeros_like(after)
        ins[:, band - 1:] = after[:, :after.shape[1] - band + 1]                       # x-band+1 .. x
        out = np.zeros_like(after)
        out[:, :-2] = after[:, 2:]                                                     # x+2 .. x+band+1
        r = ins - out
    r = np.clip(r * 1.5, -1, 1)
    return r if axis == 1 else r.T


class Search:
    """Edge maps of one video, so the rectangle can be searched more than once."""

    def __init__(self, quads: list[np.ndarray], keep: list[int] | None = None):
        self.keep = steady(quads) if keep is None else keep
        self.A = activity([quads[i] for i in self.keep])
        self.L, self.R = _side(self.A, 1, True), _side(self.A, 1, False)
        self.T, self.B = _side(self.A, 0, True), _side(self.A, 0, False)

    def find(self, ratio: float | None = None, min_frac: float = .28) -> dict | None:
        """``ratio``: vertical / horizontal stretch of the video (1 = none); None tries every ratio.
        -> {'rect': (x0, y0, x1, y1) inclusive, 'score': 0..1, 'sides': [left, right, top, bottom]} or None."""
        H, W = self.A.shape
        cl = np.vstack([np.zeros((1, W)), np.cumsum(self.L, 0)])
        cr = np.vstack([np.zeros((1, W)), np.cumsum(self.R, 0)])
        ct = np.hstack([np.zeros((H, 1)), np.cumsum(self.T, 1)])
        cb = np.hstack([np.zeros((H, 1)), np.cumsum(self.B, 1)])
        m = int(.25 * H)                                            # a side must be visible on a quarter of the height
        xl = _peaks((cl[m:] - cl[:-m]).max(0), 60)
        xr = _peaks((cr[m:] - cr[:-m]).max(0), 60)
        best = []
        for x0 in xl:
            for x1 in xr:
                w = x1 - x0 + 1
                if w < min_frac * W:
                    continue
                t, b = (ct[:, x1 + 1] - ct[:, x0]) / w, (cb[:, x1 + 1] - cb[:, x0]) / w
                hn = w / ASPECT * (ratio or 1.0)
                pt, pb = _peaks(t, 5), _peaks(b, 5)
                hs = {int(hn), int(hn) + 1}
                pairs = [(y0, y0 + h - 1) for h in hs for y0 in pt] + [(y1 - h + 1, y1) for h in hs for y1 in pb]
                if ratio is None:
                    pairs += [(y0, y1) for y0 in pt for y1 in pb if .86 <= (y1 - y0 + 1) / hn <= 1.18]
                P = np.array([p for p in pairs if p[0] >= 0 and p[1] < H])
                if not len(P):
                    continue
                y0, y1 = P[:, 0], P[:, 1]
                h = y1 - y0 + 1
                s = np.stack([(cl[y1 + 1, x0] - cl[y0, x0]) / h, (cr[y1 + 1, x1] - cr[y0, x1]) / h, t[y0], b[y1]])
                dev = np.abs(h / hn - 1)                            # another ratio is possible, with a small price
                v = s.mean(0) - np.where(dev < .004, 0, .03 + .1 * dev)
                i = int(v.argmax())
                best.append((float(v[i]), (x0, int(y0[i]), x1, int(y1[i])), [round(float(z), 2) for z in s[:, i]]))
        if not best:
            return None
        v, r, sides = max(best)
        return {'rect': tuple(int(z) for z in r), 'score': round(v, 3), 'sides': sides}

    def refine(self, rect, ratio: float = 1.0) -> tuple[float, float, float, float]:
        """Border with fractions of a pixel (outer edges): (x0, y0, x1, y1), x1 and y1 exclusive.  Sides that are hidden
        by an overlay are rebuilt from the others with the known shape 15 x 11."""
        x0, y0, x1, y1 = rect
        H, W = self.A.shape

        def edge(p, i, inside_after):
            """Half crossing of the activity profile ``p`` near index ``i``."""
            a, b = max(0, i - 5), min(len(p), i + 6)
            q = p[a:b]
            lo, hi = (q[:3].mean(), q[-3:].mean()) if inside_after else (q[-3:].mean(), q[:3].mean())
            if hi - lo < .15:
                return None
            f = np.clip((q - lo) / (hi - lo), 0, 1)
            return b - float(f.sum()) if inside_after else a + float(f.sum())
        A = self.A
        e = [edge(A[y0:y1].mean(0), x0, True), edge(A[y0:y1].mean(0), x1, False),
             edge(A[:, x0:x1].mean(1), y0, True), edge(A[:, x0:x1].mean(1), y1, False)]
        d = [x0, x1 + 1, y0, y1 + 1]
        v = [float(b) if a is None or abs(a - b) > 2.5 else a for a, b in zip(e, d)]
        k = ROWS_T / COLS * ratio                                    # height = k * width
        S = [self.L[y0:y1 + 1, max(0, x0 - 1):x0 + 2].max(1).mean(), self.R[y0:y1 + 1, x1 - 1:x1 + 2].max(1).mean(),
             self.T[max(0, y0 - 1):y0 + 2, x0:x1 + 1].max(0).mean(), self.B[y1 - 1:y1 + 2, x0:x1 + 1].max(0).mean()]
        i = int(np.argmin(S))                                       # rebuild the weakest side
        if S[i] < .85:
            w, h = v[1] - v[0], v[3] - v[2]
            if i == 0:
                v[0] = v[1] - h / k
            elif i == 1:
                v[1] = v[0] + h / k
            elif i == 2:
                v[2] = v[3] - w * k
            else:
                v[3] = v[2] + w * k
        return v[0], v[2], v[1], v[3]


def _peaks(v: np.ndarray, n: int) -> list[int]:
    v = v.copy()
    out = []
    for _ in range(n):
        i = int(v.argmax())
        if v[i] <= 0:
            break
        out.append(i)
        v[max(0, i - 1):i + 2] = -1
    return out
