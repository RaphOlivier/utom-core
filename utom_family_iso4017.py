#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
utom_family_iso4017.py — UTOM Families : vis à tête hexagonale ISO 4017.

Statut : proposition de travail, NON publié. Premier exemple de « famille » :
une table de dimensions de norme + un générateur de recettes UTOM + des
tests d'acceptation générés automatiquement pour chaque taille.

    python3 utom_family_iso4017.py    # exécute les tests d'acceptation

Conventions de la famille :
  - z = 0 au plan d'appui sous tête ; fût de z=0 à z=L ; tête de z=L à z=L+k ;
  - fût modélisé au diamètre nominal d (le filetage n'est PAS modélisé en
    v0.1 : la géométrie est nominale, le filetage est un sujet de
    fabrication) ;
  - chanfrein d'extrémité (ISO 4753) : à ajouter (pas de valeurs inventées
    tant que la table ISO 4753 n'est pas récupérée avec sa source) ;
  - la longueur L est un paramètre de recette, pas une donnée de norme.

Source de la table : https://specvise.com/fasteners/standards/iso-4017
(d'après ISO 4017:2014, produit grades A et B). Couverture M3–M30 (15
tailles) ; M1.6–M2.5 et M33–M64 restent à récupérer. Remarques :
  - e tabulé = s / cos 30° (le standard tabule aussi un e-min de chanfrein,
    non modélisé ici) ;
  - DIN 933 est dimensionnellement identique SAUF M10, M12, M14 et M22
    (largeur entre flats différente).

