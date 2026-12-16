"""Distribute elastic energy back to paths. The role fractions are not failure-load fractions."""

import numpy as np

from paths import MOVE, TOKENS, strokes
from texture import accum
from voxelize import deposit

NAMES = ("wall", "infill", "other")


def labeled(raw):
    """Associate the same positive E strokes as the primary parser with their BS feature."""
    lines, roles, _, _ = strokes(raw)
    segment = raw[raw.index(b"; CHANGE_LAYER") :].split(b"; FEATURE: Custom")[0]
    kinds = np.empty(len(lines), dtype=np.int8)
    i = 0
    current = None
    for match in TOKENS.finditer(segment):
        s = match.group()
        if s.startswith(b"; FEATURE: "):
            feature = s[11:].strip()
            current = (
                0
                if feature in (b"Outer wall", b"Inner wall")
                else 1
                if feature == b"Sparse infill"
                else 2
            )
            continue
        if b" E" not in s:
            continue
        pair = MOVE.match(s)
        if pair and float(pair[3] or 0) > 0:
            assert current is not None
            kinds[i] = current
            i += 1
    assert i == len(lines)
    assert abs(lines[kinds == 0, 4].sum() - roles[b"Outer wall"] - roles[b"Inner wall"]) < 1e-7
    assert abs(lines[kinds == 1, 4].sum() - roles[b"Sparse infill"]) < 1.0e-5
    return lines, kinds


def by_feature(lines, kinds, rho, step):
    source = np.empty((3, *rho.shape))
    moment = np.zeros((3, 2, *rho.shape))
    for j in range(3):
        strokes = lines[kinds == j]
        source[j] = deposit(strokes, *rho.shape[::-1], *step, 0.0, 1.0)[0]
        m = accum(strokes, *rho.shape[::-1], *step)
        assert abs(m[0] + 2 * m[2] + m[4] - source[j]).max() < 1e-8
        moment[j] = np.stack([m[0] + m[2], m[1] + m[3]]) / np.where(
            source[j] > 1e-12, source[j], 1.0
        )
    total = source.sum(axis=0)
    assert np.max(np.abs(rho - np.minimum(total, 65535 / 16000))) < 1 / 32000 + 0.00000002
    part = source / np.where(total > 0, total, 1.0) * np.clip(rho, 0, 1)
    assert np.max(np.abs(part.sum(axis=0) - np.clip(rho, 0, 1))) < 1e-10
    return part, moment
