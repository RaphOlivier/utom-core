#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
utom_build123d.py — UTOM Geometry v0.1 : backend réel build123d (prototype).

Statut : proposition de travail, NON publié. La suite de tests ci-dessous
(golden tests à métriques analytiques + démonstrateur vis M8×30) est la porte
d'acceptation.

    python3 utom_build123d.py    # exécute les tests d'acceptation
                                 (nécessite : pip install build123d)

Périmètre (étape 2) : catalogue lot 1 de la spécification Geometry v0.1
derrière le contrat backend (§5.1) : execute/capabilities/version, repères
nommés (descripteurs position/normale), sélection d'arêtes par repère plan
d'orientation quelconque (chamfer/fillet/drill), forage le long de la normale
du plan cible, plans de référence orientés (datumPlane), repère externe via
datumNode, métriques topologiques des résultats, démonstrateur vis M8×30
(ISO 4017).

Conventions géométriques v0.1 :
  - primitives posées sur Z=0, centrées en X/Y ;
  - repères : {"kind": "axis"|"plane"|"point", "origin": [x,y,z],
    "direction"/"normal": [dx,dy,dz]} ;
  - chamfer/fillet : arêtes entièrement portées par le plan cible,
    orientation quelconque du plan ;
  - drill pénètre à l'opposé de la normale du repère plan cible,
    orientation quelconque du plan.

Dépendances : build123d (backend), utom_geometry (interpréteur).
Licence : Apache-2.0 (décision du 2026-11-10).
"""

from __future__ import annotations

import math
import sys
from importlib.metadata import version as _pkg_version

from build123d import (
    Align,
    Box,
    Circle,
    Compound,
    Cylinder,
    Plane,
    Polygon,
    Pos,
    RegularPolygon,
    chamfer,
    extrude,
    fillet,
)

from utom_geometry import MMQ, QUDT, UtomError, execute_recipe

TOL = 1e-6


def _b3d_version() -> str:
    try:
        return _pkg_version("build123d")
    except Exception:
        return "unknown"


def _plane(origin, normal):
    return {"kind": "plane", "origin": [float(origin[0]), float(origin[1]), float(origin[2])],
            "normal": [float(normal[0]), float(normal[1]), float(normal[2])]}


def _axis(origin, direction=(0.0, 0.0, 1.0)):
    return {"kind": "axis", "origin": [float(origin[0]), float(origin[1]), float(origin[2])],
            "direction": [float(direction[0]), float(direction[1]), float(direction[2])]}


def _point(origin):
    return {"kind": "point", "origin": [float(origin[0]), float(origin[1]), float(origin[2])]}


def _shift_datum(d, tx, ty, tz):
    d = dict(d)
    o = d.get("origin")
    if o:
        d["origin"] = [o[0] + tx, o[1] + ty, o[2] + tz]
    return d


def _unsupported(msg: str):
    raise UtomError("UTOM-GEO-013", msg)


def _unit(v):
    n = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    if n < TOL:
        _unsupported("vecteur normal nul")
    return (v[0] / n, v[1] / n, v[2] / n)


def _target_datum(target):
    """Résout le descripteur du repère cible : soit dans le résultat porteur
    externe (datumNode), soit dans le résultat de la cible elle-même."""
    td = target["result"]
    dsrc = target.get("datumResult") or td
    datum = dsrc["datums"][target["datum"]]
    if datum["kind"] != "plane":
        _unsupported("le repère cible doit être un plan")
    return datum


def _edges_in_plane(shape, origin, normal):
    """Arêtes entièrement portées par le plan (origin, normal), quelle que
    soit l'orientation du repère cible."""
    nx, ny, nz = _unit(normal)
    ox, oy, oz = origin

    def _dist(p):
        return abs((p.X - ox) * nx + (p.Y - oy) * ny + (p.Z - oz) * nz)

    out = []
    for e in shape.edges():
        if all(_dist(e.position_at(t)) < TOL for t in (0.0, 0.25, 0.5, 0.75, 1.0)):
            out.append(e)
    if not out:
        _unsupported("aucune arête dans le plan cible")
    return out


def _topo_metrics(g):
    """Métriques topologiques d'une forme : nombres de faces, d'arêtes et de
    sommets. Les repères sans géométrie (datumPlane) renvoient des zéros."""
    if g is None:
        return {"faces": 0, "edges": 0, "vertices": 0}
    return {"faces": len(g.faces()), "edges": len(g.edges()),
            "vertices": len(g.vertices())}


