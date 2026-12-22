## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
"""Lid, knob and fit test ring for an old French ceramic butter crock.
Writes out/stl and out/3mf, each part already turned for printing. Sizes are in mm. The front of the crock
("Beurre") is -Y."""
import os
import numpy as np
import trimesh
from manifold3d import CrossSection, JoinType, Manifold

## measured crock: 96.1 to 97 outside; the mouth is oval, 84.9 across and 83.9 front to back
JAR_OD       =  97.0   # largest outside diameter
ID_X         =  84.9   # mouth, across
ID_Y         =  83.9   # mouth, front to back
## lid
OVERHANG     =   3.0   # lid past the crock, per side
GAP          =   0.4   # play around the inset, per side
INSET        =  12.0   # inset depth
THICK        =  10.0   # lid thickness above the rim
TOP_BEVEL    =   2.5
LEAD_IN      =   1.2   # chamfer on the bottom of the inset
CORNER       =   3.0   # radius on the notch corners, so they do not lift off the bed
KNIFE_W      =  18.0   # knife notch width
NOTCH_AT     =  50.0   # degrees counterclockwise from front
KNIFE_IN     =   6.0   # notch reach inside the crock wall
SOCKET_D     =  16.8   # knob hole
SOCKET_DEPTH =   7.0
## knob
PEG_D        =  16.1
## fit ring
BRIM         =   1.6   # flat ring thickness
LIP_WALL     =   1.2
TEST_THICK   =  0.65   # grain test: 3 layers (0.25 + 2 x 0.20)
## tree rings, in the toolpaths only: every other band between rings is an OrcaSlicer modifier, so the slicer fills
## each band with its own concentric loops and the rings show where they meet; the face stays flat
GRAIN_D      =  0.45   # modifier height, first two layers (0.25 + 0.20)
GRAIN_SEED   =     7   # fixes the ring pattern
PITH_X       =   4.0   # ring centre, off the lid centre
PITH_Y       =  -3.0
KNOT_X       = -39.5   # knot centre, on the ring and the lid
KNOT_Y       = -14.4
KNOT_R       =   4.0   # knot half-length along the rings
KNOT_CORE    =  0.62   # core, as a share of KNOT_R; filled with straight lines, so no tiny loops to lift

SEG   = 256
R_OUT = JAR_OD / 2 + OVERHANG
IN_A  = ID_X / 2 - GAP     # inset half-width, across
IN_B  = ID_Y / 2 - GAP     # inset half-width, front to back


def revolve(profile):
    """Solid of revolution about Z from (radius, z) points."""
    pts = np.asarray(profile, float)
    x, y = pts[:, 0], pts[:, 1]
    if np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y) < 0:     # outline must run counterclockwise
        pts = pts[::-1]
    return Manifold.revolve(CrossSection([pts.tolist()]), SEG)


def circle(r):
    return CrossSection.circle(r, SEG)


def oval(a, b):
    return CrossSection.circle(1.0, SEG).scale((a, b))


def rounded(cs, r=CORNER):
    """Round the convex corners of a plan."""
    return cs.offset(-r, JoinType.Round, circular_segments=SEG).offset(r, JoinType.Round, circular_segments=SEG)


def slab(cs, z0, z1):
    return cs.extrude(z1 - z0).translate((0, 0, z0))


def notch_plan():
    a = np.radians(NOTCH_AT - 90)
    near = ID_Y / 2 - KNIFE_IN + KNIFE_W / 2
    far = R_OUT + KNIFE_W
    ends = [circle(KNIFE_W / 2).translate((r * np.cos(a), r * np.sin(a))) for r in (near, far)]
    return (ends[0] + ends[1]).hull()


def ring_curves(knot=False):
    """Closed tree-ring outlines at uneven spacing (wide good years, narrow bad ones) around an off-centre pith,
    nested and slightly out of round. With a knot, the rings part around it and two ovals mark the knot."""
    rng = np.random.default_rng(GRAIN_SEED)
    rk = np.hypot(KNOT_X - PITH_X, KNOT_Y - PITH_Y)
    ak = np.arctan2(KNOT_Y - PITH_Y, KNOT_X - PITH_X)
    th = np.linspace(0, 2 * np.pi, 720, endpoint=False)
    m = np.arange(2, 6)
    amp = np.array([0.020, 0.012, 0.005, 0.004]) * rng.uniform(0.6, 1.4, m.size)
    shape = 1 + (amp[:, None] * np.cos(np.outer(m, th) + rng.uniform(0, 6.3, m.size)[:, None])).sum(0)
    curves, r, good = [], 7.0, True
    while r < R_OUT + 12:
        good = good if rng.random() > 0.35 else not good
        r += rng.uniform(3.0, 4.6) if good else rng.uniform(1.5, 2.0)
        wob = sum(0.06 * np.cos(k * th + rng.uniform(0, 6.3)) for k in (4, 7))
        rad = r * shape + wob
        rng.uniform()     # one spare draw per ring, so GRAIN_SEED keeps its rings
        if knot:
            ## push each ring away from the knot (out above it, in below it), most at the knot, none 7 mm along
            u = rad - rk
            near = np.exp(-(rk * np.angle(np.exp(1j * (th - ak))) / 6.5) ** 2)
            rad = rad + np.sign(u) * 4.4 * near * np.exp(-np.abs(u) / 5.5)
        curves.append(CrossSection([np.c_[PITH_X + rad * np.cos(th), PITH_Y + rad * np.sin(th)].tolist()]))
    if knot:
        curves += [knot_oval(KNOT_CORE), knot_oval(1.0)]
    return curves