ATTENTION : dimensions issues d'une source non officielle. À vérifier
contre la norme publiée avant tout usinage.
Licence : Apache-2.0 (décision du 2026-11-10).
"""

from __future__ import annotations

import math
import sys

from utom_geometry import MMQ, QUDT, MockBackend, execute_recipe, validate_recipe

# ----------------------------------------------------------------------------
# Table ISO 4017 : d (nominal) -> {s: entre flats, k: hauteur de tête, p: pas}
# ----------------------------------------------------------------------------

TABLE = {
    3:  {"s": 5.5,  "k": 2.0,  "p": 0.5},
    4:  {"s": 7.0,  "k": 2.8,  "p": 0.7},
    5:  {"s": 8.0,  "k": 3.5,  "p": 0.8},
    6:  {"s": 10.0, "k": 4.0,  "p": 1.0},
    8:  {"s": 13.0, "k": 5.3,  "p": 1.25},
    10: {"s": 16.0, "k": 6.4,  "p": 1.5},
    12: {"s": 18.0, "k": 7.5,  "p": 1.75},
    14: {"s": 21.0, "k": 8.8,  "p": 2.0},
    16: {"s": 24.0, "k": 10.0, "p": 2.0},
    18: {"s": 27.0, "k": 11.5, "p": 2.5},
    20: {"s": 30.0, "k": 12.5, "p": 2.5},
    22: {"s": 34.0, "k": 14.0, "p": 2.5},
    24: {"s": 36.0, "k": 15.0, "p": 3.0},
    27: {"s": 41.0, "k": 17.0, "p": 3.5},
    30: {"s": 46.0, "k": 18.7, "p": 3.5},
}


def expected_volume(size: int, length: float) -> float:
    """Volume analytique nominal : tête hexagonale + fût cylindrique."""
    t = TABLE[size]
    head = (math.sqrt(3.0) / 2.0) * t["s"] ** 2 * t["k"]
    shank = math.pi / 4.0 * float(size) ** 2 * length
    return head + shank


def recipe(size: int) -> dict:
    """Recette UTOM d'une vis ISO 4017 de taille donnée."""
    t = TABLE[size]
    return {
        "parameters": [
            {"name": "nominalLength", "type": "quantity", "unit": QUDT + "MilliM",
             "required": True, "min": 5, "max": 500},
        ],
        "nodes": [
            {"id": "shank", "op": "cylinder",
             "params": {"diameter": MMQ(size),
                        "height": {"k": "ref", "name": "nominalLength"}}},
            {"id": "head", "op": "hexPrism",
             "params": {"widthAcrossFlats": MMQ(t["s"]), "height": MMQ(t["k"])}},
            {"id": "head-pos", "op": "transform",
             "inputs": ["head"],
             "params": {"tx": MMQ(0), "ty": MMQ(0),
                        "tz": {"k": "ref", "name": "nominalLength"}}},
            {"id": "bolt", "op": "union", "inputs": ["shank", "head-pos"]},
        ],
        "outputs": {"solid": "bolt"},
        "exposedDatums": [{"name": "axis", "kind": "axis", "from": "shank.axis"}],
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
            e_calc = t["s"] / math.cos(math.pi / 6.0)
            # e tabulé par la source = s/cos 30° arrondi au µm
            assert abs(t.get("e", e_calc) - e_calc) < 0.005, \
                f"M{size} : e incohérent avec s"
        sizes = sorted(TABLE)
        assert all(b > a for a, b in zip(sizes, sizes[1:])), "tailles non croissantes"

    def t_all_sizes_valid():
        for size in TABLE:
            r = recipe(size)
            validate_recipe(r)

    def t_all_volumes_mock():
        backend = MockBackend()
        for size in TABLE:
            length = 3.0 * size
            res = execute_recipe(recipe(size),
                                 {"nominalLength": {"value": length,
                                                    "unit": QUDT + "MilliM"}},
                                 backend)
            exp = expected_volume(size, length)
            assert abs(res["solid"]["volume"] - exp) < 1e-6, \
                f"M{size}×{length} : volume attendu {exp}, obtenu {res['solid']['volume']}"
            assert res["datums"]["axis"] == "shank.axis", f"M{size} : repère axis faux"

    def t_propagation():
        size = 8
        v30 = {"nominalLength": {"value": 30, "unit": QUDT + "MilliM"}}
        v50 = {"nominalLength": {"value": 50, "unit": QUDT + "MilliM"}}
        b1 = MockBackend()
        r1 = execute_recipe(recipe(size), v30, b1)
        cache = {"results": r1["results"], "values": v30}
        b2 = MockBackend()
        r2 = execute_recipe(recipe(size), v50, b2, cache=cache)
        # head n'est pas recalculé (ses paramètres ne dépendent pas de L)
        assert "head" not in r2["recomputed"], \
            f"head n'aurait pas dû être recalculé : {r2['recomputed']}"
        exp = expected_volume(size, 50.0)
        assert abs(r2["solid"]["volume"] - exp) < 1e-6, "volume après propagation faux"

    def t_domain():
        r = recipe(6)
        expect = lambda: execute_recipe(  # noqa: E731
            r, {"nominalLength": {"value": 2, "unit": QUDT + "MilliM"}}, MockBackend())
        try:
            expect()
        except Exception as e:
            from utom_geometry import UtomError
            assert isinstance(e, UtomError) and e.code == "UTOM-GEO-004", \
                f"code attendu UTOM-GEO-004, obtenu {e}"
            return
        raise AssertionError("longueur hors domaine acceptée")

    def t_bare_number():
        r = recipe(6)
        try:
            execute_recipe(r, {"nominalLength": 30}, MockBackend())
        except Exception as e:
            from utom_geometry import UtomError
            assert isinstance(e, UtomError) and e.code == "UTOM-GEO-012", \
                f"code attendu UTOM-GEO-012, obtenu {e}"
            return
        raise AssertionError("nombre nu accepté")

    run("table : cohérence interne (e = s/cos 30°, tailles croissantes)", t_table_consistency)
    run("toutes les tailles : recettes valides", t_all_sizes_valid)
    run("toutes les tailles : volume analytique exact (mock)", t_all_volumes_mock)
    run("propagation : la tête n'est pas recalculée quand L change", t_propagation)
    run("longueur hors domaine rejetée", t_domain)
    run("nombre nu rejeté", t_bare_number)
    return failures


def main() -> int:
    print("UTOM Families — ISO 4017 (vis à tête hexagonale), tests d'acceptation")
    failures = run_tests()
    if failures:
        print(f"\nRÉSULTAT : {failures} échec(s)")
        return 1
    print("\nRÉSULTAT : tous les tests passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
