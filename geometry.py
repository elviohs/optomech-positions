# =============================================================================
# geometry.py — Trazado del rayo central y comprobación de la ley de reflexión
# =============================================================================
# El rayo central se reconstruye como la poligonal que une, en orden de superficie:
#   punto inicial (última superficie etiquetada antes del primer elemento)
#   -> posición de cada elemento incluido (con su offset de posición)
#   -> punto final (última superficie con coordenadas finitas tras el último elemento)
#
# En cada elemento se compara la dirección de salida real con la que predice la
# ley de reflexión usando su normal (eje Z local de Zemax = columna 2 de R):
#     d_refl = d_in - 2·(d_in·n)·n
# Estados:
#   "ok"          reflexión coherente (error < tolerancia)
#   "transmisión" el rayo no cambia de dirección (lente, ventana, filtro…)
#   "error"       ni reflexión ni transmisión: revisar ángulos, posición u orden
#   "fuera de eje" elemento con offset de posición cuya superficie no permite calcular la
#                 normal en el punto de impacto (tipo no soportado o sin radio/cónica)
#
# Elementos fuera de eje (offset de posición > 0): el punto de impacto se obtiene
# proyectando la posición mecánica sobre la superficie según su eje Z local, y la normal
# se calcula en ese punto a partir del radio y la cónica (superficies STANDARD):
#     z(r) = c·r² / (1 + √(1 − (1+k)·c²·r²)),   dz/dr = c·r / √(1 − (1+k)·c²·r²)
#   "extremo"     primer/último punto del trazado
# =============================================================================
from __future__ import annotations

import math
from dataclasses import dataclass, field

import core

FINITE_LIMIT = 1e6     # superficies más lejanas (objeto en el infinito) se ignoran


@dataclass
class PathNode:
    name: str
    p: tuple                      # posición global (mm)
    normal: tuple | None = None   # normal unitaria (orientada hacia el rayo incidente)
    is_element: bool = False
    status: str = "extremo"
    aoi_deg: float | None = None  # ángulo de incidencia
    err_deg: float | None = None  # error respecto a la ley de reflexión
    defl_deg: float | None = None # desviación total del rayo
    z_label: str = ""
    normal_src: str = "vértice"   # "vértice" | "impacto (cónica)" | "vértice (no válida)"
    p_creo: tuple | None = None   # posición mecánica usada en CREO (si difiere del impacto)
    hit_offset_mm: float = 0.0    # distancia entre el punto de impacto y la posición CREO
    note: str = ""
    kind: str = ""                # espejo | lente | ventana | otro | "" (sin datos) | "cara2"
    p_back: tuple | None = None   # lente/ventana: vértice de la última cara
    normal_back: tuple | None = None


def _sub(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def _dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def _norm(v):
    m = math.sqrt(_dot(v, v))
    return tuple(c / m for c in v) if m > 1e-12 else None


def _ang(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, _dot(a, b)))))


def hit_on_surface(s, ps):
    """Punto de impacto y normal en una superficie cónica (tipo STANDARD).

    s: superficie etiquetada (vértice, R, radio, cónica); ps: superficie de posición (offset).
    Devuelve (punto, normal, sagita) en coordenadas globales, o (None, motivo, None).
    """
    if s.radius is None and not s.surf_type:
        return None, "el fichero no incluye la tabla SURFACE DATA SUMMARY (radio y cónica)", None
    if s.surf_type != "STANDARD" or s.radius is None:
        return None, f"superficie tipo {s.surf_type or 'desconocido'}: solo se calcula la normal en " \
                     f"superficies cónicas (STANDARD)", None
    R = s.R
    V = (s.x, s.y, s.z)
    d = _sub((ps.x, ps.y, ps.z), V)
    x0 = sum(R[i][0] * d[i] for i in range(3))          # coordenadas locales (Rᵀ·d)
    y0 = sum(R[i][1] * d[i] for i in range(3))
    c = 0.0 if math.isinf(s.radius) or s.radius == 0 else 1.0 / s.radius
    k = s.conic
    r2 = x0 * x0 + y0 * y0
    arg = 1.0 - (1.0 + k) * c * c * r2
    if arg <= 0:
        return None, "punto fuera del dominio de la cónica", None
    sag = c * r2 / (1.0 + math.sqrt(arg))
    r = math.sqrt(r2)
    if r < 1e-12:
        nl = (0.0, 0.0, 1.0)
    else:
        dzdr = c * r / math.sqrt(arg)
        nl = _norm((-dzdr * x0 / r, -dzdr * y0 / r, 1.0))
    loc = (x0, y0, sag)
    hit = tuple(V[i] + sum(R[i][j] * loc[j] for j in range(3)) for i in range(3))
    n = tuple(sum(R[i][j] * nl[j] for j in range(3)) for i in range(3))
    return hit, _norm(n), sag


