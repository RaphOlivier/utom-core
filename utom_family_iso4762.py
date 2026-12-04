#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
utom_family_iso4762.py — UTOM Families : vis à six pans creux ISO 4762 (DIN 912).

Statut : proposition de travail, NON publié. Deuxième famille, sur le gabarit
d'utom_family_iso4017 : table de dimensions + générateur de recettes + tests
d'acceptation auto-générés pour chaque taille.

    python3 utom_family_iso4762.py    # exécute les tests d'acceptation

Conventions de la famille :
  - z = 0 au plan d'appui sous tête ; fût de z=0 à z=L ; tête de z=L à z=L+k ;
  - fût au diamètre nominal d (filetage non modélisé en v0.1) ;
  - tête cylindrique dk × k, avec empreinte hexagonale modélisée en
    soustrayant un hexPrisme (largeur entre flats s) depuis la face
    supérieure, sur une profondeur t (prise de clé MINIMALE tabulée ; le
    logement réel est plus profond — simplification assumée) ;
  - chanfreins/fraisure de tête : à ajouter quand les tables seront
    récupérées avec leur source ;
  - la longueur L est un paramètre de recette, pas une donnée de norme.

Source de la table : https://lz-engineering.com/engineering-center/iso-4762/
(compilation d'ISO 4762:2004, Tables 1 et 2). Couverture M3–M30 (12 tailles ;
la norme ne définit pas M18, M22 ni M27). Remarques :
  - k = d exactement pour toutes les tailles (vérifié dans les tests) ;
  - DIN 912 : 20/20 tailles identiques à ISO 4762:2004.

ATTENTION : dimensions issues d'une source non officielle. À vérifier
contre la norme publiée avant tout usinage.
Licence : Apache-2.0 (décision du 2026-11-10).
"""

from __future__ import annotations

import math
import sys

from utom_geometry import MMQ, QUDT, MockBackend, execute_recipe, validate_recipe

# ----------------------------------------------------------------------------
# Table ISO 4762 : d (nominal) -> {dk: Ø tête max, k: hauteur tête, s: clé,
# t: prise de clé min}
# ----------------------------------------------------------------------------

TABLE = {
    3:  {"dk": 5.5,  "k": 3.0,  "s": 2.5,  "t": 1.3},
    4:  {"dk": 7.0,  "k": 4.0,  "s": 3.0,  "t": 2.0},
    5:  {"dk": 8.5,  "k": 5.0,  "s": 4.0,  "t": 2.5},
    6:  {"dk": 10.0, "k": 6.0,  "s": 5.0,  "t": 3.0},
    8:  {"dk": 13.0, "k": 8.0,  "s": 6.0,  "t": 4.0},
    10: {"dk": 16.0, "k": 10.0, "s": 8.0,  "t": 5.0},
    12: {"dk": 18.0, "k": 12.0, "s": 10.0, "t": 6.0},
    14: {"dk": 21.0, "k": 14.0, "s": 12.0, "t": 7.0},
    16: {"dk": 24.0, "k": 16.0, "s": 14.0, "t": 8.0},
    20: {"dk": 30.0, "k": 20.0, "s": 17.0, "t": 10.0},
    24: {"dk": 36.0, "k": 24.0, "s": 19.0, "t": 12.0},
    30: {"dk": 45.0, "k": 30.0, "s": 22.0, "t": 15.5},
}


def expected_volume(size: int, length: float) -> float:
    """Volume analytique nominal : fût + tête cylindrique − empreinte hex."""
    t = TABLE[size]
    shank = math.pi / 4.0 * float(size) ** 2 * length
    head = math.pi / 4.0 * t["dk"] ** 2 * t["k"]
    socket = (math.sqrt(3.0) / 2.0) * t["s"] ** 2 * t["t"]
    return shank + head - socket


def recipe(size: int) -> dict:
    """Recette UTOM d'une vis ISO 4762 de taille donnée (L = paramètre)."""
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
            {"id": "head", "op": "cylinder",
             "params": {"diameter": MMQ(t["dk"]), "height": MMQ(t["k"])}},
            {"id": "socket", "op": "hexPrism",
             "params": {"widthAcrossFlats": MMQ(t["s"]), "height": MMQ(t["t"])}},
            {"id": "socket-pos", "op": "transform",
             "inputs": ["socket"],
             "params": {"tx": MMQ(0), "ty": MMQ(0),
                        "tz": {"k": "add",
                               "args": [{"k": "ref", "name": "nominalLength"},
                                        MMQ(t["k"] - t["t"])]}}},
            {"id": "head-bored", "op": "subtract", "inputs": ["head", "socket-pos"]},
            {"id": "bolt", "op": "union", "inputs": ["shank", "head-bored"]},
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
            assert t["k"] == float(size), f"M{size} : k != d (ISO 4762 : k = d)"
            assert t["s"] < t["dk"], f"M{size} : empreinte plus large que la tête"
            assert t["t"] < t["k"], f"M{size} : prise de clé >= hauteur de tête"
            e_socket = t["s"] * 2.0 / math.sqrt(3.0)
            assert e_socket < t["dk"], f"M{size} : entre-pointes de l'empreinte >= dk"
        sizes = sorted(TABLE)
        assert all(b > a for a, b in zip(sizes, sizes[1:])), "tailles non croissantes"

    def t_all_sizes_valid():
        for size in TABLE:
            validate_recipe(recipe(size))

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
        # head et socket : aucun des deux ne dépend de L
        for nid in ("head", "socket"):
            assert nid not in r2["recomputed"], \
                f"{nid} n'aurait pas dû être recalculé : {r2['recomputed']}"
        exp = expected_volume(size, 50.0)
        assert abs(r2["solid"]["volume"] - exp) < 1e-6, "volume après propagation faux"

    def t_domain():
        r = recipe(6)
        try:
            execute_recipe(r, {"nominalLength": {"value": 2, "unit": QUDT + "MilliM"}},
                           MockBackend())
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

    run("table : cohérence interne (k = d, empreinte < tête, prise < k)", t_table_consistency)
    run("toutes les tailles : recettes valides", t_all_sizes_valid)
    run("toutes les tailles : volume analytique exact (mock)", t_all_volumes_mock)
    run("propagation : tête et empreinte non recalculées quand L change", t_propagation)
    run("longueur hors domaine rejetée", t_domain)
    run("nombre nu rejeté", t_bare_number)
    return failures


def main() -> int:
    print("UTOM Families — ISO 4762 (vis à six pans creux), tests d'acceptation")
    failures = run_tests()
    if failures:
        print(f"\nRÉSULTAT : {failures} échec(s)")
        return 1
    print("\nRÉSULTAT : tous les tests passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
