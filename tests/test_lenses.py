"""Lentes y ventanas: tipo automático, cara 2, espesor, vista 2D y salida Excel."""
import copy
import json
from pathlib import Path

import pytest

import core
import geometry

EXAMPLE = Path(__file__).resolve().parents[1] / "ejemplos" / "sistema_lente_espejo"
I3 = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def _load():
    d = json.loads((EXAMPLE / "ejemplo_lente_espejo.json").read_text(encoding="utf-8"))
    zf, prm, els, t0, cases, _, _, dref = core.profile_from_dict(d, base=EXAMPLE)
    surfs, info = core.read_zemax(zf)
    return surfs, info, els, prm, d


def _surf(sid, z, glass="", radius=float("inf"), comment="", surf_type="STANDARD", x=0.0):
    return core.Surface(sid, comment, copy.deepcopy(I3), x, 0.0, z, 0.0, 0.0, 0.0,
                        surf_type=surf_type, radius=radius, glass=glass)


def _by_acr(items, acr):
    return next(i for i in items if (i.cfg.acronym if hasattr(i, "cfg") else i.acronym) == acr)


# ---------------------------------------------------------------- tipo automático
def test_kinds_detected_from_glass_column():
    surfs, *_ = _load()
    idx = {}
    for k, s in enumerate(surfs):
        if s.comment:
            idx.setdefault(s.comment, k)             # primera aparición (cara 1 de la lente)
    kinds = {c: core.element_kind(surfs, k) for c, k in idx.items()}
    assert kinds["L1"] == "lente"            # N-BK7 con caras curvas
    assert kinds["M1"] == "espejo"           # MIRROR
    assert kinds["Ventana"] == "ventana"     # F_SILICA con caras planas
    assert kinds["Detector"] == "otro"


def test_kind_unknown_without_surface_data_summary():
    surfs = [_surf(0, 0.0), _surf(1, 10.0)]
    for s in surfs:
        s.surf_type, s.glass = "", ""
    assert core.element_kind(surfs, 1) == ""


def test_forced_kind_wins():
    surfs, *_ = _load()
    k = next(i for i, s in enumerate(surfs) if s.comment == "L1")
    cfg = core.ElementCfg(surf_id=surfs[k].surf_id, zemax_label="L1", acronym="L1", kind="otro")
    assert core.element_kind(surfs, k, cfg) == "otro"


# ---------------------------------------------------------------- cara 2 y espesor
def test_back_face_disabled_by_default():
    surfs, *_ = _load()
    els = core.default_elements(surfs)
    back = [e for e in els if e.description == "Cara 2 de L1"]
    assert len(back) == 1 and back[0].include is False
    assert _by_acr(els, "L1").include is True


def test_doublet_skips_cemented_face():
    surfs = [_surf(0, 0.0, comment="Entrada"),
             _surf(1, 100.0, "N-BK7", 60.0, "D1"),
             _surf(2, 106.0, "SF5", -45.0, "D1"),           # cara cementada
             _surf(3, 109.0, "", -200.0, "D1"),             # última cara
             _surf(4, 200.0, comment="Salida")]
    assert core.lens_back_index(surfs, 1) == 3
    assert core.lens_thickness(surfs[1], surfs[3]) == pytest.approx(9.0)
    els = core.default_elements(surfs)
    d = [e for e in els if e.zemax_label == "D1"]
    assert [e.include for e in d] == [True, False, False]
    assert d[1].description == "Cara intermedia de D1"
    assert d[2].description == "Cara 2 de D1"


def test_coordbrk_between_faces_is_skipped():
    surfs = [_surf(0, 0.0, comment="Entrada"),
             _surf(1, 50.0, "N-BK7", 80.0, "L"),
             _surf(2, 50.0, surf_type="COORDBRK"),
             _surf(3, 54.0, "", -80.0, "L"),
             _surf(4, 100.0, comment="Salida")]
    assert core.lens_back_index(surfs, 1) == 3


