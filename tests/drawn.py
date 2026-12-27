r"""What the drawing tests share: the overlay's own painter with every stroke written down, so
that a check reads what is drawn, where and in which colour, and never pixels.

Not a test file: tests/test_on_foot.py, tests/test_contract_place.py and others import it.
"""

from helpers.overlay.canvas import GdipCanvas
from helpers.overlay.panel import BITMAP_H, W


class Drawn:
    """`draw(canvas, S)`, drawn.

    texts   (left, right, baseline, words, colour, size)
    rects   (x, y, w, h, fill, stroke)
    arcs    (cx, cy, radius, start, span, colour, alpha)
    circles (cx, cy, radius, fill, stroke)
    polys   (points, fill, stroke)
    images  (picture, x, y, w, h)
    strokes everything, in its order: two drawings with the same ones are the same picture
    """

    def __init__(self, draw, S):
        self.canvas = GdipCanvas(W, BITMAP_H)
        self.texts, self.rects, self.arcs, self.circles, self.strokes, self.polys, self.images = [], [], [], [], [], [], []
        self.canvas.begin()
        draw(self, S)
        self.canvas.end()

    def text(self, x, y, s, size, color, align="l", weight=400, **more):
        width = self.canvas.text_width(s, size, weight)
        left = x - (width if align == "r" else width / 2 if align == "c" else 0)
        self.texts.append((left, left + width, y, s, tuple(color[:3]), size))
        self.strokes.append(("text", x, y, s, size, color, align, weight))
        self.canvas.text(x, y, s, size, color, align, weight, **more)

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1, r=0, **more):
        self.rects.append((x, y, w, h, fill, stroke))
        self.strokes.append(("rect", x, y, w, h, fill, stroke, sw, r))
        self.canvas.rect(x, y, w, h, fill, stroke, sw, r, **more)

    def arc(self, cx, cy, radius, start, span, color, sw=1, **more):
        self.arcs.append((cx, cy, radius, start, span, tuple(color[:3]), color[3]))
        self.strokes.append(("arc", cx, cy, radius, start, span, color, sw))
        self.canvas.arc(cx, cy, radius, start, span, color, sw, **more)

    def circle(self, cx, cy, r, fill=None, stroke=None, sw=1, **more):
        self.circles.append((cx, cy, r, fill, stroke))
        self.strokes.append(("circle", cx, cy, r, fill, stroke, sw))
        self.canvas.circle(cx, cy, r, fill, stroke, sw, **more)

    def line(self, x1, y1, x2, y2, color, sw=1, *more, **others):
        self.strokes.append(("line", x1, y1, x2, y2, color, sw))
        self.canvas.line(x1, y1, x2, y2, color, sw, *more, **others)

    def poly(self, points, fill=None, stroke=None, sw=1, closed=True, **more):
        self.polys.append((tuple(points), fill, stroke))
        self.strokes.append(("poly", tuple(points), fill, stroke, sw, closed))
        self.canvas.poly(points, fill, stroke, sw, closed, **more)

    def image(self, picture, x, y, w, h):
        self.images.append((picture, x, y, w, h))
        self.strokes.append(("image", picture, x, y, w, h))
        self.canvas.image(picture, x, y, w, h)

    def __getattr__(self, name):
        return getattr(self.canvas, name)

    @property
    def words(self):
        return [entry[3] for entry in self.texts]

    def color(self, word):
        return next((entry[4] for entry in self.texts if entry[3] == word), None)

    def place(self, word):
        return next((entry for entry in self.texts if entry[3] == word), None)
