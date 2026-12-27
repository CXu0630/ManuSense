"""Write the demos' importable settings ("Import settings…" in the GUI, step 1) from motor_mount_rev_a.py and bracket.py.

    cd manusense-gui/app && ../.venv/bin/python ../../usability/demo/make_settings.py

Labels carry the faces' geometric fingerprints, so re-run this after changing the part. Writes, next to this file:
  motor_mount-settings.json   brief, design-intent labels and the job-shop setup
  bracket-settings.json       the same for the three-setup bracket
  shop-job-shop.json          the job shop only (Custom form: travel, a min-wall limit, rates, stock prices)
  shop-techspark.json         the shared CMU TechSpark profile, with the same rates
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "manusense-gui" / "app"))
from backend import geometry, topology  # noqa: E402
from backend.shop import new_shop      # noqa: E402

def load(name: str) -> list[dict]:
    return topology.mesh_payload(geometry.run_cadquery((HERE / name).read_text()))["faces"]


faces = load("motor_mount_rev_a.py")


def pick(test) -> list[dict]:
    out = [f for f in faces if test(f["fp"])]
    assert out, "no face matched: the part changed, update the selectors"
    return out


cyl = lambda r, axis=None: lambda fp: (fp["kind"] == "CYLINDER" and abs(fp["radius"] - r) < 1e-3
                                       and (axis is None or [abs(a) for a in fp["axis"]] == axis))
plane = lambda n, z: lambda fp: fp["kind"] == "PLANE" and fp["normal"] == n and abs(fp["center"][2] - z) < 1e-3


def labels(sel, prop, strictness, why, extra=None):
    return [{"target": {"type": "face", "id": f["id"], "fp": f["fp"]}, "property": prop, "strictness": strictness,
             "tolerance": "", "extra": extra or {}, "why": why} for f in pick(sel)]


intents = (
    labels(plane([0, 0, -1], -8), "position_fixed", "locked", "Datum: the plate sits on the frame rail here.")
    + labels(plane([0, 0, 1], 0), "position_fixed", "locked", "The motor face seats on the pocket floor; it sets the shaft height.")
    + labels(cyl(1.7), "position_fixed", "locked", "Must line up with the NEMA 17 motor's M3 holes (31 mm square).")
    + labels(cyl(1.7), "diameter_fixed", "locked", "M3 clearance for the motor screws.", {"fit": "Clearance"})
    + labels(cyl(2.75), "position_fixed", "prefer", "Frame rail holes; the rail can be re-drilled if the shop needs margin.")
    + labels(cyl(1.0), "position_fixed", "locked", "The position-sensor pin lines up with the encoder target.")
)


def number(intents):
    for k, it in enumerate(intents, 1):
        it["id"], it["match"] = f"I{k:02d}", "same"
    return intents


number(intents)

brief = {"purpose": "Holds a NEMA 17 stepper on the robot arm's base; four corner bolts fix it to the frame rail.",
         "mates": "NEMA 17 motor (4× M3 on a 31 mm square), frame rail (4× M5), sensor pin",
         "quantity": 25, "material": "Aluminum 6061", "materialLocked": False, "envelope": [100, 70, 16],
         "priorities": ["Cost", "Lead time", "Strength", "Weight", "Appearance"]}
rates = {"machine_rate_usd_hr": 95, "labour_rate_usd_hr": 65,
         "stock_usd_kg": {"Aluminum 6061": 8.5, "Aluminum 7075": 12, "Steel 1018": 4, "Stainless 304": 11, "Delrin (POM)": 20}}
job_shop = {**new_shop(), "profile": None, "name": "Demo job shop", "machine": "3-axis vertical mill (VF-2 class)",
            "min_wall_mm": 1.0, **rates,
            "tools": [["T01", "Flat end mill", 3, 12], ["T02", "Flat end mill", 6, 24], ["T03", "Flat end mill", 10, 35],
                      ["T04", "Flat end mill", 12, 40]]}
techspark = {**new_shop(), "profile": "cmu-techspark", "name": "CMU TechSpark", "machine": "techspark-haas-vf2", **rates}


def write(name, part="Motor mount plate", **body):
    (HERE / name).write_text(json.dumps({"schema": "manusense-settings/1", "part": part, **body}, indent=1) + "\n")
    print(name, {k: len(v) if isinstance(v, list) else "yes" for k, v in body.items()})


write("motor_mount-settings.json", brief=brief, intents=intents, shop=job_shop)
write("shop-job-shop.json", shop=job_shop)
write("shop-techspark.json", shop=techspark)

# Bracket: 120 x 80 x 30 block, cut from the top, the +x end and the -y side (three setups).
faces = load("bracket.py")
side_hole = lambda fp: cyl(5.0, [0.0, 1.0, 0.0])(fp)
bracket_intents = number(
    labels(plane([0, 0, -1], -15), "position_fixed", "locked", "Datum: the bracket sits on the machine base here.")
    + labels(cyl(4.25), "position_fixed", "locked", "Bolt pattern matches the base: 100 x 60 mm.")
    + labels(cyl(4.25), "diameter_fixed", "locked", "Clearance for the M8 bolts.", {"fit": "Clearance"})
    + labels(side_hole, "diameter_fixed", "locked", "Tapped M10 on the drawing: the sensor arm bolts on here.", {"fit": "Threaded"})
    + labels(side_hole, "position_fixed", "prefer", "Can move if the shop needs wall margin; the sensor arm has slotted holes.")
    + labels(lambda fp: fp["kind"] == "PLANE" and abs(fp["center"][0] - 56) < 1e-3 and abs(fp["normal"][2]) == 1,
             "size_fixed", "prefer", "Cable slot: 10 mm wide fits the harness; a little wider is fine.")
    + labels(plane([0, 0, 1], 3), "position_fixed", "free", "Weight-saving pocket: depth and shape are free to change.")
)
bracket_brief = {"purpose": "Mounting bracket: four M8 bolts fix it to the machine base; a sensor arm bolts to its side.",
                 "mates": "Machine base (4x M8 on 100 x 60 mm), sensor arm (2x M10 in the side), cable harness through the end slot",
                 "quantity": 10, "material": "Aluminum 6061", "materialLocked": False, "envelope": [120, 80, 30],
                 "priorities": ["Cost", "Strength", "Lead time", "Weight", "Appearance"]}
write("bracket-settings.json", part="Bracket", brief=bracket_brief, intents=bracket_intents, shop=job_shop)