def test_positions_report_kind_and_thickness():
    surfs, info, els, prm, _ = _load()
    logs = []
    res = core.compute_positions(surfs, els, prm, log=logs.append)
    l1, m1, win = (_by_acr(res, a) for a in ("L1", "M1", "VENTANA"))
    assert (l1.kind, m1.kind, win.kind) == ("lente", "espejo", "ventana")
    assert l1.thickness == pytest.approx(8.0)
    assert win.thickness == pytest.approx(5.0)
    assert m1.thickness is None and m1.back_surface is None
    # Referencia de la lente: vértice de la primera cara
    s_l1 = next(s for s in surfs if s.comment == "L1")
    assert l1.surface.surf_id == s_l1.surf_id
    assert not any("tipo" in str(m).lower() for m in logs)


def test_warning_when_forced_kind_differs():
    surfs, info, els, prm, _ = _load()
    _by_acr(els, "L1").kind = "espejo"
    logs = []
    core.compute_positions(surfs, els, prm, log=logs.append)
    assert any("L1" in str(m) and "espejo" in str(m) for m in logs)


# ---------------------------------------------------------------- vista 2D
def test_path_with_lens_and_window():
    surfs, info, els, prm, _ = _load()
    nodes, warns = geometry.build_path(surfs, els, ignore=core.parse_ignore(prm.ignore_labels))
    names = [n.name for n in nodes]
    assert names == ["Pupila", "L1", "L1 · cara 2", "M1", "VENTANA", "VENTANA · cara 2", "Detector"]
    st = {n.name: n.status for n in nodes if n.is_element}
    assert st == {"L1": "transmisión", "M1": "ok", "VENTANA": "transmisión"}
    m1 = next(n for n in nodes if n.name == "M1")
    assert m1.aoi_deg == pytest.approx(45.0) and m1.err_deg < 1e-6
    l1 = next(n for n in nodes if n.name == "L1")
    assert l1.err_deg is None and l1.p_back is not None
    assert not warns


def test_tilted_lens_reports_refraction():
    surfs, info, els, prm, _ = _load()
    det = next(s for s in surfs if s.comment == "Detector")
    det.y += 20.0                                    # el rayo sale de la ventana desviado
    nodes, warns = geometry.build_path(surfs, els, ignore=core.parse_ignore(prm.ignore_labels))
    win = next(n for n in nodes if n.name == "VENTANA")
    assert win.status == "refracción"
    assert any("Snell" in w for w in warns)


def test_mirror_crossed_straight_is_error():
    surfs, info, els, prm, _ = _load()
    _by_acr(els, "L1").kind = "espejo"               # tipo forzado incorrecto
    nodes, warns = geometry.build_path(surfs, els, ignore=core.parse_ignore(prm.ignore_labels))
    l1 = next(n for n in nodes if n.name == "L1")
    assert l1.status == "error"
    assert any("atraviesa" in w for w in warns)


def test_back_face_included_is_not_drawn_twice():
    surfs, info, els, prm, _ = _load()
    back = next(e for e in els if e.description == "Cara 2 de L1")
    back.include = True                              # perfil antiguo con la cara 2 marcada
    nodes, warns = geometry.build_path(surfs, els, ignore=core.parse_ignore(prm.ignore_labels))
    assert [n.name for n in nodes].count("L1 · cara 2") == 1
    assert back.acronym not in [n.name for n in nodes]
    assert any(back.acronym in w and "L1" in w for w in warns)


def test_merge_warns_about_old_back_face():
    surfs, *_ = _load()
    fresh = core.default_elements(surfs)
    old = copy.deepcopy(fresh)
    for e in old:
        e.include = True                             # perfil anterior a v1.6 con todo marcado
    merged, msgs, _ = core.merge_elements(old, fresh)
    assert any("Cara 2 de L1".lower() in m.lower() for m in msgs)


