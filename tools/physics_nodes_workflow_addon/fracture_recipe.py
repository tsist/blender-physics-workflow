"""Shared, Blender-independent validation for saved destruction recipes."""
import math

DENSITY = {"concrete": 2350., "stone": 2700., "glass": 2500., "wood": 650.}
DEFAULT = dict(mode="precut", material="concrete", count=36, seed=7, strength=1., min_size=.12,
               roughness=.6, relief=.5, detail=1, mass_mode="DENSITY", density=2350., total_mass=100.,
               friction=.6, trigger="", trigger_frame=25, reference_frame=25, debris=False, debris_amount=1.,
               dust=False, impact_dust="EVENT", dust_amount=1., voxel=.1, zones=[], keys=[])


def normalize(changes, saved=None):
    if not isinstance(changes, dict) or changes.keys() - DEFAULT.keys():
        raise ValueError("Unexpected destruction recipe or unknown field")
    r = {**DEFAULT, **(saved or {}), **changes}
    for key, options in (("mode", ("impact", "precut")), ("impact_dust", ("EVENT", "ENGINE")), ("material", DENSITY),
                         ("mass_mode", ("DENSITY", "TOTAL_MASS"))):
        if not isinstance(r[key], str) or r[key] not in options:
            raise ValueError(f"Invalid {key}. Choose from {list(options)}")
    if "density" not in changes and (not saved or saved["material"] != r["material"]):
        r["density"] = DENSITY[r["material"]]

    def number(k, v, lo, hi):
        if type(v) not in (float, int) or not lo <= v <= hi or not math.isfinite(v):
            raise ValueError(f"Expected finite {k} in [{lo}, {hi}]")

    for k, lo, hi in (("count",2,50000), ("seed",0,2147483647), ("detail",0,6),
                      ("trigger_frame",-1048574,1048574), ("reference_frame",-1048574,1048574)):
        if type(r[k]) is not int:
            raise ValueError(f"{k} requires an integer")
        number(k, r[k], lo, hi)
    for k, lo, hi in (("roughness",0,1), ("relief",0,2), ("friction",0,1000), ("strength",0,1e9),
                      ("min_size",1e-5,1e6), ("density",1e-5,1e9), ("total_mass",1e-5,1e9),
                      ("debris_amount",0,100), ("dust_amount",0,100), ("voxel",.01,1)):
        number(k, r[k], lo, hi)
    if any(type(r[k]) is not bool for k in ("debris", "dust")) or not isinstance(r["trigger"], str):
        raise ValueError("Expected boolean debris/dust switches and a trigger name")
    keys = r["keys"]
    if (not isinstance(keys, list) or any(not isinstance(k, str) or not k for k in keys)
            or len(set(keys)) != len(keys)):
        raise ValueError("keys requires distinct shard names")
    if not isinstance(r["zones"], list) or (r["mode"] == "impact" and r["zones"]):
        raise ValueError("Only precut accepts a list of strength zones")
    for zone in r["zones"]:
        if not isinstance(zone, dict) or set(zone) != {"axis", "min", "max", "factor"} or zone["axis"] not in ("X","Y","Z"):
            raise ValueError("Use world-space {axis: X/Y/Z, min, max, factor} strength zones")
        number("min", zone["min"], -1e9, 1e9)
        number("max", zone["max"], zone["min"], 1e9)
        number("factor", zone["factor"], 0, 1e6)
    return r
