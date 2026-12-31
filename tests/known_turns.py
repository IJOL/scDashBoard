"""How five bodies were turned when players measured them (2026-12-27 to 31), as the server's table `calibration` has it. For the checks that
work out a place: the app has none of its own, and knows them once the server has answered."""

from helpers.atlas.calibration import Calibration, Measure
from helpers.atlas.turn import Turn

BUILD = "5.0.205.51942"
ROWS = [dict(one._asdict(), key=one.key) for one in (
    Measure("Stanton3b", "Stanton3b_ArcCorp_Area056", 107.394426, 1798718434.179, 0.1, True, BUILD),  # Wala, landed at ArcCorp Mining Area 056: Paradise Cove, 198 km from there, was within 100 m
    Measure("Nyx1", "Nam's Hub", 122.70731, 1798385313.959, 0.1, True, BUILD),  # on a ship on a landing pad: within 50 m
    Measure("Pyro6", "RR_P6_LEO", 19.588, 1798659558.493, 0.3, True, BUILD),  # Terminus, from two readings at Ruin Station
    Measure("Pyro4", "Pyro4_Outpost_col_s_trdpst_otlw_001", 224.174164, 1798668216.7715647, 0.1, True, BUILD),  # Pyro IV, landed at Goner's Deal
    Measure("Pyro5e", "Pyro5e_Outpost_col_s_drlct_otpst_occ_001", 274.770066252, 1798654409.486, 0.1, True, BUILD),  # Fuego, that does not turn: as much as its system (atlas.TURNED)
)]
KNOWN = {row["body"]: Turn(row["degrees"], row["at"]) for row in ROWS}


def calibrated(*args, **kwargs) -> Calibration:
    """What the app has once the server has answered."""
    one = Calibration(*args, **kwargs)
    one.others(ROWS)
    return one
