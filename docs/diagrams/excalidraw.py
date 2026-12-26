"""Draws Excalidraw diagrams from Python. Used by make_diagrams.py; the same tool and look as in RF-Power-Monitor.

Layout rules, checked by Diagram.check(), which prints a warning for each break: arrows run straight or in
orthogonal steps through the gaps between boxes, never along a box edge or zone border and never through a box;
every segment is long enough to see; an arrow's label is free text beside its segment (above a horizontal one,
right of a vertical one, unless told otherwise), so no line or arrowhead crosses it.
"""

import hashlib
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Excalidraw palette
BLUE, GREEN, YELLOW, RED, VIOLET = "#a5d8ff", "#b2f2bb", "#ffec99", "#ffc9c9", "#d0bfff"
ORANGE, CYAN, GRAY, WHITE = "#ffd8a8", "#99e9f2", "#e9ecef", "#ffffff"
INK, MUTED, NOTE = "#1e1e1e", "#868e96", "#495057"
ZONE_BLUE, ZONE_GREEN, ZONE_YELLOW, ZONE_RED = "#e7f5ff", "#ebfbee", "#fff9db", "#fff5f5"
ZONE_ORANGE, ZONE_GRAY = "#fff4e6", "#f8f9fa"

CHAR_W = 0.58      # average Virgil glyph width per font size unit (for layout)
LINE_H = 1.25      # line height per font size unit
MIN_SEGMENT = 30   # shortest visible arrow segment
CLEARANCE = 12     # an arrow segment parallel to an edge or border keeps at least this distance


def _num(key):
    return int(hashlib.sha1(key.encode()).hexdigest()[:8], 16)


def _text_size(text, size):
    lines = text.split("\n")
    return max(len(l) for l in lines) * size * CHAR_W, len(lines) * size * LINE_H


def _seg_hits_rect(p, q, rect, pad=0.0):
    """True if segment p-q passes through rect (x0, y0, x1, y1) grown by pad."""
    x0, y0, x1, y1 = rect[0] - pad, rect[1] - pad, rect[2] + pad, rect[3] + pad
    steps = max(1, int(math.dist(p, q) / 2))
    for i in range(steps + 1):
        t = i / steps
        x, y = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
        if x0 < x < x1 and y0 < y < y1:
            return True
    return False


def _rects_overlap(a, b, pad=0.0):
    return a[0] - pad < b[2] and b[0] - pad < a[2] and a[1] - pad < b[3] and b[1] - pad < a[3]


