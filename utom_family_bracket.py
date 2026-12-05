#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
utom_family_bracket.py — UTOM Families : équerre d'angle pliée (tôlerie, 1 pli).

Statut : proposition de travail, NON publié. Première famille de la couche
tôlerie, bâtie sur l'opération déclarative "bend" (pli à 90°) du catalogue
Geometry.

Conventions de la famille :
  - la pièce vient d'un nœud "bend" : aile plate x ∈ [0, a] (z ∈ [0, t]),
    zone de pli = quart d'anneau de rayons r (intérieur) et r+t (extérieur),
    aile verticale x ∈ [a+r, a+r+t] au-dessus de z = t+r ;
  - 2 trous de passage (Ø d) par aile, percés via des datumPlane externes
    ciblés avec datumNode (normale z pour l'aile plate, normale x pour
    l'aile verticale) ;
  - a = b = wingLength (paramètre de recette) ; largeur W, épaisseur t,
    rayon de pliage r, marge de perçage m : données de la table.

TABLE : tailles commerciales DE-FACTO (équerres d'angle du commerce).
AUCUNE norme ISO ne couvre cette quincaillerie : valeurs typiques à
VÉRIFIER contre la fiche technique du fournisseur avant tout usinage.
Table greffable : ajouter une taille = une ligne.

Licence : Apache-2.0 (décision du 2026-11-10).
"""

from __future__ import annotations

import math
import sys

from utom_geometry import MMQ, QUDT, MockBackend, execute_recipe, validate_recipe

TABLE = {
    30: {"W": 16.0, "t": 2.0, "r": 1.5, "d": 4.5, "m": 8.0},
    40: {"W": 16.0, "t": 2.0, "r": 2.0, "d": 5.0, "m": 10.0},
    50: {"W": 20.0, "t": 2.5, "r": 2.5, "d": 5.5, "m": 12.0},
    60: {"W": 20.0, "t": 2.5, "r": 2.5, "d": 5.5, "m": 15.0},
    80: {"W": 26.0, "t": 3.0, "r": 3.0, "d": 6.5, "m": 20.0},
}

_ONE = {"k": "qty", "value": 1, "unit": QUDT + "One"}
_ZERO = {"k": "qty", "value": 0, "unit": QUDT + "One"}


def expected_volume(size: int, wing: float) -> float:
    """Volume analytique : tôle pliée − 4 trous de passage."""
    t = TABLE[size]
    W, th, r = t["W"], t["t"], t["r"]
    sheet = W * (th * (2.0 * wing) + math.pi / 4.0 * (2.0 * r * th + th * th))
    holes = 4.0 * (math.pi / 4.0 * t["d"] ** 2 * th)
    return sheet - holes


def recipe(size: int) -> dict:
    """Recette UTOM d'une équerre pliée (aile = wingLength, paramètre)."""
    t = TABLE[size]
    oy = MMQ(t["W"] / 2.0)
    return {
        "parameters": [
            {"name": "wingLength", "type": "quantity", "unit": QUDT + "MilliM",
             "required": True, "min": 2.0 * t["m"] + 1.0, "max": 400},
        ],
        "nodes": [
            {"id": "bent", "op": "bend",
             "params": {"width": MMQ(t["W"]),
                        "armFlat": {"k": "ref", "name": "wingLength"},
                        "armWall": {"k": "ref", "name": "wingLength"},
                        "thickness": MMQ(t["t"]), "radius": MMQ(t["r"])}},
            {"id": "dp-f1", "op": "datumPlane",
             "params": {"ox": MMQ(t["m"]), "oy": oy, "oz": MMQ(t["t"]),
                        "nx": _ZERO, "ny": _ZERO, "nz": _ONE}},
            {"id": "hole-f1", "op": "drill",
             "params": {"diameter": MMQ(t["d"]), "depth": MMQ(t["t"])},
             "target": {"node": "bent", "datum": "plane", "datumNode": "dp-f1"}},
            {"id": "dp-f2", "op": "datumPlane",
             "params": {"ox": {"k": "sub", "args": [{"k": "ref", "name": "wingLength"},
                                                    MMQ(t["m"])]},
                        "oy": oy, "oz": MMQ(t["t"]),
                        "nx": _ZERO, "ny": _ZERO, "nz": _ONE}},
            {"id": "hole-f2", "op": "drill",
             "params": {"diameter": MMQ(t["d"]), "depth": MMQ(t["t"])},
             "target": {"node": "hole-f1", "datum": "plane", "datumNode": "dp-f2"}},
            {"id": "dp-w1", "op": "datumPlane",
             "params": {"ox": {"k": "add", "args": [{"k": "ref", "name": "wingLength"},
                                                    MMQ(t["r"] + t["t"])]},
                        "oy": oy, "oz": MMQ(t["t"] + t["r"] + t["m"]),
                        "nx": _ONE, "ny": _ZERO, "nz": _ZERO}},
            {"id": "hole-w1", "op": "drill",
             "params": {"diameter": MMQ(t["d"]), "depth": MMQ(t["t"])},
             "target": {"node": "hole-f2", "datum": "plane", "datumNode": "dp-w1"}},
            {"id": "dp-w2", "op": "datumPlane",
             "params": {"ox": {"k": "add", "args": [{"k": "ref", "name": "wingLength"},
                                                    MMQ(t["r"] + t["t"])]},
                        "oy": oy,
                        "oz": {"k": "add", "args": [{"k": "ref", "name": "wingLength"},
                                                    MMQ(t["t"] + t["r"] - t["m"])]},
                        "nx": _ONE, "ny": _ZERO, "nz": _ZERO}},
            {"id": "hole-w2", "op": "drill",
             "params": {"diameter": MMQ(t["d"]), "depth": MMQ(t["t"])},
             "target": {"node": "hole-w1", "datum": "plane", "datumNode": "dp-w2"}},
        ],
        "outputs": {"solid": "hole-w2"},
        "exposedDatums": [{"name": "flat", "kind": "plane", "from": "bent.flat"}],
    }


# ----------------------------------------------------------------------------
# Tests d'acceptation (génériques : toutes les tailles de la table)
# ----------------------------------------------------------------------------

def run_tests() -> int:
    failures = 0

    def run(name, fn):
        nonlocal failures
        try:
            fn()
            print(f"PASS  {name}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL  {name} : {e}")

    def t_table_consistency():
        for size, t in TABLE.items():
            assert 2.0 * t["m"] < float(size), f"{size} : trous confondus (2m >= aile)"
            assert t["d"] / 2.0 < t["m"], f"{size} : trou plus large que la marge"
            assert t["d"] < t["W"], f"{size} : trou plus large que la pièce"
            assert 0.0 < t["r"] <= t["t"] + 1.0, f"{size} : rayon de pliage aberrant"
        sizes = sorted(TABLE)
        assert all(b > a for a, b in zip(sizes, sizes[1:])), "tailles non croissantes"

    def t_all_sizes_valid():
        for size in TABLE:
            validate_recipe(recipe(size))

    def t_all_volumes_mock():
        backend = MockBackend()
        for size in TABLE:
            wing = float(size)
            res = execute_recipe(recipe(size),
                                 {"wingLength": {"value": wing,
                                                 "unit": QUDT + "MilliM"}},
                                 backend)
            exp = expected_volume(size, wing)
            got = res["solid"]["volume"]
            assert abs(got - exp) < 1e-6, \
                f"équerre {size} : volume attendu {exp}, obtenu {got}"
            assert res["datums"]["flat"] == "bent.flat", f"{size} : repère flat faux"

    def t_propagation():
        size = 40
        v40 = {"wingLength": {"value": 40, "unit": QUDT + "MilliM"}}
        v60 = {"wingLength": {"value": 60, "unit": QUDT + "MilliM"}}
        r1 = execute_recipe(recipe(size), v40, MockBackend())
        cache = {"results": r1["results"], "values": v40}
        r2 = execute_recipe(recipe(size), v60, MockBackend(), cache=cache)
        # dp-f1 ne dépend pas de wingLength : il ne doit PAS être recalculé
        assert "dp-f1" not in r2["recomputed"], \
            f"dp-f1 recalculé à tort : {r2['recomputed']}"
        for nid in ("bent", "dp-w1", "dp-w2", "hole-w2"):
            assert nid in r2["recomputed"], \
                f"{nid} aurait dû être recalculé : {r2['recomputed']}"
        exp = expected_volume(size, 60.0)
        assert abs(r2["solid"]["volume"] - exp) < 1e-6, "volume après propagation faux"

    def t_domain():
        r = recipe(40)  # min = 2m+1 = 21
        try:
            execute_recipe(r, {"wingLength": {"value": 15, "unit": QUDT + "MilliM"}},
                           MockBackend())
        except Exception as e:
            from utom_geometry import UtomError
            assert isinstance(e, UtomError) and e.code == "UTOM-GEO-004", \
                f"code attendu UTOM-GEO-004, obtenu {e}"
            return
        raise AssertionError("aile hors domaine acceptée")

    def t_bare_number():
        r = recipe(40)
        try:
            execute_recipe(r, {"wingLength": 40}, MockBackend())
        except Exception as e:
            from utom_geometry import UtomError
            assert isinstance(e, UtomError) and e.code == "UTOM-GEO-012", \
                f"code attendu UTOM-GEO-012, obtenu {e}"
            return
        raise AssertionError("nombre nu accepté")

    run("table : cohérence interne (marges, trous, rayon)", t_table_consistency)
    run("toutes les tailles : recettes valides", t_all_sizes_valid)
    run("toutes les tailles : volume analytique exact (mock)", t_all_volumes_mock)
    run("propagation : seul dp-f1 évite le recalcul quand l'aile change", t_propagation)
    run("aile hors domaine rejetée", t_domain)
    run("nombre nu rejeté", t_bare_number)
    return failures


def main() -> int:
    print("UTOM Families — équerre d'angle pliée, tests d'acceptation")
    failures = run_tests()
    if failures:
        print(f"\nRÉSULTAT : {failures} échec(s)")
        return 1
    print("\nRÉSULTAT : tous les tests passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