# ---------------------------------------------------------------- validación y perfiles
def test_invalid_kind_rejected():
    surfs, info, els, prm, _ = _load()
    _by_acr(els, "L1").kind = "prisma"
    errs = core.validate_setup(els, prm, surfaces=surfs)
    assert any("prisma" in e for e in errs)


def test_kind_survives_profile_round_trip(tmp_path):
    surfs, info, els, prm, d = _load()
    _by_acr(els, "M1").kind = "espejo"
    dd = core.profile_to_dict(EXAMPLE / d["zemax_file"], prm, els, "", [], str(tmp_path), "r.xlsx",
                              base=tmp_path)
    _, _, els2, *_ = core.profile_from_dict(json.loads(json.dumps(dd)), base=tmp_path)
    assert _by_acr(els2, "M1").kind == "espejo"
    assert _by_acr(els2, "L1").kind == ""


def test_old_profile_without_kind_loads():
    d = json.loads((EXAMPLE / "ejemplo_lente_espejo.json").read_text(encoding="utf-8"))
    for e in d["elements"]:
        e.pop("kind", None)
    _, _, els, *_ = core.profile_from_dict(d, base=EXAMPLE)
    assert all(e.kind == "" for e in els)


# ---------------------------------------------------------------- Excel
def test_excel_lens_columns(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    import excel_out
    surfs, info, els, prm, d = _load()
    zf = str(EXAMPLE / d["zemax_file"])
    res = core.compute_positions(surfs, els, prm, log=lambda m: None)
    out = excel_out.write_workbook(tmp_path / "r.xlsx", zf, info, prm, res, [], [], "", [], [])
    wb = openpyxl.load_workbook(out)
    zg = wb["Zemax global"]
    header_row = next(r for r in range(1, 10) if zg.cell(r, 1).value and zg.cell(r, 10).value == "Tipo")
    rows = {zg.cell(r, 1).value: [zg.cell(r, c).value for c in range(10, 17)]
            for r in range(header_row + 1, zg.max_row + 1) if zg.cell(r, 1).value}
    assert rows["L1"][0] == "lente" and rows["L1"][1] == "N-BK7"
    assert rows["L1"][6] == pytest.approx(8.0)
    assert rows["M1"][0] == "espejo" and rows["M1"][6] in (None, "—")
    assert rows["VENTANA"][6] == pytest.approx(5.0)
    pc = wb["Posiciones CREO"]
    tipos = [pc.cell(r, 38).value for r in range(1, pc.max_row + 1)]
    assert {"lente", "espejo", "ventana"} <= set(tipos)


# ---------------------------------------------------------------- punto de referencia (1.7)
def _l1_cold(lens_ref, seat="", offset=0):
    surfs, info, els, prm, _ = _load()
    l1 = _by_acr(els, "L1")
    l1.lens_ref, l1.seat_diam, l1.pos_offset = lens_ref, seat, offset
    logs = []
    res = core.compute_positions(surfs, els, prm, log=logs.append)
    return _by_acr(res, "L1"), logs


def _sphere_sag(R, r):
    return R - (R * R - r * r) ** 0.5 if R > 0 else -((-R) - ((R * R - r * r) ** 0.5))


@pytest.mark.parametrize("ref,seat,z", [
    ("", "", 150.0),                                   # vértice cara 1 (por defecto)
    ("cara1", "", 150.0),
    ("cara2", "", 158.0),
    ("centro", "", 154.0),
    ("asiento1", "50", 150.0 + _sphere_sag(103.4, 25.0)),
    ("asiento2", "50", 158.0 + _sphere_sag(-103.4, 25.0)),
])
def test_lens_reference_point(ref, seat, z):
    r, logs = _l1_cold(ref, seat)
    assert (r.cold.x, r.cold.y) == pytest.approx((0.0, 0.0), abs=1e-9)
    assert r.cold.z == pytest.approx(z, abs=1e-9)
    assert not any("[ERROR]" in m for m in logs)


def test_reference_keeps_orientation_and_follows_bench():
    r1, _ = _l1_cold("")
    r2, _ = _l1_cold("centro")
    assert (r2.cold.tx, r2.cold.ty, r2.cold.tz) == (r1.cold.tx, r1.cold.ty, r1.cold.tz)
    assert r2.ref_desc == "centro del espesor"
    # la conversión frío→caliente se aplica al punto elegido (dilatación del banco, no del vidrio)
    _, prm, _ = _l1_warm("")
    assert r2.warm.z - r1.warm.z == pytest.approx((r2.cold.z - r1.cold.z) * (1 + prm.factor), rel=1e-12)


def test_seat_errors_are_reported():
    surfs, info, els, prm, _ = _load()
    l1 = _by_acr(els, "L1")
    l1.lens_ref = "asiento1"
    errs = core.validate_setup(els, prm, surfaces=surfs)
    assert any("diámetro del asiento" in e for e in errs)
    l1.seat_diam = "250"                                # mayor que 2R: fuera de la esfera
    errs = core.validate_setup(els, prm, surfaces=surfs)
    assert any("fuera de la superficie" in e for e in errs)
    l1.seat_diam = "abc"
    assert any("asiento no válido" in e for e in core.validate_setup(els, prm, surfaces=surfs))
    l1.seat_diam, l1.lens_ref = "", "punta"
    assert any("punta" in e for e in core.validate_setup(els, prm, surfaces=surfs))


def test_offset_wins_over_reference_point():
    r, logs = _l1_cold("centro", offset=1)
    assert r.cold.z == pytest.approx(158.0)            # superficie siguiente (cara 2)
    assert any("se ignora el punto de referencia" in m for m in logs)


def test_conic_sag():
    assert core.conic_sag(float("inf"), 0.0, 10) == 0.0
    assert core.conic_sag(100.0, 0.0, 10) == pytest.approx(_sphere_sag(100.0, 10))
    assert core.conic_sag(100.0, -1.0, 10) == pytest.approx(10 * 10 / 200)      # paraboloide
    assert core.conic_sag(10.0, 0.0, 20) is None


def test_view_marks_reference_point():
    surfs, info, els, prm, _ = _load()
    _by_acr(els, "L1").lens_ref = "centro"
    nodes, _ = geometry.build_path(surfs, els, ignore=core.parse_ignore(prm.ignore_labels))
    l1 = next(n for n in nodes if n.name == "L1")
    assert l1.p == pytest.approx((0, 0, 150))          # el rayo sigue entrando por la cara 1
    assert l1.p_creo == pytest.approx((0, 0, 154))
    assert "centro" in l1.note


# ---------------------------------------------------------------- espesor en caliente (1.7)
def _l1_warm(glass_mat):
    surfs, info, els, prm, _ = _load()
    _by_acr(els, "L1").glass_mat = glass_mat
    logs = []
    res = core.compute_positions(surfs, els, prm, log=logs.append)
    return _by_acr(res, "L1"), prm, logs


def test_no_glass_data_means_no_warm_thickness():
    r, prm, logs = _l1_warm("")                        # N-BK7 no está en materiales.json
    assert r.thickness == pytest.approx(8.0) and r.thickness_warm is None
    assert "N-BK7" in r.glass_desc
    assert any("espesor en caliente" in m for m in logs)


def test_warm_thickness_with_manual_cte():
    r, prm, _ = _l1_warm("7,1 ppm/K")
    expected = 8.0 * (1 + 7.1e-6 * (prm.t_warm_k - prm.t_cold_k))
    assert r.thickness_warm == pytest.approx(expected, rel=1e-12)
    assert "7.1 ppm/K" in r.glass_desc


def test_warm_thickness_with_glass_curve():
    import materials
    r, prm, logs = _l1_warm("Zafiro (NIST)")
    m = materials.get_material("Zafiro (NIST)")
    assert r.thickness_warm == pytest.approx(8.0 * (1 + m.factor(prm.t_cold_k, prm.t_warm_k)))
    assert r.thickness_warm > r.thickness                 # en caliente el vidrio es más largo
    assert any("no está marcada como verificada" in m_ for m_ in logs)


def test_glass_auto_from_zemax_alias():
    surfs = [_surf(0, 0.0, comment="Entrada"),
             _surf(1, 100.0, "SAPPHIRE", comment="W"),
             _surf(2, 103.0, comment="W"),
             _surf(3, 200.0, comment="Salida")]
    els = core.default_elements(surfs)
    prm = core.Params()
    res = core.compute_positions(surfs, els, prm, log=lambda m: None)
    w = _by_acr(res, "W")
    assert w.kind == "ventana" and w.thickness == pytest.approx(3.0)
    assert w.thickness_warm is not None and "Zafiro" in w.glass_desc


def test_doublet_warm_thickness_by_segment():
    surfs = [_surf(0, 0.0, comment="Entrada"),
             _surf(1, 100.0, "N-BK7", 60.0, "D1"),
             _surf(2, 106.0, "SF5", -45.0, "D1"),
             _surf(3, 109.0, "", -200.0, "D1"),
             _surf(4, 200.0, comment="Salida")]
    assert core.lens_segments(surfs, 1) == [("N-BK7", pytest.approx(6.0)), ("SF5", pytest.approx(3.0))]
    els = core.default_elements(surfs)
    _by_acr(els, "D1").glass_mat = "8"
    logs = []
    prm = core.Params()
    d1 = _by_acr(core.compute_positions(surfs, els, prm, log=logs.append), "D1")
    assert d1.thickness_warm == pytest.approx(9.0 * (1 + 8e-6 * (prm.t_warm_k - prm.t_cold_k)))
    assert any("varios vidrios" in m for m in logs)


def test_invalid_glass_rejected():
    surfs, info, els, prm, _ = _load()
    _by_acr(els, "L1").glass_mat = "Unobtainium"
    errs = core.validate_setup(els, prm, surfaces=surfs)
    assert any("Unobtainium" in e for e in errs)


def test_lens_fields_survive_profile(tmp_path):
    surfs, info, els, prm, d = _load()
    l1 = _by_acr(els, "L1")
    l1.lens_ref, l1.seat_diam, l1.glass_mat = "asiento2", "40", "7.1"
    dd = core.profile_to_dict(EXAMPLE / d["zemax_file"], prm, els, "", [], str(tmp_path), "r.xlsx",
                              base=tmp_path)
    _, _, els2, *_ = core.profile_from_dict(json.loads(json.dumps(dd)), base=tmp_path)
    l1b = _by_acr(els2, "L1")
    assert (l1b.lens_ref, l1b.seat_diam, l1b.glass_mat) == ("asiento2", "40", "7.1")


def test_excel_reference_and_warm_thickness(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    import excel_out
    surfs, info, els, prm, d = _load()
    l1 = _by_acr(els, "L1")
    l1.lens_ref, l1.glass_mat = "centro", "7.1"
    res = core.compute_positions(surfs, els, prm, log=lambda m: None)
    out = excel_out.write_workbook(tmp_path / "r.xlsx", str(EXAMPLE / d["zemax_file"]), info, prm, res,
                                   [], [], "", [], [])
    zg = openpyxl.load_workbook(out)["Zemax global"]
    hdr = next(r for r in range(1, 10) if zg.cell(r, 10).value == "Tipo")
    row = next(r for r in range(hdr + 1, zg.max_row + 1) if zg.cell(r, 1).value == "L1")
    assert zg.cell(row, 6).value == pytest.approx(154.0)              # Z del punto usado
    assert zg.cell(row, 17).value == "centro del espesor"
    assert zg.cell(row, 18).value == pytest.approx(8.0 * (1 + 7.1e-6 * (prm.t_warm_k - prm.t_cold_k)))
    assert "7.1 ppm/K" in zg.cell(row, 19).value