def _finite(s):
    return all(abs(c) < FINITE_LIMIT for c in (s.x, s.y, s.z))


def build_path(surfaces, elements, tol_deg: float = 0.05, ignore=None):
    """Devuelve (lista de PathNode, lista de avisos)."""
    warnings = []
    idx = {s.surf_id: i for i, s in enumerate(surfaces)}
    els = []
    for e in elements:
        if not e.include or e.surf_id not in idx:
            continue
        if not 0 <= idx[e.surf_id] + e.pos_offset < len(surfaces):
            warnings.append(f"{e.acronym}: offset de posición fuera de rango; no se dibuja.")
            continue
        els.append(e)
    els.sort(key=lambda e: idx[e.surf_id])
    if not els:
        return [], ["No hay elementos incluidos."]

    ignore = {t.lower() for t in (ignore or ())}
    nodes = []
    first_i, last_i = idx[els[0].surf_id], idx[els[-1].surf_id] + els[-1].pos_offset
    fe, le = els[0], els[-1]
    p_first = surfaces[first_i + fe.pos_offset]
    p_last = surfaces[last_i]

    def distinct(s, ref):
        return math.dist((s.x, s.y, s.z), (ref.x, ref.y, ref.z)) > 1e-6

    def usable(s, ref):
        return _finite(s) and distinct(s, ref) and s.comment.lower() not in ignore

    # Punto inicial: última superficie etiquetada (no auxiliar) antes del primer elemento
    start = next((s for s in reversed(surfaces[:first_i]) if s.comment and usable(s, p_first)), None)
    if start is None:
        start = next((s for s in reversed(surfaces[:first_i]) if usable(s, p_first)), None)
    if start is not None:
        nodes.append(PathNode(start.comment or f"Sup {start.surf_id}", (start.x, start.y, start.z)))

    lens_span = None                     # (acrónimo, índice de la cara 1, índice de la última cara)
    for e in els:
        i = idx[e.surf_id]
        if lens_span is not None and lens_span[1] < i <= lens_span[2]:
            warnings.append(f"{e.acronym}: es una cara de {lens_span[0]}, que ya se dibuja como una sola "
                            f"lente; no se dibuja por separado.")
            continue
        s = surfaces[i]
        ps = surfaces[min(i + e.pos_offset, len(surfaces) - 1)]
        n = (s.R[0][2], s.R[1][2], s.R[2][2])
        node = PathNode(e.acronym, (ps.x, ps.y, ps.z), _norm(n), True, "")
        node.kind = core.element_kind(surfaces, i, e)
        j = core.lens_back_index(surfaces, i) if node.kind in core.REFRACTIVE_KINDS else None
        if j is not None:
            # Lente o ventana: el rayo entra por el vértice de la cara 1 y sale por el de la última cara.
            b = surfaces[j]
            node.p = (s.x, s.y, s.z)
            if e.pos_offset:
                node.p_creo = (ps.x, ps.y, ps.z)
                node.hit_offset_mm = math.dist(node.p, node.p_creo)
            elif (e.lens_ref or "cara1") != "cara1":
                try:
                    rx, ry, rz, rdesc = core.lens_ref_point(surfaces, i, e)
                    node.p_creo = (rx, ry, rz)
                    node.hit_offset_mm = math.dist(node.p, node.p_creo)
                except ValueError as ex:
                    warnings.append(f"{e.acronym}: punto de referencia de la lente: {ex}.")
            node.p_back = (b.x, b.y, b.z)
            node.normal_back = _norm((b.R[0][2], b.R[1][2], b.R[2][2]))
            node.normal_src = f"eje de la {node.kind}"
            lens_span = (e.acronym, i, j)
            node.note = f"espesor {core.lens_thickness(s, b):.3f} mm, vidrio {s.glass}"
            if node.p_creo is not None and not e.pos_offset:
                node.note += f", ref. CREO: {core.LENS_REF_TEXT[e.lens_ref]}"
            nodes.append(node)
            nodes.append(PathNode(f"{e.acronym} · cara 2", node.p_back, None, False, "", kind="cara2"))
            last_i = max(last_i, j)
            p_last = surfaces[last_i]
            continue
        if e.pos_offset:
            hit, n_hit, sag = hit_on_surface(s, ps)
            if hit is None:
                node.status = "fuera de eje"
                node.normal_src = "vértice (no válida)"
                node.note = n_hit
            else:
                node.p_creo = (ps.x, ps.y, ps.z)
                node.p = hit
                node.normal = n_hit
                node.normal_src = "impacto (cónica)"
                node.hit_offset_mm = math.dist(hit, node.p_creo)
                node.note = f"sagita {sag:.4f} mm"
        nodes.append(node)

    # Punto final: última superficie finita después del último elemento
    end = next((s for s in reversed(surfaces[last_i + 1:]) if usable(s, p_last)), None)
    if end is not None:
        nodes.append(PathNode(end.comment or f"Sup {end.surf_id}", (end.x, end.y, end.z)))

    # Comprobaciones en los elementos interiores
    for k, nd in enumerate(nodes):
        nd.z_label = f"Z={nd.p[2]:.1f}"
        if not nd.is_element:
            continue
        k_out = k + 2 if nd.p_back is not None else k + 1        # una lente ocupa dos nodos
        if k == 0 or k_out >= len(nodes):
            nd.status = nd.status or "extremo"
            continue
        exit_p = nd.p_back if nd.p_back is not None else nd.p
        d_in = _norm(_sub(nd.p, nodes[k - 1].p))
        d_out = _norm(_sub(nodes[k_out].p, exit_p))
        if d_in is None or d_out is None:
            nd.status = nd.status or "extremo"
            warnings.append(f"{nd.name}: coincide con el punto anterior o el siguiente; "
                            f"no se puede comprobar la dirección del rayo.")
            continue
        nd.defl_deg = _ang(d_in, d_out)
        n = nd.normal
        if n is not None:
            if _dot(n, d_in) > 0:          # orientar la normal hacia el rayo incidente
                n = tuple(-c for c in n)
                nd.normal = n
            nd.aoi_deg = _ang(tuple(-c for c in d_in), n)
            if nd.kind not in core.REFRACTIVE_KINDS:
                refl = tuple(d_in[i] - 2 * _dot(d_in, n) * n[i] for i in range(3))
                nd.err_deg = _ang(refl, d_out)
        if nd.status == "fuera de eje":
            warnings.append(f"{nd.name}: elemento fuera de eje no comprobable ({nd.note}).")
            continue
        _classify(nd, tol_deg, warnings)
    return nodes, warnings