def knot_axis(flipped=False):
    """Direction of the knot's long axis in degrees (0 to 180), in print position."""
    a = np.degrees(np.arctan2(KNOT_Y - PITH_Y, KNOT_X - PITH_X)) + 90
    return float((-a if flipped else a) % 180)


def knot_oval(f):
    """Knot outline at a share f of its size, long along the tree rings."""
    return oval(KNOT_R * f, 0.75 * KNOT_R * f).rotate(knot_axis()).translate((KNOT_X, KNOT_Y))


def grain(knot=False, core=True):
    """Every other band between the ring outlines (the outlines' interiors, exclusive-or'd), less the knot core
    when it has its own straight-line modifier (core=True)."""
    acc = ring_curves(knot)
    odd = acc[0]
    for c in acc[1:]:
        odd = (odd - c) + (c - odd)
    odd = odd ^ circle(R_OUT + 1)
    return odd - knot_oval(KNOT_CORE) if knot and core else odd


def lid():
    """Top face at z = THICK, inset below z = 0. Chamfers are scaled extrusions of the plan, so the notch and its
    rounded corners run through them."""
    plan = rounded(circle(R_OUT) - notch_plan())
    k = (R_OUT - TOP_BEVEL) / R_OUT
    top = slab(plan, 0, THICK - TOP_BEVEL) + plan.extrude(TOP_BEVEL, scale_top=(k, k)).translate((0, 0, THICK - TOP_BEVEL))
    ## oval plug with a lead-in chamfer at the bottom
    inner = rounded(oval(IN_A, IN_B) - notch_plan())
    s = ((IN_A - LEAD_IN) / IN_A, (IN_B - LEAD_IN) / IN_B)
    chamf = inner.scale(s).extrude(LEAD_IN, scale_top=(1 / s[0], 1 / s[1])).translate((0, 0, -INSET))
    plug = chamf + slab(inner, -INSET + LEAD_IN, 0)
    socket = slab(circle(SOCKET_D / 2), THICK - SOCKET_DEPTH, THICK + 1)
    return top + plug - socket


def knob():
    """Peg below z = 0, grip above."""
    return revolve([(0, -6.6), (PEG_D / 2 - 0.8, -6.6), (PEG_D / 2, -5.8), (PEG_D / 2, 0), (13, 0), (13, 1.5),
                    (10, 4.5), (10, 8), (17, 13), (17, 16.5), (14.5, 19), (0, 19)])


def ring_plan():
    """Flat ring of the fit ring: the lid's outline with a hole 7 mm inside the inset."""
    return rounded(circle(R_OUT) - oval(IN_A, IN_B).offset(-7) - notch_plan())


def fit_ring():
    """Thin stand-in for the lid: same outer size, oval inset at full depth, and notch."""
    lip_out = oval(IN_A, IN_B)
    lip = slab(lip_out - lip_out.offset(-LIP_WALL) - notch_plan(), BRIM - 0.01, BRIM + INSET)
    return slab(ring_plan(), 0, BRIM) + lip


def grain_test():
    """The fit ring's flat ring alone, 3 layers, to try the tree rings and the knot on the plate."""
    return slab(ring_plan(), 0, TEST_THICK)


def on_bed(m, *also):
    """Centre m on the bed at z = 0, and move the others (its modifiers) with it."""
    b = m.bounding_box()
    t = (-(b[0] + b[3]) / 2, -(b[1] + b[4]) / 2, -b[2])
    return [x.translate(t) for x in (m,) + also]


def parts():
    """Print orientation: lid and knob top face down, ring as modelled. The *_grain and *_core parts are the
    tree-ring and knot-core modifiers over the first layers."""
    flip = (180, 0, 0)
    core = knot_oval(KNOT_CORE)
    lid_m, lid_g, lid_c = on_bed(lid().rotate(flip), slab(grain(knot=True), THICK - GRAIN_D, THICK).rotate(flip),
                                 slab(core, THICK - GRAIN_D, THICK).rotate(flip))
    ring_m, ring_g, ring_c = on_bed(fit_ring(), slab(grain(knot=True), 0, GRAIN_D), slab(core, 0, GRAIN_D))
    test_m, test_g, test_c = on_bed(grain_test(), slab(grain(knot=True), 0, GRAIN_D), slab(core, 0, GRAIN_D))
    rtest_m, rtest_g = on_bed(grain_test(), slab(grain(knot=True, core=False), 0, GRAIN_D))
    return {"butter_lid": lid_m, "butter_lid_grain": lid_g, "butter_lid_core": lid_c,
            "butter_knob": on_bed(knob().rotate(flip))[0],
            "fit_ring": ring_m, "fit_ring_grain": ring_g, "fit_ring_core": ring_c,
            "grain_test": test_m, "grain_test_grain": test_g, "grain_test_core": test_c,
            "grain_test_rings": rtest_m, "grain_test_rings_grain": rtest_g}


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    for sub in ("stl", "3mf"):
        os.makedirs(f"{here}/out/{sub}", exist_ok=True)
    for name, m in parts().items():
        m = m.simplify(1e-4)     # drops the near-zero edges the corner rounding leaves
        mesh = m.to_mesh()
        tm = trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3], faces=np.asarray(mesh.tri_verts),
                             process=False)
        assert tm.is_watertight and tm.is_volume, name
        tm.export(f"{here}/out/stl/{name}.stl")
        tm.export(f"{here}/out/3mf/{name}.3mf")
        b = m.bounding_box()
        print(f"{name}: {b[3] - b[0]:.1f} x {b[4] - b[1]:.1f} x {b[5] - b[2]:.1f} mm, {m.volume() / 1000:.1f} cm3")


if __name__ == "__main__":
    main()
