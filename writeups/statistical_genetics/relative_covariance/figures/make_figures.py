"""Generate the path diagrams for `relative_covariance.tex`, and check the tables against them.

    python figures/make_figures.py          # regenerate the .tikz files, run the checks
    python figures/make_figures.py --check  # checks only, touch nothing

Each figure is emitted as a bare `tikzpicture` for `\\input`, using pathMgr
(https://github.com/nunixnunix04/pathMgr; local checkout at ~/alkes_nuno/pathMgr).

The covariance tables in the writeup are typeset by hand, because their *structure* is the point
being made and a generated table cannot carry it. So every entry in them is asserted here against
what pathMgr's RAM engine actually returns: if a hand-typed entry drifts, this script fails.
"""

from __future__ import annotations

import argparse
import collections
import math
import re
import sys
from pathlib import Path

import sympy as sp

import pathmgr as pm
from pathmgr.render import DiagramStyle, Layout, to_tikz
from pathmgr.render.diagnostics import diagnose

HERE = Path(__file__).resolve().parent

# ----------------------------------------------------------------------------------------------
# Figure 1: one mated pair at generation 0, trait built from two causal variants.
# Nothing about the assortment is specified except the single co-path on the phenotypes; every
# covariance in the table below is *derived* from it.
# ----------------------------------------------------------------------------------------------

# The exogenous nodes are the HAPLOID alleles, not the diploid genotypes. Var[z] = 1/2 is fixed
# by the standardization and by allele frequencies not moving, so it is the same in every
# generation; Var[x] = 1 + alpha is not, and would have to be re-derived each time. Putting the
# fixed quantity at the bottom of the model is what keeps the diagram reusable downstream.
_ALLELES = [(who, origin, k) for who in "mp" for origin in ("mat", "pat") for k in (1, 2)]


def _z(who: str, origin: str, k: int) -> str:
    return f"z_{origin}_{who}{k}"


MATED_PAIR_2V = "\n".join(
    [
        "latent: g_m, e_m, g_p, e_p",
        "latent: " + ", ".join(_z(*a) for a in _ALLELES),
        "positive: V_E",
        "real: beta_1, beta_2",
        *[
            f"label: {_z(who, o, k)} = $z^{{({o[0]})}}_{{{who},{k}}}$"
            for who, o, k in _ALLELES
        ],
        *[f"label: x_{who}{k} = $x_{{{who},{k}}}$" for who in "mp" for k in (1, 2)],
        *[f"label: {v}_{who} = ${v}_{who}$" for who in "mp" for v in "gey"],
        # a genotype is the sum of the two alleles behind it -- unit coefficients, no free
        # parameter, and no variance of its own
        *[
            f"x_{who}{k} ~ {_z(who, 'mat', k)} + {_z(who, 'pat', k)}"
            for who in "mp"
            for k in (1, 2)
        ],
        "g_m ~ beta_1*x_m1 + beta_2*x_m2",
        "g_p ~ beta_1*x_p1 + beta_2*x_p2",
        "y_m ~ g_m + e_m",
        "y_p ~ g_p + e_p",
        *[f"{_z(*a)} ~~ 1/2*{_z(*a)}" for a in _ALLELES],
        "e_m ~~ V_E*e_m",
        "e_p ~~ V_E*e_p",
        "y_m -- [rho_y]*y_p",
    ]
)

# Two variants side by side per individual, alleles on the top row. Kept under ~14.5cm wide so it
# fits the a4/1in textwidth without scaling.
def _person_layout(who: str, dx: float) -> dict[str, tuple[float, float]]:
    return {
        _z(who, "mat", 1): (dx + 0.0, 4.6), _z(who, "pat", 1): (dx + 1.6, 4.6),
        f"x_{who}1": (dx + 0.8, 3.0),
        _z(who, "mat", 2): (dx + 3.4, 4.6), _z(who, "pat", 2): (dx + 5.0, 4.6),
        f"x_{who}2": (dx + 4.2, 3.0),
        f"e_{who}": (dx + 0.0, 1.5), f"g_{who}": (dx + 2.5, 1.5),
        f"y_{who}": (dx + 2.5, 0.0),
    }


MATED_PAIR_2V_LAYOUT = Layout({**_person_layout("m", 0.0), **_person_layout("p", 8.0)})


def mated_pair_2v() -> pm.Model:
    return pm.from_text(MATED_PAIR_2V, name="mated pair, two causal variants, allele level")


# ----------------------------------------------------------------------------------------------
# Figure 3: the REDUCED diagram. The base population is gone; what it left behind is carried by
# bidirected edges among each generation-1 individual's own alleles, per eq:reduction. Two such
# individuals mate and produce one generation-2 offspring.
# ----------------------------------------------------------------------------------------------

def reduced_pair_offspring() -> pm.Model:
    lines = [
        "latent: g_m, e_m, g_p, e_p, g_o, e_o",
        "latent: " + ", ".join(
            _z(w, o, k) for w in ("m", "p", "o") for o in ("mat", "pat") for k in (1, 2)
        ),
        "positive: V_E",
        "real: beta_1, beta_2",
        *[
            f"label: {_z(w, o, k)} = $z^{{({o[0]})}}_{{{w},{k}}}$"
            for w in ("m", "p", "o") for o in ("mat", "pat") for k in (1, 2)
        ],
        *[f"label: x_{w}{k} = $x_{{{w},{k}}}$" for w in ("m", "p", "o") for k in (1, 2)],
        *[f"label: {v}_{w} = ${v}_{{{w}}}$" for w in ("m", "p", "o") for v in "gey"],
    ]
    for who in ("m", "p"):
        # generation-1 individuals are now FOUNDERS: allele variance still 1/2 ...
        lines += [f"{_z(who, o, k)} ~~ 1/2*{_z(who, o, k)}" for o in ("mat", "pat") for k in (1, 2)]
        # ... but no longer mutually uncorrelated. eq:reduction, consolidated form: opposite
        # gametes carry beta_k beta_l rho_y / (4 V_P(0)) for EVERY pair of variants, k = l
        # included; same-gamete pairs carry nothing, so no edge is drawn for them.
        for k in (1, 2):
            for lidx in (1, 2):
                lines.append(
                    f"{_z(who, 'mat', k)} ~~ "
                    f"beta_{k}*beta_{lidx}*rho_y/(4*(beta_1**2+beta_2**2+V_E))*{_z(who, 'pat', lidx)}"
                )
    for k in (1, 2):
        for origin, parent in _FROM.items():
            child = _z("o", origin, k)
            lines.append(f"{child} ~ 1/2*{_z(parent, 'mat', k)} + 1/2*{_z(parent, 'pat', k)}")
            # eq:seg-var-a with the transmitting parent's a^(1)_kk, NOT 1/4
            lines.append(
                f"{child} ~~ (1 - beta_{k}**2*rho_y/(2*(beta_1**2+beta_2**2+V_E)))/4*{child}"
            )
    for who in ("m", "p", "o"):
        lines += [f"x_{who}{k} ~ {_z(who, 'mat', k)} + {_z(who, 'pat', k)}" for k in (1, 2)]
        lines.append(f"g_{who} ~ beta_1*x_{who}1 + beta_2*x_{who}2")
        lines.append(f"y_{who} ~ g_{who} + e_{who}")
        lines.append(f"e_{who} ~~ V_E*e_{who}")
    # declared by the CORRELATION, so mu^(1) = rho_y / V_P^(1) is derived from this model's own
    # variances rather than hand-computed -- V_P^(1) is an output here, not an input
    lines.append("y_m -- [rho_y]*y_p")
    return pm.from_text("\n".join(lines), name="reduced: two generation-1 mates, one offspring")


#: Landscape, like Figure 2. Four bidirected edges run among each parent's four alleles, and
#: they carry labels; squeezed into a text-column width that row becomes unreadable, which a
#: node count does not predict and only the render shows. Width is spent on the allele rows and
#: recovered by keeping the vertical rows tight, so the caption still fits the rotated page.
def _reduced_layout():
    out = {}
    for who, dx in (("m", 0.0), ("p", 13.0)):
        a, b, c, d = dx + 0.0, dx + 2.2, dx + 5.0, dx + 7.2
        out[_z(who, "mat", 1)] = (a, 6.2); out[_z(who, "pat", 1)] = (b, 6.2)
        out[_z(who, "mat", 2)] = (c, 6.2); out[_z(who, "pat", 2)] = (d, 6.2)
        out[f"x_{who}1"] = ((a + b) / 2, 7.7); out[f"x_{who}2"] = ((c + d) / 2, 7.7)
        out[f"g_{who}"] = (dx + 3.6, 9.1); out[f"e_{who}"] = (dx + 8.2, 9.1)
        out[f"y_{who}"] = (dx + 3.6, 10.5)
    # the child's maternal alleles under the mother, paternal under the father, so the eight
    # transmission edges stay short; the cost is four long z -> x edges into the centre
    out[_z("o", "mat", 1)] = (1.1, 4.0); out[_z("o", "mat", 2)] = (6.1, 4.0)
    out[_z("o", "pat", 1)] = (14.1, 4.0); out[_z("o", "pat", 2)] = (19.1, 4.0)
    out["x_o1"] = (7.6, 2.6); out["x_o2"] = (12.6, 2.6)
    out["g_o"] = (10.1, 1.2); out["e_o"] = (5.6, 1.2)
    out["y_o"] = (10.1, -0.2)
    return Layout(out)


REDUCED_LAYOUT = _reduced_layout()


def reduced_general(n_variants: int) -> pm.Model:
    """The reduced diagram at arbitrary M, for checking the generation-2 allele table."""
    kk = range(1, n_variants + 1)
    V_P0 = "(" + "+".join(f"beta_{k}**2" for k in kk) + "+V_E)"
    lines = [
        "latent: " + ", ".join(
            [f"{v}_{w}" for w in ("m", "p", "o") for v in "ge"]
            + [_z(w, o, k) for w in ("m", "p", "o") for o in ("mat", "pat") for k in kk]
        ),
        "positive: V_E",
        "real: " + ", ".join(f"beta_{k}" for k in kk),
    ]
    for who in ("m", "p"):
        lines += [f"{_z(who, o, k)} ~~ 1/2*{_z(who, o, k)}" for o in ("mat", "pat") for k in kk]
        # eq:reduction: opposite gametes only, every pair of variants
        lines += [
            f"{_z(who, 'mat', k)} ~~ beta_{k}*beta_{lidx}*rho_y/(4*{V_P0})*{_z(who, 'pat', lidx)}"
            for k in kk for lidx in kk
        ]
    for k in kk:
        for origin, parent in _FROM.items():
            child = _z("o", origin, k)
            lines.append(f"{child} ~ 1/2*{_z(parent, 'mat', k)} + 1/2*{_z(parent, 'pat', k)}")
            lines.append(f"{child} ~~ (1 - beta_{k}**2*rho_y/(2*{V_P0}))/4*{child}")
    for who in ("m", "p", "o"):
        lines += [f"x_{who}{k} ~ {_z(who, 'mat', k)} + {_z(who, 'pat', k)}" for k in kk]
        lines.append(f"g_{who} ~ " + " + ".join(f"beta_{k}*x_{who}{k}" for k in kk))
        lines.append(f"y_{who} ~ g_{who} + e_{who}")
        lines.append(f"e_{who} ~~ V_E*e_{who}")
    lines.append("y_m -- [rho_y]*y_p")
    return pm.from_text("\n".join(lines), name=f"reduced, M={n_variants}")


def check_gen2_alleles(n_variants: int = 3) -> int:
    """Assert the generation-2 allele table -- the four allele-pair cases inside one individual.

    Run at M > 2 because the table is stated for general M; the same-gamete entry in particular
    is a sum over the OTHER variants in disguise and a two-variant model barely exercises it.
    """
    model = reduced_general(n_variants)
    assert not [i for i in model.validate() if i.severity == "error"]
    engine = pm.RAMEngine(model)
    kk = range(1, n_variants + 1)
    betas = {k: model.sym(f"beta_{k}") for k in kk}
    V_E, rho_y = model.sym("V_E"), model.sym("rho_y")
    V_A0 = sp.Add(*[b**2 for b in betas.values()])
    V_P0 = V_A0 + V_E
    V_A1 = V_A0 * (1 + rho_y * V_A0 / (2 * V_P0))
    V_P1 = V_A1 + V_E
    ratio = V_A1 / V_A0
    checked = 0

    for k in kk:
        # same variant, same gamete: still exactly 1/2, which is [Constant-freq]
        assert sp.simplify(engine.var(_z("o", "mat", k)) - sp.Rational(1, 2)) == 0
        checked += 1
        for lidx in kk:
            # opposite gametes: ONE expression for every pair of variants, k = l included
            want = betas[k] * betas[lidx] * ratio**2 * rho_y / (4 * V_P1)
            got = engine.cov(_z("o", "mat", k), _z("o", "pat", lidx))
            assert sp.simplify(got - want) == 0, f"u!=v, k={k}, l={lidx}: {sp.simplify(got)}"
            checked += 1
            if lidx == k:
                continue
            # same gamete, different variants: ZERO at generation 1, nonzero now. It is a
            # quarter of the parent's own within-individual disequilibrium, so it lags a
            # generation -- note it carries V_P(0), not V_P(1).
            want_same = betas[k] * betas[lidx] * rho_y / (8 * V_P0)
            for origin in ("mat", "pat"):
                got = engine.cov(_z("o", origin, k), _z("o", origin, lidx))
                assert sp.simplify(got - want_same) == 0, f"u=v, k={k}, l={lidx}"
                checked += 1
    return checked


def check_as_recursion(n_variants: int = 3) -> int:
    """Assert the (a, s) recursion the section is now built on.

    a_kl = Cov[z^(u)_k, z^(v)_l], u != v      s_kl = Cov[z^(u)_k, z^(u)_l], k != l
    with the convention s_kk = 1/2 (the allele variance, held there by the segregation term).

        c_k       = sum_l beta_l (s_kl + a_kl)
        a'_kl     = mu c_k c_l
        s'_kl     = (s_kl + a_kl) / 2
        V_A       = 2 sum_k beta_k c_k,   V_P = V_A + V_E,   mu = rho_y / V_P

    Implemented from the equations as written in the document, then compared against pathMgr's
    generation-1 and generation-2 models. The point is that the recursion is checked against the
    diagrams, not merely against itself.
    """
    kk = list(range(1, n_variants + 1))
    betas = {k: 0.55 - 0.08 * (k - 1) for k in kk}      # deliberately unequal
    V_E, rho_y = 0.83, 0.32
    V_A0 = sum(b * b for b in betas.values())
    assert abs(V_A0 + V_E - 1.0) > 0.1, "keep V_P(0) away from 1 so a factor of V_P cannot hide"

    a = {(k, l): 0.0 for k in kk for l in kk}
    s = {(k, l): (0.5 if k == l else 0.0) for k in kk for l in kk}   # eq:skk

    def advance(a, s):
        c = {k: sum(betas[l] * (s[(k, l)] + a[(k, l)]) for l in kk) for k in kk}   # eq:c-def
        V_A = 2 * sum(betas[k] * c[k] for k in kk)                                 # eq:VA-from-as
        mu = rho_y / (V_A + V_E)
        a2 = {(k, l): mu * c[k] * c[l] for k in kk for l in kk}                    # eq:a-recursion
        s2 = {(k, l): (0.5 if k == l else 0.5 * (s[(k, l)] + a[(k, l)]))           # eq:s-recursion
              for k in kk for l in kk}
        return a2, s2, c, V_A

    checked = 0
    # t = 0 must reproduce the base population
    _, _, c0, V_A_at_0 = advance(a, s)
    assert abs(V_A_at_0 - V_A0) < 1e-12, V_A_at_0
    for k in kk:
        assert abs(c0[k] - betas[k] / 2) < 1e-12, "c^(0)_k should be beta_k / 2"
        checked += 1
    checked += 1

    a1, s1, _, _ = advance(a, s)
    a2, s2, _, _ = advance(a1, s1)

    # closed forms the document prints for generations 1 and 2
    V_P0 = V_A0 + V_E
    V_A1 = V_A0 * (1 + rho_y * V_A0 / (2 * V_P0))
    V_P1 = V_A1 + V_E
    for k in kk:
        for lidx in kk:
            assert abs(a1[(k, lidx)] - betas[k] * betas[lidx] * rho_y / (4 * V_P0)) < 1e-12
            want2 = betas[k] * betas[lidx] * rho_y / (4 * V_P1) * (V_A1 / V_A0) ** 2
            assert abs(a2[(k, lidx)] - want2) < 1e-12, f"a^(2)_{k}{lidx}"
            checked += 2
            if lidx != k:
                assert abs(s1[(k, lidx)]) < 1e-15, "s^(1) must be exactly zero"
                assert abs(s2[(k, lidx)] - betas[k] * betas[lidx] * rho_y / (8 * V_P0)) < 1e-12
                checked += 2

    # ... and against the actual path diagrams, which is the check that matters
    subs = {sp.Symbol(f"beta_{k}", real=True): betas[k] for k in kk}
    subs[sp.Symbol("V_E", positive=True)] = V_E
    subs[sp.Symbol("rho_y", real=True)] = rho_y

    def numeric(expr):
        expr = sp.sympify(expr)
        return float(sp.N(expr.subs({v: subs[v] for v in expr.free_symbols if v in subs})))

    e1 = pm.RAMEngine(pair_offspring_general(n_variants))       # Figure 2's model
    e2 = pm.RAMEngine(reduced_general(n_variants))              # Figure 3's model
    for k in kk:
        for lidx in kk:
            assert abs(numeric(e1.cov(_z("o1", "mat", k), _z("o1", "pat", lidx)))
                       - a1[(k, lidx)]) < 1e-10, f"a^(1) disagrees with Figure 2 at {k},{lidx}"
            assert abs(numeric(e2.cov(_z("o", "mat", k), _z("o", "pat", lidx)))
                       - a2[(k, lidx)]) < 1e-10, f"a^(2) disagrees with Figure 3 at {k},{lidx}"
            checked += 2
            if lidx != k:
                assert abs(numeric(e1.cov(_z("o1", "mat", k), _z("o1", "mat", lidx)))
                           - s1[(k, lidx)]) < 1e-10
                assert abs(numeric(e2.cov(_z("o", "mat", k), _z("o", "mat", lidx)))
                           - s2[(k, lidx)]) < 1e-10
                checked += 2

    # the two claims the section closes on
    prev = a1
    for _ in range(4000):
        a_next, s_next, _, _ = advance(a1, s1)
        a1, s1 = a_next, s_next
    k, lidx = kk[0], kk[-1]
    assert abs(s1[(k, lidx)] / a1[(k, lidx)] - 1.0) < 1e-9, "s and a must converge to each other"
    checked += 1
    return checked


def check_c_recursion(n_variants: int = 4) -> int:
    """Assert the collapsed c recursion, eq:c-recursion, and the two halves it is built from.

        c'_k = (1 + rho_y V_A / V_P) c_k / 2  +  beta_k (1/4 - a_kk / 2)

    SYMBOLIC in an ARBITRARY state (a_kl, s_kl free symbols), not in a state reached by iterating
    from t = 0. That is the claim the document makes -- "no assumption has been made about the
    effect sizes, and it holds for any state whatever" -- and iterating forward from the base
    population could not test it, since every reachable state is already rank-one-ish in beta.
    """
    kk = range(1, n_variants + 1)
    beta = {k: sp.Symbol(f"beta_{k}", real=True) for k in kk}
    rho_y, V_E = sp.symbols("rho_y V_E", positive=True)
    half, quarter = sp.Rational(1, 2), sp.Rational(1, 4)

    # a free symmetric state; s_kk is not a symbol -- it is pinned at 1/2 by eq:skk
    sym = {}
    for k in kk:
        for lidx in kk:
            key = (min(k, lidx), max(k, lidx))
            sym.setdefault(("a",) + key, sp.Symbol(f"a_{key[0]}{key[1]}", real=True))
            if k != lidx:
                sym.setdefault(("s",) + key, sp.Symbol(f"s_{key[0]}{key[1]}", real=True))
    A = lambda k, l: sym[("a", min(k, l), max(k, l))]
    S = lambda k, l: half if k == l else sym[("s", min(k, l), max(k, l))]

    c = {k: sum(beta[l] * (S(k, l) + A(k, l)) for l in kk) for k in kk}     # eq:c-def
    V_A = 2 * sum(beta[k] * c[k] for k in kk)                              # eq:VA-from-as
    mu = rho_y / (V_A + V_E)
    # the document deliberately does NOT name this rho_g in the equilibrium section -- it keeps
    # everything in V_A, V_P and rho_y -- so the checks compare against the expanded ratio.
    inflate = rho_y * V_A / (V_A + V_E)

    a_next = {(k, l): mu * c[k] * c[l] for k in kk for l in kk}            # eq:a-recursion
    s_next = lambda k, l: half if k == l else half * (S(k, l) + A(k, l))   # eq:s-recursion, eq:skk

    checked = 0
    # the two identities eq:c-part-a leans on, checked before the step that uses them
    assert sp.simplify(sum(beta[k] * c[k] for k in kk) - V_A / 2) == 0
    assert sp.simplify(mu * V_A - inflate) == 0
    checked += 2

    for k in kk:
        part_a = sum(beta[l] * a_next[(k, l)] for l in kk)                 # eq:c-part-a
        assert sp.simplify(part_a - half * inflate * c[k]) == 0, f"(i) at k={k}"
        part_s = sum(beta[l] * s_next(k, l) for l in kk)                   # eq:c-part-s
        want_s = half * c[k] + quarter * beta[k] - half * beta[k] * A(k, k)
        assert sp.simplify(part_s - want_s) == 0, f"(ii) at k={k}"
        # eq:c-recursion itself, assembled from eq:c-def one generation on
        c_next = sum(beta[l] * (s_next(k, l) + a_next[(k, l)]) for l in kk)
        want = half * (1 + inflate) * c[k] + quarter * beta[k] - half * beta[k] * A(k, k)
        assert sp.simplify(sp.together(c_next - want)) == 0, f"eq:c-recursion at k={k}"
        checked += 3

    # the readings the prose gives of the result
    for k in kk:
        # the bracket in eq:c-recursion IS eq:seg-var-a, not a new quantity
        seg_var = quarter - half * A(k, k)
        assert sp.simplify(quarter * beta[k] - half * beta[k] * A(k, k)
                           - beta[k] * seg_var) == 0
        checked += 1
    # random mating: rho_y = 0 leaves c_k = beta_k / 2 a fixed point
    assert sp.simplify((half * beta[1] / 2 + quarter * beta[1]) - half * beta[1]) == 0
    # a null variant stays null forever, so causal vs non-causal needs no separate treatment.
    # Checked by iterating the recursion with beta_k = 0 rather than by inspecting it: the
    # claim is about every generation, and c enters a_kl multiplicatively.
    null = {k: (0.0 if k == 1 else 0.4 + 0.1 * k) for k in kk}
    c_num = {k: null[k] / 2 for k in kk}
    for _ in range(50):
        V_A_n = 2 * sum(null[k] * c_num[k] for k in kk)
        rg = 0.4 * V_A_n / (V_A_n + 0.7)
        mu_n = 0.4 / (V_A_n + 0.7)
        c_num = {k: 0.5 * (1 + rg) * c_num[k] + null[k] * (0.25 - 0.5 * mu_n * c_num[k] ** 2)
                 for k in kk}
        assert c_num[1] == 0.0, "a null variant must stay null at every generation"
    assert all(c_num[k] > 0 for k in kk if k != 1), "the others must not be null"
    checked += 2
    return checked


def check_state_readouts(n_variants: int = 4) -> int:
    """Assert the restructured section's central claim: c is the state, the rest are readouts.

    The section is now organized around the claim that (c, a_kk) advances on its own and that
    V_A, V_P, a_kl and s_kl are computed FROM it rather than tracked alongside it. That is a
    claim about the whole trajectory, not about any one equation, so it is checked by running
    the two systems side by side for many generations and comparing every readout.

    Also pins eq:c-def and eq:c-gen1 against the path diagrams, since c is now introduced as a
    covariance in its own right rather than as an abbreviation for a sum.
    """
    kk = list(range(1, n_variants + 1))
    betas = {k: 0.62 - 0.09 * (k - 1) for k in kk}          # deliberately unequal
    V_E, rho_y = 0.71, 0.38
    V_A0 = sum(b * b for b in betas.values())
    V_P0 = V_A0 + V_E
    checked = 0

    # -- eq:c-def and eq:c-gen1 against Figure 2's model ---------------------------------------
    subs = {sp.Symbol(f"beta_{k}", real=True): betas[k] for k in kk}
    subs[sp.Symbol("V_E", positive=True)] = V_E
    subs[sp.Symbol("rho_y", real=True)] = rho_y

    def num(expr):
        expr = sp.sympify(expr)
        return float(sp.N(expr.subs({v: subs[v] for v in expr.free_symbols if v in subs})))

    e1 = pm.RAMEngine(pair_offspring_general(n_variants))
    for k in kk:
        # the base-population parents: c^(0)_k = beta_k / 2  (eq:as-gen0)
        for origin in ("mat", "pat"):
            assert abs(num(e1.cov(_z("m", origin, k), "y_m")) - betas[k] / 2) < 1e-12
            checked += 1
        # their generation-1 offspring: eq:c-gen1, and it must not depend on which gamete
        want = betas[k] / 2 * (1 + rho_y * V_A0 / (2 * V_P0))
        for origin in ("mat", "pat"):
            got = num(e1.cov(_z("o1", origin, k), "y_o1"))
            assert abs(got - want) < 1e-12, f"c^(1)_{k} via {origin}: {got} != {want}"
            checked += 1
        # eq:c-def is an expansion of that same covariance over every variant, not just k
        expand = sum(betas[l] * num(e1.cov(_z("o1", "mat", k), f"x_o1{l}")) for l in kk)
        assert abs(expand - want) < 1e-12, f"eq:c-def expansion at k={k}"
        checked += 1
    # eq:VA-from-as at t = 1, against the diagram's own genetic variance
    V_A1 = num(e1.var("g_o1"))
    assert abs(V_A1 - 2 * sum(betas[k] * betas[k] / 2 * (1 + rho_y * V_A0 / (2 * V_P0))
                              for k in kk)) < 1e-12
    assert abs(V_A1 - V_A0 * (1 + rho_y * V_A0 / (2 * V_P0))) < 1e-12
    checked += 2

    # -- the closure claim, over a long trajectory ---------------------------------------------
    # (A) the full system the section derives: two M x M matrices.
    a = {(k, l): 0.0 for k in kk for l in kk}
    s = {(k, l): (0.5 if k == l else 0.0) for k in kk for l in kk}

    def step_as(a, s):
        c = {k: sum(betas[l] * (s[(k, l)] + a[(k, l)]) for l in kk) for k in kk}   # eq:c-def
        V_A = 2 * sum(betas[k] * c[k] for k in kk)                                 # eq:VA-from-as
        mu = rho_y / (V_A + V_E)
        return ({(k, l): mu * c[k] * c[l] for k in kk for l in kk},                # eq:a-recursion
                {(k, l): (0.5 if k == l else 0.5 * (s[(k, l)] + a[(k, l)]))        # eq:s-recursion
                 for k in kk for l in kk}, c, V_A)

    # (B) the state the section claims is sufficient: c and the diagonal of a. No s at all.
    c_b = {k: betas[k] / 2 for k in kk}
    a_kk = {k: 0.0 for k in kk}

    def step_c(c, a_kk):
        V_A = 2 * sum(betas[k] * c[k] for k in kk)
        V_P = V_A + V_E
        nxt = {k: 0.5 * (1 + rho_y * V_A / V_P) * c[k]                             # eq:c-recursion
               + betas[k] * (0.25 - 0.5 * a_kk[k]) for k in kk}
        return nxt, {k: (rho_y / V_P) * c[k] ** 2 for k in kk}, V_A, V_P

    a_history, c_trace = [], []
    for _ in range(150):
        a_history.append(a)
        c_trace.append(dict(c_b))
        a_n, s_n, c_a, V_A_a = step_as(a, s)
        c_b_n, a_kk_n, V_A_b, V_P_b = step_c(c_b, a_kk)
        # c and V_A agree at every generation
        assert max(abs(c_a[k] - c_b[k]) for k in kk) < 1e-12, "c diverged"
        assert abs(V_A_a - V_A_b) < 1e-12, "V_A diverged"
        # every off-diagonal a_kl is a readout of c, not part of the state
        mu_b = rho_y / V_P_b
        assert max(abs(a_n[(k, l)] - mu_b * c_b[k] * c_b[l])
                   for k in kk for l in kk) < 1e-12, "a_kl is not a readout of c"
        a, s, c_b, a_kk = a_n, s_n, c_b_n, a_kk_n
    checked += 3

    # eq:c-closed: the same trajectory with V_A, V_P and a_kk all substituted away, so that only
    # past c values and (beta, rho_y, V_E) appear. Run as a SEPARATE second-order iteration rather
    # than by rearranging the first, since the document's claim is that this form stands alone.
    def V_A_of(cc):
        return 2 * sum(betas[j] * cc[j] for j in kk)

    c_prev, c_cur = None, {k: betas[k] / 2 for k in kk}
    for t in range(150):
        assert max(abs(c_cur[k] - c_trace[t][k]) for k in kk) < 1e-12, f"eq:c-closed at t={t}"
        drag = ({k: 0.0 for k in kk} if c_prev is None else
                {k: rho_y * betas[k] * c_prev[k] ** 2 / (2 * (V_A_of(c_prev) + V_E)) for k in kk})
        c_prev, c_cur = c_cur, {
            k: 0.5 * (1 + 2 * rho_y * sum(betas[j] * c_cur[j] for j in kk)
                      / (V_A_of(c_cur) + V_E)) * c_cur[k] + 0.25 * betas[k] - drag[k]
            for k in kk}
    checked += 1

    # s as the discounted history of a, the form printed in the readout list. OFF-DIAGONAL only:
    # s_kk is pinned at 1/2 by eq:skk and is not governed by eq:s-recursion, so the unrolling
    # does not apply there -- which is the same k = l exception eq:c-part-s has to correct for.
    for k, lidx in ((1, n_variants), (2, 3)):
        unrolled = sum(0.5 ** (j + 1) * a_history[len(a_history) - 1 - j][(k, lidx)]
                       for j in range(len(a_history)))
        assert abs(s[(k, lidx)] - unrolled) < 1e-12, f"s unrolling at {k},{lidx}"
        checked += 1
    return checked


