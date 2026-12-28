"""Puts the fonts, the ship and the icons inside panel.html and writes ../web/dz.html.

    py source\\build.py

Edit panel.html, never web/dz.html. The page carries a hash of itself: the devices that have it
open load the new one by themselves within a minute.
"""
import base64
import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def data(name, kind):
    with open(os.path.join(HERE, name), "rb") as fh:
        return "data:%s;base64,%s" % (kind, base64.b64encode(fh.read()).decode())


def text(name):
    with open(os.path.join(HERE, name), encoding="utf-8", newline="") as fh:
        return fh.read().replace("\r\n", "\n")


def main():
    fonts = "".join("@font-face{font-family:Sa;font-weight:%d;src:url(%s)}\n" % (
        w, data("fonts/saira-extra-condensed-latin-%d-normal.woff2" % w, "font/woff2")) for w in (500, 700, 800))
    page = text("panel.html")
    for mark, value in (("/*FUENTES*/", fonts), ("/*NAVE*/", data("ship.webp", "image/webp")), ("/*ICONOS*/", text("icons.js").rstrip("\n"))):
        if mark not in page:
            raise SystemExit("panel.html has lost its mark " + mark)
        page = page.replace(mark, value)
    page = page.replace("/*VERSION*/", hashlib.sha1(page.encode()).hexdigest()[:10])
    with open(os.path.join(HERE, os.pardir, "web", "dz.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(page)
    print("web/dz.html, %d KB" % (len(page) // 1024))


if __name__ == "__main__":
    main()