class Diagram:
    warnings = 0

    def __init__(self, folder, name, title):
        self.path = os.path.join(ROOT, folder, "docs", "diagrams", name + ".excalidraw")
        self.name = name
        self.elements = []
        self.by_id = {}
        self.shapes = {}   # box id -> rect
        self.zones = {}    # zone id -> rect
        self.texts = []    # (rect, text) of free text: titles, notes
        self.labels = []   # (rect, text, arrow id)
        self.arrows = []   # (arrow id, points, start box, end box)
        self.text(40, 20, title, size=32)

    # ---- element basics ----

    def _base(self, eid, etype, x, y, w, h, **kw):
        e = {
            "id": eid, "type": etype, "x": x, "y": y, "width": w, "height": h, "angle": 0,
            "strokeColor": kw.get("stroke", INK), "backgroundColor": kw.get("bg", "transparent"),
            "fillStyle": "solid", "strokeWidth": kw.get("stroke_width", 2),
            "strokeStyle": "dashed" if kw.get("dashed") else "solid", "roughness": 1, "opacity": 100,
            "groupIds": kw.get("groups", []), "frameId": None, "roundness": kw.get("roundness"),
            "seed": _num(self.name + eid), "version": 1, "versionNonce": _num(eid + self.name),
            "isDeleted": False, "boundElements": [], "updated": 1, "link": None, "locked": False,
        }
        self.elements.append(e)
        self.by_id[eid] = e
        return e

    def _text_el(self, eid, x, y, text, size, align, valign, container=None, color=INK, groups=()):
        w, h = _text_size(text, size)
        if container is not None:
            cx, cy = container
            x, y = cx - w / 2, cy - h / 2
        e = self._base(eid, "text", x, y, w, h, stroke=color, groups=list(groups))
        e.update({"text": text, "originalText": text, "fontSize": size, "fontFamily": 1,
                  "textAlign": align, "verticalAlign": valign, "containerId": None,
                  "lineHeight": LINE_H, "autoResize": True, "boundElements": None})
        return e

    def text(self, x, y, text, size=20, color=INK):
        e = self._text_el("t%d" % len(self.elements), x, y, text, size, "left", "top", color=color)
        self.texts.append(((x, y, x + e["width"], y + e["height"]), text))
        return e

    def note(self, x, y, text):
        return self.text(x, y, text, size=16, color=NOTE)

    # ---- shapes ----

    def box(self, eid, x, y, w, h, text, bg=BLUE, size=20, shape="rectangle", dashed=False):
        e = self._base(eid, shape, x, y, w, h, bg=bg, dashed=dashed,
                       roundness={"type": 3} if shape == "rectangle" else {"type": 2})
        self.shapes[eid] = (x, y, x + w, y + h)
        if text:
            t = self._text_el(eid + "-text", 0, 0, text, size, "center", "middle",
                              container=(x + w / 2, y + h / 2))
            t["containerId"] = eid
            e["boundElements"].append({"type": "text", "id": t["id"]})
            tw, th = _text_size(text, size)
            room = (w * 0.62, h * 0.62) if shape == "diamond" else (w - 12, h - 6)
            if tw > room[0] or th > room[1]:
                self.warn("text of %s does not fit (%dx%d in %dx%d)" % (eid, tw, th, w, h))
        return e

    def zone(self, eid, x, y, w, h, title, bg=ZONE_GRAY, title_at="top", title_x=16):
        """Dashed group box with its title inside at the top (or bottom) left."""
        self._base(eid, "rectangle", x, y, w, h, bg=bg, stroke=MUTED, dashed=True, roundness={"type": 3})
        self.zones[eid] = (x, y, x + w, y + h)
        _, th = _text_size(title, 20)
        ty = y + 10 if title_at == "top" else y + h - th - 10
        self.text(x + title_x, ty, title, size=20, color=NOTE)

    def swatch(self, x, y, bg, text):
        """Small colour key: a square and its meaning."""
        eid = "key-%d" % len(self.elements)
        self._base(eid, "rectangle", x, y, 22, 22, bg=bg, roundness={"type": 3})
        return self.text(x + 30, y, text, size=16, color=NOTE)

    # ---- arrows ----

    def _anchor(self, eid, side, frac=0.5, at=None):
        """Point on a side of a box: at frac of the side, or at the absolute coordinate `at`."""
        x0, y0, x1, y1 = self.shapes[eid]
        w, h = x1 - x0, y1 - y0
        if side in ("top", "bottom"):
            px = at if at is not None else x0 + w * frac
            return (px, y0 if side == "top" else y1)
        py = at if at is not None else y0 + h * frac
        return (x0 if side == "left" else x1, py)

    def arrow(self, a, a_side, b, b_side, label=None, via=(), a_frac=0.5, b_frac=0.5, a_at=None, b_at=None,
              both=False, dashed=False, size=16, color=INK, lseg=None, lpos=0.5, lside=None, loff=10):
        """Arrow from box a to box b (a uses / sends to b).

        via: corner points of an orthogonal route. The label goes beside segment lseg (default: the
        longest) at lpos along it, on side lside ("above"/"below" for a horizontal segment,
        "left"/"right" for a vertical one; default above / right), loff away from the line.
        """
        eid = "a-%s-%s-%d" % (a, b, len(self.elements))
        start = self._anchor(a, a_side, a_frac, a_at)
        end = self._anchor(b, b_side, b_frac, b_at)
        pts = [start] + list(via) + [end]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        groups = [eid + "-g"] if label else []
        e = self._base(eid, "arrow", start[0], start[1], max(xs) - min(xs), max(ys) - min(ys),
                       stroke=color, dashed=dashed, roundness=None, groups=groups)
        e.update({"points": [[px - start[0], py - start[1]] for px, py in pts],
                  "lastCommittedPoint": None,
                  "startBinding": {"elementId": a, "focus": 0, "gap": 1},
                  "endBinding": {"elementId": b, "focus": 0, "gap": 1},
                  "startArrowhead": "arrow" if both else None, "endArrowhead": "arrow", "elbowed": False})
        for target in (a, b):
            self.by_id[target]["boundElements"].append({"type": "arrow", "id": eid})
        self.arrows.append((eid, pts, a, b))
        if label:
            self._label(eid, pts, label, size, color, groups, lseg, lpos, lside, loff)
        return e

    def _label(self, eid, pts, label, size, color, groups, seg, pos, side, off):
        segs = list(zip(pts, pts[1:]))
        if seg is None:
            seg = max(range(len(segs)), key=lambda i: math.dist(*segs[i]))
        (x1, y1), (x2, y2) = segs[seg]
        px, py = x1 + (x2 - x1) * pos, y1 + (y2 - y1) * pos
        w, h = _text_size(label, size)
        horizontal = abs(x2 - x1) >= abs(y2 - y1)
        side = side or ("above" if horizontal else "right")
        if side == "above":
            x, y, align = px - w / 2, py - off - h, "center"
        elif side == "below":
            x, y, align = px - w / 2, py + off, "center"
        elif side == "right":  # a little further: glyphs of left-aligned text start slightly left of x
            x, y, align = px + off + 4, py - h / 2, "left"
        else:
            x, y, align = px - off - 4 - w, py - h / 2, "right"
        self._text_el(eid + "-label", x, y, label, size, align, "top", color=color, groups=groups)
        self.labels.append(((x, y, x + w, y + h), label, eid))

    def line_arrow(self, start, end, color=MUTED):
        """An arrow not attached to any shape."""
        eid = "free-%d" % len(self.elements)
        e = self._base(eid, "arrow", start[0], start[1], abs(end[0] - start[0]), abs(end[1] - start[1]),
                       stroke=color, roundness=None)
        e.update({"points": [[0, 0], [end[0] - start[0], end[1] - start[1]]], "lastCommittedPoint": None,
                  "startBinding": None, "endBinding": None, "startArrowhead": None,
                  "endArrowhead": "arrow", "elbowed": False})
        return e

    # ---- flow charts: a column of steps, with answers going out to the side ----

    def steps(self, x, y, w, items, gap=50):
        """items: (id, text, height, colour[, label of the arrow down to the next]). Diamonds: colour YELLOW."""
        for i, it in enumerate(items):
            eid, text, h, bg = it[:4]
            self.box(eid, x, y, w, h, text, bg, 16, "diamond" if bg == YELLOW else "rectangle")
            if i:
                self.arrow(items[i - 1][0], "bottom", eid, "top", items[i - 1][4] if len(items[i - 1]) > 4 else None)
            y += h + gap

    def side(self, a, eid, x, w, h, text, bg, label=None, dy=0):
        """A box to the right (or left) of box a, level with its middle, and the arrow to it."""
        x0, y0, x1, y1 = self.shapes[a]
        mid = (y0 + y1) / 2
        self.box(eid, x, mid - h / 2 + dy, w, h, text, bg, 16)
        right = x > x0
        self.arrow(a, "right" if right else "left", eid, "left" if right else "right", label, a_at=mid, b_at=mid)

    # ---- layout check ----

    def warn(self, msg):
        Diagram.warnings += 1
        print("  warning %s: %s" % (self.name, msg))

    def check(self):
        """Print a warning for each break of the layout rules (see the module docstring)."""
        warn = self.warn
        for eid, pts, a, b in self.arrows:
            segs = list(zip(pts, pts[1:]))
            for i, (p, q) in enumerate(segs):
                length = math.dist(p, q)
                if length < MIN_SEGMENT:
                    warn("%s segment %d is only %d px" % (eid, i, length))
                if p[0] != q[0] and p[1] != q[1]:
                    warn("%s segment %d is diagonal" % (eid, i))
                for sid, r in self.shapes.items():
                    if sid in (a, b) and (i == 0 and sid == a or i == len(segs) - 1 and sid == b):
                        continue
                    if _seg_hits_rect(p, q, r, pad=-1):
                        warn("%s segment %d runs through %s" % (eid, i, sid))
                for rid, r in list(self.shapes.items()) + list(self.zones.items()):
                    self._check_parallel(warn, eid, i, p, q, rid, r)
            for rect, text, _ in self.labels:
                if any(_seg_hits_rect(p, q, rect, pad=3) for p, q in segs):
                    warn("label %r is crossed by %s" % (text, eid))
        others = [(r, t) for r, t in self.texts] + [(r, t) for r, t, _ in self.labels]
        for rect, text, _ in self.labels:
            for sid, r in self.shapes.items():
                if _rects_overlap(rect, r, pad=2):
                    warn("label %r overlaps box %s" % (text, sid))
            for zid, (x0, y0, x1, y1) in self.zones.items():
                for edge in ((x0, y0, x1, y0), (x0, y1, x1, y1), (x0, y0, x0, y1), (x1, y0, x1, y1)):
                    if _seg_hits_rect(edge[:2], edge[2:], rect, pad=3):
                        warn("label %r touches the border of %s" % (text, zid))
            for r, t in others:
                if r is not rect and _rects_overlap(rect, r, pad=2):
                    warn("label %r overlaps text %r" % (text, t))
        for r, t in self.texts:
            for eid, pts, _, _ in self.arrows:
                if any(_seg_hits_rect(p, q, r, pad=3) for p, q in zip(pts, pts[1:])):
                    warn("text %r is crossed by %s" % (t, eid))
            for sid, s in self.shapes.items():
                if _rects_overlap(r, s):
                    warn("text %r overlaps box %s" % (t, sid))

    def _check_parallel(self, warn, eid, i, p, q, rid, r):
        x0, y0, x1, y1 = r
        if p[1] == q[1]:  # horizontal segment against horizontal edges
            lo, hi = sorted((p[0], q[0]))
            if min(hi, x1) - max(lo, x0) > 4:
                for edge_y in (y0, y1):
                    if 0 < abs(p[1] - edge_y) < CLEARANCE or (abs(p[1] - edge_y) == 0 and hi - lo > 0
                                                                and rid in self.zones):
                        warn("%s segment %d runs along an edge of %s" % (eid, i, rid))
        if p[0] == q[0]:
            lo, hi = sorted((p[1], q[1]))
            if min(hi, y1) - max(lo, y0) > 4:
                for edge_x in (x0, x1):
                    if 0 < abs(p[0] - edge_x) < CLEARANCE or (abs(p[0] - edge_x) == 0 and rid in self.zones):
                        warn("%s segment %d runs along an edge of %s" % (eid, i, rid))

    def save(self):
        self.check()
        doc = {"type": "excalidraw", "version": 2, "source": "https://excalidraw.com",
               "elements": self.elements,
               "appState": {"gridSize": None, "viewBackgroundColor": "#ffffff"}, "files": {}}
        with open(self.path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(doc, f, indent=1, ensure_ascii=False)
            f.write("\n")
        print("wrote", os.path.relpath(self.path, ROOT))