class Build123dBackend:
    """Backend réel build123d pour le lot 1 d'UTOM Geometry v0.1."""

    def __init__(self):
        self.calls = []

    def version(self) -> str:
        return "build123d/" + _b3d_version()

    def capabilities(self):
        return ["box", "cylinder", "hexPrism", "circle2d", "polygon2d", "extrude",
                "union", "subtract", "intersect", "chamfer", "fillet", "drill",
                "bend", "patternLinear", "transform", "datumPlane"]

    def execute(self, op, params, inputs, target):
        """Exécute une opération du lot 1 et enrichit le résultat des
        métriques topologiques (faces, arêtes, sommets)."""
        self.calls.append(op)
        res = self._execute_impl(op, params, inputs, target)
        res["metrics"] = _topo_metrics(res.get("geometry"))
        return res

    def _execute_impl(self, op, params, inputs, target):
        if op == "box":
            w, d, h = params["width"], params["depth"], params["height"]
            g = Box(w, d, h, align=(Align.CENTER, Align.CENTER, Align.MIN))
            return {"geometry": g, "volume": g.volume, "datums": {
                "top": _plane((0, 0, h), (0, 0, 1)),
                "bottom": _plane((0, 0, 0), (0, 0, -1)),
                "left": _plane((-w / 2, 0, h / 2), (-1, 0, 0)),
                "right": _plane((w / 2, 0, h / 2), (1, 0, 0)),
                "front": _plane((0, -d / 2, h / 2), (0, -1, 0)),
                "back": _plane((0, d / 2, h / 2), (0, 1, 0)),
            }}

        if op == "cylinder":
            r, h = params["diameter"] / 2.0, params["height"]
            g = Cylinder(radius=r, height=h, align=(Align.CENTER, Align.CENTER, Align.MIN))
            return {"geometry": g, "volume": g.volume, "datums": {
                "axis": _axis((0, 0, 0)),
                "top": _plane((0, 0, h), (0, 0, 1)),
                "bottom": _plane((0, 0, 0), (0, 0, -1)),
            }}

        if op == "hexPrism":
            w, h = params["widthAcrossFlats"], params["height"]
            g = extrude(RegularPolygon(radius=w / 2, side_count=6, major_radius=False), h)
            return {"geometry": g, "volume": g.volume, "datums": {
                "axis": _axis((0, 0, 0)),
                "top": _plane((0, 0, h), (0, 0, 1)),
                "bottom": _plane((0, 0, 0), (0, 0, -1)),
            }}

        if op == "circle2d":
            g = Circle(radius=params["diameter"] / 2.0)
            return {"geometry": g, "volume": 0.0, "area": g.area, "profile": True,
                    "datums": {"center": _point((0, 0, 0))}}

        if op == "polygon2d":
            g = Polygon(*params["points"], align=None)
            return {"geometry": g, "volume": 0.0, "area": g.area, "profile": True,
                    "datums": {"center": _point((0, 0, 0))}}

        if op == "extrude":
            prof = inputs[0]
            g = extrude(prof["geometry"], params["height"])
            h = params["height"]
            datums = {k: _shift_datum(v, 0, 0, 0) for k, v in prof["datums"].items()}
            datums["top"] = _plane((0, 0, h), (0, 0, 1))
            datums["bottom"] = _plane((0, 0, 0), (0, 0, -1))
            return {"geometry": g, "volume": g.volume, "datums": datums}

        if op in ("union", "subtract", "intersect"):
            a, b = inputs[0]["geometry"], inputs[1]["geometry"]
            g = a + b if op == "union" else a - b if op == "subtract" else a & b
            return {"geometry": g, "volume": g.volume,
                    "datums": dict(inputs[0]["datums"])}

        if op in ("chamfer", "fillet"):
            td = target["result"]
            datum = _target_datum(target)
            edges = _edges_in_plane(td["geometry"], datum["origin"], datum["normal"])
            g = chamfer(edges, params["size"]) if op == "chamfer" \
                else fillet(edges, params["size"])
            return {"geometry": g, "volume": g.volume, "datums": dict(td["datums"])}

        if op == "drill":
            td = target["result"]
            datum = _target_datum(target)
            o, n = datum["origin"], _unit(datum["normal"])
            d = (-n[0], -n[1], -n[2])  # pénètre à l'opposé de la normale
            r, depth = params["diameter"] / 2.0, params["depth"]
            cyl = Plane(o, z_dir=d) * Cylinder(
                radius=r, height=depth, align=(Align.CENTER, Align.CENTER, Align.MIN))
            g = td["geometry"] - cyl
            return {"geometry": g, "volume": g.volume, "datums": dict(td["datums"])}

        if op == "patternLinear":
            direction = params["direction"]
            if direction not in ("x", "y", "z"):
                _unsupported(f"patternLinear : direction inconnue : {direction!r}")
            count, spacing = int(params["count"]), params["spacing"]
            base = inputs[0]["geometry"]
            step = {"x": (spacing, 0.0, 0.0), "y": (0.0, spacing, 0.0),
                    "z": (0.0, 0.0, spacing)}[direction]
            instances = [Pos(i * step[0], i * step[1], i * step[2]) * base
                         for i in range(count)]
            g = Compound(children=instances)
            return {"geometry": g, "volume": g.volume,
                    "datums": {"instances": _point((0, 0, 0))}}

        if op == "transform":
            tx, ty, tz = params["tx"], params["ty"], params["tz"]
            g = Pos(tx, ty, tz) * inputs[0]["geometry"]
            datums = {k: _shift_datum(v, tx, ty, tz)
                      for k, v in inputs[0]["datums"].items()}
            return {"geometry": g, "volume": g.volume, "datums": datums}

        if op == "bend":
            w, a = params["width"], params["armFlat"]
            b, t = params["armWall"], params["thickness"]
            r = params["radius"]
            if min(w, a, b, t, r) <= 0:
                raise UtomError("UTOM-GEO-004",
                                "bend : dimensions strictement positives requises")
            flat = Box(a, w, t, align=(Align.MIN, Align.MIN, Align.MIN))
            corner = Pos(a, 0, 0) * Box(r + t, w, t + r,
                                        align=(Align.MIN, Align.MIN, Align.MIN))
            cy = Plane((a, 0, t + r), z_dir=(0, 1, 0))
            outer = cy * Cylinder(radius=r + t, height=w,
                                  align=(Align.CENTER, Align.CENTER, Align.MIN))
            inner = cy * Cylinder(radius=r, height=w,
                                  align=(Align.CENTER, Align.CENTER, Align.MIN))
            zone = (corner & outer) - inner
            wall = Pos(a + r, 0, t + r) * Box(t, w, b,
                                              align=(Align.MIN, Align.MIN, Align.MIN))
            g = flat + zone + wall
            return {"geometry": g, "volume": g.volume, "datums": {
                "flat": _plane((0, 0, t), (0, 0, 1)),
                "wall": _plane((a + r + t, 0, t + r), (1, 0, 0)),
            }}

        if op == "datumPlane":
            off = params.get("offset", 0.0)
            origin = (params.get("ox", 0.0), params.get("oy", 0.0),
                      params.get("oz", 0.0))
            n = _unit((params.get("nx", 0.0), params.get("ny", 0.0),
                       params.get("nz", 1.0)))
            origin = (origin[0] + n[0] * off, origin[1] + n[1] * off,
                      origin[2] + n[2] * off)
            return {"geometry": None, "volume": 0.0,
                    "datums": {"plane": _plane(origin, n)}}

        _unsupported(f"opération non implémentée par le backend : {op!r}")


