"""KDL logo: exact 4-fold symmetric pinwheel. One arm is defined by its two edges
(cubic Bezier curves, coordinates of the original draft), then rotated 4x."""
import sys

NAVY, CREAM = "#1b4a72", "#f2eedf"
K = 1.15  # draft px -> 1000-unit icon

def spline(pts, n=24):
    """Smooth Catmull-Rom curve through the points (endpoints included)."""
    P = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for j in range(n):
            t = j / n
            out.append(tuple(0.5 * (2*b + (-a + c)*t + (2*a - 5*b + 4*c - d)*t*t + (-a + 3*b - 3*c + d)*t**3)
                             for a, b, c, d in zip(p0, p1, p2, p3)))
    out.append(pts[-1])
    return out

# one arm, in draft pixels relative to the centre (y down); the arm sits on the
# diamond's top-right side and hooks up towards 12 o'clock
OUTER = [(124, 0), (158, -30), (192, -72), (220, -126), (233, -186), (226, -246), (197, -300)]
INNER = [(197, -300), (203, -240), (198, -180), (181, -134), (152, -101), (112, -84), (66, -88), (28, -104), (0, -124)]

def logo(outer=OUTER, inner=INNER, base=124, hole=106, ring_r=376, ring_w=23, disc=432, arm_k=K):
    pts = [(0, 0)] + spline(outer) + spline(inner)[1:]  # closed via the centre: no seams
    d = "M" + " L".join(f"{x*arm_k:.1f},{y*arm_k:.1f}" for x, y in pts) + " Z"
    arms = "\n".join(f'    <path d="{d}" transform="rotate({a})"/>' for a in (0, 90, 180, 270))
    b, h = base * arm_k, hole * arm_k
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="-500 -500 1000 1000">
  <circle r="{disc*K:.0f}" fill="{NAVY}"/>
  {f'<circle r="{ring_r*K:.0f}" fill="none" stroke="{CREAM}" stroke-width="{ring_w*K:.0f}"/>' if ring_w else ''}
  <g fill="{CREAM}">
{arms}
    <path d="M0,{-b:.1f} L{b:.1f},0 L0,{b:.1f} L{-b:.1f},0 Z"/>
  </g>
  <path d="M0,{-h:.1f} L{h:.1f},0 L0,{h:.1f} L{-h:.1f},0 Z" fill="{NAVY}"/>
</svg>
'''

out = sys.argv[1]
open(f"{out}/icon.svg", "w").write(logo())
# small sizes (16-32 px): bolder ring and arms, smaller hole, so it stays crisp
OUTER_S = [(136, 0), (180, -38), (217, -88), (242, -140), (250, -196), (238, -252), (197, -298)]
INNER_S = [(197, -298), (190, -236), (180, -176), (156, -130), (122, -96), (84, -84), (46, -94), (16, -114), (0, -136)]
open(f"{out}/icon_small.svg", "w").write(logo(OUTER_S, INNER_S, base=136, hole=96, ring_r=380, ring_w=40))
# 16-24 px: no ring, bigger and bolder pinwheel
open(f"{out}/icon_tiny.svg", "w").write(logo(OUTER_S, INNER_S, base=136, hole=92, ring_w=0, arm_k=K * 1.3))
