"""The atlas: what the game knows of its planets, read from the player's own files.

2026-12-27 (user): the maps and the places come from the game and not from anybody else's
files, and each app reads them from its own player's disk. Nothing of it goes to git or to the
log, and to the group only the place of one's own contract.

- archive.py and tables.py read the game's formats;
- build.py makes the atlas of an install, in a process of its own (`gui.py --atlas`), for it
  takes some seconds and half a gigabyte of memory;
- atlas.py is what the rest of the app asks, and spots.py finds places in it;
- picture.py reads one planet's flat map out of the game's file when it is needed.

helpers.services.atlas_keeper keeps it up to date with the game's patches.
"""