# ---------------------------------------------------------------------------
# Tests d'acceptation : golden tests à métriques analytiques
# ---------------------------------------------------------------------------

def expect_close(actual, expected, tol, name):
    assert abs(actual - expected) <= tol, \
        f"{name} : attendu {expected}, obtenu {actual} (écart {actual - expected})"


def run_tests() -> int:
    failures = 0

    def run(name, fn):
        nonlocal failures
        try:
            fn()
            print(f"PASS  {name}")
        except Exception as e:  # noqa: BLE001 — rapport de test volontairement large
            failures += 1
            print(f"FAIL  {name} : {e}")

    def t_box():
        b = Build123dBackend()
        r = b.execute("box", {"width": 10.0, "depth": 20.0, "height": 5.0}, [], None)
        expect_close(r["volume"], 1000.0, 1e-6, "volume box")
        bb = r["geometry"].bounding_box()
        expect_close(bb.size.X, 10.0, 1e-6, "bbox X")
        expect_close(bb.size.Y, 20.0, 1e-6, "bbox Y")
        expect_close(bb.min.Z, 0.0, 1e-6, "bbox zmin")
        expect_close(bb.max.Z, 5.0, 1e-6, "bbox zmax")
        expect_close(r["datums"]["right"]["origin"][2], 2.5, 1e-9, "repère right centré")
        assert r["metrics"] == {"faces": 6, "edges": 12, "vertices": 8}, \
            f"métriques box fausses : {r['metrics']}"

    def t_cylinder():
        b = Build123dBackend()
        r = b.execute("cylinder", {"diameter": 8.0, "height": 10.0}, [], None)
        expect_close(r["volume"], math.pi * 16.0 * 10.0, 1e-6, "volume cylindre")
        bb = r["geometry"].bounding_box()
        expect_close(bb.size.X, 8.0, 1e-6, "bbox X")
        expect_close(bb.max.Z, 10.0, 1e-6, "bbox zmax")
        expect_close(r["datums"]["top"]["origin"][2], 10.0, 1e-9, "repère top")
        assert r["metrics"]["faces"] == 3, f"métriques cylindre fausses : {r['metrics']}"

    def t_hexprism():
        b = Build123dBackend()
        r = b.execute("hexPrism", {"widthAcrossFlats": 13.0, "height": 5.3}, [], None)
        expect_close(r["volume"], (math.sqrt(3.0) / 2.0) * 13.0 ** 2 * 5.3, 1e-6,
                     "volume prisme hexagonal")
        bb = r["geometry"].bounding_box()
        across_corners = 13.0 / math.cos(math.pi / 6)
        expect_close(max(bb.size.X, bb.size.Y), across_corners, 1e-4, "entre pointes")
        expect_close(min(bb.size.X, bb.size.Y), 13.0, 1e-4, "entre flats")
        expect_close(bb.max.Z, 5.3, 1e-6, "bbox zmax")
        assert r["metrics"] == {"faces": 8, "edges": 18, "vertices": 12}, \
            f"métriques hexPrism fausses : {r['metrics']}"

    def t_profiles():
        b = Build123dBackend()
        c = b.execute("circle2d", {"diameter": 10.0}, [], None)
        expect_close(c["area"], math.pi * 25.0, 1e-6, "aire disque")
        assert c["profile"] is True, "circle2d doit produire un profil"
        p = b.execute("polygon2d", {"points": [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0),
                                               (0.0, 10.0)]}, [], None)
        expect_close(p["area"], 100.0, 1e-6, "aire carré")
        e = b.execute("extrude", {"height": 7.0}, [c], None)
        expect_close(e["volume"], math.pi * 25.0 * 7.0, 1e-6, "volume extrusion")
        expect_close(e["geometry"].bounding_box().max.Z, 7.0, 1e-6, "extrusion zmax")

    def t_booleans():
        b = Build123dBackend()
        box = b.execute("box", {"width": 10.0, "depth": 10.0, "height": 10.0}, [], None)
        cyl = b.execute("cylinder", {"diameter": 4.0, "height": 20.0}, [], None)
        through = math.pi * 4.0 * 10.0
        u = b.execute("union", {}, [box, cyl], None)
        expect_close(u["volume"], 1000.0 + math.pi * 4.0 * 20.0 - through,
                     1e-6, "union")
        s = b.execute("subtract", {}, [box, cyl], None)
        expect_close(s["volume"], 1000.0 - through, 1e-6, "subtract")
        i = b.execute("intersect", {}, [box, cyl], None)
        expect_close(i["volume"], through, 1e-6, "intersect")

    def t_chamfer():
        b = Build123dBackend()
        cyl = b.execute("cylinder", {"diameter": 8.0, "height": 10.0}, [], None)
        target = {"node": "shaft", "datum": "bottom", "result": cyl}
        r = b.execute("chamfer", {"size": 1.0}, [], target)
        removed = math.pi * 1.0 ** 2 * (4.0 - 1.0 / 3.0)
        expect_close(r["volume"], math.pi * 16.0 * 10.0 - removed, 1e-4,
                     "volume chanfreiné (cône exact)")

    def t_fillet():
        b = Build123dBackend()
        cyl = b.execute("cylinder", {"diameter": 8.0, "height": 10.0}, [], None)
        target = {"node": "shaft", "datum": "bottom", "result": cyl}
        r = b.execute("fillet", {"size": 1.0}, [], target)
        removed = math.pi * (2.0 * (1.0 - math.pi / 4.0) * 3.0 + 1.0 / 3.0)
        expect_close(r["volume"], math.pi * 16.0 * 10.0 - removed, 1e-4,
                     "volume congé (tore exact)")

    def t_drill():
        b = Build123dBackend()
        cyl = b.execute("cylinder", {"diameter": 8.0, "height": 10.0}, [], None)
        target = {"node": "shaft", "datum": "top", "result": cyl}
        r = b.execute("drill", {"diameter": 4.0, "depth": 5.0}, [], target)
        expect_close(r["volume"], math.pi * 16.0 * 10.0 - math.pi * 4.0 * 5.0, 1e-6,
                     "volume percé")

    def t_chamfer_side():
        b = Build123dBackend()

        def cube():
            return b.execute("box", {"width": 10.0, "depth": 10.0, "height": 10.0}, [], None)

        top = b.execute("chamfer", {"size": 1.0}, [],
                        {"node": "c", "datum": "top", "result": cube()})
        side = b.execute("chamfer", {"size": 1.0}, [],
                         {"node": "c", "datum": "right", "result": cube()})
        expect_close(side["volume"], top["volume"], 1e-4,
                     "chanfrein latéral = chanfrein supérieur (symétrie du cube)")
        assert side["volume"] < 1000.0, "le chanfrein doit retirer de la matière"
        assert side["metrics"] == top["metrics"], \
            "métriques identiques par symétrie du cube"

    def t_fillet_side():
        b = Build123dBackend()

        def cube():
            return b.execute("box", {"width": 10.0, "depth": 10.0, "height": 10.0}, [], None)

        top = b.execute("fillet", {"size": 1.0}, [],
                        {"node": "c", "datum": "top", "result": cube()})
        side = b.execute("fillet", {"size": 1.0}, [],
                         {"node": "c", "datum": "right", "result": cube()})
        expect_close(side["volume"], top["volume"], 1e-4,
                     "congé latéral = congé supérieur (symétrie du cube)")
        assert side["volume"] < 1000.0, "le congé doit retirer de la matière"
        assert side["metrics"] == top["metrics"], \
            "métriques identiques par symétrie du cube"

    def t_drill_side():
        b = Build123dBackend()
        box = b.execute("box", {"width": 10.0, "depth": 10.0, "height": 10.0}, [], None)
        target = {"node": "part", "datum": "right", "result": box}
        r = b.execute("drill", {"diameter": 4.0, "depth": 5.0}, [], target)
        expect_close(r["volume"], 1000.0 - math.pi * 4.0 * 5.0, 1e-6,
                     "volume percé en face latérale")
        bb = r["geometry"].bounding_box()
        expect_close(bb.size.X, 10.0, 1e-6, "bbox X inchangée")
        expect_close(bb.size.Z, 10.0, 1e-6, "bbox Z inchangée")
        assert r["metrics"]["faces"] > 6, \
            f"le perçage doit ajouter des faces : {r['metrics']}"

    def _radial_hole_recipe():
        one = {"k": "qty", "value": 1, "unit": QUDT + "One"}
        zero = {"k": "qty", "value": 0, "unit": QUDT + "One"}
        return {
            "parameters": [],
            "nodes": [
                {"id": "wheel", "op": "cylinder",
                 "params": {"diameter": MMQ(20), "height": MMQ(10)}},
                {"id": "hole", "op": "drill",
                 "params": {"diameter": MMQ(6), "depth": MMQ(10)},
                 "target": {"node": "wheel", "datum": "plane", "datumNode": "dp"}},
                {"id": "dp", "op": "datumPlane",
                 "params": {"ox": MMQ(10), "oy": MMQ(0), "oz": MMQ(5),
                            "nx": one, "ny": zero, "nz": zero}},
            ],
            "outputs": {"solid": "hole"},
            "exposedDatums": [],
        }

    def t_drill_radial():
        b = Build123dBackend()
        res = execute_recipe(_radial_hole_recipe(), {}, b)
        v0 = math.pi * 100.0 * 10.0
        full_hole = math.pi * 9.0 * 10.0
        v = res["solid"]["volume"]
        assert v0 - full_hole - 1e-6 < v < v0 - 1.0, \
            f"volume percé radialement hors bornes : {v}"
        bb = res["solid"]["geometry"].bounding_box()
        expect_close(bb.size.X, 20.0, 1e-6, "bbox X roue")
        expect_close(bb.size.Z, 10.0, 1e-6, "bbox Z roue")

    def t_bend():
        b = Build123dBackend()
        r = b.execute("bend", {"width": 20.0, "armFlat": 40.0, "armWall": 40.0,
                               "thickness": 2.0, "radius": 2.0}, [], None)
        expected = 20.0 * (2.0 * (40.0 + 40.0)
                           + math.pi / 4.0 * (2.0 * 2.0 * 2.0 + 2.0 ** 2))
        expect_close(r["volume"], expected, 1e-4, "volume équerre pliée")
        bb = r["geometry"].bounding_box()
        expect_close(bb.size.X, 40.0 + 2.0 + 2.0, 1e-6, "équerre bbox X")
        expect_close(bb.max.Z, 2.0 + 2.0 + 40.0, 1e-6, "équerre bbox Z")

    def t_pattern():
        b = Build123dBackend()
        box = b.execute("box", {"width": 5.0, "depth": 5.0, "height": 5.0}, [], None)
        r = b.execute("patternLinear",
                      {"count": 3, "spacing": 10.0, "direction": "x"}, [box], None)
        expect_close(r["volume"], 375.0, 1e-6, "volume motif")
        expect_close(r["geometry"].bounding_box().size.X, 25.0, 1e-6, "étendue motif")
        assert r["metrics"] == {"faces": 18, "edges": 36, "vertices": 24}, \
            f"métriques motif fausses : {r['metrics']}"

    def t_transform():
        b = Build123dBackend()
        box = b.execute("box", {"width": 5.0, "depth": 5.0, "height": 5.0}, [], None)
        r = b.execute("transform", {"tx": 0.0, "ty": 0.0, "tz": 10.0}, [box], None)
        expect_close(r["volume"], 125.0, 1e-6, "volume translaté")
        bb = r["geometry"].bounding_box()
        expect_close(bb.min.Z, 10.0, 1e-6, "translation zmin")
        expect_close(bb.max.Z, 15.0, 1e-6, "translation zmax")
        expect_close(r["datums"]["top"]["origin"][2], 15.0, 1e-9, "repère translaté")
        assert r["metrics"] == box["metrics"], "translation : métriques inchangées"

    def t_datum_plane():
        b = Build123dBackend()
        r = b.execute("datumPlane", {"offset": 2.5}, [], None)
        expect_close(r["datums"]["plane"]["origin"][2], 2.5, 1e-9, "plan décalé")
        assert r["datums"]["plane"]["normal"] == [0.0, 0.0, 1.0], "normale par défaut"
        assert r["metrics"] == {"faces": 0, "edges": 0, "vertices": 0}, \
            "un repère sans géométrie a des métriques nulles"

    def t_datum_plane_oriented():
        b = Build123dBackend()
        r = b.execute("datumPlane", {"ox": 10.0, "oy": 0.0, "oz": 5.0,
                                     "nx": 1.0, "ny": 0.0, "nz": 0.0}, [], None)
        d = r["datums"]["plane"]
        assert d["normal"] == [1.0, 0.0, 0.0], "normale orientée"
        expect_close(d["origin"][0], 10.0, 1e-9, "origine x du plan orienté")
        expect_close(d["origin"][2], 5.0, 1e-9, "origine z du plan orienté")

    def _screw_recipe():
        return {
            "parameters": [
                {"name": "nominalLength", "type": "quantity", "unit": QUDT + "MilliM",
                 "required": True, "min": 5, "max": 300},
            ],
            "nodes": [
                {"id": "shaft", "op": "cylinder",
                 "params": {"diameter": MMQ(8),
                            "height": {"k": "sub",
                                       "args": [{"k": "ref", "name": "nominalLength"},
                                                MMQ(5.3)]}}},
                {"id": "head", "op": "hexPrism",
                 "params": {"widthAcrossFlats": MMQ(13), "height": MMQ(5.3)}},
                {"id": "head-pos", "op": "transform",
                 "params": {"tx": MMQ(0), "ty": MMQ(0),
                            "tz": {"k": "sub",
                                   "args": [{"k": "ref", "name": "nominalLength"},
                                            MMQ(5.3)]}},
                 "inputs": ["head"]},
                {"id": "tip", "op": "chamfer", "params": {"size": MMQ(1)},
                 "target": {"node": "shaft", "datum": "bottom"}},
                {"id": "body", "op": "union", "inputs": ["tip", "head-pos"]},
            ],
            "outputs": {"solid": "body"},
            "exposedDatums": [{"name": "axis", "kind": "axis", "from": "shaft.axis"}],
        }

    def t_screw_golden():
        b = Build123dBackend()
        res = execute_recipe(_screw_recipe(),
                             {"nominalLength": {"value": 30, "unit": QUDT + "MilliM"}}, b)
        expected = ((math.sqrt(3.0) / 2.0) * 13.0 ** 2 * 5.3
                    + math.pi * 16.0 * (30.0 - 5.3)
                    - math.pi * 1.0 ** 2 * (4.0 - 1.0 / 3.0))
        expect_close(res["solid"]["volume"], expected, 1e-4, "volume vis M8×30")
        bb = res["solid"]["geometry"].bounding_box()
        expect_close(bb.min.Z, 0.0, 1e-6, "vis zmin")
        expect_close(bb.max.Z, 30.0, 1e-6, "vis zmax")
        expect_close(max(bb.size.X, bb.size.Y), 13.0 / math.cos(math.pi / 6), 1e-4,
                     "vis entre pointes")
        expect_close(min(bb.size.X, bb.size.Y), 13.0, 1e-4, "vis entre flats")
        assert res["datums"]["axis"] == "shaft.axis", "repère exposé faux"
        axis = res["results"]["shaft"]["datums"]["axis"]
        assert axis["direction"] == [0.0, 0.0, 1.0], "direction d'axe fausse"
        assert set(res["solid"]["metrics"]) == {"faces", "edges", "vertices"}, \
            "métriques topologiques absentes du résultat final"

    def t_determinism():
        vols, mets = [], []
        for _ in range(2):
            res = execute_recipe(_screw_recipe(),
                                 {"nominalLength": {"value": 30, "unit": QUDT + "MilliM"}},
                                 Build123dBackend())
            vols.append(res["solid"]["volume"])
            mets.append(res["solid"]["metrics"])
        assert abs(vols[0] - vols[1]) < 1e-9, f"exécution non déterministe : {vols}"
        assert mets[0] == mets[1], f"topologie non déterministe : {mets}"

    run("box : volume, boîte englobante, métriques", t_box)
    run("cylinder : volume, bbox, repères, métriques", t_cylinder)
    run("hexPrism : volume analytique et topologie exacte", t_hexprism)
    run("circle2d / polygon2d / extrude", t_profiles)
    run("union / subtract / intersect", t_booleans)
    run("chamfer : volume du cône exact", t_chamfer)
    run("fillet : volume du tore exact", t_fillet)
    run("drill : perçage sur repère plan", t_drill)
    run("chamfer : plan vertical (symétrie du cube)", t_chamfer_side)
    run("fillet : plan vertical (symétrie du cube)", t_fillet_side)
    run("drill : perçage en face latérale", t_drill_side)
    run("drill : perçage radial d'un cylindre via datumNode", t_drill_radial)
    run("bend : équerre à un pli", t_bend)
    run("patternLinear : motif, étendue et métriques", t_pattern)
    run("transform : translation et repères", t_transform)
    run("datumPlane : plan décalé", t_datum_plane)
    run("datumPlane : plan orienté", t_datum_plane_oriented)
    run("golden : vis M8×30 (ISO 4017)", t_screw_golden)
    run("déterminisme de la reconstruction", t_determinism)
    return failures


def main() -> int:
    print("UTOM Geometry v0.1 — backend build123d, tests d'acceptation")
    failures = run_tests()
    if failures:
        print(f"\nRÉSULTAT : {failures} échec(s)")
        return 1
    print("\nRÉSULTAT : tous les tests passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
