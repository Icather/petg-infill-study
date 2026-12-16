"""Join opening-related outputs, including a check on both bending senses. No fracture law."""

import numpy as np

from all_patterns import LABELS
from dense_cases import OUT
from matches import match
from paths import writecsv
from rank import tag
from study import CONTROL, LEVELS, PN, SHAPES, feed, load_study

AXES = ("x", "top", "base")
RULES = ("p99", "p999", "ptail", "z99", "z999", "ztail")
DIMS = [s + "_" + m for s in SHAPES for m in AXES]


def fields(row):
    return np.array([[float(row[m + "_" + f]) for f in RULES] for m in AXES])


class Opening:
    """Self-consistent indices per reference, shape, load direction and tail definition."""

    def __init__(self, st, locked=False, snapshot=False):
        self.st = st
        n = st.n
        self.value = np.full((n, 2, 3, len(RULES)), np.nan)
        base = {
            r["shape"]: r for r in feed("data/v2/snapshot_opening.csv" if snapshot else "data/v2/opening.csv") if r["case"].startswith("ideal_")
        }
        assert len(base) == 2
        self.solid = np.stack([fields(base[s]) for s in SHAPES])
        which = {r["case"]: (i, j) for i, pair in enumerate(st.rows) for j, r in enumerate(pair)}
        files = ("_locked", "_one_locked") if locked else ("", "_integer", "_one")
        for arm in (("",) if snapshot else files):
            f = "data/v2/fea" + arm + ".csv"
            a = "data/v2/opening" + arm + ".csv"
            if snapshot:
                f, a = "data/v2/snapshot_solve.csv", "data/v2/snapshot_opening.csv"
            for result, r in zip(feed(f), feed(a), strict=True):
                assert all(
                    result[k] == r[k]
                    for k in ("case", "model", "encoded_sha256", "shape", "ax", "bend")
                )
                name = r["case"]
                if name.startswith("ideal_"):
                    continue
                i, j = which[name]
                ref = base[r["shape"]]
                assert r["opening_model"] == ref["opening_model"] and r["model"] == ref["model"]
                assert np.isnan(self.value[i, j]).all()
                scale = np.array([float(r[c]) / float(ref[c]) for c in ("ax", "bend", "bend")])
                self.value[i, j] = scale[:, None] * self.solid[j] / fields(r)
        use = st.p == PN["lockedzag"] if locked else np.ones(n, bool)
        assert np.isfinite(self.value[use]).all() and self.value[use].min() > 0
        np.testing.assert_allclose(
            self.value[use, :, :2, 0].reshape(-1, 4), st.scores["principal"][use], rtol=2e-7
        )
        self.web = self.value[:, :, :, 0].reshape(n, 6)
        self.low = self.value.min(axis=(1, 2, 3))

    def targets(self, l, ref=None, ultra=0.95):
        if l in (0, 4):
            return np.full((2, 3, len(RULES)), 0.0 if l == 0 else ultra)
        return self.value[self.st.loc[ref or CONTROL[l]]]

    def scores(self, l, ref=None):
        t = self.targets(l, ref)
        return self.value / t if l else np.full_like(self.value, np.inf)

    def factor(self, l, ref=None):
        return self.scores(l, ref).min(axis=(1, 2, 3))

    def passes(self, l):
        return self.st.roof & (self.factor(l) >= 1 - 1e-12)

    def weakest(self, l, i):
        if l == 0:
            return np.inf, "none", ""
        ratio = self.value[i] / self.targets(l)
        a, b, c = np.unravel_index(ratio.argmin(), ratio.shape)
        return float(ratio[a, b, c]), RULES[c], DIMS[a * 3 + b]

    def export(self):
        st = self.st
        rows = []
        factor = [self.factor(i) for i in range(1, 5)]
        for i, k in enumerate(st.keys):
            rows.append(
                dict(
                    setting=tag(k),
                    **{lab: self.web[i, j] for j, lab in enumerate(DIMS)},
                    min_all=self.low[i],
                    **{"ratio_" + lab: x[i] for x, lab in zip(factor, LEVELS[1:])},
                )
            )
        writecsv(OUT / "opening_pairs.csv", rows)
        comparisons = []
        for axis in [*range(6), 6]:
            for level in [3] if axis == 6 else [1, 2, 3, 4]:
                values = self.web[:, axis] if axis < 6 else factor[2]
                goal = self.targets(level).reshape(6, -1)[axis, 0] if axis < 6 else 1.0
                for j in (axis // 3,) if axis < 6 else (0, 1):
                    roof = st.roof2[:, j] if axis < 6 else st.roof
                    for pattern in LABELS:
                        subset = np.flatnonzero((st.p == PN[pattern]) & roof)
                        for w in range(9):
                            ids = subset[st.w[subset] == w] if w else subset
                            comparisons.append(
                                dict(
                                    axis=DIMS[axis] if axis < 6 else "relative_high_36",
                                    level=LEVELS[level],
                                    target=goal,
                                    time_beam=SHAPES[j],
                                    pattern=pattern,
                                    walls=w,
                                    **match(st, ids, values, goal, j, axis < 6),
                                )
                            )
        writecsv(OUT / "opening_matches.csv", comparisons)
        return self


def resistant_post(st, op, l, rules, anchor=None):
    """Tighten light duty by requiring bending as well. Keep all three opening checks."""
    mask = st.roof.copy()
    if l == 0:
        return mask
    mask &= op.factor(l, anchor) >= 1 - 1e-12
    for crit in rules:
        target = st.scores[crit][st.loc[anchor or CONTROL[l]]] if l < 4 else np.full(4, 0.95)
        mask &= (st.scores[crit] + 1e-12 >= target).all(axis=1)
    return mask


def sensitivity(st, op):
    from guard import POST

    data = []
    for l, lab in enumerate(LEVELS):
        rows = [
            ("all_opening", op.passes(l)),
            ("all_opening_and_post", resistant_post(st, op, l, POST)),
        ]
        if l > 0:
            q = op.scores(l)
            for p, name in enumerate(RULES):
                rows.append((name, st.roof & (q[:, :, :, p] >= 1 - 1e-12).all(axis=(1, 2))))
            for j, name in enumerate(AXES):
                rows.append((name, st.roof & (q[:, :, j, :] >= 1 - 1e-12).all(axis=(1, 2))))
            if l == 3:
                for w in range(1, 9):
                    ref = (w, 100, "hilbertcurve")
                    rows.append((f"anchor_{w}", resistant_post(st, op, l, POST, ref)))
                    rows.append((f"walls_{w}", resistant_post(st, op, l, POST) & (st.w == w)))
            if l == 4:
                max_value = np.max(op.low[st.roof])
                rows.append(("highest_opening_floor", st.roof & (op.low >= max_value - 1.0e-12)))
        for test, mask in rows:
            ranked = st.order(mask, front=False)
            info = dict(level=lab, scenario=test, eligible=int(mask.sum()))
            if ranked:
                i, sc, _ = ranked[0]
                info.update(
                    **st.record(i),
                    cost_excess=sc,
                    min_opening=op.low[i],
                    **{"p99_" + a: op.web[i, j] for j, a in enumerate(DIMS)},
                )
            data.append(info)
    writecsv(OUT / "opening_sensitivity.csv", data)
    return data


if __name__ == "__main__":
    st = load_study()
    op = Opening(st).export()
    sensitivity(st, op)
    print("Opening comparisons", st.n)