def check_equilibrium() -> int:
    """Assert the equilibrium section: the exact per-variant quadratic, and what the
    [Uniform-inflation] approximation costs.

    Numeric, and with MIXED-SIGN effects: eq:c-eq claims beta_k enters the denominator only as
    beta_k^2, so c_k inherits its sign from the numerator alone. An all-positive spectrum could
    not test that.
    """
    b = {1: 0.62, 2: -0.44, 3: 0.31, 4: -0.18, 5: 0.09}     # deliberately unequal, mixed signs
    kk = list(b)
    V_E, rho_y = 0.71, 0.38
    V_A0 = sum(v * v for v in b.values())
    V_P0 = V_A0 + V_E
    h0 = V_A0 / V_P0
    checked = 0

    # -- the exact fixed point, reached by iterating eq:c-recursion --------------------------
    c = {k: b[k] / 2 for k in kk}
    a_kk = {k: 0.0 for k in kk}
    for _ in range(6000):
        V_A = 2 * sum(b[j] * c[j] for j in kk)
        V_P = V_A + V_E
        nxt = {k: 0.5 * (1 + rho_y * V_A / V_P) * c[k] + b[k] * (0.25 - 0.5 * a_kk[k])
               for k in kk}
        a_kk = {k: (rho_y / V_P) * c[k] ** 2 for k in kk}
        c = nxt
    V_A = 2 * sum(b[j] * c[j] for j in kk)
    V_P = V_A + V_E
    mu, rho_g = rho_y / V_P, rho_y * V_A / V_P
    u = 1 - rho_g

    # eq:c-eq-quadratic -- the fixed point must satisfy it, at every variant
    for k in kk:
        resid = 2 * mu * b[k] * c[k] ** 2 + 2 * u * c[k] - b[k]
        assert abs(resid) < 1e-12, f"eq:c-eq-quadratic at k={k}: {resid}"
        checked += 1
    # eq:c-eq -- the rationalized positive root, and the sign claim
    for k in kk:
        root = b[k] / (u + math.sqrt(u * u + 2 * mu * b[k] ** 2))
        assert abs(root - c[k]) < 1e-12, f"eq:c-eq at k={k}"
        assert (root > 0) == (b[k] > 0), "c_k must inherit the sign of beta_k"
        checked += 2
    # the rho_y = 0 limit stated under eq:c-eq
    for k in kk:
        assert abs(b[k] / (1 + math.sqrt(1.0)) - b[k] / 2) < 1e-15
        checked += 1
    # Summing eq:c-eq over variants must reproduce V_A. The document no longer prints this
    # implicit form -- the prose says only that the M radicals cannot be gathered -- but the
    # identity is what that claim is about, so it stays checked.
    lhs = 2 * sum(b[k] ** 2 / (u + math.sqrt(u * u + 2 * mu * b[k] ** 2)) for k in kk)
    assert abs(lhs - V_A) < 1e-12, "sum of eq:c-eq over variants"
    checked += 1

    # -- the approximation, and the closed forms it buys -------------------------------------
    # eq:rhog-eq, then eq:VA-eq. Checked against the CLOSED recursion (drop the drag term),
    # which is what the approximation actually corresponds to -- not against the exact fixed
    # point, which it only approximates.
    disc = 1 - 4 * rho_y * h0 * (1 - h0)
    assert disc >= 0, "eq:rhog-eq discriminant must be non-negative"
    rho_g_ap = (1 - math.sqrt(disc)) / (2 * (1 - h0))
    assert abs((1 - h0) * rho_g_ap**2 - rho_g_ap + rho_y * h0) < 1e-14   # eq:rhog-quadratic
    V_A_ap = V_A0 / (1 - rho_g_ap)                                       # eq:VA-eq
    # eq:hsq-eq, in BOTH boxed forms plus the intermediate. These are algebraic rewrites of
    # V_A/(V_A+V_E), so a slip in either would leave the V_A checks green -- each is compared
    # against the ratio directly, not against the other.
    h_direct = V_A_ap / (V_A_ap + V_E)
    box1 = V_A0 / (V_A0 + (1 - rho_g_ap) * V_E)
    mid = h0 / (h0 + (1 - rho_g_ap) * (1 - h0))
    box2 = h0 / (1 - rho_g_ap * (1 - h0))
    for label, val in (("eq:hsq-eq box 1", box1), ("eq:hsq-eq middle", mid),
                       ("eq:hsq-eq box 2", box2)):
        assert abs(val - h_direct) < 1e-14, label
        checked += 1
    # the shortened rho_g route: substituting box 2 into rho_g = rho_y h^2 must give the same
    # quadratic the long route gave, so eq:rhog-eq is unchanged by the shortcut
    assert abs(rho_g_ap - rho_y * box2) < 1e-14, "rho_g = rho_y * eq:hsq-eq box 2"
    assert abs(rho_g_ap - rho_g_ap**2 * (1 - h0) - rho_y * h0) < 1e-14, "eq:rhog-quadratic line 2"
    checked += 2
    V_ap = V_A0
    for _ in range(6000):
        rg = rho_y * V_ap / (V_ap + V_E)
        V_ap = 0.5 * (1 + rg) * V_ap + 0.5 * V_A0
    assert abs(V_ap - V_A_ap) < 1e-9, "eq:VA-eq vs the drag-free recursion"
    # self-consistency: rho_g computed from V_A_ap must reproduce rho_g_ap
    assert abs(rho_y * V_A_ap / (V_A_ap + V_E) - rho_g_ap) < 1e-12
    checked += 4
    # the h0 = 1 degenerate case the text calls out
    assert abs((1 - 1.0) * rho_y**2 - rho_y + rho_y * 1.0) < 1e-15
    # ... and that the discriminant is non-negative across the whole admissible square
    for i in range(51):
        for j in range(51):
            ry, hh = i / 50, j / 50
            assert 1 - 4 * ry * hh * (1 - hh) >= -1e-15
    checked += 2

    # -- eq:VA-eq-exact, step by step -------------------------------------------------------
    # Built from the FULL a and s matrices rather than from the closed forms, so the split into
    # "one rule for every pair" plus a diagonal correction is checked as bookkeeping, not assumed.
    a_s, s_s = {}, {}
    aa = {(k, l): 0.0 for k in kk for l in kk}
    ss = {(k, l): (0.5 if k == l else 0.0) for k in kk for l in kk}
    for _ in range(6000):
        cc = {k: sum(b[l] * (ss[(k, l)] + aa[(k, l)]) for l in kk) for k in kk}
        VA = 2 * sum(b[k] * cc[k] for k in kk)
        m = rho_y / (VA + V_E)
        aa = {(k, l): m * cc[k] * cc[l] for k in kk for l in kk}
        ss = {(k, l): (0.5 if k == l else 0.5 * (ss[(k, l)] + aa[(k, l)])) for k in kk for l in kk}
    cc = {k: sum(b[l] * (ss[(k, l)] + aa[(k, l)]) for l in kk) for k in kk}
    VA = 2 * sum(b[k] * cc[k] for k in kk)
    m, rgx = rho_y / (VA + V_E), rho_y * VA / (VA + V_E)
    cov = lambda k, l: 2 * (ss[(k, l)] + aa[(k, l)])          # eq:x-from-as, from the state

    # the ingredients the derivation names
    assert max(abs(ss[(k, l)] - aa[(k, l)]) for k in kk for l in kk if k != l) < 1e-15
    assert max(abs(cov(k, l) - 4 * aa[(k, l)]) for k in kk for l in kk if k != l) < 1e-15
    assert max(abs(cov(k, k) - (1 + 2 * aa[(k, k)])) for k in kk) < 1e-15
    checked += 3
    # the split, term by term
    total = sum(b[k] * b[l] * cov(k, l) for k in kk for l in kk)
    rule = sum(b[k] * b[l] * 4 * aa[(k, l)] for k in kk for l in kk)
    diag = sum(b[k] ** 2 * ((1 + 2 * aa[(k, k)]) - 4 * aa[(k, k)]) for k in kk)
    assert abs(total - VA) < 1e-12 and abs(rule + diag - total) < 1e-12
    # the square, and its collapse to rho_g V_A
    assert abs(rule - 4 * m * sum(b[k] * cc[k] for k in kk) ** 2) < 1e-12
    assert abs(rule - rgx * VA) < 1e-12
    S_exact = sum(b[k] ** 2 * aa[(k, k)] for k in kk)
    assert abs(diag - (V_A0 - 2 * S_exact)) < 1e-12
    # eq:VA-eq-exact solved
    assert abs(VA - (V_A0 - 2 * S_exact) / (1 - rgx)) < 1e-12
    checked += 5

    # eq:VA-eq-drag and eq:VA-eq-correction: the approximated drag, and that keeping it is a
    # strict improvement on eq:VA-eq -- the point of printing the correction at all.
    drag = rgx / (2 * V_A0 * (1 - rgx)) * sum(v**4 for v in b.values())
    plain = V_A0 / (1 - rgx)
    corrected = plain * (1 - rgx / (2 * (1 - rgx)) * sum(v**4 for v in b.values()) / V_A0**2)
    assert abs(corrected - (V_A0 - drag) / (1 - rgx)) < 1e-12, "eq:VA-eq-correction factoring"
    assert abs(corrected - VA) < abs(plain - VA), "the correction must reduce the error"
    checked += 2

    # eq:Me-def and eq:Me-bound: M_e as defined, its relation to O'Connor's 3M/kappa, and the
    # bound by which [Large-Me] delivers the small per-variant share it is also used for.
    # [Small-effects] no longer exists as a separate box -- the two were merged, and the bound is
    # what licenses using either form, so it is checked rather than trusted.
    M_e = V_A0**2 / sum(v**4 for v in b.values())
    n = len(kk)
    E2, E4 = V_A0 / n, sum(v**4 for v in b.values()) / n
    kappa = E4 / E2**2
    assert abs(M_e - n / kappa) < 1e-12, "M_e == M/kappa"
    assert abs(3 * n / kappa - 3 * M_e) < 1e-12, "O'Connor's 3M/kappa is 3x ours"
    max_share = max(v * v for v in b.values()) / V_A0
    assert max_share <= 1 / math.sqrt(M_e) + 1e-12, "eq:Me-bound"
    assert M_e >= 1 / max_share - 1e-9, "the reverse direction claimed in [Large-Me]"
    # equal effects must give M_e = M exactly, as the text claims
    eq_b = {j: math.sqrt(1.0 / 7) for j in range(1, 8)}
    eq_Me = sum(v * v for v in eq_b.values())**2 / sum(v**4 for v in eq_b.values())
    assert abs(eq_Me - 7) < 1e-12, "M_e = M at equal effects"
    checked += 5

    # [VA-inflation]'s justification: the error written through M_e, and its SIGN
    assert abs(rho_g / (2 * (1 - rho_g)) / M_e
               - rho_g / (2 * (1 - rho_g)) * sum(v**4 for v in b.values()) / V_A0**2) < 1e-14
    assert V_A0 / (1 - rho_g) > V_A, "dropping the term must OVERSTATE V_A, as the box claims"
    checked += 2

    # -- eq:s-eq, eq:a-eq and eq:covx-eq ------------------------------------------------------
    # s == a off-diagonal is EXACT -- it is the fixed point of the linear eq:s-recursion -- and
    # is already asserted above straight off the iterated state. What is added here is the
    # closed form for a, which is only as good as [Uniform-inflation] + [VA-inflation], and the
    # genotype covariance it implies.
    #
    # The boxed collapse is exact GIVEN V_A = V_A0/(1-rho_g), so that algebra is separated out
    # and checked at machine precision; only the numeric comparison against the true fixed
    # point is allowed to carry approximation error.
    mu_ap = rho_g_ap / V_A_ap
    for k in kk:
        for l in kk:
            step = mu_ap * b[k] * b[l] / (4 * (1 - rho_g_ap) ** 2)      # eq:a-eq, line 2
            box = b[k] * b[l] / (4 * V_A0) * rho_g_ap / (1 - rho_g_ap)  # eq:a-eq, boxed
            assert abs(step - box) < 1e-15, f"eq:a-eq algebra at ({k},{l})"
            assert abs(4 * box - b[k] * b[l] / V_A0 * rho_g_ap / (1 - rho_g_ap)) < 1e-15
    checked += 2
    # The t=1 column of tab:as-recursion is the same expression with rho_g^(0) in place of
    # rho_g/(1-rho_g), which is the "geometric series" reading the prose gives it.
    for k in kk:
        for l in kk:
            gen1 = b[k] * b[l] / (4 * V_A0) * (rho_y * h0)
            ratio = rho_g_ap / ((1 - rho_g_ap) * rho_y * h0)
            box = b[k] * b[l] / (4 * V_A0) * rho_g_ap / (1 - rho_g_ap)
            assert abs(gen1 * ratio - box) < 1e-15, f"eq:a-eq vs t=1 at ({k},{l})"
    checked += 1
    # Numeric, against the exact fixed point. These effects are deliberately far from
    # polygenic (M_e is under 3), so the tolerance is the predicted error with slack; the
    # polygenic battery below is where the prediction has to be tight.
    predicted_a = rho_g_ap / (2 * (1 - rho_g_ap) * M_e)
    for k in kk:
        for l in kk:
            if k == l:
                continue
            box = b[k] * b[l] / (4 * V_A0) * rho_g_ap / (1 - rho_g_ap)
            rel = abs(box - aa[(k, l)]) / abs(aa[(k, l)])
            assert rel < 2 * predicted_a, f"eq:a-eq at ({k},{l}): rel {rel:.3e}"
            assert abs(cov(k, l) - 4 * aa[(k, l)]) < 1e-15, "eq:covx-eq is eq:x-from-as with s=a"
    checked += 2

    # The same claims where [Large-Me] actually holds: many variants, so the leading-order
    # error printed under eq:a-eq must not merely bound the truth but MATCH it. A closed form
    # that happened to be wrong by a constant factor would pass the loose bound above and
    # fail here. Signs alternate so that the error's own sign claim is exercised on pairs
    # whose product beta_k beta_l is negative.
    for n_poly, spread, ry_poly, VE_poly in ((60, 0.35, 0.40, 1.0), (90, 0.20, 0.65, 0.5),
                                             (150, 0.80, 0.30, 2.0)):
        bp = {j: (1.0 + spread * math.cos(2.7 * j)) * math.sqrt(1.0 / n_poly)
                 * (1 if j % 3 else -1)
              for j in range(1, n_poly + 1)}
        kp = list(bp)
        VA0p = sum(v * v for v in bp.values())
        Mep = VA0p**2 / sum(v**4 for v in bp.values())
        assert Mep > 40, "the polygenic battery must actually be polygenic"
        # only the diagonal of a feeds the c recursion, so the full matrix is never formed
        cp = {k: bp[k] / 2 for k in kp}
        adg = {k: 0.0 for k in kp}
        for _ in range(4000):
            VAp = 2 * sum(bp[j] * cp[j] for j in kp)
            mp = ry_poly / (VAp + VE_poly)
            nxt = {k: 0.5 * (1 + ry_poly * VAp / (VAp + VE_poly)) * cp[k]
                   + bp[k] * (0.25 - 0.5 * adg[k]) for k in kp}
            adg = {k: mp * cp[k] ** 2 for k in kp}
            cp = nxt
        VAp = 2 * sum(bp[j] * cp[j] for j in kp)
        mp, rgp = ry_poly / (VAp + VE_poly), ry_poly * VAp / (VAp + VE_poly)
        for k, l in ((1, 2), (3, n_poly // 2), (7, n_poly), (2, 2)):
            exact = mp * cp[k] * cp[l]                                   # eq:a-recursion
            box = bp[k] * bp[l] / (4 * VA0p) * rgp / (1 - rgp)           # eq:a-eq
            rel = (box - exact) / exact                                  # signed, not |.|
            pred = (rgp / (2 * (1 - rgp))
                    * ((bp[k] ** 2 + bp[l] ** 2) / VA0p - 1 / Mep))
            assert abs(rel / pred - 1) < 0.05, \
                f"eq:a-eq error {rel:+.3e} vs printed {pred:+.3e} at ({k},{l})"
            # the sign claim: large-effect pairs overstated, small-effect pairs understated
            big = (bp[k] ** 2 + bp[l] ** 2) * Mep > VA0p
            assert (rel > 0) == big, f"eq:a-eq sign at ({k},{l})"
            checked += 2

    # -- the justification's error term -------------------------------------------------------
    # relative error in V_A of order rho_g / (2(1-rho_g) M_e), with M_e the effective count.
    M_e = V_A0**2 / sum(v**4 for v in b.values())
    predicted = rho_g / (2 * (1 - rho_g) * M_e)
    actual = (V_A_ap - V_A) / V_A
    assert actual > 0, "the approximation should overestimate V_A"
    assert 0.5 < actual / predicted < 2.0, f"error term off by {actual / predicted:.2f}x"
    checked += 2
    return checked


def check_g_transmit(n_variants: int = 2) -> int:
    """Assert eq:g-transmit and eq:g-seg-var -- the drop from alleles to genetic values.

    The claim is that g_o = g_m/2 + g_p/2 + eps_o is an EXACT linear model, so the checks take
    the expectation over all 2^M Bernoulli configurations per parent explicitly, with the allele
    second moments (a_kl, s_kl, and the cross-mate covariances) left as free symbols. Iterating
    the recursion to equilibrium would not test this: the independence claims must hold for an
    arbitrary state, and a state reached from t = 0 is a special one.

    M = 2 is enough: every claim is about the independence of coins, and two variants already
    give a same-variant pair, a cross-variant pair, a cross-parent pair and a cross-sib pair.
    The symbolic cost grows like 4^M, so a larger M buys nothing and costs minutes.
    """
    import itertools

    ks = list(range(1, n_variants + 1))
    half = sp.Rational(1, 2)
    zm = {k: sp.Symbol(f"zm{k}") for k in ks}      # mother, maternal gamete
    zp = {k: sp.Symbol(f"zp{k}") for k in ks}      # mother, paternal gamete
    wm = {k: sp.Symbol(f"wm{k}") for k in ks}      # father, maternal gamete
    wp = {k: sp.Symbol(f"wp{k}") for k in ks}
    beta = {k: sp.Symbol(f"beta_{k}", real=True) for k in ks}
    A = {(min(k, l), max(k, l)): sp.Symbol(f"a_{min(k,l)}{max(k,l)}") for k in ks for l in ks}
    S = {(min(k, l), max(k, l)): sp.Symbol(f"s_{min(k,l)}{max(k,l)}")
         for k in ks for l in ks if k != l}
    X = {(k, l): sp.Symbol(f"x_{k}{l}") for k in ks for l in ks}   # cross-mate

    def moment(p1, u1, k, p2, u2, l):
        if p1 != p2:                                   # different individuals
            return X[(k, l)]
        if k == l:
            return half if u1 == u2 else A[(k, k)]
        return S[(min(k, l), max(k, l))] if u1 == u2 else A[(min(k, l), max(k, l))]

    sub = {}
    for k in ks:
        for l in ks:
            for n1, d1, pp1, uu1 in (("zm", zm, 0, "m"), ("zp", zp, 0, "p"),
                                     ("wm", wm, 1, "m"), ("wp", wp, 1, "p")):
                for n2, d2, pp2, uu2 in (("zm", zm, 0, "m"), ("zp", zp, 0, "p"),
                                         ("wm", wm, 1, "m"), ("wp", wp, 1, "p")):
                    sub[d1[k] * d2[l]] = moment(pp1, uu1, k, pp2, uu2, l)
    E = lambda e: sp.expand(e).subs(sub)

    cfgs = list(itertools.product([0, 1], repeat=n_variants))
    epsM = lambda c: {k: (sp.Rational(c[i]) - half) * (zm[k] - zp[k]) for i, k in enumerate(ks)}
    epsP = lambda c: {k: (sp.Rational(c[i]) - half) * (wm[k] - wp[k]) for i, k in enumerate(ks)}
    eps_o = lambda c1, c2: sum(beta[k] * (epsM(c1)[k] + epsP(c2)[k]) for k in ks)
    g_m = sum(beta[k] * (zm[k] + zp[k]) for k in ks)
    g_p = sum(beta[k] * (wm[k] + wp[k]) for k in ks)
    avg2 = lambda f: sum(f(c1, c2) for c1 in cfgs for c2 in cfgs) / len(cfgs) ** 2
    checked = 0

    # the three bulleted properties, in the order the document lists them
    for parent in (g_m, g_p):
        assert sp.expand(avg2(lambda a, b: E(eps_o(a, b) * parent))) == 0
        checked += 1
    for k in ks:                                       # different variants, same parent
        for l in ks:
            if k == l:
                continue
            v = sum(E(epsM(c)[k] * epsM(c)[l]) for c in cfgs) / len(cfgs)
            assert sp.expand(v) == 0, f"cross-variant at {k},{l}"
            checked += 1
    # the two parents, and two sibs (independent coin draws each)
    assert sp.expand(avg2(lambda a, b: E(sum(beta[k]*epsM(a)[k] for k in ks)
                                           * sum(beta[k]*epsP(b)[k] for k in ks)))) == 0
    # two sibs: their coin draws are independent, so E[eps_1 eps_2] = E[eps_1] E[eps_2] and it
    # suffices that each has mean zero. Checked that way rather than by a 2^(4M) double sum.
    mean_eps = avg2(lambda a, b: sp.expand(eps_o(a, b)))
    assert sp.expand(mean_eps) == 0, "each sib's residual must have mean zero"
    checked += 2

    # eq:g-seg-var, and that ONE parent's share is half of it -- the factor that is easy to drop
    var_eps = avg2(lambda a, b: E(eps_o(a, b) ** 2))
    want = sum(beta[k] ** 2 * (half - A[(k, k)]) for k in ks)
    assert sp.expand(var_eps - want) == 0, "eq:g-seg-var"
    one = sum(E(sum(beta[k] * epsM(c)[k] for k in ks) ** 2) for c in cfgs) / len(cfgs)
    assert sp.expand(2 * one - want) == 0, "each parent contributes exactly half"
    checked += 2

    # eq:g-transmit itself: g_o built from eq:transmit must equal the boxed decomposition
    for c1 in cfgs[:2]:
        for c2 in cfgs[:2]:
            z_om = {k: sp.Rational(c1[i]) * zm[k] + (1 - sp.Rational(c1[i])) * zp[k]
                    for i, k in enumerate(ks)}
            z_op = {k: sp.Rational(c2[i]) * wm[k] + (1 - sp.Rational(c2[i])) * wp[k]
                    for i, k in enumerate(ks)}
            g_o = sum(beta[k] * (z_om[k] + z_op[k]) for k in ks)
            assert sp.expand(g_o - (g_m / 2 + g_p / 2 + eps_o(c1, c2))) == 0
            checked += 1
    return checked


def check_reduced_figure() -> int:
    """The reduced diagram must reproduce what the full three-generation pedigree gives."""
    model = reduced_pair_offspring()
    assert not [i for i in model.validate() if i.severity == "error"]
    engine = pm.RAMEngine(model)
    b1, b2, V_E, rho_y = (model.sym(s) for s in ("beta_1", "beta_2", "V_E", "rho_y"))
    betas = {1: b1, 2: b2}
    V_A0 = b1**2 + b2**2
    V_P0 = V_A0 + V_E
    checked = 0
    # generation-1 individuals: alleles still variance 1/2, genotypes now inflated by alpha^(1)
    for who in ("m", "p"):
        for k in (1, 2):
            assert engine.var(_z(who, "mat", k)) == sp.Rational(1, 2)
            alpha1 = betas[k] ** 2 * rho_y / (2 * V_P0)
            assert sp.simplify(engine.var(f"x_{who}{k}") - (1 + alpha1)) == 0
            checked += 2
    # V_A(1) must come out right, which is what the cross-variant edges buy
    V_A1 = V_A0 * (1 + rho_y * V_A0 / (2 * V_P0))
    assert sp.simplify(engine.var("g_m") - V_A1) == 0, engine.var("g_m")
    # [Uniform-inflation] at t = 1, exactly
    for k in (1, 2):
        assert sp.simplify(engine.cov(f"x_m{k}", "y_m") - betas[k] * V_A1 / V_A0) == 0
        checked += 1
    # the generation-2 offspring: alleles STILL variance 1/2 (the (1-alpha)/4 residual), and
    # alpha^(2) matching eq:alpha-recursion-VA
    V_P1 = V_A1 + V_E
    for k in (1, 2):
        assert sp.simplify(engine.var(_z("o", "mat", k)) - sp.Rational(1, 2)) == 0
        want = rho_y * betas[k] ** 2 * (V_A1 / V_A0) ** 2 / (2 * V_P1)
        got = 2 * engine.cov(_z("o", "mat", k), _z("o", "pat", k))
        assert sp.simplify(got - want) == 0, f"alpha^(2)_{k}: {sp.simplify(got)}"
        checked += 2

    # eq:VA-from-as and eq:hsq-t at t = 1, in BOTH forms the document prints: the ratio of
    # variance components, and the same thing written out in betas and c's.
    c1 = {k: engine.cov(_z("m", "mat", k), "y_m") for k in (1, 2)}
    from_c = 2 * sum(betas[k] * c1[k] for k in (1, 2))
    assert sp.simplify(from_c - V_A1) == 0, "eq:VA-from-as boxed form at t = 1"
    assert sp.simplify(V_A1 / V_P1 - from_c / (from_c + V_E)) == 0, "eq:hsq-t in betas and c's"
    checked += 2

    # eq:rhog-t at t = 1, derived rather than assumed: the document builds it from the co-path
    # rule plus Cov[g_i, y_i] = V_A, at general t. This checks it at the first generation where
    # V_A and V_P have actually moved, so it is not vacuous, and in every form printed.
    # both mates have genetic variance V_A^(t), which is the step that turns the correlation's
    # sqrt(Var Var) denominator into a plain V_A^(t) -- asserted rather than left to sympy, which
    # will not reduce sqrt(V_A^2) without a positivity assumption on the symbols.
    assert sp.simplify(engine.var("g_m") - V_A1) == 0
    assert sp.simplify(engine.var("g_p") - V_A1) == 0
    rho_g1 = engine.cov("g_m", "g_p") / V_A1
    assert sp.simplify(rho_g1 - (rho_y / V_P1) * V_A1) == 0, "rho_g = mu V_A"
    assert sp.simplify(rho_g1 - rho_y * V_A1 / V_P1) == 0, "rho_g = rho_y V_A / V_P"
    assert sp.simplify(rho_g1 - rho_y * (V_A1 / V_P1)) == 0, "rho_g = rho_y h^2"
    # the intermediate the derivation leans on: a genetic value against its own phenotype is V_A
    for who in ("m", "p"):
        assert sp.simplify(engine.cov(f"g_{who}", f"y_{who}") - V_A1) == 0
    checked += 7
    return checked


# ----------------------------------------------------------------------------------------------
# Figure 4: the genetic-value-level diagram. Alleles and genotypes are gone; what is left is
# eq:g-transmit -- two 1/2 edges into each offspring's genetic value and a disturbance carrying
# eq:g-seg-var. Everything is at equilibrium, so V_A and rho_g are the equilibrium values and the
# diagram must reproduce Var[g_o] = V_A on its own.
# ----------------------------------------------------------------------------------------------

#: the equilibrium disturbance on an offspring's genetic value, (1/2) V_A (1 - rho_g), written in
#: the model's own free parameters so that pathMgr derives rho_g rather than being handed it.
_G_SEG = "(V_A*(1 - rho_y*V_A/(V_A+V_E))/2)"


def g_only_pair_offspring() -> pm.Model:
    """Genetic values only. The environment is not drawn as its own node: since e enters only
    through y and is uncorrelated with everything else, it is equivalent -- and smaller -- to
    carry V_E as exogenous variance ON the phenotype. Var[y] = V_A + V_E either way."""
    kids = ("o1", "o2")
    lines = [
        "latent: " + ", ".join(f"g_{w}" for w in ("m", "p") + kids),
        "positive: V_A, V_E",
        "real: rho_y",
        *[f"label: {v}_{w} = ${v}_{w}$" for w in ("m", "p") for v in "gy"],
        *[f"label: {v}_{k} = ${v}_{{{k[0]}_{k[1]}}}$" for k in kids for v in "gy"],
        # founders: the equilibrium genetic variance is exogenous to the diagram
        "g_m ~~ V_A*g_m",
        "g_p ~~ V_A*g_p",
        # eq:g-transmit, twice: each offspring gets 1/2 from each parent plus its own disturbance
        *[f"g_{k} ~ 1/2*g_m + 1/2*g_p" for k in kids],
        *[f"g_{k} ~~ {_G_SEG}*g_{k}" for k in kids],
        # the environment, folded into the phenotype as its own disturbance
        *[f"y_{w} ~ g_{w}" for w in ("m", "p") + kids],
        *[f"y_{w} ~~ V_E*y_{w}" for w in ("m", "p") + kids],
        "y_m -- [rho_y]*y_p",
    ]
    return pm.from_text("\n".join(lines), name="genetic values only, at equilibrium")


# Each phenotype sits directly below its own genetic value, so the four g -> y edges are vertical
# and a reader can read each person as a column. This is the arrangement the figure wants, and it
# was briefly not available: pathMgr used to draw every self-loop ABOVE its node, which put each
# parent's V_A label on the phenotype above it, so the phenotypes had to be offset sideways to get
# out of the way. Loops now choose a free side per node, and the offset is no longer needed.
# Measured on the way back: this layout has no collisions and no ambiguous labels, and it places
# the two offspring disturbances SYMMETRICALLY (loops mirrored at 180/0, each with a leader),
# which the sideways version did not -- there g_o1 sat inline and g_o2 was pushed out.
G_ONLY_LAYOUT = Layout({
    "y_m": (2.0, 5.2), "y_p": (8.0, 5.2),
    "g_m": (2.0, 3.4), "g_p": (8.0, 3.4),
    # the two disturbance labels are wide; this separation is what lets both step out sideways
    "g_o1": (3.3, 1.6), "g_o2": (6.7, 1.6),
    "y_o1": (3.3, 0.0), "y_o2": (6.7, 0.0),
})


def check_g_only_figure() -> int:
    """Assert the genetic-value diagram reproduces the allele-level results at equilibrium.

    The disturbance is written in the model's own parameters, so Var[g_o] = V_A is a real test:
    if eq:g-seg-var had the wrong factor the diagram would not be stationary, and that is exactly
    the error the author's first draft made (one parent's share instead of both).
    """
    model = g_only_pair_offspring()
    assert not [i for i in model.validate() if i.severity == "error"], model.validate()
    e = pm.RAMEngine(model)
    V_A, V_E, rho_y = (model.sym(s) for s in ("V_A", "V_E", "rho_y"))
    V_P = V_A + V_E
    rho_g = rho_y * V_A / V_P
    checked = 0

    # eq:rhog-t, at the genetic-value level
    assert sp.simplify(e.cov("g_m", "g_p") - rho_g * V_A) == 0
    # stationarity: an offspring's genetic variance must come back to V_A
    for k in ("o1", "o2"):
        assert sp.simplify(e.var(f"g_{k}") - V_A) == 0, f"Var[g_{k}]"
        assert sp.simplify(e.var(f"y_{k}") - V_P) == 0
        checked += 2
    # the two first-degree covariances, and that they coincide at the GENETIC level
    for a, b in (("g_o1", "g_o2"), ("g_m", "g_o1"), ("g_p", "g_o1")):
        assert sp.simplify(e.cov(a, b) - V_A * (1 + rho_g) / 2) == 0, f"Cov[{a},{b}]"
        checked += 1
    # ... but NOT at the phenotypic level: parent-offspring carries rho_y, siblings rho_g.
    # This is the asymmetry tab:relatives-gen1 records, and it must survive the reduction.
    assert sp.simplify(e.cov("y_o1", "y_o2") - V_A * (1 + rho_g) / 2) == 0
    assert sp.simplify(e.cov("y_m", "y_o1") - V_A * (1 + rho_y) / 2) == 0
    assert sp.simplify(e.cov("y_m", "y_o1") - e.cov("y_o1", "y_o2")) != 0
    checked += 4

    # Fisher's law, as Eftedal et al. state it: correlations fall by (1+rho_g)/2 per degree.
    # Checked by tracing one extra generation rather than by asserting the closed form.
    h2 = V_A / V_P
    assert sp.simplify(e.cov("y_o1", "y_o2") / V_P - h2 * (1 + rho_g) / 2) == 0
    assert sp.simplify(e.cov("g_m", "g_m") - V_A) == 0
    checked += 2

    # the disturbance string really is eq:g-seg-var. sympify must be given the MODEL's symbols,
    # not fresh ones -- pathMgr declares V_A and V_E positive, and a bare sympify would build
    # unconstrained duplicates that never cancel.
    assert sp.simplify(sp.sympify(_G_SEG, locals={"V_A": V_A, "V_E": V_E, "rho_y": rho_y})
                       - V_A * (1 - rho_g) / 2) == 0
    checked += 1
    return checked


# ----------------------------------------------------------------------------------------------
# v2, fig:ibd-one-gen and tab:ibd-one-gen: founder alleles across one generation.
#
# The nodes are FOUNDER ALLELES (\mathring x in the text): the value of the founder allele each
# allele descends from, IBD alleles sharing a value. The figure is in CORRELATION units -- every
# allele has variance 1 -- because the correlation between two of them given the pedigree is their
# expected IBD state (eq:allele-kinship), so every bidirected edge carries an expected IBD state
# and every check below reads one straight off a covariance.
# The parents are any two mates in the pedigree, NOT founders (Outbred-founders makes founders
# non-inbred and unrelated): inbred (f_m, f_p = \widehat f_m, \widehat f_p) and related to each
# other (one expected IBD state per cross-parent allele pair, k_uv = \widehat\Theta^{(uv)}_{mp}),
# which summarizes their undrawn ancestry. Each offspring allele gets the residual variance of
# eq:founder-resid-var (divided by p_k(1-p_k)) as exogenous variance, which holds its variance at 1.
# ----------------------------------------------------------------------------------------------

_IBD_FROM = {"mat": "m", "pat": "p"}       # the parent an offspring allele is inherited from


def _zh(who: str, origin: str) -> str:
    return f"zh_{origin}_{who}"


def ibd_one_generation() -> pm.Model:
    founders = [_zh(w, o) for w in "mp" for o in ("mat", "pat")]
    kids = [_zh(k, o) for k in "ij" for o in ("mat", "pat")]
    lines = [
        "latent: " + ", ".join(founders + kids),
        "real: f_m, f_p, k_mm, k_mp, k_pm, k_pp",
        *[f"label: {_zh(w, o)} = $\\mathring{{x}}^{{({o[0]})}}_{{{w}k}}$"
          for w in "mpij" for o in ("mat", "pat")],
        *[f"{n} ~~ 1*{n}" for n in founders],
        f"{_zh('m', 'mat')} ~~ f_m*{_zh('m', 'pat')}",
        f"{_zh('p', 'mat')} ~~ f_p*{_zh('p', 'pat')}",
        *[f"{_zh('m', u)} ~~ k_{u[0]}{v[0]}*{_zh('p', v)}"
          for u in ("mat", "pat") for v in ("mat", "pat")],
    ]
    for k in "ij":
        for origin, par in _IBD_FROM.items():
            child = _zh(k, origin)
            # eq:founder-transmit and eq:founder-resid-var
            lines.append(f"{child} ~ 1/2*{_zh(par, 'mat')} + 1/2*{_zh(par, 'pat')}")
            lines.append(f"{child} ~~ (1 - f_{par})/2*{child}")
    return pm.from_text("\n".join(lines), name="founder alleles across one generation")


# Chosen by a sweep over the parent gap, the spacing between parents, the row height, the
# offspring inset and the spacing of each offspring's two alleles, scored by diagnose(): zero
# collisions, zero ambiguous labels, zero crossings, 8.8cm wide. The offspring alleles sit 2.2 apart
# rather than the parents' 2.0 because their loop labels, 1/4(1 - \widehat f), are wider than the
# node gap. Offspring loops are sent straight down; left to the placer, the inner ones lean
# sideways into the transmission edges.
IBD_ONE_GEN_LAYOUT = Layout({
    _zh("m", "mat"): (0.0, 3.0), _zh("m", "pat"): (2.0, 3.0),
    _zh("p", "mat"): (5.5, 3.0), _zh("p", "pat"): (7.5, 3.0),
    _zh("i", "mat"): (0.4, 0.0), _zh("i", "pat"): (2.6, 0.0),
    _zh("j", "mat"): (4.9, 0.0), _zh("j", "pat"): (7.1, 0.0),
})


def ibd_one_generation_style() -> DiagramStyle:
    """Labels in the document's own symbols. Three groups of edges are left unlabelled and named
    by the caption instead: the eight transmission edges (all 1/2), the four founder variances
    (all 1), and the four cross-parent bidirected edges. Labelling those last four was tried:
    four arcs among four collinear nodes put labels over nodes and on the wrong arcs (3 ambiguous,
    3 label-edge collisions at best), and the caption states their values in one clause."""
    overrides = {
        (_zh("m", "mat"), _zh("m", "pat")): r"\widehat{f}_m",
        (_zh("p", "mat"), _zh("p", "pat")): r"\widehat{f}_p",
    }
    for k in "ij":
        for origin, par in _IBD_FROM.items():
            overrides[(_zh(k, origin), _zh(k, origin))] = rf"\tfrac12(1-\widehat{{f}}_{par})"
    founders = [_zh(w, o) for w in "mp" for o in ("mat", "pat")]
    suppressed = (
        {(_zh(par, a), _zh(k, o)) for k in "ij" for o, par in _IBD_FROM.items()
         for a in ("mat", "pat")}
        | {(n, n) for n in founders}
        | {(_zh("m", u), _zh("p", v)) for u in ("mat", "pat") for v in ("mat", "pat")}
    )
    return DiagramStyle(
        show_variances=True,
        show_unit_coefficients=False,
        label_overrides=overrides,
        suppressed_labels=frozenset(suppressed),
        loop_overrides={_zh(k, o): (270.0, IBD_ONE_GEN_LOOSENESS) for k in "ij" for o in ("mat", "pat")},
    )


#: Tighter than pathMgr's default of 6, which drew loops nearly as big as the nodes.
IBD_ONE_GEN_LOOSENESS = 4.0


def ibd_one_generation_tikz(model: pm.Model, style: DiagramStyle) -> str:
    """to_tikz plus two fixes pathMgr has no option for.

    1. The founders' loops have suppressed labels, so pathMgr never places them and emits its
       default looseness; they are tightened here to match the offspring loops.
    2. pathMgr puts a loop's label a fixed clearance past ITS OWN estimate of the arc, and that
       estimate (a quadratic through the arc's ends) falls short of the cubic TikZ actually draws,
       so the label lands on the loop. Attaching the label to the loop path itself, at the apex
       and anchored below it, puts it under the drawn arc whatever its true size.
    Both substitutions are counted, so a change in pathMgr's output fails here, not in the PDF.
    """
    tikz = to_tikz(model, layout=IBD_ONE_GEN_LAYOUT, style=style)
    tikz, n_founder = re.subn(
        r"to\[loop above, looseness=6,",
        f"to[loop above, looseness={IBD_ONE_GEN_LOOSENESS:g},",
        tikz,
    )
    tikz, n_offspring = re.subn(
        r"(\\draw\[pmBidirected[^\n]*?to\[loop, [^\]\n]*\]) (\(zh_\w+\));\n"
        r"  \\node\[pmLabelAt\] at \([^)\n]*\) (\{[^\n]*\});\n",
        r"\1 node[pmLabelAt, pos=0.5, below=1pt] \3 \2;\n",
        tikz,
    )
    assert (n_founder, n_offspring) == (4, 4), (n_founder, n_offspring)
    return tikz


def check_ibd_one_generation() -> int:
    """Assert every entry of tab:ibd-one-gen, eq:founder-resid-var, and the worked sibling chain
    sum, against the diagram. IBD probability = correlation (eq:allele-kinship), and every allele
    has variance 1, so it is the covariance itself."""
    model = ibd_one_generation()
    assert not [i for i in model.validate() if i.severity == "error"], model.validate()
    e = pm.RAMEngine(model)
    f_m, f_p = model.sym("f_m"), model.sym("f_p")
    theta_mp = sum(model.sym(f"k_{u}{v}") for u in "mp" for v in "mp") / 4   # eq:parents-kinship
    half, quarter, eighth = sp.Rational(1, 2), sp.Rational(1, 4), sp.Rational(1, 8)
    ibd = lambda a, b: e.cov(a, b)
    rand = lambda A, B: sum(ibd(a, b) for a in A for b in B) / (len(A) * len(B))
    M = [_zh("m", o) for o in ("mat", "pat")]
    I = [_zh("i", o) for o in ("mat", "pat")]
    J = [_zh("j", o) for o in ("mat", "pat")]
    checked = 0

    # every allele, founder or not, has variance 1 in correlation units; for the offspring this
    # is what the residual variance of eq:founder-resid-var is for
    for k in "ij":
        for o in ("mat", "pat"):
            assert sp.simplify(e.var(_zh(k, o)) - 1) == 0, f"Var[{_zh(k, o)}]"
            checked += 1

    # tab:ibd-one-gen, General column, row by row
    general = [
        (ibd(*M), f_m),
        (rand(M, [_zh("i", "mat")]), half * (1 + f_m)),
        (rand(M, I), quarter * (1 + f_m) + half * theta_mp),
        (ibd(*I), theta_mp),
        (ibd(_zh("i", "mat"), _zh("j", "mat")), half * (1 + f_m)),
        (rand(I, J), quarter + eighth * (f_m + f_p) + half * theta_mp),
    ]
    # the three constrained columns are the General entry with f_m = f_p = 0, theta_mp = 0, or
    # both; asserted by substituting into the DIAGRAM's result, not into the typed formula
    no_kin = {model.sym(f"k_{u}{v}"): 0 for u in "mp" for v in "mp"}
    no_f = {f_m: 0, f_p: 0}
    columns = [
        (no_f, [0, half, quarter + half * theta_mp, theta_mp, half,
                quarter + half * theta_mp]),
        (no_kin, [f_m, half * (1 + f_m), quarter * (1 + f_m), 0, half * (1 + f_m),
                  quarter + eighth * (f_m + f_p)]),
        ({**no_f, **no_kin}, [0, half, quarter, 0, half, quarter]),
    ]
    for got, want in general:
        assert sp.simplify(got - want) == 0, (got, want)
        checked += 1
    for subs, wants in columns:
        for (got, _), want in zip(general, wants):
            assert sp.simplify(got.subs(subs) - want) == 0, (subs, got, want)
            checked += 1
    return checked


# ----------------------------------------------------------------------------------------------
# v2 fig:path-diagram-example (path-analysis appendix): two mates and one offspring in the first
# generation of assortative mating. It shows all three edge types: directed (g -> y, coefficient 1;
# transmission, 1/2), bidirected self-loops (V_A, V_E, and the offspring's segregation residual
# 1/2 V_A), and the co-path between the mates' phenotypes, labeled [rho_y]. The caption's worked
# covariance, Cov[g_o, g_m] = 1/2 V_A + 1/2 rho_y V_A^2 / V_Y, is asserted below.
# ----------------------------------------------------------------------------------------------

def path_diagram_example() -> pm.Model:
    who = ("m", "p", "o")
    lines = [
        "latent: g_m, g_p, g_o",
        "positive: V_A, V_E",
        "real: rho_y",
        *[f"label: {v}_{w} = ${v}_{w}$" for w in who for v in "gy"],
        "g_m ~~ V_A*g_m",
        "g_p ~~ V_A*g_p",
        "g_o ~ 1/2*g_m + 1/2*g_p",
        "g_o ~~ V_A/2*g_o",
        *[f"y_{w} ~ g_{w}" for w in who],
        *[f"y_{w} ~~ V_E*y_{w}" for w in who],
        "y_m -- [rho_y]*y_p",
    ]
    return pm.from_text("\n".join(lines), name="path diagram example")


PATH_DIAGRAM_LAYOUT = Layout({
    "y_m": (2.0, 5.2), "y_p": (8.0, 5.2),
    "g_m": (2.0, 3.4), "g_p": (8.0, 3.4),
    "g_o": (5.0, 1.6), "y_o": (5.0, 0.0),
})


def path_diagram_style(model: pm.Model) -> DiagramStyle:
    V_A = model.sym("V_A")
    return DiagramStyle(show_variances=True, show_unit_coefficients=False,
                        latex_names={V_A / 2: r"\tfrac12 V_A"})


def check_path_diagram_example() -> int:
    model = path_diagram_example()
    assert not [i for i in model.validate() if i.severity == "error"], model.validate()
    e = pm.RAMEngine(model)
    V_A, V_E, rho = (model.sym(x) for x in ("V_A", "V_E", "rho_y"))
    V_Y = V_A + V_E
    checks = [
        (e.var("y_m"), V_Y),
        (e.cov("y_m", "y_p"), rho * V_Y),                              # the co-path's correlation
        (e.cov("g_m", "g_p"), rho * V_A**2 / V_Y),
        (e.cov("g_o", "g_m"), V_A / 2 + rho * V_A**2 / (2 * V_Y)),     # the caption's example
    ]
    for got, want in checks:
        assert sp.simplify(got - want) == 0, (got, want)
    return len(checks)


# ----------------------------------------------------------------------------------------------
# v2 fig:am-pair, tab:am-pair-within and tab:am-pair-between: v1's Figure 1 and Tables 1-2 redone
# in the v2 notation. The exogenous nodes are the CENTERED (unstandardized) alleles x^{(u)}_{ik},
# each with variance p_k(1-p_k) (Constant-freq keeps that fixed across generations), rather than
# v1's standardized z's. Every hand-typed table entry is asserted in check_am_pair.
# ----------------------------------------------------------------------------------------------

_AM_PAIR_ALLELES = [(w, u, k) for w in "mp" for u in "mp" for k in (1, 2)]


def _xa(who: str, u: str, k: int) -> str:
    return f"xa_{u}_{who}{k}"


def am_pair() -> pm.Model:
    lines = [
        "latent: g_m, e_m, g_p, e_p",
        "latent: " + ", ".join(_xa(*a) for a in _AM_PAIR_ALLELES),
        "positive: V_E, p_1, p_2",
        "real: beta_1, beta_2",
        *[f"label: {_xa(w, u, k)} = $x^{{({u})}}_{{{w}{k}}}$" for w, u, k in _AM_PAIR_ALLELES],
        *[f"label: x_{w}{k} = $x_{{{w}{k}}}$" for w in "mp" for k in (1, 2)],
        *[f"label: {v}_{w} = ${v}_{w}$" for w in "mp" for v in "gey"],
        # a genotype is the sum of its two alleles (eq:centered-genotype): unit coefficients, no
        # variance of its own
        *[f"x_{w}{k} ~ {_xa(w, 'm', k)} + {_xa(w, 'p', k)}" for w in "mp" for k in (1, 2)],
        "g_m ~ beta_1*x_m1 + beta_2*x_m2",
        "g_p ~ beta_1*x_p1 + beta_2*x_p2",
        "y_m ~ g_m + e_m",
        "y_p ~ g_p + e_p",
        *[f"{_xa(w, u, k)} ~~ p_{k}*(1 - p_{k})*{_xa(w, u, k)}" for w, u, k in _AM_PAIR_ALLELES],
        "e_m ~~ V_E*e_m",
        "e_p ~~ V_E*e_p",
        "y_m -- [rho_y]*y_p",
    ]
    return pm.from_text("\n".join(lines), name="v2 mated pair, two causal variants, centered alleles")


def _am_pair_person(who: str, dx: float) -> dict[str, tuple[float, float]]:
    return {
        _xa(who, "m", 1): (dx + 0.0, 4.6), _xa(who, "p", 1): (dx + 1.6, 4.6),
        f"x_{who}1": (dx + 0.8, 3.0),
        _xa(who, "m", 2): (dx + 3.4, 4.6), _xa(who, "p", 2): (dx + 5.0, 4.6),
        f"x_{who}2": (dx + 4.2, 3.0),
        f"e_{who}": (dx + 0.0, 1.5), f"g_{who}": (dx + 2.5, 1.5),
        f"y_{who}": (dx + 2.5, 0.0),
    }


AM_PAIR_LAYOUT = Layout({**_am_pair_person("m", 0.0), **_am_pair_person("p", 8.0)})

#: the traced chain, and the closed form the caption ends on
AM_PAIR_CHAIN = (_xa("m", "m", 1), _xa("p", "p", 2))
AM_PAIR_CHAIN_RESULT = r"p_1 q_1\, p_2 q_2\, \beta_1 \beta_2\, \rho_y / \VYo"


def am_pair_tikz() -> str:
    """The figure with AM_PAIR_CHAIN traced on it. Same conventions as v1's Figure 1: every
    coefficient shown (so the reader can multiply along the chain), and the edges off the chain
    faded rather than dropped. pathMgr's simplified product reads (p_1 - 1)(p_2 - 1); it is
    replaced by AM_PAIR_CHAIN_RESULT, which check_am_pair asserts equal to the covariance."""
    model = am_pair()
    p1, p2, b1, b2, V_E = (model.sym(s) for s in ("p_1", "p_2", "beta_1", "beta_2", "V_E"))
    V_Y = sp.expand(2 * p1 * (1 - p1) * b1**2 + 2 * p2 * (1 - p2) * b2**2 + V_E)
    # q_k := 1 - p_k. Written out as p_k(1-p_k), the allele loop labels were too wide for v1's
    # node spacing and ran into each other; p_k q_k fits.
    names = {V_Y: r"\VYo", p1 * (1 - p1): "p_1 q_1", p2 * (1 - p2): "p_2 q_2"}
    style = DiagramStyle(show_variances=True, show_unit_coefficients=True, latex_names=names)
    report = diagnose(model, AM_PAIR_LAYOUT, style, max_width=15.0)
    assert not report.collisions.collisions and not report.collisions.ambiguous, report
    decomposition = pm.WrightTracer(model).trace(*AM_PAIR_CHAIN)
    assert len(decomposition) == 1, f"expected a single chain, got {len(decomposition)}"
    tikz = to_tikz(
        model,
        layout=AM_PAIR_LAYOUT,
        style=style,
        highlight=decomposition.chains[0],
        caption_name=r"\operatorname{Cov}\left[x^{(m)}_{m1}, x^{(p)}_{p2}\right]",
    )
    tikz, n = re.subn(
        r"= \\frac\{\\beta_\{1\} \\beta_\{2\} p_\{1\} p_\{2\} \\rho_\{y\} "
        r"\\left\(p_\{1\} - 1\\right\) \\left\(p_\{2\} - 1\\right\)\}\{\\VYo\}\$\}",
        lambda _: "= " + AM_PAIR_CHAIN_RESULT + "$}",
        tikz,
    )
    assert n == 1, n
    return tikz


def check_am_pair() -> int:
    """Assert tab:am-pair-within and tab:am-pair-between entry by entry, the traced chain, the
    leg rule (eq:leg-rule) and the three highlighted results, against the diagram."""
    model = am_pair()
    assert not [i for i in model.validate() if i.severity == "error"], model.validate()
    e = pm.RAMEngine(model)
    p1, p2, b1, b2, V_E, rho = (
        model.sym(s) for s in ("p_1", "p_2", "beta_1", "beta_2", "V_E", "rho_y")
    )
    H1, H2 = 2 * p1 * (1 - p1), 2 * p2 * (1 - p2)          # Var[x_{i1}], Var[x_{i2}]
    V_A = H1 * b1**2 + H2 * b2**2                           # \VAo, as the caption states it
    V_Y = V_A + V_E                                         # \VYo
    checked = 0

    def eq(got, want, what):
        nonlocal checked
        assert sp.simplify(got - want) == 0, f"{what}: got {sp.factor(got)}, want {want}"
        checked += 1

    # allele variance p_k(1-p_k), in both mates
    for w, u, k in _AM_PAIR_ALLELES:
        eq(e.var(_xa(w, u, k)), p1 * (1 - p1) if k == 1 else p2 * (1 - p2), f"Var[{_xa(w, u, k)}]")

    # tab:am-pair-within, both mates
    cols = ("x_?1", "x_?2", "g_?", "e_?", "y_?")
    within = {
        ("x_?1", "x_?1"): H1, ("x_?1", "x_?2"): 0, ("x_?1", "g_?"): H1 * b1,
        ("x_?1", "e_?"): 0, ("x_?1", "y_?"): H1 * b1,
        ("x_?2", "x_?2"): H2, ("x_?2", "g_?"): H2 * b2, ("x_?2", "e_?"): 0,
        ("x_?2", "y_?"): H2 * b2,
        ("g_?", "g_?"): V_A, ("g_?", "e_?"): 0, ("g_?", "y_?"): V_A,
        ("e_?", "e_?"): V_E, ("e_?", "y_?"): V_E,
        ("y_?", "y_?"): V_Y,
    }
    for w in "mp":
        for (a, b), want in within.items():
            eq(e.cov(a.replace("?", w), b.replace("?", w)), want, f"within {a},{b} ({w})")

    # tab:am-pair-between, all 25 entries: the outer product of the y_? column of the within
    # table, times rho_y / \VYo (eq:leg-rule)
    leg = dict(zip(cols, (H1 * b1, H2 * b2, V_A, V_E, V_Y)))
    for a in cols:
        for b in cols:
            got = e.cov(a.replace("?", "m"), b.replace("?", "p"))
            eq(got, leg[a] * leg[b] * rho / V_Y, f"between {a},{b}")
            # eq:leg-rule, read off the engine's own legs
            eq(got, e.cov(a.replace("?", "m"), "y_m") * rho / V_Y
               * e.cov("y_p", b.replace("?", "p")), f"leg rule {a},{b}")

    # the traced chain and the caption's closed form
    eq(e.cov(*AM_PAIR_CHAIN), p1 * (1 - p1) * p2 * (1 - p2) * b1 * b2 * rho / V_Y, "chain")

    # result 3: rho_g^(0) = rho_y h^2_(0), and its sum-over-variants form
    # (Var[g_m] = Var[g_p] = \VAo is asserted above, so the square root is just \VAo; sympy
    # cannot take it itself, since it does not know p_k < 1)
    eq(e.cov("g_m", "g_p") / V_A, rho * V_A / V_Y, "rho_g")
    betas, Hs = {1: b1, 2: b2}, {1: H1, 2: H2}
    eq(sum(betas[k] * betas[l] * e.cov(f"x_m{k}", f"x_p{l}") for k in (1, 2) for l in (1, 2)),
       V_A**2 * rho / V_Y, "sum over variant pairs")
    # result 1, in the M-variant form the text states
    for k in (1, 2):
        for l in (1, 2):
            eq(e.cov(f"x_m{k}", f"x_p{l}"), Hs[k] * Hs[l] * betas[k] * betas[l] * rho / V_Y,
               f"Cov[x_m{k}, x_p{l}]")
    # result 2, and the environments
    eq(e.cov("e_m", "g_p"), V_A * V_E * rho / V_Y, "Cov[e_m, g_p]")
    eq(e.cov("e_m", "e_p"), V_E**2 * rho / V_Y, "Cov[e_m, e_p]")
    return checked


# ----------------------------------------------------------------------------------------------
# v2 fig:am-offspring and tab:am-relatives-gen1: v1's Figure 2 and Table 3 redone in the v2
# notation, with two variants k and l, as in v1. Parents m, p are generation 0, offspring i, j
# generation 1 (m = m(i) = m(j), as in fig:ibd-one-gen). The two-variant model draws the
# figure; the table and the generation-1 results are stated for general M, so they are checked
# on pair_offspring_v2(M) at M = 3.
# ----------------------------------------------------------------------------------------------

_AMO_WHO = ("m", "p", "i", "j")
_AMO_FROM = {"m": "m", "p": "p"}        # an offspring's u-allele comes from parent u


def _xo(who: str, u: str, k: int | None = None) -> str:
    return f"xo_{u}_{who}" if k is None else f"xo_{u}_{who}{k}"


#: the two variants the figures draw, named as the text names them
_AMV = ("k", "l")


def am_offspring() -> pm.Model:
    """Mated pair (generation 0) and two offspring, variants k and l, centered alleles."""
    alleles = [_xo(w, u, v) for w in _AMO_WHO for u in "mp" for v in _AMV]
    lines = [
        "latent: " + ", ".join([f"{c}_{w}" for w in _AMO_WHO for c in "ge"] + alleles),
        "positive: V_E, p_k, p_l",
        "real: beta_k, beta_l",
        *[f"label: {_xo(w, u, v)} = $x^{{({u})}}_{{{w}{v}}}$"
          for w in _AMO_WHO for u in "mp" for v in _AMV],
        *[f"label: x_{w}{v} = $x_{{{w}{v}}}$" for w in _AMO_WHO for v in _AMV],
        *[f"label: {c}_{w} = ${c}_{w}$" for w in _AMO_WHO for c in "gey"],
    ]
    for w in "mp":
        lines += [f"{_xo(w, u, v)} ~~ p_{v}*(1 - p_{v})*{_xo(w, u, v)}" for u in "mp" for v in _AMV]
    for w in "ij":
        for u, par in _AMO_FROM.items():
            for v in _AMV:
                # eq:allele-transmit-resid, and eq:seg-var-allele with D^(0)_{v/v} = 0
                lines.append(f"{_xo(w, u, v)} ~ 1/2*{_xo(par, 'm', v)} + 1/2*{_xo(par, 'p', v)}")
                lines.append(f"{_xo(w, u, v)} ~~ p_{v}*(1 - p_{v})/2*{_xo(w, u, v)}")
    for w in _AMO_WHO:
        lines += [f"x_{w}{v} ~ {_xo(w, 'm', v)} + {_xo(w, 'p', v)}" for v in _AMV]
        lines += [
            f"g_{w} ~ beta_k*x_{w}k + beta_l*x_{w}l",
            f"y_{w} ~ g_{w} + e_{w}",
            f"e_{w} ~~ V_E*e_{w}",
        ]
    lines.append("y_m -- [rho_y]*y_p")
    return pm.from_text("\n".join(lines), name="v2 mated pair and two offspring, two variants")


# v1's Figure 2 layout (PAIR_OFFSPRING_2V_LAYOUT), with the v2 node names: each parent flows
# upward so the two allele rows face each other across the generation boundary, and a child's
# maternal alleles sit under the mother's, its paternal ones under the father's, i offset left
# and j right. Drawn as a sidewaysfigure, as in v1.
_AMO_PARENT_X = {"m": (0.0, 2.0, 4.6, 6.6), "p": (14.6, 16.6, 19.2, 21.2)}
#: wider than v1's 0.85, which the longer 	frac12 p_k q_k loop labels need: at 0.85 one sibling's
#: loop label sits on the other sibling's allele-to-genotype edge
_AMO_CHILD_OFFSET = {"i": -1.15, "j": 1.15}


def _amo_layout() -> Layout:
    out = {}
    for w, (a, b, c, d) in _AMO_PARENT_X.items():
        mid_k, mid_l = (a + b) / 2, (c + d) / 2
        centre = (mid_k + mid_l) / 2
        out.update({
            _xo(w, "m", "k"): (a, 8.4), _xo(w, "p", "k"): (b, 8.4),
            _xo(w, "m", "l"): (c, 8.4), _xo(w, "p", "l"): (d, 8.4),
            f"x_{w}k": (mid_k, 10.0), f"x_{w}l": (mid_l, 10.0),
            f"g_{w}": (centre, 11.6), f"e_{w}": (centre + 3.6, 11.6), f"y_{w}": (centre, 13.2),
        })
    for w, xs in (("i", (5.2, 8.2)), ("j", (13.0, 16.0))):
        for u, par in _AMO_FROM.items():
            a, b, c, d = _AMO_PARENT_X[par]
            for v, (lo, hi) in (("k", (a, b)), ("l", (c, d))):
                out[_xo(w, u, v)] = ((lo + hi) / 2 + _AMO_CHILD_OFFSET[w], 5.0)
        out[f"x_{w}k"], out[f"x_{w}l"] = (xs[0], 2.6), (xs[1], 2.6)
        centre = (xs[0] + xs[1]) / 2
        out.update({f"g_{w}": (centre, 1.1), f"e_{w}": (centre - 3.4, 1.1),
                    f"y_{w}": (centre, -0.3)})
    return Layout(out)


AM_OFFSPRING_LAYOUT = _amo_layout()


def _pq_names(model: pm.Model) -> dict:
    out = {}
    for v in _AMV:
        p = model.sym(f"p_{v}")
        out[p * (1 - p)] = f"p_{v} q_{v}"
        out[p * (1 - p) / 2] = rf"\tfrac12 p_{v} q_{v}"
    return out


def am_offspring_style(model: pm.Model) -> DiagramStyle:
    # as in v1: the two outermost offspring loops go straight down, which keeps the figure inside
    # the rotated text block
    loops = {_xo("i", "m", "k"): (270.0, 6.0), _xo("j", "p", "l"): (270.0, 6.0)}
    return DiagramStyle(show_variances=True, show_unit_coefficients=False,
                        latex_names=_pq_names(model), loop_overrides=loops)


def am_offspring_tikz() -> str:
    model = am_offspring()
    style = am_offspring_style(model)
    report = diagnose(model, AM_OFFSPRING_LAYOUT, style, max_width=23.0)
    assert not report.collisions.collisions and not report.collisions.ambiguous, report
    return to_tikz(model, layout=AM_OFFSPRING_LAYOUT, style=style)


def pair_offspring_v2(n_variants: int) -> pm.Model:
    """am_offspring at arbitrary M, for checking the generation-1 results and the table."""
    kk = range(1, n_variants + 1)
    alleles = [_xo(w, u, k) for w in _AMO_WHO for u in "mp" for k in kk]
    lines = [
        "latent: " + ", ".join([f"{v}_{w}" for w in _AMO_WHO for v in "ge"] + alleles),
        "positive: V_E, " + ", ".join(f"p_{k}" for k in kk),
        "real: " + ", ".join(f"beta_{k}" for k in kk),
    ]
    for w in "mp":
        lines += [f"{_xo(w, u, k)} ~~ p_{k}*(1 - p_{k})*{_xo(w, u, k)}" for u in "mp" for k in kk]
    for w in "ij":
        for u, par in _AMO_FROM.items():
            for k in kk:
                lines.append(f"{_xo(w, u, k)} ~ 1/2*{_xo(par, 'm', k)} + 1/2*{_xo(par, 'p', k)}")
                lines.append(f"{_xo(w, u, k)} ~~ p_{k}*(1 - p_{k})/2*{_xo(w, u, k)}")
    for w in _AMO_WHO:
        lines += [f"x_{w}{k} ~ {_xo(w, 'm', k)} + {_xo(w, 'p', k)}" for k in kk]
        lines.append(f"g_{w} ~ " + " + ".join(f"beta_{k}*x_{w}{k}" for k in kk))
        lines += [f"y_{w} ~ g_{w} + e_{w}", f"e_{w} ~~ V_E*e_{w}"]
    lines.append("y_m -- [rho_y]*y_p")
    return pm.from_text("\n".join(lines), name=f"v2 pair + 2 offspring, M={n_variants}")


def check_am_offspring(n_variants: int = 3) -> int:
    """Assert Section 3.2.3: eq:D-gen1 (and its four-chain derivation), eq:gamma-gen1, every
    entry of tab:am-relatives-gen1, and the parent-offspring phenotype decomposition."""
    small = am_offspring()
    assert not [i for i in small.validate() if i.severity == "error"], small.validate()
    model = pair_offspring_v2(n_variants)
    e = pm.RAMEngine(model)
    kk = range(1, n_variants + 1)
    b = {k: model.sym(f"beta_{k}") for k in kk}
    pq = {k: model.sym(f"p_{k}") * (1 - model.sym(f"p_{k}")) for k in kk}
    V_E, rho = model.sym("V_E"), model.sym("rho_y")
    V_A = sum(2 * pq[k] * b[k] ** 2 for k in kk)
    V_Y = V_A + V_E
    rg = rho * V_A / V_Y
    checked = 0

    def eq(got, want, what):
        nonlocal checked
        assert sp.simplify(got - want) == 0, f"{what}: got {sp.factor(got)}, want {sp.factor(want)}"
        checked += 1

    for k in kk:
        for u in "mp":
            eq(e.var(_xo("i", u, k)), pq[k], f"Var[x^({u})_ik]")       # Constant-freq holds
        for l in kk:
            # eq:D-gen1, both forms
            got = e.cov(_xo("i", "m", k), _xo("i", "p", l))
            eq(got, pq[k] * pq[l] * b[k] * b[l] * rho / V_Y, f"D(1)_{k}/{l}")
            eq(got, pq[k] * b[k] * pq[l] * b[l] * rg / V_A, f"D(1)_{k}/{l} via rho_g")
            if l != k:
                for u in "mp":
                    eq(e.cov(_xo("i", u, k), _xo("i", u, l)), 0, f"D(1)_{k}{l}")
            # the four chains of the text, each p_k q_k p_l q_l b_k b_l rho_y / (4 V_Y)
            d = pm.WrightTracer(model).trace(_xo("i", "m", k), _xo("i", "p", l))
            assert len(d) == 4, f"text says four chains, tracer found {len(d)}"
            for chain in d:
                eq(chain.contribution, pq[k] * pq[l] * b[k] * b[l] * rho / (4 * V_Y), "chain")
        # eq:gamma-gen1
        eq(e.cov(_xo("i", "m", k), "y_i") / pq[k], b[k] * (1 + rg / 2), f"gamma(1)_{k}")

    # tab:am-relatives-gen1. Columns: self (i,i), full siblings (i,j), parent-offspring (m,i)
    for k in kk:
        kk_rand = 2 * (pq[k] * b[k]) ** 2 * rg / V_A
        eq(e.var(f"x_i{k}"), 2 * pq[k] + kk_rand, "self, k=l")
        eq(e.cov(f"x_i{k}", f"x_j{k}"), pq[k] + kk_rand, "sibs, k=l")
        eq(e.cov(f"x_m{k}", f"x_i{k}"), pq[k] + kk_rand, "PO, k=l")
        for l in kk:
            if l == k:
                continue
            want = 2 * pq[k] * b[k] * pq[l] * b[l] * rg / V_A
            eq(e.cov(f"x_i{k}", f"x_i{l}"), want, "self, k!=l")
            eq(e.cov(f"x_i{k}", f"x_j{l}"), want, "sibs, k!=l")
            eq(e.cov(f"x_m{k}", f"x_i{l}"), want, "PO, k!=l")
    eq(e.var("g_i"), V_A * (1 + rg / 2), "self, g")
    eq(e.cov("g_i", "g_j"), V_A * (1 + rg) / 2, "sibs, g")
    eq(e.cov("g_m", "g_i"), V_A * (1 + rg) / 2, "PO, g")
    eq(e.var("y_i"), V_A * (1 + rg / 2) + V_E, "self, y")
    eq(e.cov("y_i", "y_j"), V_A * (1 + rg) / 2, "sibs, y")
    eq(e.cov("y_m", "y_i"), V_A * (1 + rho) / 2, "PO, y")
    # the closing decomposition: the parent-offspring excess is Cov[e_m, g_i]
    eq(e.cov("g_m", "g_i"), V_A / 2 + rho * V_A**2 / (2 * V_Y), "Cov[g_m, g_i]")
    eq(e.cov("e_m", "g_i"), rho * V_A * V_E / (2 * V_Y), "Cov[e_m, g_i]")
    # V_A^(1) through the general formula, eq:VA-from-gamma
    eq(sum(2 * pq[k] * b[k] * e.cov(_xo("i", "m", k), "y_i") / pq[k] for k in kk),
       e.var("g_i"), "VA(1) from gamma")
    return checked


# ----------------------------------------------------------------------------------------------
# v2 fig:am-reduced: v1's Figure 3 in the v2 notation, variants k and l. Two generation-1 mates,
# whose alleles carry the non-gametic disequilibrium D^(1)_{k/l} of eq:D-gen1 across their two
# gametes (free symbols D_kk, D_kl, D_ll here) and nothing within a gamete (D^(1)_{kl} = 0), and
# their generation-2 offspring i, whose alleles carry the segregation variance
# 1/2(p_v q_v - D^(1)_{v/v}) of eq:seg-var-allele.
# ----------------------------------------------------------------------------------------------

#: the non-gametic disequilibrium symbol joining x^(m)_{w v1} and x^(p)_{w v2}
_AMR_D = {("k", "k"): "D_kk", ("k", "l"): "D_kl", ("l", "k"): "D_kl", ("l", "l"): "D_ll"}


def am_reduced() -> pm.Model:
    who = ("m", "p", "i")
    alleles = [_xo(w, u, v) for w in who for u in "mp" for v in _AMV]
    lines = [
        "latent: " + ", ".join([f"{c}_{w}" for w in who for c in "ge"] + alleles),
        "positive: V_E, p_k, p_l",
        "real: beta_k, beta_l, D_kk, D_kl, D_ll",
        *[f"label: {_xo(w, u, v)} = $x^{{({u})}}_{{{w}{v}}}$"
          for w in who for u in "mp" for v in _AMV],
        *[f"label: x_{w}{v} = $x_{{{w}{v}}}$" for w in who for v in _AMV],
        *[f"label: {c}_{w} = ${c}_{w}$" for w in who for c in "gey"],
    ]
    for w in "mp":
        lines += [f"{_xo(w, u, v)} ~~ p_{v}*(1 - p_{v})*{_xo(w, u, v)}" for u in "mp" for v in _AMV]
        lines += [f"{_xo(w, 'm', v1)} ~~ {_AMR_D[(v1, v2)]}*{_xo(w, 'p', v2)}"
                  for v1 in _AMV for v2 in _AMV]
    for u, par in _AMO_FROM.items():
        for v in _AMV:
            lines.append(f"{_xo('i', u, v)} ~ 1/2*{_xo(par, 'm', v)} + 1/2*{_xo(par, 'p', v)}")
            lines.append(f"{_xo('i', u, v)} ~~ (p_{v}*(1 - p_{v}) - D_{v}{v})/2*{_xo('i', u, v)}")
    for w in who:
        lines += [f"x_{w}{v} ~ {_xo(w, 'm', v)} + {_xo(w, 'p', v)}" for v in _AMV]
        lines += [
            f"g_{w} ~ beta_k*x_{w}k + beta_l*x_{w}l",
            f"y_{w} ~ g_{w} + e_{w}",
            f"e_{w} ~~ V_E*e_{w}",
        ]
    lines.append("y_m -- [rho_y]*y_p")
    return pm.from_text("\n".join(lines), name="v2 reduced: generation-1 mates, one offspring")


# v1's Figure 3 layout (REDUCED_LAYOUT) with the v2 node names. Sidewaysfigure, as in v1. Each
# parent's two variants sit 0.6 further apart than in v1: at v1's spacing the inner alleles'
# p_v q_v loop labels either land on the (unlabeled) D edges or, forced aside, on the edges below.
def _amr_layout() -> Layout:
    out = {}
    for w, dx in (("m", 0.0), ("p", 13.6)):
        a, b, c, d = dx + 0.0, dx + 2.2, dx + 5.6, dx + 7.8
        out.update({
            _xo(w, "m", "k"): (a, 6.2), _xo(w, "p", "k"): (b, 6.2),
            _xo(w, "m", "l"): (c, 6.2), _xo(w, "p", "l"): (d, 6.2),
            f"x_{w}k": ((a + b) / 2, 7.7), f"x_{w}l": ((c + d) / 2, 7.7),
            f"g_{w}": (dx + 3.9, 9.1), f"e_{w}": (dx + 8.8, 9.1), f"y_{w}": (dx + 3.9, 10.5),
        })
    out.update({
        _xo("i", "m", "k"): (1.1, 4.0), _xo("i", "m", "l"): (6.1, 4.0),
        _xo("i", "p", "k"): (14.1, 4.0), _xo("i", "p", "l"): (19.1, 4.0),
        # 0.8 lower than v1, so the long allele-to-genotype edges pass clear of the inner
        # offspring alleles' loop labels
        "x_ik": (7.6, 1.8), "x_il": (12.6, 1.8),
        "g_i": (10.1, 0.4), "e_i": (5.6, 0.4), "y_i": (10.1, -1.0),
    })
    return Layout(out)


AM_REDUCED_LAYOUT = _amr_layout()

#: the parents' D^(1)_{v1/v2} edges, whose labels v1 found cannot all be attributed to the right
#: edge (four bidirected edges among four collinear nodes have overlapping midpoints)
_AMR_D_EDGES = frozenset((_xo(w, "m", v1), _xo(w, "p", v2))
                         for w in "mp" for v1 in _AMV for v2 in _AMV)


def am_reduced_style(model: pm.Model, label_d: bool = False) -> DiagramStyle:
    overrides = {}
    for v in _AMV:
        for u in "mp":
            overrides[(_xo("i", u, v), _xo("i", u, v))] = (
                rf"\tfrac12\big(p_{v} q_{v} - D^{{(1)}}_{{{v}/{v}}}\big)")
    if label_d:
        for w in "mp":
            for v1 in _AMV:
                for v2 in _AMV:
                    overrides[(_xo(w, "m", v1), _xo(w, "p", v2))] = rf"D^{{(1)}}_{{{v1}/{v2}}}"
    return DiagramStyle(show_variances=True, show_unit_coefficients=False,
                        latex_names=_pq_names(model), label_overrides=overrides,
                        suppressed_labels=frozenset() if label_d else _AMR_D_EDGES)


def am_reduced_tikz() -> str:
    model = am_reduced()
    style = am_reduced_style(model)
    report = diagnose(model, AM_REDUCED_LAYOUT, style, max_width=23.0)
    assert not report.collisions.collisions and not report.collisions.ambiguous, report
    return to_tikz(model, layout=AM_REDUCED_LAYOUT, style=style)


def check_am_compounding(n_variants: int = 2) -> int:
    """Assert Section 3.2.4's recursions one generation on, from a reduced model whose
    generation-1 parents carry exactly the eq:D-gen1 state (no gametic, all non-gametic):
    eq:D-nongametic-recursion, eq:D-gametic-recursion, eq:gamma-recursion, and the figure's
    claim that segregation keeps the offspring allele variance at p_k q_k for any D."""
    small = am_reduced()
    assert not [i for i in small.validate() if i.severity == "error"], small.validate()
    es = pm.RAMEngine(small)
    checked = 0
    for v in _AMV:
        pv = small.sym(f"p_{v}")
        for u in "mp":
            assert sp.simplify(es.var(_xo("i", u, v)) - pv * (1 - pv)) == 0
            checked += 1
    # the figure's own D^(1)_{k/l} edge turns into gametic disequilibrium D^(2)_{kl} = D_kl / 2
    for u in "mp":
        assert sp.simplify(es.cov(_xo("i", u, "k"), _xo("i", u, "l")) - small.sym("D_kl") / 2) == 0
        checked += 1

    kk = range(1, n_variants + 1)
    who = ("m", "p", "i")
    syms = {}
    lines = [
        "latent: " + ", ".join([f"{v}_{w}" for w in who for v in "ge"]
                               + [_xo(w, u, k) for w in who for u in "mp" for k in kk]),
        "positive: V_E, " + ", ".join(f"p_{k}" for k in kk),
        "real: " + ", ".join(f"beta_{k}" for k in kk),
    ]
    # generation-1 state, eq:D-gen1, written out in the model's own symbols
    VA0 = " + ".join(f"2*p_{k}*(1-p_{k})*beta_{k}**2" for k in kk)
    D1 = lambda k, l: (f"p_{k}*(1-p_{k})*p_{l}*(1-p_{l})*beta_{k}*beta_{l}*rho_y/({VA0} + V_E)")
    for w in "mp":
        lines += [f"{_xo(w, u, k)} ~~ p_{k}*(1 - p_{k})*{_xo(w, u, k)}" for u in "mp" for k in kk]
        lines += [f"{_xo(w, 'm', k)} ~~ {D1(k, l)}*{_xo(w, 'p', l)}" for k in kk for l in kk]
    for u, par in _AMO_FROM.items():
        for k in kk:
            lines.append(f"{_xo('i', u, k)} ~ 1/2*{_xo(par, 'm', k)} + 1/2*{_xo(par, 'p', k)}")
            lines.append(f"{_xo('i', u, k)} ~~ (p_{k}*(1 - p_{k}) - {D1(k, k)})/2*{_xo('i', u, k)}")
    for w in who:
        lines += [f"x_{w}{k} ~ {_xo(w, 'm', k)} + {_xo(w, 'p', k)}" for k in kk]
        lines.append(f"g_{w} ~ " + " + ".join(f"beta_{k}*x_{w}{k}" for k in kk))
        lines += [f"y_{w} ~ g_{w} + e_{w}", f"e_{w} ~~ V_E*e_{w}"]
    lines.append("y_m -- [rho_y]*y_p")
    model = pm.from_text("\n".join(lines), name="v2 reduced, general M")
    e = pm.RAMEngine(model)
    b = {k: model.sym(f"beta_{k}") for k in kk}
    pq = {k: model.sym(f"p_{k}") * (1 - model.sym(f"p_{k}")) for k in kk}
    V_E, rho = model.sym("V_E"), model.sym("rho_y")
    V_A0 = sum(2 * pq[k] * b[k] ** 2 for k in kk)
    rg0 = rho * V_A0 / (V_A0 + V_E)
    gamma1 = {k: b[k] * (1 + rg0 / 2) for k in kk}
    D1v = {(k, l): pq[k] * pq[l] * b[k] * b[l] * rho / (V_A0 + V_E) for k in kk for l in kk}
    V_A1 = sum(2 * pq[k] * b[k] * gamma1[k] for k in kk)
    V_Y1 = V_A1 + V_E

    def eq(got, want, what):
        nonlocal checked
        assert sp.simplify(got - want) == 0, f"{what}: got {sp.factor(got)}, want {sp.factor(want)}"
        checked += 1

    eq(e.var("g_m"), V_A1, "parents carry V_A^(1)")
    for k in kk:
        eq(e.cov(_xo("m", "m", k), "y_m") / pq[k], gamma1[k], "parents carry gamma^(1)")
        for l in kk:
            eq(e.cov(_xo("i", "m", k), _xo("i", "p", l)),
               rho / V_Y1 * pq[k] * gamma1[k] * pq[l] * gamma1[l], f"D(2)_{k}/{l}")
            if l != k:
                eq(e.cov(_xo("i", "m", k), _xo("i", "m", l)), (0 + D1v[(k, l)]) / 2, f"D(2)_{k}{l}")
        rg1 = rho * V_A1 / V_Y1
        want = (1 + rg1) * gamma1[k] / 2 + b[k] * (1 - D1v[(k, k)] / pq[k]) / 2
        eq(e.cov(_xo("i", "m", k), "y_i") / pq[k], want, f"gamma(2)_{k}")
    return checked


def check_am_dynamics_numeric(n_variants: int = 6, generations: int = 400) -> int:
    """Iterate the exact allele-level recursion of a primary-AM population (eq:D-nongametic-
    recursion and eq:D-gametic-recursion, read straight off the model of fig:am-reduced) and
    assert every closed form of Sections 3.2.3-3.2.5 against it: eq:gamma-recursion,
    eq:gamma-closed, eq:gamma-eq (exact), eq:VA-eq-exact, eq:D-eq-gametic, eq:rhog-eq, and that
    the approximations of eq:gamma-eq-approx, eq:VA-eq and eq:D-eq land within their stated
    error. Plain floats: the symbolic checks above cover one step, this covers the long run."""
    import random
    rnd = random.Random(1)
    M = n_variants
    p = [rnd.uniform(0.05, 0.95) for _ in range(M)]
    pq = [x * (1 - x) for x in p]
    beta = [rnd.gauss(0, 1) for _ in range(M)]
    V_E, rho = 30.0, 0.4
    rng = range(M)
    D = [[pq[k] if k == l else 0.0 for l in rng] for k in rng]       # gametic, diag p_k q_k
    N = [[0.0] * M for _ in rng]                                      # non-gametic
    hist = []
    for _ in range(generations):
        C = [[2 * (D[k][l] + N[k][l]) for l in rng] for k in rng]
        covxy = [sum(C[k][l] * beta[l] for l in rng) for k in rng]
        gamma = [covxy[k] / (2 * pq[k]) for k in rng]
        VA = sum(beta[k] * covxy[k] for k in rng)
        VY = VA + V_E
        hist.append((D, N, gamma, VA, VY, rho * VA / VY))
        N = [[covxy[k] * covxy[l] * rho / (4 * VY) for l in rng] for k in rng]
        D = [[pq[k] if k == l else (D[k][l] + hist[-1][1][k][l]) / 2 for l in rng] for k in rng]
    checked = 0

    def close(a, b, what, tol=1e-9):
        nonlocal checked
        assert abs(a - b) <= tol * abs(b) + 1e-14, f"{what}: {a} vs {b}"
        checked += 1

    VA0 = sum(2 * pq[k] * beta[k] ** 2 for k in rng)
    rg0 = hist[0][5]
    for k in rng:
        close(hist[1][2][k], beta[k] * (1 + rg0 / 2), "gamma(1)")
    for t in range(1, 40):
        _, Nt, gt, VAt, VYt, rgt = hist[t]
        gp, VYp = hist[t - 1][2], hist[t - 1][4]
        gn = hist[t + 1][2]
        for k in rng:
            close(gn[k], (1 + rgt) * gt[k] / 2 + beta[k] * (1 - Nt[k][k] / pq[k]) / 2, "recursion")
            closed = (beta[k] / 2 + (1 + rho * VAt / VYt) * gt[k] / 2
                      - beta[k] * rho * pq[k] * gp[k] ** 2 / (2 * VYp))
            close(gn[k], closed, "closed form")
    De, Ne, ge, VAe, VYe, rge = hist[-1]
    mu = rho / VYe
    for k in rng:
        exact = 2 * beta[k] / ((1 - rge) + math.sqrt((1 - rge) ** 2 + 4 * mu * pq[k] * beta[k] ** 2))
        close(ge[k], exact, "gamma eq exact")
        for l in rng:
            if l != k:
                close(De[k][l], Ne[k][l], "D eq gametic = non-gametic")
    close(VAe * (1 - rge), VA0 - 2 * sum(beta[k] ** 2 * Ne[k][k] for k in rng), "VA eq exact")
    h0 = VA0 / (VA0 + V_E)
    Me = VA0 ** 2 / sum((2 * pq[k] * beta[k] ** 2) ** 2 for k in rng)
    # the approximations: each within a few times its stated relative error
    err = rge / (2 * (1 - rge) * Me)
    close(VAe, VA0 / (1 - rge), "VA eq approx", tol=3 * err)
    close(rge, (1 - math.sqrt(1 - 4 * rho * h0 * (1 - h0))) / (2 * (1 - h0)), "rho_g eq", tol=3 * err)
    for k in rng:
        share = 2 * pq[k] * beta[k] ** 2 / VA0
        close(ge[k], beta[k] / (1 - rge), "gamma eq approx", tol=2 * rge / (1 - rge) * share + 3 * err)
    return checked


# ----------------------------------------------------------------------------------------------
# v2 fig:ibd-cousins: full first cousins i and j in an outbred recent pedigree, drawn as
# fig:ibd-one-gen two generations down. Their fathers p(i) and p(j) are full brothers, so the two
# most recent common ancestors are the paternal grandparents, m(p(i)) = m(p(j)) and
# p(p(i)) = p(p(j)). Under Unrelated-mates the grandparents are non-inbred and unrelated,
# so the between-parent arrows of fig:ibd-one-gen are gone. Each cousin's maternal allele comes
# from a mother outside the drawn pedigree, so it is exogenous: the only node drawn for her.
# The figure is about which allele can flow where, so it carries no coefficients and no variance
# loops; the model behind it is the full one, and the check traces it.
# ----------------------------------------------------------------------------------------------

#: individual -> (node-name stem, label subscript); generation order
_COUSIN_WHO = {"mp": ("mp", "m(p(i)),k"), "pp": ("pp", "p(p(i)),k"),
               "pi": ("pi", "p(i),k"), "pj": ("pj", "p(j),k"),
               "i": ("i", "ik"), "j": ("j", "jk")}
#: (child allele) -> its parent in the drawn pedigree; the cousins' maternal alleles have none
_COUSIN_FROM = {("pi", "mat"): "mp", ("pi", "pat"): "pp",
                ("pj", "mat"): "mp", ("pj", "pat"): "pp",
                ("i", "pat"): "pi", ("j", "pat"): "pj"}


def ibd_cousins() -> pm.Model:
    exogenous = [_zh(w, o) for w in ("mp", "pp") for o in ("mat", "pat")] \
        + [_zh("i", "mat"), _zh("j", "mat")]
    lines = [
        "latent: " + ", ".join(_zh(w, o) for w in _COUSIN_WHO for o in ("mat", "pat")),
        *[f"label: {_zh(w, o)} = $\\mathring{{x}}^{{({o[0]})}}_{{{sub}}}$"
          for w, (_, sub) in _COUSIN_WHO.items() for o in ("mat", "pat")],
        *[f"{n} ~~ 1*{n}" for n in exogenous],
    ]
    for (who, o), par in _COUSIN_FROM.items():
        child = _zh(who, o)
        # eq:founder-transmit; every parent is non-inbred, so eq:founder-resid-var gives 1/2 in
        # correlation units
        lines.append(f"{child} ~ 1/2*{_zh(par, 'mat')} + 1/2*{_zh(par, 'pat')}")
        lines.append(f"{child} ~~ 1/2*{child}")
    return pm.from_text("\n".join(lines), name="full first cousins")


# The middle row is fig:ibd-one-gen's offspring row, so the two figures read as one generation and
# its extension. The grandparents' labels, m(p(i)) and p(p(i)), are wider than fig:ibd-one-gen's
# m and p, so their pairs sit 2.5 apart rather than 2.0, or the two ellipses touch. Each cousin's
# pedigree allele sits under its father's pair; the exogenous maternal allele goes outboard, where
# nothing crosses it.
IBD_COUSINS_LAYOUT = Layout({
    _zh("mp", "mat"): (-0.25, 6.0), _zh("mp", "pat"): (2.25, 6.0),
    _zh("pp", "mat"): (5.25, 6.0), _zh("pp", "pat"): (7.75, 6.0),
    _zh("pi", "mat"): (0.4, 3.0), _zh("pi", "pat"): (2.6, 3.0),
    _zh("pj", "mat"): (4.9, 3.0), _zh("pj", "pat"): (7.1, 3.0),
    _zh("i", "mat"): (-0.8, 0.0), _zh("i", "pat"): (1.5, 0.0),
    _zh("j", "pat"): (6.0, 0.0), _zh("j", "mat"): (8.3, 0.0),
})


def ibd_cousins_style() -> DiagramStyle:
    """No coefficients and no variance loops: every directed edge is 1/2 and the caption says so."""
    suppressed = {(_zh(par, a), _zh(who, o)) for (who, o), par in _COUSIN_FROM.items()
                  for a in ("mat", "pat")}
    return DiagramStyle(show_variances=False, show_unit_coefficients=False,
                        suppressed_labels=frozenset(suppressed))


def check_ibd_cousins() -> int:
    """The cousin figure's model against the outbred-pedigree results of Section 1.7.6: four
    possible coalescence paths between the cousins' paternal alleles, each of length 4, and none
    through a maternal allele, so Theta_ij = 1/4 * 4 * 2^-4 = |A| 2^-(n_i + n_j + 1) = 1/16."""
    model = ibd_cousins()
    assert not [i for i in model.validate() if i.severity == "error"], model.validate()
    e = pm.RAMEngine(model)
    ibd = lambda a, b: sp.simplify(e.cov(a, b))          # correlation units: IBD = covariance
    checked = 0
    for w in _COUSIN_WHO:
        for o in ("mat", "pat"):
            assert sp.simplify(e.var(_zh(w, o)) - 1) == 0, (w, o)
            checked += 1
    want = {("pat", "pat"): sp.Rational(1, 4)}            # 4 paths x 2^-4
    for u in ("mat", "pat"):
        for v in ("mat", "pat"):
            got = ibd(_zh("i", u), _zh("j", v))
            assert got == want.get((u, v), 0), (u, v, got)
            checked += 1
    theta = sum(ibd(_zh("i", u), _zh("j", v)) for u in ("mat", "pat") for v in ("mat", "pat")) / 4
    n_mrca, n_i, n_j = 2, 2, 2
    assert theta == sp.Rational(n_mrca, 2 ** (n_i + n_j + 1)) == sp.Rational(1, 16), theta
    # the fathers are full siblings, and each cousin's paternal allele is a grandchild's
    assert ibd(_zh("pi", "mat"), _zh("pj", "mat")) == sp.Rational(1, 2)
    assert ibd(_zh("pi", "mat"), _zh("pj", "pat")) == 0     # parent-of-origin: never shared
    assert ibd(_zh("i", "pat"), _zh("mp", "mat")) == sp.Rational(1, 4)
    return checked + 4


# ----------------------------------------------------------------------------------------------
# v2, Section 1.7.6: the outbred closed forms against the general coalescence-path sum.
#
# One outbred pedigree holding every relationship the text names: full and half siblings,
# avuncular, grandparent, full and half first cousins, full second cousins, self. For EVERY pair
# of individuals in it, the MRCAs are found from the definition (common ancestors of the most
# recent generation that has one, each individual counted as their own ancestor), Unrelated-mates
# and Max-MRCAs are asserted to hold, and then
#   |C(i,j)| = 2|A_ij|,  every path has length N_T = (t_i - t_hat) + (t_j - t_hat),
#   Theta_ij = 1/4 |C(i,j)| 2^-N_T = 1/2 2^-d_ij,  d_ij = N_T - 1 (full) or N_T (half, lineal)
# are checked against eq:kinship-cpaths, the sum _ibd_cpath_sum already checked against exact
# enumeration and pathMgr on inbred pedigrees.
# ----------------------------------------------------------------------------------------------

#: founders (any generation: married-in individuals included), then (child, mother, father)
DEGREE_FOUNDERS = ("A", "B", "C", "D", "E", "F", "G", "I")
DEGREE_KIDS = (
    ("S1", "B", "A"), ("S2", "B", "A"), ("H", "C", "A"),        # S1, S2 full sibs; H their half sib
    ("K1", "D", "S1"), ("K2", "E", "S2"), ("K3", "F", "H"),     # K1, K2 full cousins; K3 half
    ("L1", "G", "K1"), ("L2", "I", "K2"),                       # L1, L2 full second cousins
)
DEGREE_FOUNDER_GEN = {"A": 0, "B": 0, "C": 0, "D": 1, "E": 1, "F": 1, "G": 2, "I": 2}
#: the degree each named relationship must come out with (the textbook values)
DEGREE_WANT = {
    ("S1", "S1"): 0, ("A", "S1"): 1, ("S1", "S2"): 1, ("S1", "H"): 2, ("A", "K1"): 2,
    ("S1", "K2"): 2, ("K1", "K2"): 3, ("K1", "K3"): 4, ("L1", "L2"): 5,
}


def check_genetic_degree() -> int:
    parents = {c: (m, p) for c, m, p in DEGREE_KIDS}
    gen = dict(DEGREE_FOUNDER_GEN)
    for c, m, p in DEGREE_KIDS:
        assert gen[m] == gen[p]
        gen[c] = gen[m] + 1
    people = list(DEGREE_FOUNDERS) + [c for c, _, _ in DEGREE_KIDS]

    def anc(x):                                # recent ancestors, x included (zero-length run)
        out = {x}
        if x in parents:
            for par in parents[x]:
                out |= anc(par)
        return out

    # Unrelated-mates
    for _, m, p in DEGREE_KIDS:
        assert not anc(m) & anc(p), (m, p)

    checked = 0
    seen = set()
    for a in people:
        for b in people:
            common = anc(a) & anc(b)
            theta = sum(_ibd_cpath_sum(parents, gen, (a, u), (b, v))
                        for u in "mp" for v in "mp") / 4               # eq:kinship-cpaths
            if not common:                                             # unrelated
                assert theta == 0, (a, b, theta)
                checked += 1
                continue
            t_hat = max(gen[x] for x in common)
            mrca = {x for x in common if gen[x] == t_hat}
            # Max-MRCAs: at most two, mates if two, every other common ancestor above one
            assert len(mrca) in (1, 2), (a, b, mrca)
            if len(mrca) == 2:
                assert tuple(sorted(mrca)) in {tuple(sorted((m, p))) for _, m, p in DEGREE_KIDS}
            assert all(any(x in anc(y) for y in mrca) for x in common), (a, b)
            n_t = (gen[a] - t_hat) + (gen[b] - t_hat)
            n_paths = 2 * len(mrca)
            d = n_t - 1 if len(mrca) == 2 else n_t
            assert theta == sp.Rational(n_paths, 4) * sp.Rational(1, 2) ** n_t, (a, b, theta)
            assert theta == sp.Rational(1, 2) * sp.Rational(1, 2) ** d, (a, b, theta, d)
            seen.add((a, b))
            if (a, b) in DEGREE_WANT:
                assert d == DEGREE_WANT[(a, b)], (a, b, d)
            checked += 2
    assert set(DEGREE_WANT) <= seen
    return checked


# ----------------------------------------------------------------------------------------------
# v2, eq:ibd-cpaths and eq:kinship-cpaths: the possible-coalescence-path sum, on INBRED pedigrees.
#
# Three independent computations of the expected IBD state of every allele pair, which must agree:
#   1. the definition: E[IBD | P] by exact enumeration of every transmission outcome, an allele
#      pair being IBD when both trace back to the same founder allele;
#   2. the text's sum over possible coalescence paths, eq:possible-cpaths and eq:ibd-cpaths;
#   3. pathMgr: 2 x Cov given P on the founder-allele path diagram, built one generation at a time
#      with eq:founder-transmit and the residual variance of eq:founder-resid-var.
# Founders are exactly generation 0, and founder alleles are pairwise non-IBD (Outbred-founders).
# An allele is (individual, side), side "m" or "p" meaning inherited from m(i) or p(i).
# ----------------------------------------------------------------------------------------------

#: name -> (founders, (child, mother, father) in generation order). Every one is inbred, and each
#: has a pair of chains that pass through the same individual by different alleles, which is the
#: case "share no other allele" has to get right.
IBD_CPATH_PEDIGREES = {
    # Z is the child of two half-siblings, who share the parent A
    "half-sib mating": (("A", "B", "C"), (("X", "A", "B"), ("Y", "A", "C"),
                                           ("Z", "X", "Y"), ("W", "X", "Y"))),
    # K is the child of two double first cousins
    "double cousins": (("A", "B", "C", "D"), (("E", "A", "B"), ("F", "A", "B"),
                                              ("G", "C", "D"), ("H", "C", "D"),
                                              ("I", "E", "G"), ("J", "H", "F"),
                                              ("K", "I", "J"))),
    # three generations of full-sib mating, so the inbred parents have inbred parents
    "repeated sib mating": (("A", "B"), (("C", "A", "B"), ("D", "A", "B"),
                                         ("E", "C", "D"), ("F", "C", "D"),
                                         ("G", "E", "F"), ("H", "E", "F"))),
}


def _ibd_cpath_sum(parents, gen, a, b):
    """eq:ibd-cpaths: sum of 2^-|C| over the possible coalescence paths of alleles a and b.

    A possible transmission chain back to generation t is a word in {m,p}^(t_i - t)
    (eq:possible-tchains), turned here into the list of alleles it visits, sink first."""
    def chains(allele, t):
        who, side = allele
        if gen[who] == t:
            return [[allele]]
        if who not in parents:
            return []                      # a founder: no chain reaches further back
        parent = parents[who][0 if side == "m" else 1]
        return [[allele] + rest for s in "mp" for rest in chains((parent, s), t)]

    total = sp.Integer(0)
    for t in range(0, min(gen[a[0]], gen[b[0]]) + 1):
        for c1 in chains(a, t):
            for c2 in chains(b, t):
                # same source, and no other allele shared
                if c1[-1] == c2[-1] and set(c1) & set(c2) == {c1[-1]}:
                    total += sp.Rational(1, 2) ** ((len(c1) - 1) + (len(c2) - 1))
    return total


def check_ibd_cpaths() -> int:
    """Assert the possible-coalescence-path sum against the definition of expected IBD and against
    pathMgr, for every allele pair of every pedigree in IBD_CPATH_PEDIGREES."""
    import itertools
    half = sp.Rational(1, 2)
    checked = 0
    for name, (founders, kids) in IBD_CPATH_PEDIGREES.items():
        parents = {c: (m, p) for c, m, p in kids}
        gen = {f: 0 for f in founders}
        for c, m, p in kids:
            assert gen[m] == gen[p], f"{name}: {m} and {p} mate across generations"
            gen[c] = gen[m] + 1
        people = list(founders) + [c for c, _, _ in kids]
        alleles = [(w, s) for w in people for s in "mp"]
        node = lambda al: f"z_{al[0]}_{al[1]}"

        # 1. the definition, by exact enumeration: each non-founder allele copies one of its
        #    parent's two alleles with probability 1/2, independently (Independent-assortment)
        meioses = [(c, s) for c, _, _ in kids for s in "mp"]
        exact = collections.Counter()
        for picks in itertools.product("mp", repeat=len(meioses)):
            pick = dict(zip(meioses, picks))
            source = {}
            for w in people:                               # generation order
                for s in "mp":
                    if w in parents:
                        parent = parents[w][0 if s == "m" else 1]
                        source[(w, s)] = source[(parent, pick[(w, s)])]
                    else:
                        source[(w, s)] = (w, s)            # a founder allele is its own source
            for a, b in itertools.combinations_with_replacement(alleles, 2):
                exact[(a, b)] += source[a] == source[b]
        n_outcomes = 2 ** len(meioses)

        # 3. pathMgr, one generation at a time: an offspring allele's residual variance needs its
        #    parent's f, which is a covariance in the model built so far
        lines = ["latent: " + ", ".join(node(al) for al in alleles)]
        lines += [f"{node((w, s))} ~~ 1/2*{node((w, s))}" for w in founders for s in "mp"]
        for depth in range(1, max(gen.values()) + 1):
            e = pm.RAMEngine(pm.from_text("\n".join(lines), name=name))
            for c, m, p in kids:
                if gen[c] != depth:
                    continue
                for s, par in (("m", m), ("p", p)):
                    f_par = 2 * e.cov(node((par, "m")), node((par, "p")))
                    resid = sp.nsimplify((1 - f_par) / 4)
                    lines.append(f"{node((c, s))} ~ 1/2*{node((par, 'm'))} + 1/2*{node((par, 'p'))}")
                    lines.append(f"{node((c, s))} ~~ {resid}*{node((c, s))}")
        e = pm.RAMEngine(pm.from_text("\n".join(lines), name=name))

        for al in alleles:                                 # every allele keeps variance 1/2
            assert sp.simplify(e.var(node(al)) - half) == 0, (name, al)
            checked += 1
        for a, b in itertools.combinations_with_replacement(alleles, 2):
            definition = sp.Rational(exact[(a, b)], n_outcomes)
            path_sum = _ibd_cpath_sum(parents, gen, a, b)
            traced = sp.simplify(2 * e.cov(node(a), node(b)))
            assert path_sum == definition, (name, a, b, path_sum, definition)
            assert sp.simplify(traced - definition) == 0, (name, a, b, traced, definition)
            checked += 2
        # and the inbred individual the pedigree was built for really is inbred
        last = kids[-1][0]
        assert exact[((last, "m"), (last, "p"))] > 0, (name, last)
    return checked


# ----------------------------------------------------------------------------------------------
# Section 2.3: expected covariance between relatives, by (modified) degree.
#
# Every model here is at equilibrium and genetic-value level, and every co-path is declared by its
# RAW coefficient mu rather than by a correlation. That is not a style choice: as soon as one
# individual has two mates -- which is every half-relative and every in-law -- the correlation form
# cannot be resolved, because the second co-path changes the variance the first one was normalised
# against. pathMgr raises CoPathVarianceError rather than returning a wrong number.
# ----------------------------------------------------------------------------------------------

_MU = "(rho_y/(V_A+V_E))"
_SEG_G = "(V_A*(1 - rho_y*V_A/(V_A+V_E))/2)"      # eq:g-seg-var, in the model's own parameters


def _pedigree(founders, kids, matings, name):
    """Build a genetic-value-level pedigree at equilibrium and return (model, engine).

    founders: names whose genetic variance is exogenous (V_A).
    kids:     (child, parent, parent) triples, each carrying eq:g-transmit and eq:g-seg-var.
    matings:  (a, b) pairs joined by a co-path of raw coefficient mu.
    """
    people = list(founders) + [c for c, _, _ in kids]
    lines = [
        "positive: V_A, V_E",
        "real: rho_y",
        "latent: " + ", ".join(f"g_{p}" for p in people),
        *[f"g_{f} ~~ V_A*g_{f}" for f in founders],
    ]
    for c, a, b in kids:
        lines += [f"g_{c} ~ 1/2*g_{a} + 1/2*g_{b}", f"g_{c} ~~ {_SEG_G}*g_{c}"]
    for n in people:
        lines += [f"y_{n} ~ g_{n}", f"y_{n} ~~ V_E*y_{n}"]
    lines += [f"y_{a} -- {_MU}*y_{b}" for a, b in matings]
    model = pm.from_text("\n".join(lines), name=name)
    bad = [i for i in model.validate() if i.severity == "error"]
    assert not bad, (name, bad)
    return model, pm.RAMEngine(model)


#: A step-sibling pedigree, which is the smallest one exhibiting every mating count the section
#: uses. Four parents in a row, joined by three matings, and one child per mating. Reading left to
#: right, p1--p2 are the parents of o1, p2--p3 of o3, and p3--p4 of o2.
#:
#: Giving the MIDDLE mating a child is what makes the figure show the classes it is cited for
#: rather than only the mating counts. F shares B with E and C with G, so (E,F) and (F,G) are
#: half-sibling pairs -- and the n=2 pairs (A,C) and (B,D) are then exactly the "non-shared
#: parents of a half-sibling pair" the text uses as its n=2 example, visible in the same picture
#: instead of asserted about an absent one. It also makes E and G step-siblings in the sense
#: Eftedal et al. operationalise (pairs not related by blood with a half-sibling in common), which
#: the two-child version did not.
STEP_SIB_PARENTS = ("A", "B", "C", "D")
STEP_SIB_MATINGS = (("A", "B"), ("B", "C"), ("C", "D"))
STEP_SIB_KIDS = (("E", "A", "B"), ("F", "B", "C"), ("G", "C", "D"))


def step_sib_pedigree():
    return _pedigree(STEP_SIB_PARENTS, STEP_SIB_KIDS, STEP_SIB_MATINGS, "step-sibling pedigree")


# ----------------------------------------------------------------------------------------------
# Section 2.3.1: the mean-parent device, and the decomposition of a same-generation covariance
# through the two mean-parents.
#
# Everything here is a linear combination of a pedigree's nodes rather than a node, so the checks
# go through _cov_lc rather than engine.cov. Covariance is bilinear and the engine returns exact
# symbolic entries, so this is not an approximation -- it is the same arithmetic the text does.
# ----------------------------------------------------------------------------------------------

def _nmu(matings, a, b):
    """N_mu: fewest matings connecting a and b, or sympy.oo when no chain of matings does."""
    adj = collections.defaultdict(set)
    for x, y in matings:
        adj[x].add(y)
        adj[y].add(x)
    dist, queue = {a: 0}, collections.deque([a])
    while queue:
        u = queue.popleft()
        for v in adj[u] - dist.keys():
            dist[v] = dist[u] + 1
            queue.append(v)
    return dist.get(b, sp.oo)


def _generations(founders, kids):
    """t_X for every individual. `founders` may be a tuple (all at generation 0) or a dict.

    A married-in founder has to be placed alongside their mate rather than at the root, because
    [Discrete-generations] puts the two parents of a child in the same generation -- which this
    asserts rather than assumes.
    """
    g = dict(founders) if isinstance(founders, dict) else {f: 0 for f in founders}
    pending = list(kids)
    while pending:
        rest = []
        for c, a, b in pending:
            if a in g and b in g:
                assert g[a] == g[b], f"parents of {c} span two generations"
                g[c] = g[a] + 1
            else:
                rest.append((c, a, b))
        assert len(rest) < len(pending), "pedigree has a cycle in descent"
        pending = rest
    return g


def _anc(parents, gen, X, t):
    """A^(t)(X): climb one generation at a time, exactly as the text's recursion does."""
    cur = {X}
    for _ in range(gen[X] - t):
        cur = {q for y in cur for q in parents.get(y, ())}
    return cur


def _Mu_1(matings, X):
    """M^(1)(X) = { Y : 1_mu(X,Y) = 1 }: the individuals X has mated with, X itself excluded."""
    return {b if a == X else a for a, b in matings if X in (a, b)}


def _Mu_n(matings, X, n):
    """M^(n)(X): EXACTLY n matings away, by the document's recursion.

    Each shell is the mates of the previous shell minus everyone already reached, which is what
    makes the shells disjoint -- and therefore what makes N_M(X,Y) a well-defined single number.
    """
    seen, shell = {X}, {X}
    for _ in range(n):
        shell = set().union(*[_Mu_1(matings, y) for y in shell]) - seen if shell else set()
        seen |= shell
    return shell


def _Mu(matings, X):
    """M(X) = union over n of M^(n)(X)."""
    seen, shell = {X}, {X}
    while shell:
        shell = set().union(*[_Mu_1(matings, y) for y in shell]) - seen
        seen |= shell
    return seen


def _Mu_pair(matings, X, Y):
    """M(X,Y): every individual on a shortest mating chain from X to Y, endpoints included.

    The union runs to n = N, not n = N - 1. Stopping one short drops Y (whose only term is
    n = N) while keeping X, which is the off-by-one this helper exists to pin.
    """
    N = _nmu(matings, X, Y)
    if N is sp.oo:
        return set()
    return set().union(*[_Mu_n(matings, X, n) & _Mu_n(matings, Y, N - n)
                         for n in range(0, N + 1)])


def _no_mating_loops(matings, X):
    """[No-mating-loops] at X: half the summed mating counts equals |M(X)| - 1."""
    comp = _Mu(matings, X)
    return sum(len(_Mu_1(matings, Z)) for Z in comp) / 2 == len(comp) - 1


def _n_shortest_chains(matings, X, Y):
    """How many distinct shortest mating chains join X and Y (1 = unique)."""
    N = _nmu(matings, X, Y)
    if N is sp.oo:
        return 0
    counts = {X: 1}
    frontier, seen = {X}, {X}
    for _ in range(N):
        nxt = collections.defaultdict(int)
        for u in frontier:
            for v in _Mu_1(matings, u) - seen:
                nxt[v] += counts[u]
        counts.update(nxt)
        frontier = set(nxt)
        seen |= frontier
    return counts.get(Y, 0)


def _reaches(matings, S, T):
    """The members of S that reach some member of T by matings, i.e. at finite N_M."""
    return {X for X in S if any(_nmu(matings, X, Y) is not sp.oo for Y in T)}


def _single_recent_mating_chain(parents, matings, gen, A, B):
    """Return (t_AB, holds) for [Single-recent-mating-chain] + [No-mating-loops].

    t_AB is fixed by the first bullet -- N_M is infinite between the two ancestor sets at every
    more recent generation -- so it is the largest t at which anything reaches anything. The
    second bullet is then the pair of counts, and [No-mating-loops] is checked globally rather
    than on the chain alone, which is how the document now splits them.
    """
    for t in range(min(gen[A], gen[B]), -1, -1):
        aA, aB = _anc(parents, gen, A, t), _anc(parents, gen, B, t)
        hitA, hitB = _reaches(matings, aA, aB), _reaches(matings, aB, aA)
        if not hitA:
            continue
        two = len(hitA) == 2 and len(hitB) == 2
        loopfree = all(_no_mating_loops(matings, Z) for Z in gen)
        return t, (two and loopfree)
    return None, False


def check_chain_formulas() -> int:
    """Assert eq:chain-y and eq:chain-g, and the boundary that separates them.

    The pair is worth checking together because they behave differently at N_M = 0: the
    phenotypic form runs all the way down to it and returns Var[y] = V_P, while the genetic form
    would return h^2 V_A against a true V_A. That is the same N_M = 0 discontinuity that makes a
    shared ancestor a genetic identity rather than a mating, and the text states it, so it is
    asserted here rather than left to the reader.
    """
    # sp.cancel is the canonical exact test for equality of rational functions, which
    # is all these covariances are. The obvious sp.simplify(sp.together(sp.expand(...)))
    # is equivalent but far slower: the expand step inflated one comparison here to
    # 27k operations and 55 seconds by itself.
    eq = lambda a, b: sp.cancel(a - b) == 0
    checked = 0

    for L in range(1, 7):
        people = tuple(f"z{i}" for i in range(L + 1))
        matings = tuple((people[i], people[i + 1]) for i in range(L))
        model, e = _pedigree(people, (), matings, f"mating chain of {L}")
        V_A, V_E, rho_y = (model.sym(v) for v in ("V_A", "V_E", "rho_y"))
        V_P = V_A + V_E
        rho_g = rho_y * V_A / V_P
        X, Y = people[0], people[-1]
        N = _nmu(matings, X, Y)
        assert N == L, f"chain of {L}: N_M came out {N}"
        assert eq(e.cov(f"y_{X}", f"y_{Y}"), rho_y ** N * V_P), f"chain of {L}: eq:chain-y"
        assert eq(e.cov(f"g_{X}", f"g_{Y}"), rho_g * rho_y ** (N - 1) * V_A), \
            f"chain of {L}: eq:chain-g"
        # the raw product form each boxed line is derived from
        mu = rho_y / V_P
        assert eq(e.cov(f"y_{X}", f"y_{Y}"), mu ** N * V_P ** (N + 1)), f"chain of {L}: y product"
        assert eq(e.cov(f"g_{X}", f"g_{Y}"), mu ** N * V_A ** 2 * V_P ** (N - 1)), \
            f"chain of {L}: g product"
        checked += 5

    # the N_M = 0 boundary, where the two forms part company
    model, e = _pedigree(("z0", "z1"), (), (("z0", "z1"),), "one mating")
    V_A, V_E, rho_y = (model.sym(v) for v in ("V_A", "V_E", "rho_y"))
    V_P = V_A + V_E
    assert eq(e.var("y_z0"), rho_y ** 0 * V_P), "eq:chain-y must survive N_M = 0"
    assert eq(e.var("g_z0"), V_A), "an individual's own genetic variance is V_A"
    assert not eq(e.var("g_z0"), rho_y * V_A / V_P * rho_y ** (-1) * V_A), \
        "eq:chain-g must FAIL at N_M = 0"
    checked += 3
    return checked


def check_pedigree_sets() -> int:
    """Assert the Section 2.3.2 definitions, and that the assumption is the right dividing line.

    Three claims are worth stating as assertions rather than as prose:

      - N_mu(X,Y) = min{k : Y in mu^k(X)}, which is what ties the mu / M notation to the mating
        distance the closed forms are written in.
      - Mbar^(t)(X,Y) is closed under mating. The tree test counts each member's matings as
        |mu(Z)| - 1, which is only the degree WITHIN the chain if the chain contains every mate
        of every member; without closure that count would silently include outside matings.
      - the payoff: across the battery, the four-term parental sum -- which is eq:chain-weight
        at N_U = 2 -- is exact **exactly** when the assumption
        holds and t_AB is the parental generation. That is what makes it necessary and
        sufficient rather than merely sufficient.
    """
    # sp.cancel is the canonical exact test for equality of rational functions, which
    # is all these covariances are. The obvious sp.simplify(sp.together(sp.expand(...)))
    # is equivalent but far slower: the expand step inflated one comparison here to
    # 27k operations and 55 seconds by itself.
    eq = lambda a, b: sp.cancel(a - b) == 0
    checked = 0

    hs_m = (("Q1", "P"), ("P", "Q2"))
    ss_m = (("p1", "p2"), ("p2", "p3"), ("p3", "p4"))
    dj_m = (("p1", "p2"), ("p2", "x"), ("x", "p3"), ("p3", "p4"))
    fc_m = (("G1", "G2"), ("b1", "w1"), ("b2", "w2"))
    dfc_m = (("G1", "G2"), ("H1", "H2"), ("b1", "s1"), ("b2", "s2"))
    cyc_m = (("A1", "B1"), ("B1", "C1"), ("C1", "D1"), ("D1", "A1"))
    rem_m = (("a1", "a2"), ("b1", "b2"), ("a2", "b1"), ("a1", "b2"))
    # (name, founders, kids, matings, assumption holds, generations up to t_AB)
    battery = (
        ("full sibs", ("m", "p"), (("A", "m", "p"), ("B", "m", "p")), (("m", "p"),), True, 1),
        ("half sibs", ("P", "Q1", "Q2"), (("A", "P", "Q1"), ("B", "P", "Q2")), hs_m, True, 1),
        ("step sibs", ("p1", "p2", "p3", "p4"),
         (("A", "p1", "p2"), ("B", "p3", "p4")), ss_m, True, 1),
        ("disjoint k=2", ("p1", "p2", "x", "p3", "p4"),
         (("A", "p1", "p2"), ("B", "p3", "p4")), dj_m, True, 1),
        ("first cousins", {"G1": 0, "G2": 0, "w1": 1, "w2": 1},
         (("b1", "G1", "G2"), ("b2", "G1", "G2"), ("A", "b1", "w1"), ("B", "b2", "w2")),
         fc_m, True, 2),
        ("double first cousins", ("G1", "G2", "H1", "H2"),
         (("b1", "G1", "G2"), ("b2", "G1", "G2"), ("s1", "H1", "H2"), ("s2", "H1", "H2"),
          ("A", "b1", "s1"), ("B", "b2", "s2")), dfc_m, False, 2),
        ("mating 4-cycle", ("A1", "B1", "C1", "D1"),
         (("A", "A1", "B1"), ("B", "C1", "D1"), ("x1", "B1", "C1"), ("x2", "D1", "A1")),
         cyc_m, False, 1),
        ("cross-remarriage", ("a1", "a2", "b1", "b2"),
         (("A", "a1", "a2"), ("B", "b1", "b2")), rem_m, False, 1),
    )

    for name, founders, kids, matings, want_holds, want_up in battery:
        parents = {c: (a, b) for c, a, b in kids}
        gen = _generations(founders, kids)
        t_ab, holds = _single_recent_mating_chain(parents, matings, gen, "A", "B")
        assert t_ab is not None, f"{name}: t_AB undefined"
        assert holds == want_holds, f"{name}: assumption {holds}, expected {want_holds}"
        assert gen["A"] - t_ab == want_up, f"{name}: t_AB is {gen['A']-t_ab} generations up"
        checked += 3

        # [No-mating-loops] holds exactly on the pedigrees without a mating cycle. Note double
        # first cousins PASS it -- their loop runs through descent, not matings -- and are
        # excluded by the count bullet instead.
        loopfree = all(_no_mating_loops(matings, Z) for Z in gen)
        assert loopfree == (name not in ("mating 4-cycle", "cross-remarriage")), \
            f"{name}: [No-mating-loops] came out {loopfree}"
        checked += 1

        # ---- the shells: M^(0) is the singleton, they are pairwise disjoint, and M^(n) really
        # is the set at distance exactly n. Disjointness is the property that makes N_M unique.
        for Z in list(gen):
            reach = _Mu(matings, Z)
            shells = [_Mu_n(matings, Z, n) for n in range(len(gen) + 1)]
            assert shells[0] == {Z}, f"{name}: M^(0)({Z})"
            seen = set()
            for n, sh in enumerate(shells):
                assert not (sh & seen), f"{name}: shells of {Z} overlap at n={n}"
                seen |= sh
                assert all(_nmu(matings, Z, W) == n for W in sh), f"{name}: M^({n})({Z})"
            assert seen == reach, f"{name}: shells do not exhaust M({Z})"
            checked += 4
            # N_M is symmetric, and M(X,Y) is the set strictly inside a shortest chain
            for W in gen:
                if gen[W] != gen[Z]:
                    continue
                assert _nmu(matings, Z, W) == _nmu(matings, W, Z), f"{name}: N_M asymmetric"
                N = _nmu(matings, Z, W)
                pair = _Mu_pair(matings, Z, W)
                if N is not sp.oo:
                    assert Z in pair and W in pair, f"{name}: M({Z},{W}) lost an endpoint"
                    # stopping the union at N-1 would keep X and drop Y -- the off-by-one
                    short = set().union(*[_Mu_n(matings, Z, n) & _Mu_n(matings, W, N - n)
                                          for n in range(0, N)]) if N else set()
                    assert W not in short or Z == W, f"{name}: n<=N-1 unexpectedly kept Y"
                    # |M(X,Y)| = N_M + 1 exactly when the shortest chain is unique
                    unique = _n_shortest_chains(matings, Z, W) == 1
                    assert (len(pair) == N + 1) == unique, \
                        f"{name}: size identity vs uniqueness for ({Z},{W})"
            checked += 1

        # ---- the payoff: eq:chain-weight at N_U = 2 is exact <=> assumption holds AND
        # t_AB = t_A - 1
        model, e = _pedigree(tuple(founders), kids, matings, name)
        V_A, V_E, rho_y = (model.sym(v) for v in ("V_A", "V_E", "rho_y"))
        rho_g = rho_y * V_A / (V_A + V_E)
        mA, pA = parents["A"]
        mB, pB = parents["B"]
        total = 0
        for x in (mA, pA):
            for y in (mB, pB):
                k = _nmu(matings, x, y)          # shortest chain, per [Shortest-chain]
                total += V_A if k == 0 else (0 if k is sp.oo else rho_g * rho_y ** (k - 1) * V_A)
        exact = eq(e.cov("y_A", "y_B"), total / 4)
        assert exact == (holds and gen["A"] - t_ab == 1), \
            f"{name}: four-term sum exact={exact}, assumption={holds}, up={gen['A']-t_ab}"
        checked += 1
    return checked


#: Every person is a column: phenotype above the genetic value for the parents, below it for the
#: children, matching Figure 4. The three co-paths are the three horizontal segments along the top.
#:
#: The two spacings are both load-bearing. `_DX` has to be at least 3.8 or each child's
#: segregation label, which is wide, touches the two parent nodes above it (4 label-node
#: collisions at 3.4). It also has to be no MORE than that: the picture is 13.26cm wide at 3.8
#: and this is an upright figure inside a `floatcard`, so on A4 with 1in margins there is about
#: 15cm to play with once the box is drawn. That is the lesson from Figure 2, where a
#: collision-free placement pushed labels outside the node span and made the page overfull -- the
#: collision metric cannot see a bounding box, so the width is chosen here rather than discovered
#: in the LaTeX log. Dropping the children to 1.8 rather than Figure 4's 1.6 is what buys the
#: clearance at the narrower spacing.
_DX = 3.8
STEP_SIB_LAYOUT = Layout({
    **{f"y_{w}": (_DX * i, 5.2) for i, w in enumerate(STEP_SIB_PARENTS)},
    **{f"g_{w}": (_DX * i, 3.4) for i, w in enumerate(STEP_SIB_PARENTS)},
    "g_F": (1.5 * _DX, 1.8),
    "y_F": (1.5 * _DX, 0.0),
    "g_E": (_DX / 2, 1.8), "g_G": (2.5 * _DX, 1.8),
    "y_E": (_DX / 2, 0.0), "y_G": (2.5 * _DX, 0.0),
})


def check_step_sib_figure() -> int:
    """Assert every claim the step-sibling figure's caption makes about it.

    The caption lists which pairs sit at each mating count, so the caption is a set of assertions
    and this is the test of it: a relabelled or re-wired pedigree would break here rather than
    quietly ship a figure whose caption is wrong.
    """
    model, e = step_sib_pedigree()
    V_A, V_E, rho_y = (model.sym(s) for s in ("V_A", "V_E", "rho_y"))
    V_P = V_A + V_E
    h2, rho_g = V_A / V_P, rho_y * V_A / V_P
    checked = 0

    # the pedigree is at equilibrium: every genetic value has variance V_A, every phenotype V_P.
    # The children are the real test -- their variance is 1/2+1/2 plus eq:g-seg-var, and it only
    # comes out at V_A because the parents were mates rather than independent.
    for w in STEP_SIB_PARENTS + ("E", "G", "F"):
        assert sp.simplify(e.var(f"g_{w}") - V_A) == 0, f"Var[g_{w}]"
        assert sp.simplify(e.var(f"y_{w}") - V_P) == 0, f"Var[y_{w}]"
        checked += 2

    # n = 1: the three mated pairs themselves
    for a, b in STEP_SIB_MATINGS:
        assert sp.simplify(e.cov(f"g_{a}", f"g_{b}") - rho_g * V_A) == 0, f"n=1 {a},{b}"
        checked += 1
    # n = 2: two people who share a mate. A and C share B; B and D share C.
    for a, b in (("A", "C"), ("B", "D")):
        assert sp.simplify(e.cov(f"g_{a}", f"g_{b}") - rho_g * rho_y * V_A) == 0, f"n=2 {a},{b}"
        checked += 1
    # n = 3: the two outermost parents, connected by the whole chain of three matings
    assert sp.simplify(e.cov("g_A", "g_D") - rho_g * rho_y**2 * V_A) == 0, "n=3 A,D"
    checked += 1

    # the step-siblings themselves: the step-sibling row of tab:relationship-classes
    inlaw = h2 * rho_g * ((1 + rho_y) / 2) ** 2
    assert sp.simplify(e.cov("y_E", "y_G") / V_P - inlaw) == 0, "step-sibs"
    checked += 1
    # and they are NOT what the plain degree law would give at d = 2, which is the point of the
    # class existing at all
    assert sp.simplify(e.cov("y_E", "y_G") / V_P - h2 * ((1 + rho_g) / 2) ** 2) != 0
    checked += 1

    # The middle child makes two HALF-SIBLING pairs: F shares B with E and C with G. These
    # are what the n=2 pairs above are for -- (A,C) are the non-shared parents of (E,F), and
    # (B,D) of (G,F) -- so asserting both here ties the mating count to the class it prices.
    half = h2 * ((1 + rho_g) / 2) ** 2 * (1 + 2 * rho_g + rho_y * rho_g) / (1 + rho_g) ** 2
    for a, b, unshared in (("E", "F", ("A", "C")), ("F", "G", ("B", "D"))):
        assert sp.simplify(e.cov(f"y_{a}", f"y_{b}") / V_P - half) == 0, f"half-sibs {a},{b}"
        # What the half-relative multiplier is worth, exactly. The plain degree law does not treat
        # the unshared parents as unrelated -- it implicitly gives them rho_g^2 V_A, the value they
        # would have if separated by two GENETIC legs. The excess is therefore the difference
        # between their true n=2 covariance and that, carried down one meiosis each (the 1/4).
        # This is the half turn factor of the retired K framework, stated as an equation:
        # replace rho_g*rho_y by
        # rho_g^2 and the excess is zero, i.e. the half factor collapses onto the full one.
        plain = h2 * ((1 + rho_g) / 2) ** 2
        excess = sp.simplify(e.cov(f"y_{a}", f"y_{b}") / V_P - plain)
        true_n2 = e.cov(f"g_{unshared[0]}", f"g_{unshared[1]}")
        assert sp.simplify(excess - (true_n2 - rho_g**2 * V_A) / (4 * V_P)) == 0, \
            f"half-sib excess is the n=2 chain's departure from rho_g^2, {a},{b}"
        checked += 2
    # E and G are still step-siblings, not half-siblings: no shared parent, so their value is
    # the in-law form above and not `half`. Pinned so a re-wiring cannot make them siblings.
    assert sp.simplify(e.cov("y_E", "y_G") / V_P - half) != 0, "E,G must not be half-sibs"
    checked += 1

    # A step-PARENT pair: C is mated to E's parent B but is not E's parent. This is the
    # N_m = 1 case that the in-law row excludes, and it is worth pinning because it confirms
    # WHY the exclusion is there. One side of the connecting mating has a step and the other has
    # none, so exactly ONE factor of (1+rho_y)/2 appears -- not the two of the in-law row. That is
    # the p_i of the retired segment law, and the count of
    # those factors is the number of sides carrying at least one step, which is what makes
    # dtilde = 2 the smallest case with the symmetric squared form.
    for kid, step_parent in (("E", "C"), ("G", "B")):
        expected = rho_g * V_A * (1 + rho_y) / 2
        assert sp.simplify(e.cov(f"g_{kid}", f"g_{step_parent}") - expected) == 0, \
            f"step-parent {kid},{step_parent}"
        # and NOT the all-rho_g form, which is the error the in-law row guards against
        assert sp.simplify(e.cov(f"g_{kid}", f"g_{step_parent}") - rho_g * V_A * (1 + rho_g) / 2) != 0
        checked += 2

    return checked


# ----------------------------------------------------------------------------------------------
# Section 2.3.4: the worked example path. Four mating chains joined by three lineal chains -- the
# smallest pedigree that shows BOTH ways a path can meet a mating chain, which is the whole point
# of the figure:
#
#   * M(D,F) = (D, E, F) is met at a SINGLE individual on each side, because on both sides the
#     chain member is the *descendant* of its lineal chain (A is above D, I is above F).
#   * M(I,L) = (I, J, K, L) carries a COUPLE at each of its ends, because there the chain member
#     is the *ancestor* of its lineal chain -- I and J are both parents of H, K and L both of B.
#     This is the mean-parent device of eq:mean-parent, and it is forced by the text's rule that
#     a path ascending into a mating chain must use the chain containing BOTH parents, hence
#     begin at the outer one.
#
# This figure is drawn rather than rendered from a pathMgr model: a path diagram carries one node
# per *variable*, and what the text needs here is one node per *individual*. The pedigree is
# nonetheless built as a pathMgr model in check_path_example, so the wiring the picture shows and
# the algebra the text states are checked against each other.
# ----------------------------------------------------------------------------------------------

#: (name, x, y, on-the-path) per individual. Generations run DOWN the page, oldest at the top, and
#: every child sits at the exact midpoint of its two parents -- which is what keeps all twelve
#: transmission edges short, uncrossed, and readable without labels.
PATH_EX_NODES = (
    ("I", 5.50, 4.50, True),   ("J", 6.50, 4.50, True),
    ("K", 8.00, 4.50, True),   ("L", 9.50, 4.50, True),
    ("A", 0.00, 3.00, True),   ("M", 2.00, 3.00, False),
    ("N", 5.00, 3.00, False),  ("H", 6.00, 3.00, True),
    ("B", 8.75, 3.00, True),
    ("C", 1.00, 1.50, True),   ("O", 3.00, 1.50, False),
    ("P", 4.50, 1.50, False),  ("G", 5.50, 1.50, True),
    ("D", 2.00, 0.00, True),   ("E", 3.50, 0.00, True),
    ("F", 5.00, 0.00, True),
)
PATH_EX_FOUNDERS = ("A", "M", "O", "P", "N", "I", "J", "K", "L", "E")
PATH_EX_KIDS = (("C", "A", "M"), ("D", "C", "O"), ("H", "I", "J"),
                ("G", "H", "N"), ("F", "G", "P"), ("B", "K", "L"))
PATH_EX_MATINGS = (("A", "M"), ("C", "O"), ("G", "P"), ("H", "N"),
                   ("I", "J"), ("J", "K"), ("K", "L"), ("D", "E"), ("E", "F"))
#: the generation row labels, top to bottom, keyed on the y of the row
PATH_EX_GENERATIONS = ((4.50, "t"), (3.00, "t+1"), (1.50, "t+2"), (0.00, "t+3"))

#: An individual is ON the path exactly when the path's own list of chains names them: the three
#: lineal chains L(A,D), L(F,I) and L(L,B), and the two mating chains M(D,F) and M(I,L). The four
#: unhighlighted people are the mates no chain names. They are drawn because the text asks for
#: both parents of everyone on a lineal chain, and they are NOT highlighted because their
#: contribution is not a separate term -- it is the rho inside the transmission coefficient.
PATH_EX_ON_PATH = frozenset(n for n, _, _, on in PATH_EX_NODES if on)

#: The edges the path's chains actually TRAVERSE, which is not the same as the edges joining two
#: highlighted people. A lineal chain ascends into a mating chain through the OUTER parent alone,
#: so J -> H and K -> B are left cold even though J, K, H and B are all on the path: J and K are
#: reached along the mating chain, not by a meiosis. Their contribution is the inner-parent term
#: inside w, not a step of the path -- which is exactly what the figure should show.
PATH_EX_EDGES = frozenset({
    ("A", "C"), ("C", "D"),                     # L(A,D), descending
    ("I", "H"), ("H", "G"), ("G", "F"),         # L(F,I), ascending through the outer parent I
    ("L", "B"),                                 # L(L,B), descending from the outer parent L
    ("D", "E"), ("E", "F"),                     # M(D,F)
    ("I", "J"), ("J", "K"), ("K", "L"),         # M(I,L)
})


#: v2 calls arbitrary individuals i and j, so its copy of the figure names the probands i and j.
#: The I and J already in the pedigree would then read as the probands' capitals, so they become
#: Q and R. Only the drawn names change: node ids, and every check, keep v1's letters.
PATH_EX_V2_NAMES = {"A": "i", "B": "j", "I": "Q", "J": "R"}


def path_example_pedigree(names: dict[str, str] | None = None) -> str:
    """The bare tikzpicture for the worked example path. `names` replaces the drawn name of the
    named individuals.

    Highlighted edges are exactly the ones the path's chains traverse, PATH_EX_EDGES.
    """
    names = names or {}
    on = PATH_EX_ON_PATH
    out = [
        r"\definecolor{pmCPath9}{HTML}{999999}",
        r"\definecolor{pmCPathR}{HTML}{B03A2E}",
        r"\definecolor{pmCPathB}{HTML}{1F77B4}",
        r"\begin{tikzpicture}[",
        r"  every node/.style={font=\small},",
        r"  pmPerson/.style={draw=black, fill=pmCPathB!12, circle, inner sep=0.04cm,",
        r"                   minimum size=0.60cm},",
        r"  pmPersonOff/.style={draw=pmCPath9, text=pmCPath9, fill=white, circle,",
        r"                      inner sep=0.04cm, minimum size=0.60cm},",
        r"  pmDirected/.style={-{Stealth[length=2mm]}, line width=0.9pt},",
        r"  pmDirectedOff/.style={-{Stealth[length=1.7mm]}, line width=0.7pt, draw=pmCPath9},",
        r"  pmCopath/.style={line width=1.6pt, draw=pmCPathR},",
        r"  pmCopathOff/.style={line width=1.6pt, draw=pmCPath9},",
        r"  pmGen/.style={font=\footnotesize, text=pmCPath9, anchor=east},",
        r"]",
    ]
    for y, lab in PATH_EX_GENERATIONS:
        out.append(rf"  \node[pmGen] at (-0.700,{y:.3f}) {{${lab}$}};")
    for name, x, y, is_on in PATH_EX_NODES:
        style = "pmPerson" if is_on else "pmPersonOff"
        out.append(rf"  \node[{style}] ({name}) at ({x:.3f},{y:.3f}) "
                   rf"{{${names.get(name, name)}$}};")
    for child, a, b in PATH_EX_KIDS:
        for parent in (a, b):
            live = (parent, child) in PATH_EX_EDGES
            out.append(rf"  \draw[{'pmDirected' if live else 'pmDirectedOff'}] "
                       rf"({parent}) -- ({child});")
    for a, b in PATH_EX_MATINGS:
        live = (a, b) in PATH_EX_EDGES or (b, a) in PATH_EX_EDGES
        out.append(rf"  \draw[{'pmCopath' if live else 'pmCopathOff'}] ({a}) -- ({b});")
    out.append(r"\end{tikzpicture}")
    return "\n".join(out)


#: The step-sibling pedigree drawn one node per PERSON, in the style of path_example_pedigree:
#: parents in a row on top, each child centred under its two parents. Same people, matings and
#: children as STEP_SIB_*, so check_step_sib_figure covers it as well.
STEP_SIB_PEOPLE_NODES = (
    ("A", 0.00, 1.50), ("B", 2.00, 1.50), ("C", 4.00, 1.50), ("D", 6.00, 1.50),
    ("E", 1.00, 0.00), ("F", 3.00, 0.00), ("G", 5.00, 0.00),
)
STEP_SIB_PEOPLE_GENERATIONS = ((1.50, "t"), (0.00, "t+1"))


def step_sib_people() -> str:
    """The bare tikzpicture for the step-sibling pedigree, one node per individual."""
    out = [
        r"\definecolor{pmCPath9}{HTML}{999999}",
        r"\definecolor{pmCPathR}{HTML}{B03A2E}",
        r"\definecolor{pmCPathB}{HTML}{1F77B4}",
        r"\begin{tikzpicture}[",
        r"  every node/.style={font=\small},",
        r"  pmPerson/.style={draw=black, fill=pmCPathB!12, circle, inner sep=0.04cm,",
        r"                   minimum size=0.60cm},",
        r"  pmDirected/.style={-{Stealth[length=2mm]}, line width=0.9pt},",
        r"  pmCopath/.style={line width=1.6pt, draw=pmCPathR},",
        r"  pmGen/.style={font=\footnotesize, text=pmCPath9, anchor=east},",
        r"]",
    ]
    for y, lab in STEP_SIB_PEOPLE_GENERATIONS:
        out.append(rf"  \node[pmGen] at (-0.700,{y:.3f}) {{${lab}$}};")
    for name, x, y in STEP_SIB_PEOPLE_NODES:
        out.append(rf"  \node[pmPerson] ({name}) at ({x:.3f},{y:.3f}) {{${name}$}};")
    for child, a, b in STEP_SIB_KIDS:
        for parent in (a, b):
            out.append(rf"  \draw[pmDirected] ({parent}) -- ({child});")
    for a, b in STEP_SIB_MATINGS:
        out.append(rf"  \draw[pmCopath] ({a}) -- ({b});")
    out.append(r"\end{tikzpicture}")
    return "\n".join(out)


def check_path_example() -> int:
    """Assert what the example figure and its surrounding text claim about this pedigree.

    The payoff is the last block: the whole covariance between the two probands is the PRODUCT of
    one factor per chain, with the two mating chains contributing in the two different ways the
    figure is drawn to show. That product is the thing the next subsection states, so it is
    checked here against pathMgr rather than trusted.
    """
    model, e = _pedigree(PATH_EX_FOUNDERS, PATH_EX_KIDS, PATH_EX_MATINGS, "path example")
    V_A, V_E, rho_y = (model.sym(s) for s in ("V_A", "V_E", "rho_y"))
    V_P = V_A + V_E
    rho_g = rho_y * V_A / V_P
    lam_g, lam_y = (1 + rho_g) / 2, (1 + rho_y) / 2
    # sp.cancel is the canonical exact test for equality of rational functions, which is all
    # these covariances are.
    eq = lambda a, b: sp.cancel(a - b) == 0
    checked = 0

    everyone = [n for n, _, _, _ in PATH_EX_NODES]
    assert sorted(everyone) == sorted(PATH_EX_FOUNDERS + tuple(k for k, _, _ in PATH_EX_KIDS)), \
        "the drawn nodes and the modelled pedigree are not the same people"

    # equilibrium, so the picture may be read anywhere: every genetic value carries V_A and every
    # phenotype V_P, children included.
    for w in everyone:
        assert eq(e.var(f"g_{w}"), V_A), f"Var[g_{w}]"
        assert eq(e.var(f"y_{w}"), V_P), f"Var[y_{w}]"
        checked += 2

    # -- the pedigree is the one the text describes --------------------------------------------
    assert _no_mating_loops(PATH_EX_MATINGS, "I"), "[No-mating-loops] fails at I"
    for w in everyone:
        assert _no_mating_loops(PATH_EX_MATINGS, w), f"[No-mating-loops] fails at {w}"
        checked += 1
    # M_2 is crossed in two matings, and A and B are in the same generation
    assert _nmu(PATH_EX_MATINGS, "D", "F") == 2, "N_mu(D,F)"
    # The drawn rows ARE the generations: read t_X off each node's y, hand the founders' rows to
    # _generations, and let it derive the children's. Its own [Discrete-generations] assertion --
    # that a child's two parents sit in one generation -- then tests the layout, and comparing
    # what it derives against the drawn rows tests the rest. Six founders here are married-in and
    # so do NOT sit at the root, which is exactly the case the dict form exists for.
    row = {name: i for i, (y, _) in enumerate(PATH_EX_GENERATIONS)
           for name, _, ny, _ in PATH_EX_NODES if ny == y}
    assert len(row) == len(PATH_EX_NODES), "two individuals drawn at one coordinate"
    gen = _generations({f: row[f] for f in PATH_EX_FOUNDERS}, PATH_EX_KIDS)
    for name in everyone:
        assert gen[name] == row[name], f"{name} is drawn in the wrong row"
        checked += 1
    assert gen["A"] == gen["B"], "A and B should sit in the same generation"
    checked += 1
    # every individual on a lineal chain has both parents drawn, except that chain's oldest
    parents = {c: (a, b) for c, a, b in PATH_EX_KIDS}
    for chain in (("A", "C", "D"), ("I", "H", "G", "F"), ("L", "B")):
        for younger in chain[1:]:
            assert younger in parents, f"{younger} is on a lineal chain with no parents drawn"
            checked += 1
        assert chain[0] not in parents, f"{chain[0]} is the oldest on its chain and needs no parents"
        checked += 1

    # -- highlighting: the drawn edges are exactly the ones the chain list traverses -----------
    # Every highlighted edge must be a real edge of the pedigree, must join two highlighted
    # people, and must be walked by one of the five chains; and the two edges that join
    # highlighted people WITHOUT being walked -- J -> H and K -> B, the inner parents -- must be
    # absent. That last clause is the one the figure was redrawn for.
    real = {(par, kid) for kid, a, b in PATH_EX_KIDS for par in (a, b)}
    real |= set(PATH_EX_MATINGS) | {(b, a) for a, b in PATH_EX_MATINGS}
    assert PATH_EX_EDGES <= real, PATH_EX_EDGES - real
    for a, b in PATH_EX_EDGES:
        assert a in PATH_EX_ON_PATH and b in PATH_EX_ON_PATH, (a, b)
        checked += 1
    walked = {("A", "C"), ("C", "D")} | {("I", "H"), ("H", "G"), ("G", "F")} | {("L", "B")}
    walked |= {("D", "E"), ("E", "F"), ("I", "J"), ("J", "K"), ("K", "L")}
    assert PATH_EX_EDGES == walked, PATH_EX_EDGES ^ walked
    assert ("J", "H") not in PATH_EX_EDGES and ("K", "B") not in PATH_EX_EDGES, \
        "the inner parents must not be drawn as steps of the path"
    checked += 2

    # -- the covariance is a product of one factor per chain -----------------------------------
    # Chain-by-chain, left to right:
    #   lambda^2         A down two meioses to D, a SINGLE entry (A is the ancestor, D is not)
    #   rho_g rho_y      M_2 at N_mu = 2, single entry at each end            [eq:chain-g]
    #   lambda_g^2       F up to H, two of the three meioses; the third is inside the entry sum
    #   entry            the couple {I,J} against the couple {K,L}     [eq:chain-weight]
    # and the entry sum is the four-term sum over the couples' cross mating distances, which is
    # eq:chain-weight-cases at N_S = 0, N_U = 2, N_mu = 3.
    c = lambda n: V_A if n == 0 else rho_g * rho_y ** (n - 1) * V_A
    cross = {("J", "K"): 1, ("I", "K"): 2, ("J", "L"): 2, ("I", "L"): 3}
    for (x, y), n in cross.items():
        assert _nmu(PATH_EX_MATINGS, x, y) == n, f"N_mu({x},{y})"
        checked += 1
    entry = sum(sp.Rational(1, 4) * c(n) for n in cross.values())
    assert eq(entry, rho_g * lam_y ** 2 * V_A), "the four-term entry sum is not rho_g (1+rho_y)^2/4"
    checked += 1

    core = (rho_g * rho_y) * lam_g ** 2 * entry
    for a, b, want in (("g_A", "g_B", lam_g ** 2 * core), ("g_A", "y_B", lam_g ** 2 * core),
                       ("y_A", "g_B", lam_y * lam_g * core), ("y_A", "y_B", lam_y * lam_g * core)):
        assert eq(e.cov(a, b), want), f"path product for Cov[{a},{b}]"
        checked += 1
    # B's level does not move the covariance and A's does: A is the ancestor of its own lineal
    # chain and B is the descendant of its, which is the whole up-versus-down asymmetry.
    assert eq(e.cov("g_A", "g_B"), e.cov("g_A", "y_B")), "B's level should not matter"
    assert not eq(e.cov("g_A", "g_B"), e.cov("y_A", "g_B")), "A's level should matter"
    checked += 2

    # and the naive reading -- one route through the J-K mating, three separate meioses up and
    # one down -- is NOT the answer. It misses by exactly the couple bookkeeping, (lambda_g/lambda_y)^2,
    # so a figure drawn with single entries on M_3 would state something false.
    naive = lam_g ** 2 * (rho_g * rho_y) * lam_g ** 3 * rho_g * lam_g * V_A
    assert eq(sp.cancel(naive / e.cov("g_A", "g_B")), lam_g ** 2 / lam_y ** 2), "naive-route gap"
    checked += 1

    return checked

# ----------------------------------------------------------------------------------------------
# Section 2.3.5: the path-coefficient product. This is the check of the section's payload --
# eq:path-product, eq:chain-weight, eq:chain-weight-cases, eq:proband-correction and
# eq:path-product-pheno -- written here exactly as the document states them and evaluated against
# pathMgr on a pedigree carrying every standard relationship class.
#
# The point of doing it class by class rather than on one big pedigree: the formula has to land on
# the classical results (full sibs and parent-offspring both at (1+rho_g)/2, uncle-nephew and
# grandparent both at its square) from different rows of the case split, and those coincidences
# are the evidence that the general machinery is right rather than tuned.
# ----------------------------------------------------------------------------------------------

#: m--p mated with kids a, b (full sibs); p also mated q, giving h (half sib of a and b); q also
#: mated r, giving s (step sib); a, b, h, s each mate out to give A, B, H2, S; and cx--cy give cw,
#: who mates a -- so m and cx are the two grandparents of a couple's child, i.e. co-parents-in-law.
PATH_CLS_FOUNDERS = ("m", "p", "q", "r", "ax", "bx", "hx", "sx", "cx", "cy")
PATH_CLS_KIDS = (("a", "m", "p"), ("b", "m", "p"), ("h", "p", "q"), ("s", "q", "r"),
                 ("A", "a", "ax"), ("B", "b", "bx"), ("H2", "h", "hx"), ("S", "s", "sx"),
                 ("cw", "cx", "cy"))
PATH_CLS_MATINGS = (("m", "p"), ("p", "q"), ("q", "r"), ("a", "ax"), ("b", "bx"),
                    ("h", "hx"), ("s", "sx"), ("cx", "cy"), ("a", "cw"))

#: (name, probands, [N_L per lineal chain], [(N_mu, N_U) per mating chain], C-kind per proband).
#: A C-kind is where the proband sits: the young or old end of a lineal chain, or on a mating
#: chain -- the three cases of eq:proband-correction.
PATH_CLS_CASES = (
    ("mates",             ("m", "p"),   (),      ((1, 0),),                 ("mating", "mating")),
    ("parent-offspring",  ("m", "a"),   (1,),    (),                        ("old", "young")),
    ("grandparent",       ("m", "A"),   (2,),    (),                        ("old", "young")),
    ("full sibs",         ("a", "b"),   (1, 1),  ((1, 2),),                 ("young", "young")),
    ("half sibs",         ("a", "h"),   (1, 1),  ((2, 2),),                 ("young", "young")),
    ("step sibs",         ("a", "s"),   (1, 1),  ((3, 2),),                 ("young", "young")),
    ("uncle-nephew",      ("a", "B"),   (1, 2),  ((1, 2),),                 ("young", "young")),
    ("first cousins",     ("A", "B"),   (2, 2),  ((1, 2),),                 ("young", "young")),
    ("half cousins",      ("A", "H2"),  (2, 2),  ((2, 2),),                 ("young", "young")),
    ("step cousins",      ("A", "S"),   (2, 2),  ((3, 2),),                 ("young", "young")),
    ("step-child",        ("m", "h"),   (1,),    ((2, 1),),                 ("mating", "young")),
    ("mother-in-law",     ("ax", "m"),  (1,),    ((1, 0),),                 ("mating", "old")),
    ("co-parents-in-law", ("m", "cx"),  (1, 1),  ((1, 0),),                 ("old", "old")),
    ("spouses of sibs",   ("ax", "bx"), (1, 1),  ((1, 0), (1, 2), (1, 0)),  ("mating", "mating")),
)


def check_path_formula() -> int:
    """Assert eq:path-product and everything it is assembled from."""
    model, e = _pedigree(PATH_CLS_FOUNDERS, PATH_CLS_KIDS, PATH_CLS_MATINGS, "path classes")
    V_A, V_E, rho_y = (model.sym(s) for s in ("V_A", "V_E", "rho_y"))
    V_P = V_A + V_E
    h2 = V_A / V_P
    rho_g = rho_y * h2
    # the document writes these out rather than naming them; the two transmission coefficients
    lam_g, lam_y = (1 + rho_g) / 2, (1 + rho_y) / 2
    eq = lambda x, y: sp.cancel(x - y) == 0
    checked = 0

    # -- eq:chain-weight -----------------------------------------------------------------------
    c = lambda n: sp.Integer(1) if n == 0 else rho_g * rho_y ** (n - 1)
    def w(N, U):
        return sum(sp.binomial(U, s) * c(abs(N - s)) for s in range(U + 1)) / 2 ** U

    # -- eq:chain-weight-cases, and N_S = max(0, N_U + 1 - N_mu) as the text's three cases ------
    def w_cases(N, U):
        N_S = max(0, U + 1 - N)
        if N_S == 2:
            return lam_g
        if N_S == 1:
            return (1 + 2 * rho_g + rho_g * rho_y) / 4
        return rho_g * rho_y ** (N - 1 - U) * lam_y ** U
    # the two forms agree everywhere the case form is defined, and the third case is exactly the
    # binomial theorem -- which is why it needs N_mu >= N_U + 1 and the first two exist at all
    for U in (0, 1, 2):
        for N in range(1, 7):
            if max(0, U + 1 - N) == 1 and U == 1:
                continue  # N_mu = N_U = 1 is a meiosis, absorbed into a lineal chain
            assert eq(w(N, U), w_cases(N, U)), f"w({N},{U}) case form"
            checked += 1
        for N in range(U + 1, 7):
            assert eq(w(N, U), rho_g * rho_y ** (N - 1 - U) * lam_y ** U), f"w({N},{U}) closed"
            checked += 1

    # -- eq:proband-correction -----------------------------------------------------------------
    C = {"young": sp.Integer(1), "old": (1 + rho_y) / (1 + rho_g), "mating": rho_y / rho_g}
    assert eq(C["mating"], 1 / h2), "C for a proband on a mating chain should be 1/h^2"
    checked += 1

    # -- eq:path-product, class by class -------------------------------------------------------
    for name, (X, Y), lineals, matings, kinds in PATH_CLS_CASES:
        # the declared N_mu of each mating chain has to be the pedigree's own
        want = V_A * lam_g ** (sum(lineals) - sum(U for _, U in matings))
        for N, U in matings:
            want *= w(N, U)
        assert eq(e.cov(f"g_{X}", f"g_{Y}"), want), f"eq:path-product for {name}"
        # eq:path-product-pheno, and the two mixed readings that take only one correction
        CX, CY = C[kinds[0]], C[kinds[1]]
        assert eq(e.cov(f"y_{X}", f"y_{Y}"), CX * CY * want), f"eq:path-product-pheno for {name}"
        assert eq(e.cov(f"y_{X}", f"g_{Y}"), CX * want), f"C_A alone for {name}"
        assert eq(e.cov(f"g_{X}", f"y_{Y}"), CY * want), f"C_B alone for {name}"
        checked += 4

    # the two coincidences the text points at, arrived at from different rows of the case split
    assert eq(w(1, 2), lam_g), "full sibs should land on the transmission coefficient"
    assert eq(e.cov("g_a", "g_b"), e.cov("g_m", "g_a")), "full sibs == parent-offspring"
    assert eq(e.cov("g_a", "g_B"), e.cov("g_m", "g_A")), "uncle-nephew == grandparent"
    checked += 3

    # -- the worked example: Figure 6's own numbers, as the text prints them --------------------
    _, ex = _pedigree(PATH_EX_FOUNDERS, PATH_EX_KIDS, PATH_EX_MATINGS, "path example")
    lineals, matings = (2, 3, 1), ((2, 0), (3, 2))
    assert sum(lineals) == 6 and sum(U for _, U in matings) == 2, "the text's counts"
    assert sum(lineals) - sum(U for _, U in matings) == 4, "the text's exponent"
    assert _nmu(PATH_EX_MATINGS, "D", "F") == 2 and _nmu(PATH_EX_MATINGS, "I", "L") == 3
    assert eq(w(2, 0), rho_g * rho_y), "w for M(D,F)"
    assert eq(w(3, 2), rho_g * lam_y ** 2), "w for M(I,L)"
    want = V_A * rho_g ** 2 * rho_y * lam_g ** 4 * lam_y ** 2
    assert eq(ex.cov("g_A", "g_B"), want), "the worked example's final line"
    checked += 6
    # A is the OLDEST individual on L(A,D), so it takes the old-end correction; B is the youngest
    # on L(L,B) and takes none. The two ends of one path, answered differently.
    assert eq(ex.cov("y_A", "y_B"), C["old"] * C["young"] * want), "the example's phenotypes"
    assert not eq(ex.cov("y_A", "y_B"), ex.cov("g_A", "g_B")), "A's level DOES move this one"
    checked += 2

    return checked

# ----------------------------------------------------------------------------------------------
# Section 2.3.5: the chain digraph of the example path. One node per chain, edges oriented from
# the older chain to the younger. The point of the picture is that N_U is just an out-degree:
# M(D,F) is a sink and has N_U = 0, M(I,L) is a source and has N_U = 2.
#
# Hand-laid for the same reason as the path figure: the nodes are CHAINS, which no pathMgr model
# has variables for. check_chain_digraph ties it back to the pedigree.
# ----------------------------------------------------------------------------------------------

#: (key, label, lower annotation, kind) in sequence order along the path. `kind` picks the shape:
#: a proband is a small circle, a lineal chain an ellipse, a mating chain a rectangle.
PATH_EX_DIGRAPH = (
    ("pA", r"$A$",          "",                                     "proband"),
    ("L1", r"$\Lin(A,D)$",  r"$\Nlin = 2$",                         "lineal"),
    ("M1", r"$\Mu(D,F)$",   r"$\Nmu = 2$\\$N_o = 0$",   "mating"),
    ("L2", r"$\Lin(F,I)$",  r"$\Nlin = 3$",                         "lineal"),
    ("M2", r"$\Mu(I,L)$",   r"$\Nmu = 3$\\$N_o = 2$",   "mating"),
    ("L3", r"$\Lin(L,B)$",  r"$\Nlin = 1$",                         "lineal"),
    ("pB", r"$B$",          "",                                     "proband"),
)

#: Edges as (tail, head), i.e. already oriented older -> younger. Derived by hand from the
#: generations in PATH_EX_NODES and asserted against them in check_chain_digraph.
PATH_EX_DIGRAPH_EDGES = (
    ("pA", "L1"), ("L1", "M1"), ("L2", "M1"), ("M2", "L2"), ("M2", "L3"), ("L3", "pB"),
)


#: v2 writes a lineal chain source first, \Lin(ancestor, descendant), because its arrow is
#: single-headed there; v1 writes it in the order the path visits it. Only L(F,I) is climbed,
#: so it is the only label that differs. v1 keeps its own file and stays byte-identical.
PATH_EX_DIGRAPH_V2_LABELS = {
    "pA": r"$i$", "L1": r"$\Lin(i,D)$", "L2": r"$\Lin(Q,F)$",
    "M2": r"$\Mu(Q,L)$", "L3": r"$\Lin(L,j)$", "pB": r"$j$",
}


def path_example_digraph(labels: dict[str, str] | None = None,
                         note_subs: dict[str, str] | None = None) -> str:
    """The bare tikzpicture for the chain digraph of the example path. `labels` replaces the
    label of the named nodes; `note_subs` rewrites macro names inside the notes (v2 writes the
    distances as \\dmu, \\dlin where v1 has \\Nmu, \\Nlin)."""
    labels = labels or {}
    note_subs = note_subs or {}
    x = {k: 2.15 * i for i, (k, _, _, _) in enumerate(PATH_EX_DIGRAPH)}
    out = [
        r"\definecolor{pmCPathB}{HTML}{1F77B4}",
        r"\definecolor{pmCPath9}{HTML}{999999}",
        r"\begin{tikzpicture}[",
        r"  every node/.style={font=\small},",
        r"  cdMating/.style={draw=black, fill=pmCPathB!14, rectangle, rounded corners=1pt,",
        r"                   inner sep=0.10cm, minimum height=0.62cm},",
        r"  cdLineal/.style={draw=black, fill=white, ellipse,",
        r"                   inner xsep=0.06cm, inner ysep=0.10cm, minimum height=0.62cm},",
        r"  cdProband/.style={draw=black, fill=pmCPathB!14, circle, inner sep=0.04cm,",
        r"                    minimum size=0.60cm},",
        r"  cdEdge/.style={-{Stealth[length=2mm]}, line width=0.9pt},",
        r"  cdNote/.style={font=\scriptsize, text=pmCPath9, align=center, anchor=north},",
        r"]",
    ]
    style = {"proband": "cdProband", "lineal": "cdLineal", "mating": "cdMating"}
    for key, label, note, kind in PATH_EX_DIGRAPH:
        label = labels.get(key, label)
        for old, new in note_subs.items():
            note = note.replace(old, new)
        out.append(rf"  \node[{style[kind]}] ({key}) at ({x[key]:.3f},0.000) {{{label}}};")
        if note:
            out.append(rf"  \node[cdNote] at ({x[key]:.3f},-0.460) {{{note}}};")
    for a, b in PATH_EX_DIGRAPH_EDGES:
        out.append(rf"  \draw[cdEdge] ({a}) -- ({b});")
    out.append(r"\end{tikzpicture}")
    return "\n".join(out)


def check_chain_digraph() -> int:
    """Assert the digraph is the example path's, and that N_U really is an out-degree.

    The identity N_U = out-degree is definitional, not empirical, so what is worth asserting is
    that the ORIENTATION drawn in the figure is the one the pedigree's generations force, and
    that reading out-degrees off it reproduces the N_U values Section 2.3.7 uses.
    """
    keys = [k for k, _, _, _ in PATH_EX_DIGRAPH]
    checked = 0

    # -- the digraph's undirected shape is the path's own chain sequence -----------------------
    undirected = {frozenset(e) for e in PATH_EX_DIGRAPH_EDGES}
    want = {frozenset(p) for p in zip(keys, keys[1:])}
    assert undirected == want, undirected ^ want
    checked += 1

    # -- every edge is oriented older -> younger, by the generations of the drawn pedigree -----
    # The pedigree figure puts the oldest generation at the top, which in tikz coordinates is
    # the LARGEST y, so a larger y is an older individual. Each
    # lineal chain is declared by the individual at each of its two ends, and each end names the
    # digraph node attached there; the edge then has to run from the node at the OLD end into
    # the lineal chain, and out of the lineal chain into the node at its YOUNG end.
    row = {name: y for name, _, y, _ in PATH_EX_NODES}
    ends = {"L1": ("A", "D"), "L2": ("I", "F"), "L3": ("L", "B")}   # (older end, younger end)
    at = {("L1", "A"): "pA", ("L1", "D"): "M1",
          ("L2", "I"): "M2", ("L2", "F"): "M1",
          ("L3", "L"): "M2", ("L3", "B"): "pB"}
    derived = set()
    for lin, (older, younger) in ends.items():
        assert row[older] > row[younger], f"{lin}: {older} is not older than {younger}"
        derived.add((at[(lin, older)], lin))
        derived.add((lin, at[(lin, younger)]))
        checked += 1
    assert derived == set(PATH_EX_DIGRAPH_EDGES), derived ^ set(PATH_EX_DIGRAPH_EDGES)
    checked += 1
    # a mating chain really does sit inside one generation, which is what makes the orientation
    # of every edge well defined rather than a tie
    for k, members in (("M1", ("D", "E", "F")), ("M2", ("I", "J", "K", "L"))):
        assert len({row[v] for v in members}) == 1, f"{k} spans more than one generation"
        checked += 1

    # -- N_U = out-degree, for the values Section 2.3.7 quotes ---------------------------------
    outdeg = collections.Counter(a for a, _ in PATH_EX_DIGRAPH_EDGES)
    indeg = collections.Counter(b for _, b in PATH_EX_DIGRAPH_EDGES)
    assert outdeg["M1"] == 0 and outdeg["M2"] == 2, (outdeg["M1"], outdeg["M2"])
    checked += 2
    # a lineal chain always has exactly one older end and one younger end
    for k in ("L1", "L2", "L3"):
        assert indeg[k] == 1 and outdeg[k] == 1, (k, indeg[k], outdeg[k])
        checked += 2
    # the probands: A is a source (it is the oldest individual on L(A,D)) and B a sink, which is
    # what gives them different proband corrections in eq:proband-correction
    assert outdeg["pA"] == 1 and indeg["pA"] == 0, "A should be a source"
    assert outdeg["pB"] == 0 and indeg["pB"] == 1, "B should be a sink"
    checked += 2

    return checked

def check_one_step_rules() -> int:
    """Assert the two one-step relations behind the descent factor, and that their condition
    is necessary. (These predate the current text; the surviving statement is eq:lineal-g.)

    Both are boxed with a precondition -- no chain from i to P may cross any of P's matings -- and
    a precondition nobody tests is a precondition nobody believes. So this checks a case where it
    holds and a case where it does not, and pins the wrong answer that follows from ignoring it.
    """
    checked = 0

    # P and Pm are mates with two children A and B; B mates Bm and they have a child j.
    # i = A is a SIBLING of B, so no chain from A to B crosses a mating of B: condition holds.
    model, e = _pedigree(
        ("P", "Pm", "Bm"),
        (("A", "P", "Pm"), ("B", "P", "Pm"), ("j", "B", "Bm")),
        (("P", "Pm"), ("B", "Bm")),
        "sibling pair, one with a child",
    )
    V_A, V_E, rho_y = (model.sym(s) for s in ("V_A", "V_E", "rho_y"))
    V_P = V_A + V_E
    rho_g = rho_y * V_A / V_P

    # the condition itself, stated as the thing it actually means: Cov[g_A, e_B] = 0
    assert sp.simplify(e.cov("g_A", "y_B") - e.cov("g_A", "g_B")) == 0, "Cov[g_A, e_B] != 0"
    checked += 1
    base = e.cov("g_A", "g_B")
    # crossing B's mating scales A's covariance by rho_g
    assert sp.simplify(e.cov("g_A", "g_Bm") - rho_g * base) == 0, "crossing a mating costs rho_g"
    checked += 1
    # descending to B's child scales it by (1+rho_g)/2 -- the one-step form of eq:lineal-g
    assert sp.simplify(e.cov("g_A", "g_j") - (1 + rho_g) / 2 * base) == 0, "one-step descent"
    checked += 1

    # NOW THE CONDITION VIOLATED, which is the case the text works through. E is a child of B
    # by A, so E reaches C both through B's phenotype AND through A, who was matched to that
    # phenotype. Cov[g_E, e_p2] is therefore nonzero and the rho_g scaling does not apply.
    m2, e2 = step_sib_pedigree()
    V_A2, V_E2, rho_y2 = (m2.sym(s) for s in ("V_A", "V_E", "rho_y"))
    V_P2 = V_A2 + V_E2
    rho_g2 = rho_y2 * V_A2 / V_P2
    assert sp.simplify(e2.cov("g_E", "y_B") - e2.cov("g_E", "g_B")) != 0, \
        "the condition should FAIL for a child of P"
    checked += 1
    # the true value, and the value the rule would have given -- the two the document prints
    truth = rho_g2 * (1 + rho_y2) * V_A2 / 2
    naive = rho_g2 * (1 + rho_g2) * V_A2 / 2
    assert sp.simplify(e2.cov("g_E", "g_C") - truth) == 0, "step-child true value"
    assert sp.simplify(e2.cov("g_E", "g_B") * rho_g2 - naive) == 0, "step-child naive value"
    assert sp.simplify(truth - naive) != 0, "the two must differ"
    checked += 3

    return checked


def _tidy(expr, b1, b2, V_E, V_A, V_P):
    """Rewrite in terms of V_A and V_P, which is how the writeup states these."""
    e = sp.expand(expr)
    # b2**2 -> V_A - b1**2 turns every sum of squares into V_A, including inside b2**4
    e = sp.expand(e.subs(b2**2, V_A - b1**2))
    e = sp.expand(e.subs(V_E, V_P - V_A))
    return sp.simplify(sp.factor(e))


def check_mated_pair_2v() -> int:
    """Assert the writeup's two tables entry by entry. Returns the number of entries checked."""
    model = mated_pair_2v()
    issues = [i for i in model.validate() if i.severity == "error"]
    assert not issues, issues
    engine = pm.RAMEngine(model)

    b1, b2, V_E, rho_y = (model.sym(s) for s in ("beta_1", "beta_2", "V_E", "rho_y"))
    V_A, V_P = sp.symbols("V_A V_P", positive=True)

    def cov(a, b):
        return _tidy(engine.cov(a, b), b1, b2, V_E, V_A, V_P)

    # -- Table 1: within one individual (stated for the maternal member; the paternal member is
    #    identical by construction, and that is asserted rather than assumed) -------------------
    within = {
        ("x_m1", "x_m1"): sp.Integer(1),
        ("x_m1", "x_m2"): sp.Integer(0),
        ("x_m1", "g_m"): b1,
        ("x_m1", "e_m"): sp.Integer(0),
        ("x_m1", "y_m"): b1,
        ("x_m2", "x_m2"): sp.Integer(1),
        ("x_m2", "g_m"): b2,
        ("x_m2", "e_m"): sp.Integer(0),
        ("x_m2", "y_m"): b2,
        ("g_m", "g_m"): V_A,
        ("g_m", "e_m"): sp.Integer(0),
        ("g_m", "y_m"): V_A,
        ("e_m", "e_m"): V_P - V_A,   # V_E
        ("e_m", "y_m"): V_P - V_A,   # V_E
        ("y_m", "y_m"): V_P,
    }
    checked = 0
    for (a, b), expected in within.items():
        got = cov(a, b)
        assert sp.simplify(got - expected) == 0, f"Cov[{a},{b}]: got {got}, table says {expected}"
        # the same entry with m and p swapped must agree
        mirror = cov(a.replace("_m", "_p"), b.replace("_m", "_p"))
        assert sp.simplify(mirror - expected) == 0, f"m/p asymmetry at Cov[{a},{b}]: {mirror}"
        checked += 2

    # -- Table 2: between the two mates. The claim is stronger than a list of entries: every
    #    cross-mate covariance is the OUTER PRODUCT of each variable's covariance with its own
    #    phenotype, scaled by the co-path coefficient rho_y / V_P. Assert that form directly,
    #    which covers all 25 entries at once and is the statement the writeup makes. -----------
    # Checked on the engine's raw output rather than the tidied form, so the rewriting in
    # `_tidy` cannot be what makes the two sides agree.
    mu_raw = rho_y / (b1**2 + b2**2 + V_E)
    for a in ("x_m1", "x_m2", "g_m", "e_m", "y_m"):
        for b in ("x_p1", "x_p2", "g_p", "e_p", "y_p"):
            got = engine.cov(a, b)
            leg_a = engine.cov(a, "y_m")
            leg_b = engine.cov("y_p", b)
            assert sp.simplify(got - leg_a * mu_raw * leg_b) == 0, (
                f"leg rule fails at Cov[{a},{b}]: {got} != {leg_a} * {mu_raw} * {leg_b}"
            )
            checked += 1

    # -- the four cross-mate entries the writeup writes out in full ---------------------------
    named = {
        ("x_m1", "x_p1"): b1**2 * rho_y / V_P,
        ("x_m1", "x_p2"): b1 * b2 * rho_y / V_P,
        ("g_m", "g_p"): V_A**2 * rho_y / V_P,
        ("e_m", "g_p"): V_A * (V_P - V_A) * rho_y / V_P,
        ("y_m", "y_p"): rho_y * V_P,
    }
    for (a, b), expected in named.items():
        got = cov(a, b)
        assert sp.simplify(got - expected) == 0, f"Cov[{a},{b}]: got {got}, table says {expected}"
        checked += 1

    # -- rho_g: the induced genetic correlation is rho_y h^2, not rho_y ------------------------
    rho_g = sp.simplify(cov("g_m", "g_p") / sp.sqrt(cov("g_m", "g_m") * cov("g_p", "g_p")))
    assert sp.simplify(rho_g - rho_y * V_A / V_P) == 0, rho_g
    checked += 1

    # -- and the trap: a bidirected edge in place of the co-path reaches none of the causes ----
    bidirected = pm.from_text(
        MATED_PAIR_2V.replace("y_m -- [rho_y]*y_p", "y_m ~~ rho_y*V_P_sym*y_p").replace(
            "positive: V_E", "positive: V_E, V_P_sym"
        ),
        name="mated pair, bidirected instead of co-path",
    )
    other = pm.RAMEngine(bidirected)
    assert other.cov("x_m1", "x_p1") == 0, other.cov("x_m1", "x_p1")
    assert other.cov("g_m", "g_p") == 0, other.cov("g_m", "g_p")
    checked += 2

    return checked


def check_allele_level() -> int:
    """Assert the allele-level facts the text states for the base population.

    These are the ones that justify putting the alleles at the bottom of the model rather than
    the genotypes: the allele variance is fixed at 1/2, a^(0) and s^(0) are zero here, and each of
    the four cross-mate allele pairs carries exactly a quarter of the genotype covariance.
    """
    model = mated_pair_2v()
    engine = pm.RAMEngine(model)
    b1, b2, V_E, rho_y = (model.sym(s) for s in ("beta_1", "beta_2", "V_E", "rho_y"))
    V_P = b1**2 + b2**2 + V_E
    betas = {1: b1, 2: b2}
    checked = 0

    for who in "mp":
        for origin in ("mat", "pat"):
            for k in (1, 2):
                # eq:skk -- s^(t)_kk = 1/2, the convention every later formula relies on
                assert engine.var(_z(who, origin, k)) == sp.Rational(1, 2)
                checked += 1
        # eq:as-gen0, exhaustively rather than on a representative pair: EVERY a^(0)_kl is zero
        # (both orderings of the two gametes), and every off-diagonal s^(0)_kl is zero.
        for k in (1, 2):
            for lidx in (1, 2):
                for u, v in (("mat", "pat"), ("pat", "mat")):
                    got = engine.cov(_z(who, u, k), _z(who, v, lidx))       # a^(0)_kl
                    assert got == 0, f"a^(0)_{k}{lidx} = {got}, expected 0"
                    checked += 1
                if lidx == k:
                    continue
                for origin in ("mat", "pat"):
                    got = engine.cov(_z(who, origin, k), _z(who, origin, lidx))   # s^(0)_kl
                    assert got == 0, f"s^(0)_{k}{lidx} = {got}, expected 0"
                    checked += 1
        # ... so eq:varx-a gives Var[x] = 1 + 2 a^(0)_kk = 1, and only here
        for k in (1, 2):
            assert sp.simplify(engine.var(f"x_{who}{k}") - 1) == 0
            checked += 1

    # Across the mates, each of the four allele pairs carries a quarter, and they sum back to the
    # genotype-level covariance. This is the statement the figure's traced chain makes.
    for k in (1, 2):
        for lidx in (1, 2):
            total = 0
            for u in ("mat", "pat"):
                for v in ("mat", "pat"):
                    got = engine.cov(_z("m", u, k), _z("p", v, lidx))
                    want = betas[k] * betas[lidx] * rho_y / (4 * V_P)
                    assert sp.simplify(got - want) == 0, f"Cov[z_{u}_m{k}, z_{v}_p{lidx}]: {got}"
                    total += got
                    checked += 1
            assert sp.simplify(total - engine.cov(f"x_m{k}", f"x_p{lidx}")) == 0
            checked += 1
        # each allele contributes half of its variant's effect to the phenotype
        assert sp.simplify(engine.cov(_z("m", "mat", k), "y_m") - betas[k] / 2) == 0
        checked += 1
    return checked


def check_segregation_variance() -> int:
    """Assert that 1/4 - a_kk/2 is forced, not chosen.

    A transmitting parent whose own two alleles are ALREADY correlated -- so the check bites at
    a general a^(t)_kk, not only at the a = 0 of the base population, which is the case a
    generation-1 model would silently pass.
    """
    model = pm.Model("transmission from a parent with a_kk != 0")
    a_kk = model.declare("a_kk", real=True)
    for v in ("z_mat_par", "z_pat_par", "eps_o", "z_o"):
        model.add_var(v, latent=True)
    half = sp.Rational(1, 2)
    model.add_variance("z_mat_par", half)                       # eq:skk
    model.add_variance("z_pat_par", half)
    model.add_cov("z_mat_par", "z_pat_par", a_kk)               # eq:as-def
    model.add_path("z_mat_par", "z_o", half)                    # eq:transmit-mean
    model.add_path("z_pat_par", "z_o", half)
    model.add_variance("eps_o", sp.Rational(1, 4) - a_kk / 2)   # eq:seg-var-a
    model.add_path("eps_o", "z_o", 1)
    engine = pm.RAMEngine(model)

    # the whole point: the offspring's allele still has variance 1/2, for every a_kk
    assert sp.simplify(engine.var("z_o") - half) == 0, engine.var("z_o")
    # the parent's genotype variance is 1 + 2 a_kk (eq:varx-a)
    parent_x = engine.var("z_mat_par") + engine.var("z_pat_par") + 2 * engine.cov(
        "z_mat_par", "z_pat_par"
    )
    assert sp.simplify(parent_x - (1 + 2 * a_kk)) == 0, parent_x
    # eq:seg-var-forcing, term by term as the document prints it: the transmitted half carries a
    # quarter of the parent's genotype variance, and the segregation term is exactly the shortfall
    assert sp.simplify(parent_x / 4 + (sp.Rational(1, 4) - a_kk / 2) - half) == 0
    # and the residual is uncorrelated with the parental alleles, so it is a legitimate
    # exogenous node rather than a fudge factor
    for parental in ("z_mat_par", "z_pat_par"):
        assert sp.simplify(engine.cov("eps_o", parental)) == 0
    checked = 5

    # eq:seg-var-deriv, derived from the Bernoulli draw itself rather than read off the diagram.
    # The diagram cannot check this: it already ASSUMES the linear projection and the residual
    # variance the document is claiming. Averaging explicitly over B in {0, 1} tests the
    # factorization -- E[(B - 1/2)^2] Var[z_mat - z_pat] -- instead of assuming it.
    zm, zp = sp.symbols("z_mat z_pat", real=True)          # second moments supplied below
    moments = {zm**2: half, zp**2: half, zm * zp: a_kk}
    def expectation(expr):
        """E[.] of a polynomial in z_mat, z_pat, using the second moments above (means are 0)."""
        return sp.expand(expr).subs(moments)

    eps = {b: (sp.Rational(b) - half) * (zm - zp) for b in (0, 1)}
    # B is Bernoulli(1/2) and independent of the alleles, so E[f] averages the two branches
    e_eps = sum(half * expectation(e) for e in eps.values())
    e_eps2 = sum(half * expectation(e**2) for e in eps.values())
    assert sp.simplify(e_eps) == 0, e_eps                                     # mean zero
    assert sp.simplify(e_eps2 - (sp.Rational(1, 4) - a_kk / 2)) == 0, e_eps2  # eq:seg-var-a
    # ... and uncorrelated with each parental allele, which is what licenses the disturbance
    for allele in (zm, zp):
        cross = sum(half * expectation(e * allele) for e in eps.values())
        assert sp.simplify(cross) == 0, cross
    # the transmitted allele itself, built from eq:transmit rather than eq:transmit-mean
    z_o = {b: sp.Rational(b) * zm + (1 - sp.Rational(b)) * zp for b in (0, 1)}
    var_zo = sum(half * expectation(z**2) for z in z_o.values())
    assert sp.simplify(var_zo - half) == 0, var_zo
    checked += 5
    return checked


# ----------------------------------------------------------------------------------------------
# Figure 2: the same pair plus two offspring. Transmission is the ONLY thing added -- 1/2 from
# each of the transmitting parent's two alleles, plus the segregation residual.
# ----------------------------------------------------------------------------------------------

#: the parent each origin inherits from
_FROM = {"mat": "m", "pat": "p"}
_KIDS = ("o1", "o2")


def _offspring_lines(who: str) -> list[str]:
    """Transmission into one offspring, for both parental origins and both variants."""
    out = []
    for origin, parent in _FROM.items():
        for k in (1, 2):
            child = _z(who, origin, k)
            # eq:transmit-mean -- the linear projection, 1/2 from EACH of the parent's alleles
            out.append(
                f"{child} ~ 1/2*{_z(parent, 'mat', k)} + 1/2*{_z(parent, 'pat', k)}"
            )
            # eq:seg-var-a at a^(0)_kk = 0, drawn as this allele's own disturbance variance
            out.append(f"{child} ~~ 1/4*{child}")
    for k in (1, 2):
        out.append(f"x_{who}{k} ~ {_z(who, 'mat', k)} + {_z(who, 'pat', k)}")
    out += [
        f"g_{who} ~ beta_1*x_{who}1 + beta_2*x_{who}2",
        f"y_{who} ~ g_{who} + e_{who}",
        f"e_{who} ~~ V_E*e_{who}",
    ]
    return out


PAIR_OFFSPRING_2V = "\n".join(
    [MATED_PAIR_2V]
    + [
        "latent: " + ", ".join(
            [_z(who, o, k) for who in _KIDS for o in ("mat", "pat") for k in (1, 2)]
            + [f"g_{who}" for who in _KIDS]
            + [f"e_{who}" for who in _KIDS]
        )
    ]
    + [
        f"label: {_z(who, o, k)} = $z^{{({o[0]})}}_{{{who},{k}}}$"
        for who in _KIDS for o in ("mat", "pat") for k in (1, 2)
    ]
    + [f"label: x_{who}{k} = $x_{{{who},{k}}}$" for who in _KIDS for k in (1, 2)]
    + [f"label: {v}_{who} = ${v}_{{{who}}}$" for who in _KIDS for v in "gey"]
    + [line for who in _KIDS for line in _offspring_lines(who)]
)


# Layout. The transmission edges are the ones that must stay short and uncrossed, since there are
# sixteen of them; everything else can afford to travel. So:
#   - each parent is drawn flowing UPWARD (alleles at the bottom of its block, phenotype at the
#     top), putting the two allele rows adjacent across the generation boundary;
#   - a child's maternally inherited alleles sit directly beneath the mother's, and its paternally
#     inherited ones beneath the father's, rather than the child occupying one contiguous block.
# The cost is that a child's z -> x edges then span the figure, but there are eight of those
# against sixteen transmission edges, and they fan cleanly into the centre.
_PARENT_Z_Y = 8.4
#: a full 3.4cm below the parents' alleles: the self-loops carrying the segregation variance are
#: drawn above their node, and need clear air between the two generations
_CHILD_Z_Y = 5.0
#: x positions of each parent's four alleles, as (variant 1 pair, variant 2 pair)
_PARENT_Z_X = {"m": (0.0, 2.0, 4.6, 6.6), "p": (14.6, 16.6, 19.2, 21.2)}
#: a child's inherited allele sits between the two parental alleles that feed it, offset so the
#: two siblings do not overlap
_CHILD_OFFSET = {"o1": -0.85, "o2": 0.85}


def _parent_layout_up(who: str) -> dict[str, tuple[float, float]]:
    a, b, c, d = _PARENT_Z_X[who]
    mid1, mid2 = (a + b) / 2, (c + d) / 2
    centre = (mid1 + mid2) / 2
    return {
        _z(who, "mat", 1): (a, _PARENT_Z_Y), _z(who, "pat", 1): (b, _PARENT_Z_Y),
        _z(who, "mat", 2): (c, _PARENT_Z_Y), _z(who, "pat", 2): (d, _PARENT_Z_Y),
        f"x_{who}1": (mid1, 10.0), f"x_{who}2": (mid2, 10.0),
        f"g_{who}": (centre, 11.6), f"e_{who}": (centre + 3.6, 11.6),
        f"y_{who}": (centre, 13.2),
    }


def _offspring_layout(who: str, xs: tuple[float, float], ys: tuple[float, float]):
    """`xs` places this child's genotype nodes, `ys` its two lower rows."""
    out = {}
    for origin, parent in _FROM.items():
        a, b, c, d = _PARENT_Z_X[parent]
        for k, (lo, hi) in ((1, (a, b)), (2, (c, d))):
            out[_z(who, origin, k)] = ((lo + hi) / 2 + _CHILD_OFFSET[who], _CHILD_Z_Y)
    out[f"x_{who}1"], out[f"x_{who}2"] = (xs[0], ys[0]), (xs[1], ys[0])
    centre = (xs[0] + xs[1]) / 2
    out[f"g_{who}"] = (centre, ys[1])
    out[f"e_{who}"] = (centre - 3.4, ys[1])
    out[f"y_{who}"] = (centre, ys[1] - 1.4)
    return out


PAIR_OFFSPRING_2V_LAYOUT = Layout(
    {
        **_parent_layout_up("m"), **_parent_layout_up("p"),
        **_offspring_layout("o1", (5.2, 8.2), (2.6, 1.1)),
        **_offspring_layout("o2", (13.0, 16.0), (2.6, 1.1)),
    }
)


def pair_offspring_2v() -> pm.Model:
    return pm.from_text(PAIR_OFFSPRING_2V, name="mated pair with two offspring, allele level")


def check_offspring() -> int:
    """Assert what the offspring figure is there to show, at generation 1."""
    model = pair_offspring_2v()
    issues = [i for i in model.validate() if i.severity == "error"]
    assert not issues, issues
    engine = pm.RAMEngine(model)
    b1, b2, V_E, rho_y = (model.sym(s) for s in ("beta_1", "beta_2", "V_E", "rho_y"))
    betas = {1: b1, 2: b2}
    V_A, V_P = b1**2 + b2**2, b1**2 + b2**2 + V_E
    rho_g = rho_y * V_A / V_P
    checked = 0

    for who in _KIDS:
        for k in (1, 2):
            # alleles still have variance 1/2 -- the segregation term is exactly what preserves it
            for origin in ("mat", "pat"):
                assert engine.var(_z(who, origin, k)) == sp.Rational(1, 2)
                checked += 1
            # alpha^(1) is now NONZERO: the offspring departs from Hardy-Weinberg in one
            # generation, though neither parent did
            alpha1 = 2 * engine.cov(_z(who, "mat", k), _z(who, "pat", k))
            assert sp.simplify(alpha1 - betas[k] ** 2 * rho_y / (2 * V_P)) == 0, alpha1
            assert sp.simplify(engine.var(f"x_{who}{k}") - (1 + alpha1)) == 0
            checked += 2
        # gametic phase disequilibrium WITHIN the offspring, which was zero in both parents
        assert sp.simplify(
            engine.cov(f"x_{who}1", f"x_{who}2") - b1 * b2 * rho_y / (2 * V_P)
        ) == 0
        # the standard one-generation recursion
        assert sp.simplify(engine.var(f"g_{who}") - V_A * (1 + rho_g / 2)) == 0
        checked += 2

    # eq:a-gen1 as the writeup derives it: FOUR chains, each worth beta_k^2 mu / 16. Checked
    # against the tracer's own enumeration, so the chain count in the prose is verified too.
    mu = rho_y / V_P
    for k in (1, 2):
        d = pm.WrightTracer(model).trace(_z("o1", "mat", k), _z("o1", "pat", k))
        assert len(d) == 4, f"prose says four chains, tracer found {len(d)}"
        for chain in d:
            assert sp.simplify(chain.contribution - betas[k] ** 2 * mu / 16) == 0
        # the same quantity read as a share of V_A times half rho_g. The document no longer
        # states this form -- rho_g is deferred with alpha to the equilibrium step -- but it is
        # the relation the equilibrium section will need, so it is worth holding the model to.
        assert sp.simplify(2 * d.total - (betas[k] ** 2 / V_A) * (rho_g / 2)) == 0
        checked += 6

    # parent-offspring and full-sib covariances, from the same model
    assert sp.simplify(engine.cov("g_m", "g_o1") - V_A * (1 + rho_g) / 2) == 0
    assert sp.simplify(engine.cov("y_m", "g_o1") - V_A * (1 + rho_y) / 2) == 0
    # the two children are NOT identical: independent coins are what separates them
    sibs = engine.cov("g_o1", "g_o2")
    assert sp.simplify(sibs - V_A * (1 + rho_g) / 2) == 0, sibs
    assert sp.simplify(engine.var("g_o1") - sibs) != 0, "sibs must differ from a single child"
    checked += 4
    return checked


def pair_offspring_general(n_variants: int) -> pm.Model:
    """The pair-plus-two-offspring model at arbitrary M, for checking Table 3."""
    kk = range(1, n_variants + 1)
    lines = [
        "latent: "
        + ", ".join(
            [f"{v}_{w}" for w in ("m", "p", "o1", "o2") for v in "ge"]
            + [
                _z(w, o, k)
                for w in ("m", "p", "o1", "o2")
                for o in ("mat", "pat")
                for k in kk
            ]
        ),
        "positive: V_E",
        "real: " + ", ".join(f"beta_{k}" for k in kk),
    ]
    for who in ("m", "p"):                                   # founders: alleles are exogenous
        lines += [f"{_z(who, o, k)} ~~ 1/2*{_z(who, o, k)}" for k in kk for o in ("mat", "pat")]
    for who in ("o1", "o2"):                                 # children: transmission
        for k in kk:
            for origin, parent in _FROM.items():
                lines.append(
                    f"{_z(who, origin, k)} ~ 1/2*{_z(parent, 'mat', k)} + 1/2*{_z(parent, 'pat', k)}"
                )
                lines.append(f"{_z(who, origin, k)} ~~ 1/4*{_z(who, origin, k)}")
    for who in ("m", "p", "o1", "o2"):
        lines += [f"x_{who}{k} ~ {_z(who, 'mat', k)} + {_z(who, 'pat', k)}" for k in kk]
        lines.append(f"g_{who} ~ " + " + ".join(f"beta_{k}*x_{who}{k}" for k in kk))
        lines.append(f"y_{who} ~ g_{who} + e_{who}")
        lines.append(f"e_{who} ~~ V_E*e_{who}")
    lines.append("y_m -- [rho_y]*y_p")
    return pm.from_text("\n".join(lines), name=f"pair + 2 offspring, M={n_variants}")


def check_relative_table(n_variants: int = 3) -> int:
    """Assert the first-degree relative table (tab:relatives-gen1) -- six covariances.

    Run at M > 2 because the table is stated for general M, and a cross-variant term that
    happened to work for two variants would not show up at two.
    """
    model = pair_offspring_general(n_variants)
    engine = pm.RAMEngine(model)
    kk = range(1, n_variants + 1)
    betas = {k: model.sym(f"beta_{k}") for k in kk}
    V_E, rho_y = model.sym("V_E"), model.sym("rho_y")
    V_A = sp.Add(*[b**2 for b in betas.values()])
    V_P = V_A + V_E
    rho_g = rho_y * V_A / V_P
    checked = 0

    for k in kk:
        alpha1 = betas[k] ** 2 * rho_y / (2 * V_P)
        # the genotype rows are the SAME for both relationships -- that is the table's claim
        for a, b in (("x_o11", "x_o21"), ("x_m1", "x_o11")):
            a, b = a[:-1] + str(k), b[:-1] + str(k)
            assert sp.simplify(engine.cov(a, b) - (sp.Rational(1, 2) + alpha1)) == 0
            checked += 1
        for lidx in kk:
            if lidx == k:
                continue
            want = betas[k] * betas[lidx] * rho_y / (2 * V_P)
            assert sp.simplify(engine.cov(f"x_o1{k}", f"x_o2{lidx}") - want) == 0
            assert sp.simplify(engine.cov(f"x_m{k}", f"x_o1{lidx}") - want) == 0
            checked += 2

    # the "self" column: variances, and the cross-variant entry that matches the other columns
    for k in kk:
        alpha1 = betas[k] ** 2 * rho_y / (2 * V_P)
        assert sp.simplify(engine.var(f"x_o1{k}") - (1 + alpha1)) == 0
        checked += 1
        for lidx in kk:
            if lidx == k:
                continue
            # gametic phase disequilibrium WITHIN one individual is the same expression as
            # between relatives -- the claim the prose makes about the cross-variant row
            want = betas[k] * betas[lidx] * rho_y / (2 * V_P)
            assert sp.simplify(engine.cov(f"x_o1{k}", f"x_o1{lidx}") - want) == 0
            checked += 1
    assert sp.simplify(engine.var("g_o1") - V_A * (1 + rho_g / 2)) == 0
    assert sp.simplify(engine.var("y_o1") - (V_A * (1 + rho_g / 2) + V_E)) == 0
    # and the expanded forms the table prints, with rho_g written out as rho_y V_A / V_P
    assert sp.simplify(engine.var("g_o1") - V_A * (1 + rho_y * V_A / (2 * V_P))) == 0
    assert sp.simplify(engine.cov("g_o1", "g_o2") - V_A / 2 * (1 + rho_y * V_A / V_P)) == 0
    checked += 4

    # genetic values agree; phenotypes do NOT -- rho_g for sibs, rho_y for parent-offspring
    assert sp.simplify(engine.cov("g_o1", "g_o2") - V_A * (1 + rho_g) / 2) == 0
    assert sp.simplify(engine.cov("g_m", "g_o1") - V_A * (1 + rho_g) / 2) == 0
    assert sp.simplify(engine.cov("y_o1", "y_o2") - V_A * (1 + rho_g) / 2) == 0
    assert sp.simplify(engine.cov("y_m", "y_o1") - V_A * (1 + rho_y) / 2) == 0
    checked += 4

    # eq:reduction, in its CONSOLIDATED form: for opposite gametes one expression covers every
    # pair of variants, the same-variant case included -- that is the claim the two-case version
    # of the equation makes, and it is only true if the k = l diagonal agrees with the rest.
    for k in kk:
        for lidx in kk:
            got = engine.cov(_z("o1", "mat", k), _z("o1", "pat", lidx))
            want = betas[k] * betas[lidx] * rho_y / (4 * V_P)
            assert sp.simplify(got - want) == 0, f"opposite gametes, k={k}, l={lidx}: {got}"
            checked += 1
            if lidx != k:      # same gamete, different variants: still zero at generation 1
                for origin in ("mat", "pat"):
                    assert engine.cov(_z("o1", origin, k), _z("o1", origin, lidx)) == 0
                    checked += 1

    # the two explanations the prose gives for the table, checked rather than asserted:
    # (1) every genotype-level excess is half the parents' cross-mate genotype covariance
    assert sp.simplify(
        engine.cov("x_o11", "x_o21") - sp.Rational(1, 2) - engine.cov("x_m1", "x_p1") / 2
    ) == 0
    # (2) the parent-offspring phenotype excess is exactly Cov[e_m, g_o]
    assert sp.simplify(
        engine.cov("y_m", "y_o1") - engine.cov("g_m", "g_o1") - engine.cov("e_m", "g_o1")
    ) == 0
    checked += 2

    # tab:relatives-gen1 as it is now printed: every added term through rho_g instead of
    # rho_y / V_P. These are algebraic rewrites of the assertions above, which is exactly where a
    # slip would go unnoticed -- the rho_y forms would still pass -- so each is checked against the
    # diagram independently rather than against its own rho_y version.
    for k in kk:
        share = betas[k] ** 2 / V_A                       # variant k's share of V_A
        assert sp.simplify(engine.var(f"x_o1{k}") - (1 + share * rho_g / 2)) == 0
        assert sp.simplify(engine.cov(f"x_o1{k}", f"x_o2{k}")
                           - (sp.Rational(1, 2) + share * rho_g / 2)) == 0
        checked += 2
        for lidx in kk:
            if lidx == k:
                continue
            want = betas[k] * betas[lidx] * rho_g / (2 * V_A)
            assert sp.simplify(engine.cov(f"x_o1{k}", f"x_o2{lidx}") - want) == 0
            checked += 1
    # eq:a-gen1-rhog, the allele-level statement the same rewrite gives
    for k in kk:
        for lidx in kk:
            want = betas[k] * betas[lidx] * rho_g / (4 * V_A)
            got = engine.cov(_z("o1", "mat", k), _z("o1", "pat", lidx))
            assert sp.simplify(got - want) == 0, f"eq:a-gen1-rhog at {k},{lidx}"
            checked += 1
    # eq:c-gen1's rho_g form, and the genetic-value and phenotype rows
    for k in kk:
        assert sp.simplify(engine.cov(_z("o1", "mat", k), "y_o1")
                           - betas[k] / 2 * (1 + rho_g / 2)) == 0, "eq:c-gen1 in rho_g"
        checked += 1
    assert sp.simplify(engine.var("g_o1") - V_A * (1 + rho_g / 2)) == 0
    assert sp.simplify(engine.var("y_o1") - (V_A * (1 + rho_g / 2) + V_E)) == 0
    assert sp.simplify(engine.cov("g_o1", "g_o2") - V_A / 2 * (1 + rho_g)) == 0
    assert sp.simplify(engine.cov("y_o1", "y_o2") - V_A / 2 * (1 + rho_g)) == 0
    assert sp.simplify(engine.cov("g_m", "g_o1") - V_A / 2 * (1 + rho_g)) == 0
    # the one cell that carries rho_y rather than rho_g -- the point the caption now makes
    assert sp.simplify(engine.cov("y_m", "y_o1") - V_A / 2 * (1 + rho_y)) == 0
    assert sp.simplify(engine.cov("y_m", "y_o1") - engine.cov("y_o1", "y_o2")) != 0
    checked += 7

    # The parent-offspring phenotype display, underbrace by underbrace as the document prints it.
    # The point of writing it expanded rather than through rho_g is that V_P cancels, and it only
    # cancels because the two terms carry V_A and V_E over the SAME V_P -- so both are checked
    # separately, not just their sum.
    assert sp.simplify(engine.cov("g_m", "g_o1") - (V_A / 2 + rho_y * V_A**2 / (2 * V_P))) == 0
    assert sp.simplify(engine.cov("e_m", "g_o1") - rho_y * V_A * V_E / (2 * V_P)) == 0
    assert sp.simplify(
        engine.cov("y_m", "y_o1") - (V_A / 2 + rho_y * V_A * (V_A + V_E) / (2 * V_P))
    ) == 0
    checked += 3
    return checked


def check_dynamics() -> int:
    """Assert the dynamics section by building THREE generations explicitly.

    Numeric rather than symbolic: the generation-1 co-path coefficient depends on V_P(1), which
    is an output of the generation-0 half of the model, so the model has to be built in two
    passes. Parameters deliberately do not sum to 1 (V_P(0) = 1.39).

    The trap this exists to catch: a generation-2 child's segregation variance is
    (1 - alpha^(1)_k)/4, NOT 1/4, because its parents' alleles are already correlated. With 1/4
    the generation-2 alleles stop having variance 1/2 and [Constant-freq] is violated, silently.
    """
    b1, b2, V_E, rho_y = 0.6, 0.4, 0.87, 0.30
    betas = {1: b1, 2: b2}
    kk = (1, 2)
    V_A0 = b1**2 + b2**2
    V_P0 = V_A0 + V_E

    def person(model, who, exogenous):
        for k in kk:
            for o in ("mat", "pat"):
                model.add_var(_z(who, o, k), latent=True)
                if exogenous:
                    model.add_variance(_z(who, o, k), 0.5)
            model.add_var(f"x_{who}{k}")
            for o in ("mat", "pat"):
                model.add_path(_z(who, o, k), f"x_{who}{k}", 1)
        for v in ("g", "e"):
            model.add_var(f"{v}_{who}", latent=True)
        model.add_var(f"y_{who}")
        for k in kk:
            model.add_path(f"x_{who}{k}", f"g_{who}", betas[k])
        model.add_path(f"g_{who}", f"y_{who}", 1)
        model.add_path(f"e_{who}", f"y_{who}", 1)
        model.add_variance(f"e_{who}", V_E)

    def transmit(model, child, mother, father, alpha=None):
        for k in kk:
            a = 0.0 if alpha is None else alpha[k]
            for o, parent in (("mat", mother), ("pat", father)):
                for po in ("mat", "pat"):
                    model.add_path(_z(parent, po, k), _z(child, o, k), 0.5)
                model.add_variance(_z(child, o, k), (1.0 - a) / 4)   # eq:seg-var-a

    def build(mu1=None, alpha1=None):
        model = pm.Model("three generations")
        for who in ("A", "B", "C", "D"):
            person(model, who, True)
        for who in ("E", "F"):
            person(model, who, False)
        transmit(model, "E", "A", "B")
        transmit(model, "F", "C", "D")
        model.add_copath("y_A", "y_B", rho_y / V_P0, process="c0a")
        model.add_copath("y_C", "y_D", rho_y / V_P0, process="c0b")
        if mu1 is not None:
            person(model, "G", False)
            transmit(model, "G", "E", "F", alpha=alpha1)
            model.add_copath("y_E", "y_F", mu1, process="c1")
        return model

    close = lambda a, b: abs(a - b) <= 1e-9 * max(1.0, abs(b))
    checked = 0

    e1 = pm.RAMEngine(build())
    V_A1, V_P1 = float(e1.var("g_E")), float(e1.var("y_E"))
    rho_g0 = rho_y * V_A0 / V_P0
    rho_g1 = rho_y * V_A1 / V_P1
    alpha1 = {k: 2 * float(e1.cov(_z("E", "mat", k), _z("E", "pat", k))) for k in kk}
    assert close(V_A1, V_A0 * (1 + rho_g0 / 2))
    assert e1.cov("g_E", "g_F") == 0, "the two generation-1 mates must start out unrelated"
    checked += 2
    # eq:effective-effect / [Uniform-inflation], exact at t = 1
    for k in kk:
        assert close(float(e1.cov(f"x_E{k}", "y_E")), betas[k] * V_A1 / V_A0)
        checked += 1

    e2 = pm.RAMEngine(build(mu1=rho_y / V_P1, alpha1=alpha1))
    # [Constant-freq] must survive into generation 2 -- this is what (1-alpha)/4 buys
    for k in kk:
        assert close(float(e2.var(_z("G", "mat", k))), 0.5), "generation-2 allele variance moved"
        checked += 1
    # eq:alpha-recursion-VA at t = 1, i.e. alpha^(2)
    for k in kk:
        want = rho_y * betas[k] ** 2 * (V_A1 / V_A0) ** 2 / (2 * V_P1)
        assert close(2 * float(e2.cov(_z("G", "mat", k), _z("G", "pat", k))), want)
        checked += 1
    # eq:VA-recursion, INCLUDING the segregation deficit the standard form drops
    V_A2 = float(e2.var("g_G"))
    V_K1 = sum(betas[k] ** 2 * (1 - alpha1[k]) for k in kk) / 2
    assert close(V_A2, V_K1 + V_A1 * (1 + rho_g1) / 2)
    naive = V_A0 / 2 + V_A1 * (1 + rho_g1) / 2
    assert close(naive - V_A2, sum(betas[k] ** 2 * alpha1[k] for k in kk) / 2)
    checked += 2

    # eq:reduction -- deleting the base population is only faithful WITH the cross-variant terms
    def reduced(cross_variant):
        model = pm.Model("reduced")
        for who in ("E", "F"):
            person(model, who, True)
            for k in kk:
                model.add_cov(_z(who, "mat", k), _z(who, "pat", k), alpha1[k] / 2)
            if cross_variant:
                for u, v in (("mat", "pat"), ("pat", "mat")):
                    model.add_cov(
                        _z(who, u, 1), _z(who, v, 2), b1 * b2 * rho_y / (4 * V_P0)
                    )
        person(model, "G", False)
        transmit(model, "G", "E", "F", alpha=alpha1)
        model.add_copath("y_E", "y_F", rho_y / V_P1, process="c1")
        return pm.RAMEngine(model)

    full = {k: 2 * float(e2.cov(_z("G", "mat", k), _z("G", "pat", k))) for k in kk}
    with_cv = reduced(True)
    without = reduced(False)
    for k in kk:
        assert close(2 * float(with_cv.cov(_z("G", "mat", k), _z("G", "pat", k))), full[k])
        # and the same-variant-only reduction must NOT reproduce it -- if it ever does, the
        # warning in the text is wrong and should come out
        bad = 2 * float(without.cov(_z("G", "mat", k), _z("G", "pat", k)))
        assert abs(bad - full[k]) / full[k] > 0.01, "same-variant-only reduction is not wrong?"
        checked += 2

    # eq:VA-eq and eq:alpha-eq, by iterating the map to its fixed point
    V_A = V_A0
    for _ in range(2000):
        V_A = V_A0 / 2 + V_A * (1 + rho_y * V_A / (V_A + V_E)) / 2
    rho_g_eq = rho_y * V_A / (V_A + V_E)
    assert close(V_A, V_A0 / (1 - rho_g_eq))
    for k in kk:
        direct = rho_y * betas[k] ** 2 * (V_A / V_A0) ** 2 / (2 * (V_A + V_E))
        closed = (betas[k] ** 2 / V_A0) * rho_g_eq / (2 * (1 - rho_g_eq))
        assert close(direct, closed)
        checked += 1
    checked += 1
    return checked


def mated_pair_general(n_variants: int) -> pm.Model:
    """The same model with `n_variants` causal variants, for checking the general formulas."""
    betas = [f"beta_{k}" for k in range(1, n_variants + 1)]
    lines = [
        "latent: g_m, e_m, g_p, e_p",
        "positive: V_E",
        "real: " + ", ".join(betas),
    ]
    for who in ("m", "p"):
        terms = " + ".join(f"{b}*x_{who}{k}" for k, b in enumerate(betas, start=1))
        lines.append(f"g_{who} ~ {terms}")
        lines.append(f"y_{who} ~ g_{who} + e_{who}")
        lines.append(f"e_{who} ~~ V_E*e_{who}")
        for k in range(1, n_variants + 1):
            lines.append(f"x_{who}{k} ~~ 1*x_{who}{k}")
    lines.append("y_m -- [rho_y]*y_p")
    return pm.from_text("\n".join(lines), name=f"mated pair, {n_variants} causal variants")


def check_general_formulas(n_variants: int = 3) -> int:
    """Assert the three results the writeup states for a trait with M_c causal variants.

    The section derives them on a two-variant diagram and then claims them in general, so the
    general claim is what has to be checked -- at M_c > 2, where a cross-variant term that only
    happened to work for two variants would show up.
    """
    model = mated_pair_general(n_variants)
    assert not [i for i in model.validate() if i.severity == "error"]
    engine = pm.RAMEngine(model)
    betas = [model.sym(f"beta_{k}") for k in range(1, n_variants + 1)]
    V_E, rho_y = model.sym("V_E"), model.sym("rho_y")
    V_A = sp.Add(*[b**2 for b in betas])          # sum_k beta_k^2
    V_P = V_A + V_E
    checked = 0

    # 1. Cov[x_mk, x_pl] = beta_k beta_l rho_y / V_P, for EVERY pair including k == l.
    for k in range(1, n_variants + 1):
        for lidx in range(1, n_variants + 1):
            got = engine.cov(f"x_m{k}", f"x_p{lidx}")
            want = betas[k - 1] * betas[lidx - 1] * rho_y / V_P
            assert sp.simplify(got - want) == 0, f"Cov[x_m{k},x_p{lidx}]: {got}"
            checked += 1
    # ... and within an individual it is still exactly zero, which is what makes the cross-mate
    # term the whole of the new disequilibrium.
    for k in range(1, n_variants + 1):
        for lidx in range(k + 1, n_variants + 1):
            assert engine.cov(f"x_m{k}", f"x_m{lidx}") == 0
            checked += 1

    # 2. Cov[e_m, g_p] = V_A V_E rho_y / V_P
    assert sp.simplify(engine.cov("e_m", "g_p") - V_A * V_E * rho_y / V_P) == 0
    # 3. Cov[g_m, g_p] = V_A^2 rho_y / V_P, hence rho_g = rho_y h^2
    assert sp.simplify(engine.cov("g_m", "g_p") - V_A**2 * rho_y / V_P) == 0
    rho_g = engine.cov("g_m", "g_p") / engine.var("g_m")
    assert sp.simplify(rho_g - rho_y * V_A / V_P) == 0, rho_g
    checked += 3

    # and V_A really is the sum of squared effects, rather than that being an assumption
    assert sp.simplify(engine.var("g_m") - V_A) == 0
    assert sp.simplify(engine.var("y_m") - V_P) == 0
    checked += 2
    return checked


# ----------------------------------------------------------------------------------------------
# Section 2.4: genotype- and allele-level covariance between relatives at equilibrium, and the
# covariance given the meioses. Numeric, at the EXACT fixed point (no Uniform-inflation), with
# unequal mixed-sign effects, on the allele-level version of the section-2.3 path-class pedigree.
#
# The model is built at the allele level: founders carry eq:z-within as exogenous
# covariances, every descendant is built by eq:transmit-mean plus its segregation self-loop, and
# the co-paths carry the raw equilibrium mu. Nothing downstream of the founders is imposed, so
# the first check -- every descendant reproduces eq:z-within -- is what earns "equilibrium".
# E[pi | P] is computed independently of pathMgr, by the gene-origin recursion.
# ----------------------------------------------------------------------------------------------

def _exact_equilibrium(b: dict, V_E: float, rho_y: float):
    """Iterate eq:c-recursion to the exact fixed point; return c, a, V_A, mu, rho_g."""
    kk = list(b)
    c = {k: b[k] / 2 for k in kk}
    a_kk = {k: 0.0 for k in kk}
    for _ in range(20000):
        V_A = 2 * sum(b[j] * c[j] for j in kk)
        V_P = V_A + V_E
        nxt = {k: 0.5 * (1 + rho_y * V_A / V_P) * c[k] + b[k] * (0.25 - 0.5 * a_kk[k]) for k in kk}
        a_kk = {k: (rho_y / V_P) * c[k] ** 2 for k in kk}
        c = nxt
    V_A = 2 * sum(b[j] * c[j] for j in kk)
    mu = rho_y / (V_A + V_E)
    a = {(k, l): mu * c[k] * c[l] for k in kk for l in kk}
    return c, a, V_A, mu, rho_y * V_A / (V_A + V_E)


def _allele_pedigree(founders, kids, matings, b, V_E, a, mu):
    """Allele-level equilibrium pedigree; returns (model, engine)."""
    import itertools
    kk = list(b)
    people = list(founders) + [ch for ch, _, _ in kids]
    lines = ["latent: " + ", ".join([_z(w, o, k) for w in people for o in ("mat", "pat") for k in kk]
                                   + [f"g_{w}" for w in people] + [f"e_{w}" for w in people])]
    for f in founders:
        als = [(o, k) for o in ("mat", "pat") for k in kk]
        lines += [f"{_z(f, o, k)} ~~ 0.5*{_z(f, o, k)}" for o, k in als]
        lines += [f"{_z(f, o1, k1)} ~~ {a[(k1, k2)]!r}*{_z(f, o2, k2)}"         # eq:z-within
                  for (o1, k1), (o2, k2) in itertools.combinations(als, 2)]
    for ch, m, p in kids:
        for o, par in (("mat", m), ("pat", p)):
            for k in kk:
                lines.append(f"{_z(ch, o, k)} ~ 0.5*{_z(par, 'mat', k)} + 0.5*{_z(par, 'pat', k)}")
                lines.append(f"{_z(ch, o, k)} ~~ {0.25 - 0.5 * a[(k, k)]!r}*{_z(ch, o, k)}")
    for w in people:
        lines += [f"x_{w}{k} ~ {_z(w, 'mat', k)} + {_z(w, 'pat', k)}" for k in kk]
        lines.append(f"g_{w} ~ " + " + ".join(f"{b[k]!r}*x_{w}{k}" for k in kk))
        lines += [f"y_{w} ~ g_{w} + e_{w}", f"e_{w} ~~ {V_E!r}*e_{w}"]
    lines += [f"y_{x} -- {mu!r}*y_{y}" for x, y in matings]
    model = pm.from_text("\n".join(lines), name="allele-level equilibrium pedigree")
    return model, pm.RAMEngine(model)


def check_genomic_relatedness() -> int:
    """Assert Section 2.4: eq:z-within through eq:y-given-pi."""
    import random
    import numpy as np
    b = {1: 0.62, 2: -0.44, 3: 0.31}          # far from polygenic on purpose: these are exact
    kk = list(b)
    V_E, rho_y = 0.71, 0.38
    c, a, V_A, mu, rho_g = _exact_equilibrium(b, V_E, rho_y)
    tol = 1e-10
    checked = 0

    # -- eq:c-decomp, exact, and the sum it gives -----------------------------------------------
    for k in kk:
        assert abs(b[k] * (0.5 - a[(k, k)]) - (1 - rho_g) * c[k]) < 1e-12, f"eq:c-decomp k={k}"
        checked += 1
    assert abs(sum(b[k] ** 2 * (1 - 2 * a[(k, k)]) for k in kk) - (1 - rho_g) * V_A) < 1e-12
    checked += 1
    # eq:c-decomp's displayed steps: c_k expanded through eq:z-within, split into the share
    # through other alleles (rho_g c_k) and the allele itself; and its equivalence to the quadratic
    for k in kk:
        expanded = sum(b[l] * (2 * a[(k, l)] + (0.5 - a[(k, k)]) * (k == l)) for l in kk)
        through_others = 2 * mu * c[k] * sum(b[l] * c[l] for l in kk)
        itself = b[k] * (0.5 - a[(k, k)])
        assert abs(expanded - c[k]) < 1e-12, "eq:c-decomp line 1"
        assert abs(through_others - rho_g * c[k]) < 1e-12, "eq:c-decomp line 2, first brace"
        assert abs(through_others + itself - c[k]) < 1e-12
        assert abs(2 * mu * b[k] * c[k] ** 2 + 2 * (1 - rho_g) * c[k] - b[k]) < 1e-12, "== eq:c-eq-quadratic"
        checked += 4
        # eq:x-resid-within's factored line, and the finite c_k / beta_k quoted under it
        assert abs(c[k] / b[k] - 1 / ((1 - rho_g) + math.sqrt((1 - rho_g) ** 2 + 2 * mu * b[k] ** 2))) < 1e-12
        for l in kk:
            boxed = (1 - 2 * a[(k, k)]) * (k == l) - (1 - rho_g) * 4 * c[k] * c[l] / V_A
            factored = (1 - rho_g) * (2 * c[k] / b[k] * (k == l) - 4 * c[k] * c[l] / V_A)
            assert abs(boxed - factored) < 1e-12, "eq:x-resid-within factored"
        checked += 2

    # eq:c-decomp-sum's approximation and eq:x-resid-within's last line, where [Large-Me] holds:
    # the error must shrink as M_e grows, or the approximation is not the one the text claims.
    errs = []
    for n_poly in (30, 120, 480):
        bp = {j: (1.0 + 0.35 * math.cos(2.7 * j)) * math.sqrt(0.6 / n_poly) * (1 if j % 3 else -1)
              for j in range(1, n_poly + 1)}
        cp, ap, VAp, mup, rgp = _exact_equilibrium(bp, 0.7, 0.4)
        VA0p = sum(v * v for v in bp.values())
        e_sum = abs((1 - rgp) * VAp - VA0p) / VA0p
        e_res = max(abs((1 - rgp) * 4 * cp[k] * cp[l] / VAp - bp[k] * bp[l] / VA0p)
                    / abs(bp[k] * bp[l] / VA0p) for k, l in ((1, 2), (3, n_poly), (5, 7)))
        # eq:x-resid-within-approx, middle line (Uniform-inflation only), diagonal and off-diagonal
        for k, l in ((1, 1), (1, 2), (3, n_poly)):
            exact = (1 - rgp) * (2 * cp[k] / bp[k] * (k == l) - 4 * cp[k] * cp[l] / VAp)
            mid = (k == l) - bp[k] * bp[l] / ((1 - rgp) * VAp)
            assert abs(exact - mid) < 5 * rgp / (1 - rgp) * max(bp[k] ** 2, bp[l] ** 2) / VA0p + 1e-12
        errs.append((e_sum, e_res))
    for (s0, r0), (s1, r1) in zip(errs, errs[1:]):
        assert s1 < s0 and r1 < r0, f"approximation errors must shrink with M_e: {errs}"
    assert errs[-1][0] < 1e-2 and errs[-1][1] < 1e-2, errs
    checked += 2

    F, K, MT = PATH_CLS_FOUNDERS, PATH_CLS_KIDS, PATH_CLS_MATINGS
    model, eng = _allele_pedigree(F, K, MT, b, V_E, a, mu)
    cov = lambda u, v: float(eng.cov(u, v))
    people = list(F) + [ch for ch, _, _ in K]
    par = {ch: (m, p) for ch, m, p in K}

    # -- eq:z-within and eq:x-within, reproduced by EVERY descendant -----------------------
    for w in people:
        assert abs(cov(f"g_{w}", f"g_{w}") - V_A) < tol, f"Var[g_{w}]"
        for k in kk:
            for l in kk:
                for o1 in ("mat", "pat"):
                    for o2 in ("mat", "pat"):
                        want = a[(k, l)] + (0.5 - a[(k, k)]) * (o1 == o2 and k == l)
                        assert abs(cov(_z(w, o1, k), _z(w, o2, l)) - want) < tol
                want = 4 * a[(k, l)] + (1 - 2 * a[(k, k)]) * (k == l)
                assert abs(cov(f"x_{w}{k}", f"x_{w}{l}") - want) < tol
                # eq:x-resid-within
                r = cov(f"x_{w}{k}", f"x_{w}{l}") - 2 * c[k] * 2 * c[l] / V_A
                want = (1 - 2 * a[(k, k)]) * (k == l) - (1 - rho_g) * 4 * c[k] * c[l] / V_A
                assert abs(r - want) < tol, "eq:x-resid-within"
        checked += 1

    # -- the segregation-model explanation of eq:x-resid-within (a sanity check; the text no longer prints it) ----------------------------------
    # Parents m, p of child a in the path-class pedigree. Every quantity below is a linear
    # combination of model variables, so it is evaluated through the engine by bilinearity.
    def cov_lc(u, v):
        return sum(cu * cv * cov(x, y) for x, cu in u.items() for y, cv in v.items())
    bco = {k: 2 * c[k] / V_A for k in kk}
    def resid(w, k):                         # x_wk - b_k g_w
        return {f"x_{w}{k}": 1.0, f"g_{w}": -bco[k]}
    def seg(k):                              # x_ak - (x_mk + x_pk)/2
        return {f"x_a{k}": 1.0, f"x_m{k}": -0.5, f"x_p{k}": -0.5}
    g_seg = {"g_a": 1.0, "g_m": -0.5, "g_p": -0.5}
    par_x = lambda k: {f"x_m{k}": 0.5, f"x_p{k}": 0.5}
    par_g = {"g_m": 0.5, "g_p": 0.5}
    assert abs(cov_lc(g_seg, g_seg) - 0.5 * (1 - rho_g) * V_A) < tol
    for k in kk:
        assert abs(cov("x_m%d" % k, "g_p") - 2 * rho_g * c[k]) < tol
        # both parts regress on their own genetic value with coefficient b_k
        assert abs(cov_lc(par_x(k), par_g) / cov_lc(par_g, par_g) - bco[k]) < tol
        assert abs(cov_lc(seg(k), g_seg) - (1 - rho_g) * c[k]) < tol
        assert abs(cov_lc(seg(k), g_seg) / cov_lc(g_seg, g_seg) - bco[k]) < tol
        for l in kk:
            assert abs(cov(f"x_m{k}", f"x_p{l}") - 4 * a[(k, l)]) < tol
            assert abs(cov_lc(resid("m", k), resid("p", l))) < tol, "mates' residuals uncorrelated"
            assert abs(cov_lc(seg(k), seg(l)) - 0.5 * (1 - 2 * a[(k, k)]) * (k == l)) < tol
            Rp = cov_lc({**seg(k), **{x: -bco[k] * v for x, v in g_seg.items()}},
                        {**seg(l), **{x: -bco[l] * v for x, v in g_seg.items()}})
            want = 0.5 * (1 - 2 * a[(k, k)]) * (k == l) - (1 - rho_g) * 2 * c[k] * c[l] / V_A
            assert abs(Rp - want) < tol, "segregation-part residual"
            R = (1 - 2 * a[(k, k)]) * (k == l) - (1 - rho_g) * 4 * c[k] * c[l] / V_A
            assert abs(cov_lc(resid("a", k), resid("a", l)) - R) < tol
            assert abs(R - 2 * Rp) < tol, "residual = 2 x segregation residual"
    checked += 9

    # -- E[pi | P] by the gene-origin recursion, independent of the engine ---------------------
    gen = {}
    def G(w):
        if w not in par:
            return 0
        if w not in gen:
            gen[w] = 1 + max(G(par[w][0]), G(par[w][1]))
        return gen[w]
    memo = {}
    def P(A, B):                     # probability that alleles A=(who, origin), B are IBD
        if A == B:
            return 1.0
        if (G(A[0]), A[0]) < (G(B[0]), B[0]):
            A, B = B, A
        if (A, B) in memo:
            return memo[(A, B)]
        if A[0] not in par or A[0] == B[0]:
            out = 0.0                # founders' alleles are distinct; [No-inbreeding]
        else:
            src = par[A[0]][0 if A[1] == "mat" else 1]
            out = 0.5 * P((src, "mat"), B) + 0.5 * P((src, "pat"), B)
        memo[(A, B)] = out
        return out
    Epi = lambda X, Y: 1.0 if X == Y else sum(
        P((X, u), (Y, v)) for u in ("mat", "pat") for v in ("mat", "pat")) / 2

    # tab:x-rel-classes, as printed
    lam_g, lam_y = (1 + rho_g) / 2, (1 + rho_y) / 2
    table = {
        "mates": (0, rho_g, 1),
        "parent-offspring": (0.5, lam_g, 1),
        "full sibs": (0.5, lam_g, 1),
        "grandparent": (0.25, lam_g**2, (3 + rho_g) / 4),
        "uncle-nephew": (0.25, lam_g**2, (3 + rho_g) / 4),
        "first cousins": (0.125, lam_g**3, (4 + 3 * rho_g + rho_g**2) / 8),
        "half sibs": (0.25, (1 + 2 * rho_g + rho_g * rho_y) / 4, (3 + rho_y) / 4),
        "step sibs": (0, rho_g * lam_y**2, lam_y**2),
    }
    # the general rows: mating distance N and lineal distance N
    for N in range(1, 6):
        assert abs(rho_g * rho_y ** (N - 1) / rho_g - rho_y ** (N - 1)) < 1e-15
        want = ((1 + rho_g) ** N - (1 - rho_g)) / (2 ** N * rho_g)
        assert abs((lam_g ** N - (1 - rho_g) * 2.0 ** -N) / rho_g - want) < 1e-13
        checked += 2
    assert abs(table["grandparent"][2] - ((1 + rho_g) ** 2 - (1 - rho_g)) / (4 * rho_g)) < 1e-14

    cases = PATH_CLS_CASES + (("self", ("A", "A"), (), (), ("young", "young")),)
    for name, (X, Y), *_ in cases:
        cg, ep = cov(f"g_{X}", f"g_{Y}"), Epi(X, Y)
        ratio = (cg / V_A - (1 - rho_g) * ep) / rho_g                      # eq:x-rel-ratio
        if name in table:
            e0, g0, r0 = table[name]
            assert abs(ep - e0) < 1e-15 and abs(cg / V_A - g0) < tol and abs(ratio - r0) < 1e-9, name
            checked += 3
        Delta = cg - (1 - rho_g) * V_A * ep
        same = cross = 0.0
        for k in kk:
            for l in kk:
                got = cov(f"x_{X}{k}", f"x_{Y}{l}")
                want = (4 * c[k] * c[l] / V_A**2 * cg                          # eq:x-rel
                        + ep * ((1 - 2 * a[(k, k)]) * (k == l) - (1 - rho_g) * 4 * c[k] * c[l] / V_A))
                assert abs(got - want) < tol, f"eq:x-rel for {name} at ({k},{l})"
                if k != l:
                    assert abs(got / (4 * a[(k, l)]) - ratio) < 1e-8, f"eq:x-rel-ratio {name}"
                if k == l:
                    same += b[k] ** 2 * got
                else:
                    cross += b[k] * b[l] * got
            for lev in ("g", "y"):                                          # eq:x-g-rel
                want = 2 * c[k] / V_A * cov(f"g_{X}", f"{lev}_{Y}")
                assert abs(cov(f"x_{X}{k}", f"{lev}_{Y}") - want) < tol, f"eq:x-g-rel {name}"
        checked += 3
        # eq:same-cross, and that the two parts sum back to Cov[g, g]
        wgt = 4 * sum(b[k] ** 2 * c[k] ** 2 for k in kk) / V_A**2
        assert abs(same - ((1 - rho_g) * V_A * ep + wgt * Delta)) < tol, f"same-variant {name}"
        assert abs(cross - (1 - wgt) * Delta) < tol, f"cross-variant {name}"
        assert abs(same + cross - cg) < tol
        # eq:A-given-path, the exact line
        EA = sum(cov(f"x_{X}{k}", f"x_{Y}{k}") for k in kk) / len(kk)
        want = (ep * sum(1 - 2 * a[(k, k)] for k in kk) / len(kk)
                + sum(4 * c[k] ** 2 / V_A**2 for k in kk) / len(kk) * Delta)
        assert abs(EA - want) < tol, f"eq:A-given-path {name}"
        checked += 4

    # -- eq:z-rel: alleles reduce to the transmitting parents' genotypes -----------------------
    def desc(anc, w):                 # is w a descendant of anc?
        return w in par and (anc in par[w] or any(desc(anc, q) for q in par[w]))
    for name, (X, Y), *_ in PATH_CLS_CASES:
        if X == Y:
            continue
        for u in ("mat", "pat"):
            for v in ("mat", "pat"):
                for k in kk:
                    for l in kk:
                        got = cov(_z(X, u, k), _z(Y, v, l))
                        if desc(X, Y):             # lineal: replace the descendant's allele only
                            pY = par[Y][0 if v == "mat" else 1]
                            want = 0.5 * cov(_z(X, u, k), f"x_{pY}{l}")
                        elif desc(Y, X):
                            pX = par[X][0 if u == "mat" else 1]
                            want = 0.5 * cov(f"x_{pX}{k}", _z(Y, v, l))
                        elif X in par and Y in par:
                            pX, pY = par[X][0 if u == "mat" else 1], par[Y][0 if v == "mat" else 1]
                            want = 0.25 * cov(f"x_{pX}{k}", f"x_{pY}{l}")
                        else:
                            continue
                        assert abs(got - want) < tol, f"eq:z-rel {name} {u}{v} ({k},{l})"
                if X in par and not desc(Y, X):
                    pX = par[X][0 if u == "mat" else 1]
                    for k in kk:
                        want = c[k] / V_A * cov(f"g_{pX}", f"y_{Y}")
                        assert abs(cov(_z(X, u, k), f"y_{Y}") - want) < tol, f"eq:z-rel y {name}"
        checked += 1
    # the half-sibling example in the text: the two fathers' alleles carry rho_y a_kl
    for k in kk:
        for l in kk:
            assert abs(cov(_z("a", "mat", k), _z("h", "pat", l)) - rho_y * a[(k, l)]) < tol
    checked += 1

    # -- eq:sib-given-meioses, by exhaustive enumeration of the transmission indicators --------
    import itertools
    n = 4 * len(kk)
    idx = lambda who, o, k: (0 if who == "m" else 2 * len(kk)) + (0 if o == "mat" else len(kk)) + (k - 1)
    S = np.zeros((n, n))
    for w1 in "mp":
        for w2 in "mp":
            for o1 in ("mat", "pat"):
                for o2 in ("mat", "pat"):
                    for k in kk:
                        for l in kk:
                            S[idx(w1, o1, k), idx(w2, o2, l)] = cov(_z(w1, o1, k), _z(w2, o2, l))
    bb = np.array([b[k] for k in kk])
    for B in itertools.product((0, 1), repeat=n):
        B = np.array(B).reshape(4, len(kk))
        w = [np.zeros(n), np.zeros(n)]
        for s_, (rm, rp) in enumerate(((0, 1), (2, 3))):
            for j, k in enumerate(kk):
                w[s_][idx("m", "mat" if B[rm, j] else "pat", k)] += b[k]
                w[s_][idx("p", "mat" if B[rp, j] else "pat", k)] += b[k]
        ibd = (B[0] == B[2]).astype(int) + (B[1] == B[3]).astype(int)
        want = 0.5 * V_A * (1 + rho_g) + sum(
            b[k] ** 2 * (1 - 2 * a[(k, k)]) * 0.5 * (ibd[j] - 1) for j, k in enumerate(kk))
        assert abs(w[0] @ S @ w[1] - want) < tol, "eq:sib-given-meioses"
    checked += 1

    # -- eq:g-given-meioses and eq:y-given-pi's slope, by gene-dropping -------------------------
    # Given the meioses every allele is a copy of one founder allele, so a conditional
    # cross-product is a quadratic form in the founders' covariance matrix.
    rng = random.Random(20260930)
    fal = [(f, o, k) for f in F for o in ("mat", "pat") for k in kk]
    allv = [_z(*u) for u in fal] + [f"e_{w}" for w in people]
    pos = {v: i for i, v in enumerate(allv)}
    SA = np.array([[cov(u, v) for v in allv] for u in allv])
    def drop():
        src = {(f, o, k): (f, o, k) for f in F for o in ("mat", "pat") for k in kk}
        for ch, m, p in K:
            for o, pr in (("mat", m), ("pat", p)):
                for k in kk:
                    src[(ch, o, k)] = src[(pr, rng.choice(("mat", "pat")), k)]
        return src
    breaks = {"half cousins", "step cousins"}
    for name, (X, Y), _, _, kinds in PATH_CLS_CASES:
        ep, worst = Epi(X, Y), {}
        for lev in ("gg", "yg", "gy", "yy"):
            base, worst[lev] = cov(f"{lev[0]}_{X}", f"{lev[1]}_{Y}"), 0.0
            # eq:y-given-pi: rho_y in the slope when an ANCESTOR is read at the phenotype
            old = (lev[0] == "y" and kinds[0] == "old") or (lev[1] == "y" and kinds[1] == "old")
            r = rho_y if old else rho_g
            for _ in range(150):
                s_ = drop()
                wX, wY = np.zeros(len(allv)), np.zeros(len(allv))
                for o in ("mat", "pat"):
                    for k in kk:
                        wX[pos[_z(*s_[(X, o, k)])]] += b[k]
                        wY[pos[_z(*s_[(Y, o, k)])]] += b[k]
                if lev[0] == "y":
                    wX[pos[f"e_{X}"]] += 1
                if lev[1] == "y":
                    wY[pos[f"e_{Y}"]] += 1
                ibd = {k: sum(s_[(X, u, k)] == s_[(Y, v, k)] for u in ("mat", "pat")
                              for v in ("mat", "pat")) for k in kk}
                # eq:g-given-meioses written with eq:c-decomp's weights, (1-r) 2 beta_k c_k
                want = base + sum(2 * b[k] * c[k] * (1 - r) * (ibd[k] / 2 - ep) for k in kk)
                worst[lev] = max(worst[lev], abs(wX @ SA @ wY - want))
        if name in breaks:
            # the text says these two FAIL, and why; a pass here would mean the text is wrong
            assert worst["gg"] > 1e-3, f"{name} was expected to break eq:g-given-meioses"
        else:
            assert max(worst.values()) < tol, f"eq:g-given-meioses / slope for {name}: {worst}"
        checked += 1
    return checked


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="run the checks, write nothing")
    args = parser.parse_args()

    n = check_mated_pair_2v()
    print(f"mated_pair_2v: {n} covariance entries agree with pathMgr")
    print(f"allele level:  {check_allele_level()} results agree with pathMgr")
    print(f"segregation:   {check_segregation_variance()} results agree with pathMgr")
    print(f"offspring:     {check_offspring()} results agree with pathMgr")
    for m_c in (3, 4):
        print(f"relatives M={m_c}: {check_relative_table(m_c)} results agree with pathMgr")
    print(f"dynamics:      {check_dynamics()} results agree with pathMgr")
    print(f"a/s recursion: {check_as_recursion(3)} results agree with pathMgr")
    print(f"c recursion:   {check_c_recursion(4)} results agree with pathMgr")
    print(f"state&readouts: {check_state_readouts(4)} results agree with pathMgr")
    print(f"equilibrium:   {check_equilibrium()} results agree with pathMgr")
    print(f"g transmit:    {check_g_transmit(2)} results agree with pathMgr")
    print(f"g-only figure: {check_g_only_figure()} results agree with pathMgr")
    print(f"IBD one gen:   {check_ibd_one_generation()} results agree with pathMgr")
    print(f"IBD c-paths:   {check_ibd_cpaths()} results agree with pathMgr")
    print(f"IBD cousins:   {check_ibd_cousins()} results agree with pathMgr")
    print(f"path diagram:  {check_path_diagram_example()} results agree with pathMgr")
    print(f"AM pair (v2):  {check_am_pair()} results agree with pathMgr")
    print(f"AM offspring:  {check_am_offspring(3)} results agree with pathMgr")
    print(f"AM compounding: {check_am_compounding(2)} results agree with pathMgr")
    print(f"AM dynamics:   {check_am_dynamics_numeric()} results agree with the exact recursion")
    print(f"genetic degree: {check_genetic_degree()} results agree with the c-path sum")
    print(f"chain formulas: {check_chain_formulas()} results agree with pathMgr")
    print(f"pedigree sets: {check_pedigree_sets()} results agree with pathMgr")
    print(f"one-step rules: {check_one_step_rules()} results agree with pathMgr")
    print(f"step-sib fig:  {check_step_sib_figure()} results agree with pathMgr")
    print(f"path example:  {check_path_example()} results agree with pathMgr")
    print(f"path formula:  {check_path_formula()} results agree with pathMgr")
    print(f"chain digraph: {check_chain_digraph()} results agree with pathMgr")
    print(f"reduced fig:   {check_reduced_figure()} results agree with pathMgr")
    # M = 3 only: the reduced model carries M^2 bidirected edges per parent, so the symbolic
    # cost climbs steeply and M = 4 does not exercise anything M = 3 misses here.
    print(f"gen-2 alleles: {check_gen2_alleles(3)} results agree with pathMgr")
    for m_c in (3, 5):
        print(f"general M_c={m_c}: {check_general_formulas(m_c)} results agree with pathMgr")
    print(f"genomic rel.:  {check_genomic_relatedness()} results agree with pathMgr")

    if args.check:
        return 0

    model = mated_pair_2v()
    b1, b2, V_E = (model.sym(s) for s in ("beta_1", "beta_2", "V_E"))
    # pathMgr renders the phenotypic variance as the sum it is derived from; two pages of prose
    # around this figure call it \VYo. `latex_names` is how a figure is told the document's own
    # name for a quantity -- it reaches edge labels and captions alike, so the figure stays
    # internally consistent as well as consistent with the text.
    names = {b1**2 + b2**2 + V_E: r"\VYo"}

    # ONE figure, doing both jobs: the full model *and* a traced chain on it.
    #  - show_variances=True keeps the exogenous variances that are not on the chain. They are
    #    faded rather than dropped, so the figure still states the whole model -- a reader
    #    checking any other covariance has everything they need.
    #  - show_unit_coefficients=True is against the usual convention, but this figure's job is to
    #    let a reader multiply along the chain, so every factor has to be visible. The caption
    #    follows the same setting, so the product printed underneath matches the edges drawn.
    # The chain worth tracing is now allele to allele: two single alleles, in different people, at
    # different variants, with no common ancestor, whose covariance is nonetheless nonzero. It
    # carries the 1/4 that makes the four allele pairs sum to the genotype-level covariance.
    decomposition = pm.WrightTracer(model).trace(_z("m", "mat", 1), _z("p", "pat", 2))
    assert len(decomposition) == 1, f"expected a single chain, got {len(decomposition)}"
    style = DiagramStyle(show_variances=True, show_unit_coefficients=True, latex_names=names)
    target = HERE / "v1" / "mated_pair_2v.tikz"
    target.write_text(
        to_tikz(
            model,
            layout=MATED_PAIR_2V_LAYOUT,
            style=style,
            highlight=decomposition.chains[0],
            caption_name=r"\operatorname{Cov}\left[z^{(m)}_{m,1}, z^{(p)}_{p,2}\right]",
        )
    )
    print(f"wrote {target.relative_to(HERE.parent)}")

    # Figure 2: the pair plus two offspring. No highlight -- this figure's job is to state the
    # model, and the previous one has already shown the tracing rules in use.
    # The eight offspring self-loops carry the segregation variance, and placement leans each one
    # away from its sibling -- o1's up-left, o2's up-right -- except the two on the OUTERMOST
    # alleles, which have open air beside them and so go flat sideways. That is collision-free but
    # it puts their labels ~1.15cm outside the node span, and this figure is a sidewaysfigure whose
    # width is already at the page limit: the overhang alone made it 14.7pt overfull. Sending just
    # those two straight down keeps the figure inside the text block at no cost -- still zero
    # collisions and zero ambiguous labels -- where forcing ALL eight down (or up) for uniformity
    # costs 8 label-edge collisions, because the inner six have nowhere vertical to go.
    outer_loops = {
        _z("o1", "mat", 1): (270.0, 6.0),
        _z("o2", "pat", 2): (270.0, 6.0),
    }
    offspring = HERE / "v1" / "pair_offspring_2v.tikz"
    offspring.write_text(
        to_tikz(
            pair_offspring_2v(),
            layout=PAIR_OFFSPRING_2V_LAYOUT,
            style=DiagramStyle(
                show_variances=True, show_unit_coefficients=False, latex_names=names,
                loop_overrides=outer_loops,
            ),
        )
    )
    print(f"wrote {offspring.relative_to(HERE.parent)}")

    # Figure 3: the reduced diagram. The raw coefficients here are long expressions in beta and
    # V_P, and the document has already given each of them a name, so every one is relabelled to
    # the name the surrounding text uses. `label_overrides` is keyed on the edge, so this cannot
    # silently relabel the wrong thing.
    # The eight within-parent bidirected edges are left UNLABELLED, and stay that way now that
    # placement has improved enough to make labelling them an option. Re-measured: labelling all
    # eight with the document's own symbol a^(1)_kl is collision-free, but four of them come out
    # ATTRIBUTABLE TO THE WRONG EDGE (ambiguous 2 -> 6, the worst by 1.59 cm). That is structural,
    # not a placement failure -- four bidirected edges among four collinear nodes have overlapping
    # midpoints, and widening the allele row does not fix it (tried 13/15/17/19 cm spans: 5, 9, 6,
    # 7 ambiguous). Labelling only the four same-variant edges IS clean, but it would imply the
    # k != l pairs are different or zero when a^(1)_kl is one formula for every k and l -- a
    # partial labelling here states something false, where no labelling states nothing.
    # So: the pattern of arrows is what this figure contributes; the value is eq:a-gen1.
    suppressed = frozenset(
        (_z(who, "mat", k), _z(who, "pat", lidx))
        for who in ("m", "p") for k in (1, 2) for lidx in (1, 2)
    )
    overrides = {}
    for k in (1, 2):
        for origin in ("mat", "pat"):
            node = _z("o", origin, k)
            # eq:seg-var-a in the document's own symbols. alpha is no longer defined at this
            # point in the text -- it is deferred to the equilibrium step -- so a label written
            # in alpha would name a symbol the reader has not met.
            overrides[(node, node)] = rf"\tfrac14 - \tfrac12 a^{{(1)}}_{{{k}{k}}}"
    reduced = HERE / "v1" / "reduced_pair_offspring.tikz"
    reduced.write_text(
        to_tikz(
            reduced_pair_offspring(),
            layout=REDUCED_LAYOUT,
            style=DiagramStyle(
                show_variances=True,
                show_unit_coefficients=False,
                latex_names=names,
                label_overrides=overrides,
                suppressed_labels=suppressed,
            ),
        )
    )
    print(f"wrote {reduced.relative_to(HERE.parent)}")

    # Figure 4: genetic values only. The disturbance's raw expression is long and the document
    # has already named it, so it is relabelled to the name the surrounding text uses; every
    # other label here is a single symbol and needs no help.
    g_only = g_only_pair_offspring()
    V_A_s, V_E_s, rho_y_s = (g_only.sym(s) for s in ("V_A", "V_E", "rho_y"))
    seg = V_A_s * (1 - rho_y_s * V_A_s / (V_A_s + V_E_s)) / 2
    target = HERE / "v1" / "g_only_pair_offspring.tikz"
    target.write_text(
        to_tikz(
            g_only,
            layout=G_ONLY_LAYOUT,
            style=DiagramStyle(
                show_variances=True,
                show_unit_coefficients=False,
                latex_names={seg: r"\tfrac12 V_A\big(1-\rho_g\big)"},
                # The four transmission edges converge on two nodes, so their midpoint labels
                # pile up in the middle of the figure -- and all four read 1/2, so they carry no
                # information the caption cannot. Same call as Figure 3's bidirected edges: the
                # pattern of arrows is what the diagram contributes, the value is in eq:g-transmit.
                suppressed_labels=frozenset((f"g_{w}", f"g_{k}")
                                            for w in ("m", "p") for k in ("o1", "o2")),
            ),
        )
    )
    print(f"wrote {target.relative_to(HERE.parent)}")

    # v2 fig:ibd-one-gen. The layout was chosen against diagnose(), so hold it to that: a model or
    # placement change that makes this figure worse fails here instead of shipping.
    ibd_model, ibd_style = ibd_one_generation(), ibd_one_generation_style()
    report = diagnose(ibd_model, IBD_ONE_GEN_LAYOUT, ibd_style, max_width=15.0)
    assert not report.collisions.collisions and not report.collisions.ambiguous, report
    target = HERE / "v2" / "ibd_one_generation.tikz"
    target.write_text(ibd_one_generation_tikz(ibd_model, ibd_style))
    print(f"wrote {target.relative_to(HERE.parent)}")

    # v2 fig:ibd-cousins, held to diagnose() the same way
    cousins_model, cousins_style = ibd_cousins(), ibd_cousins_style()
    report = diagnose(cousins_model, IBD_COUSINS_LAYOUT, cousins_style, max_width=15.0)
    assert not report.collisions.collisions and not report.collisions.ambiguous, report
    target = HERE / "v2" / "ibd_cousins.tikz"
    target.write_text(to_tikz(cousins_model, layout=IBD_COUSINS_LAYOUT, style=cousins_style))
    print(f"wrote {target.relative_to(HERE.parent)}")

    # v2 fig:path-diagram-example, held to diagnose() the same way
    pd_model = path_diagram_example()
    pd_style = path_diagram_style(pd_model)
    report = diagnose(pd_model, PATH_DIAGRAM_LAYOUT, pd_style, max_width=15.0)
    assert not report.collisions.collisions and not report.collisions.ambiguous, report
    target = HERE / "v2" / "path_diagram_example.tikz"
    target.write_text(to_tikz(pd_model, layout=PATH_DIAGRAM_LAYOUT, style=pd_style))
    print(f"wrote {target.relative_to(HERE.parent)}")

    # v2 fig:am-pair (checked by diagnose() inside am_pair_tikz)
    target = HERE / "v2" / "am_pair.tikz"
    target.write_text(am_pair_tikz())
    print(f"wrote {target.relative_to(HERE.parent)}")
    # v2 fig:am-offspring and fig:am-reduced (each checked by diagnose() inside its *_tikz)
    for name, make in (("am_offspring", am_offspring_tikz), ("am_reduced", am_reduced_tikz)):
        target = HERE / "v2" / f"{name}.tikz"
        target.write_text(make())
        print(f"wrote {target.relative_to(HERE.parent)}")

    # Figure 5: the step-sibling pedigree that the mating-count definition is read off. Same
    # conventions as Figure 4, so the two can be compared directly; the disturbance is relabelled
    # to the document's name for it for the same reason.
    ss_model, _ = step_sib_pedigree()
    V_A_s, V_E_s, rho_y_s = (ss_model.sym(s) for s in ("V_A", "V_E", "rho_y"))
    ss_seg = V_A_s * (1 - rho_y_s * V_A_s / (V_A_s + V_E_s)) / 2
    target = HERE / "v1" / "step_sib_pedigree.tikz"
    target.write_text(
        to_tikz(
            ss_model,
            layout=STEP_SIB_LAYOUT,
            style=DiagramStyle(
                show_variances=True,
                show_unit_coefficients=False,
                latex_names={
                    ss_seg: r"\tfrac12 V_A\big(1-\rho_g\big)",
                    # This pedigree has to declare its co-paths by the raw mu, because p2 and p3
                    # each have two mates and the correlation form cannot be resolved then. Left
                    # alone that prints rho_y/(V_A+V_E) on all three lines, which is both ugly
                    # and against the document's convention of labelling a co-path with the
                    # correlation it induces (see the text below eq:copath-mu). At equilibrium
                    # that correlation is rho_y, so this restores the label Figure 4 carries.
                    rho_y_s / (V_A_s + V_E_s): r"[\rho_y]",
                },
                # all four transmission edges read 1/2 and pile up between the two generations;
                # same call as Figures 3 and 4, and the value is in eq:g-transmit
                suppressed_labels=frozenset((f"g_{parent}", f"g_{child}")
                                            for child, a, b in STEP_SIB_KIDS
                                            for parent in (a, b)),
            ),
        )
    )
    print(f"wrote {target.relative_to(HERE.parent)}")

    # The same step-sibling pedigree, one node per person (v2). Hand-laid like Figure 6.
    target = HERE / "v2" / "step_sib_people.tikz"
    target.write_text(step_sib_people() + "\n")
    print(f"wrote {target.relative_to(HERE.parent)}")

    # Figure 6: the worked example path. Hand-laid rather than rendered from a model, because
    # the text needs one node per INDIVIDUAL where a path diagram carries one per variable; the
    # pedigree behind it is checked as a pathMgr model in check_path_example.
    target = HERE / "v1" / "path_example_pedigree.tikz"
    target.write_text(path_example_pedigree() + "\n")
    print(f"wrote {target.relative_to(HERE.parent)}")
    target = HERE / "v2" / "path_example_pedigree.tikz"
    target.write_text(path_example_pedigree(PATH_EX_V2_NAMES) + "\n")
    print(f"wrote {target.relative_to(HERE.parent)}")

    # Figure 7: the chain digraph of that same path. Hand-laid; see check_chain_digraph.
    target = HERE / "v1" / "path_example_digraph.tikz"
    target.write_text(path_example_digraph() + "\n")
    print(f"wrote {target.relative_to(HERE.parent)}")
    target = HERE / "v2" / "path_example_digraph.tikz"
    target.write_text(path_example_digraph(PATH_EX_DIGRAPH_V2_LABELS,
                                           {r"\Nlin": r"\dlin", r"\Nmu": r"\dmu"}) + "\n")
    print(f"wrote {target.relative_to(HERE.parent)}")

    stale = HERE / "mated_pair_2v_traced.tikz"
    if stale.exists():
        stale.unlink()
        print(f"removed {stale.relative_to(HERE.parent)} (merged into mated_pair_2v)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