def _classify(nd, tol, warnings):
    """Estado del elemento según su tipo."""
    straight = nd.defl_deg < tol
    if nd.kind in core.REFRACTIVE_KINDS:
        # Lentes y ventanas: con el rayo central centrado no hay desviación. No se comprueba la
        # ley de Snell (haría falta el índice de cada vidrio a la longitud de onda y temperatura).
        if straight:
            nd.status = "transmisión"
        else:
            nd.status = "refracción"
            tilt = f", eje inclinado {nd.aoi_deg:.3f}° respecto al rayo de entrada" if nd.aoi_deg is not None else ""
            warnings.append(f"{nd.name}: el rayo se desvía {nd.defl_deg:.3f}° al atravesar la {nd.kind}"
                            f"{tilt} (elemento inclinado o descentrado, o prisma). Es información, no un "
                            f"error: no se comprueba la ley de Snell.")
        return
    if nd.kind == "espejo":
        if straight:
            nd.status = "error"
            warnings.append(f"{nd.name}: es un espejo pero el rayo lo atraviesa sin desviarse. Revisa el "
                            f"orden de los elementos o el tipo.")
        elif nd.err_deg is not None and nd.err_deg < tol:
            nd.status = "ok"
        else:
            nd.status = "error"
            warnings.append(f"{nd.name}: la dirección de salida no cumple la ley de reflexión "
                            f"(error {nd.err_deg:.3f}°). Revisa orientación, posición u orden "
                            f"de los elementos.")
        return
    if nd.kind == "otro":
        if straight:
            nd.status = "transmisión"
        else:
            nd.status = "error"
            warnings.append(f"{nd.name}: superficie sin vidrio ni espejo que desvía el rayo "
                            f"{nd.defl_deg:.3f}°. Revisa el tipo, la posición o el orden de los elementos.")
        return
    # Tipo desconocido (fichero sin SURFACE DATA SUMMARY): comportamiento genérico
    if straight:
        nd.status = "transmisión"
    elif nd.err_deg is not None and nd.err_deg < tol:
        nd.status = "ok"
    else:
        nd.status = "error"
        warnings.append(f"{nd.name}: la dirección de salida no cumple la ley de reflexión "
                        f"(error {nd.err_deg:.3f}°). Revisa orientación, posición u orden "
                        f"de los elementos.")


PLANES = {"XY (planta, desde +Z)": (0, 1, 2), "XZ (alzado, desde −Y)": (0, 2, 1),
          "YZ (perfil, desde +X)": (1, 2, 0)}
