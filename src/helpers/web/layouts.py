"""What each device has on MY PANEL, the page that everyone arranges (gutiforall, 2026-12-28).

A layout is one line, "hull,0,0,2,2;key0,4,0,1,1": the piece, its column and row, and how many of each
it takes. There is one for each device, each shape of window and for the ship or on foot, for the phone
may show one thing and the touch screen another. They are kept on this PC (`web.layouts`). With them
goes the page that the touch screen had open, for its browser remembers nothing from one time to the next.
"""

import re

KEY = "web.layouts"
DEVICE = re.compile(r"[a-z0-9]{1,24}")
PLACE = re.compile(r"(?:desk|bar|wide|tall)-(?:ship|foot)")
LAYOUT = re.compile(r"(?:[a-z]{1,12}\d{0,2}(?:,\d{1,2}){4}(?:;[a-z]{1,12}\d{0,2}(?:,\d{1,2}){4}){0,63})?")
PAGES = ("main", "actions", "mission", "group", "spots", "own")  # of panel.html
DEVICES_MAX = 16


def layouts(config, data) -> dict:
    """{"layouts": those of the device}, once the one that comes is kept: `place` and `pieces`, or
    `pieces` null to go back to the first one; or `page`, the one that it has open."""
    device, place, pieces, page = data.get("device"), data.get("place"), data.get("pieces"), data.get("page")
    if not isinstance(device, str) or not DEVICE.fullmatch(device):
        return {"layouts": {}}
    kept = config.get(KEY, None)
    kept = {name: dict(ones) for name, ones in kept.items() if isinstance(ones, dict)} if isinstance(kept, dict) else {}
    mine = kept.pop(device, {})
    arranged = isinstance(place, str) and PLACE.fullmatch(place) and (pieces is None or isinstance(pieces, str) and LAYOUT.fullmatch(pieces))
    if arranged:
        mine.pop(place, None)
        if pieces is not None:
            mine[place] = pieces
    turned = isinstance(page, str) and page in PAGES
    if turned:
        mine["page"] = page
    if arranged or turned:
        kept[device] = mine  # the last one, so that the oldest go first
        while len(kept) > DEVICES_MAX:
            kept.pop(next(iter(kept)))
        config.set(KEY, kept)
    return {"layouts": mine}
