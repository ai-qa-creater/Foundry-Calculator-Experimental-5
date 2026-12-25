"""Build the Experimental 5 data set from the installed Steam game, without loading Unity."""
import argparse
import gettext
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
VERSION = "0.6.0.29665"
# Custom pictograms in the last row of the extended atlas, left to right.
NEW_ICONS = [
    "lifter", "blueprint_controller", "drone_transport_startpad_small",
    "drone_transport_targetpad_small", "train_track_power_connector",
    "plant_seed_cyan", "plant_seed_green", "plant_seed_pink", "plant_seed_red",
    "plant_seed_yellow", "plant_seed_orange", "plant_seed_purple", "plant_seed_blue",
    "plant_seed_white", "plant_seed_black", "trainSignal_simple",
]


def read_templates(root, kind, names=None):
    folder = root / "Templates" / kind
    paths = sorted(folder.glob("*.yaml")) if names is None else [
        folder / (name + ".yaml") for name in names
    ]
    records = {}
    for path in paths:
        doc = yaml.load(path.read_bytes(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        for key, row in doc[kind].items():
            if key in records or row["identifier"] != key:
                raise ValueError(f"Unexpected template ID in {path}")
            records[key] = row
    if not records:
        raise ValueError(f"Missing templates: {folder}")
    return records


def amounts(entries, elements):
    result = []
    for entry in entries + elements:
        amount = float(entry.get("amount", entry.get("amount_str")))
        amount *= float(entry.get("percentage_str", 1))
        result.append({"name": entry["identifier"], "amount": amount})
    return result


def net_growth(inputs, outputs):
    # Greenhouses reinvest one seed or biomass unit each cycle. The solver
    # and the factory target both need the same *net* expected output.
    for entry in inputs[:]:
        for product in outputs:
            if product["name"] == entry["name"]:
                product["amount"] -= entry["amount"]
                if product["amount"] <= 0:
                    raise ValueError(f"Non-positive yield: {product}")
                inputs.remove(entry)
                break


def build(game):
    installed = (game / "version.txt").read_text().strip()
    if installed != VERSION:
        raise ValueError(f"Expected {VERSION}, found {installed}. Review template changes first.")
    root = game / "foundry_Data" / "StreamingAssets"
    with (root / "locale/ru/LC_MESSAGES/foundry_templates-ru.mo").open("rb") as f:
        ru = gettext.GNUTranslations(f)

    def label(kind, key, name):
        translation_key = (kind + key + "_NAME").upper()
        localized = ru.gettext(translation_key)
        return {"en": name, "ru": localized if localized != translation_key else name}

    # Keep upstream grouping, tier rules, raw resource definitions and icon positions.
    data = json.loads((ROOT / "data/vanilla-0.6.0.26518.json").read_text())
    data["sprites"].update(hash="exp5", height=1600)
    old_items = data["items"]
    items = {}
    for kind in ("ItemTemplate", "ElementTemplate"):
        for key, row in read_templates(root, kind).items():
            icon = row["icon_identifier"]
            group = "_base_plantseeds" if "plant_seed_" in icon else "_base_buildable"
            if key == "_base_blueprint_controller":
                group = "_base_handhelds"
            item = old_items.get(key, {"name": key, "group": group, "order": "a"})
            item.update(
                localized_name=label(kind, key, row["name"]), icon_identifier=icon,
                type="fluid" if kind == "ElementTemplate" else "item",
                hidden=row.get("isHiddenItem", False), stack_size=row.get("stackSize", 0),
                fuel_value=row.get("burnable_fuelValueKJ_str") or 0,
                fuel_residual=row.get("burnable_residualItemTemplate_str", ""),
                fuel_category="chemical" if key in data["fuel"] else "",
            )
            if icon in NEW_ICONS:
                item.update(icon_col=NEW_ICONS.index(icon), icon_row=24)
            items[key] = item
    data["items"] = items
    # Crystals from the world are needed to bootstrap the sludge/briquette cycle.
    data["external_resources"] = ["_base_crystal_i"]
    # Tiers select competing plate, rod and steel recipes. Direct orders for
    # crushed ore, molten metal or slag still need their own production routes.
    for tier in data["tiers"]:
        for name in list(tier["recipes"]):
            if name.startswith(("_base_ore_", "_base_bfm_")):
                del tier["recipes"][name]

    recipes = {}
    for kind in ("CraftingRecipe", "BlastFurnaceModeTemplate"):
        for key, row in read_templates(root, kind).items():
            blast = kind == "BlastFurnaceModeTemplate"
            inputs = amounts(row["input_data"], row.get("inputElemental_data", []))
            if blast:
                outputs = amounts([], row["output_data_elemental"])
                categories = ["blast_furnace"]
            else:
                outputs = amounts(row["output_data"], row["outputElemental_data"])
                categories = [tag for tag in row["tags"] if tag != "character"]
            if "greenhouse" in categories:
                net_growth(inputs, outputs)
            for entry in inputs + outputs:
                item = items[entry["name"]]
                if "icon_col" not in item or entry["amount"] <= 0:
                    raise ValueError(f"Check {key}: {entry}")
            old = data["recipes"].get(key, {})
            icon = old if "icon_col" in old else items[outputs[0]["name"]]
            recipes[key] = {
                "name": key, "type": "recipe", "category": categories,
                "localized_name": label(kind, key, row["name"]),
                "icon_identifier": row["icon_identifier"],
                "icon_col": icon["icon_col"], "icon_row": icon["icon_row"],
                "energy_required": 1 if blast else row["timeMs"] / 1000,
                "ingredients": inputs, "results": outputs,
                "enabled": False, "order": "a", "subgroup": "all", "result": {},
            }
    data["recipes"] = recipes

    miner_ids = {"drone_miner_i": "_base_drone_miner_i",
                 "drone_miner_ii": "_base_drone_miner_ii", "pump_jack": "_base_pumpjack_i"}
    buildings = read_templates(root, "BuildableObjectTemplate",
                               [*data["machine"], *data["belts"], *miner_ids.values()])
    for key, machine in data["machine"].items():
        row = buildings[key]
        speed = (row["modularProducer_recipeTimeModifier_str"]
                 or row["autoProducer_recipeTimeModifier_str"] or row["producer_recipeTimeModifier_str"])
        machine.update(crafting_speed=float(speed), localized_name=items[key]["localized_name"],
                       energy_usage=float(row["energyConsumptionKW_str"] or 0) * 1000)
    for key, belt in data["belts"].items():
        belt["speed"] = buildings[key]["conveyor_speed_slotsPerTick"] * 80
    for name, key in miner_ids.items():
        row = buildings[key]
        if name == "pump_jack":
            rate = 60 * float(row["pumpjack_amountPerSec_str"])
        else:
            rate = 3600 / float(row["droneMiner_miningSpeed_str"])  # ticks per ore at 60 Hz
        data["miners"][name].update(mining_speed=rate, localized_name=items[key]["localized_name"],
                                    energy_usage=float(row["energyConsumptionKW_str"]) * 1000)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path, help="FOUNDRY directory containing version.txt")
    data = build(parser.parse_args().game)
    output = ROOT / f"data/vanilla-{VERSION}.json"
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    print(f"{output.name}: {len(data['recipes'])} recipes, {len(data['items'])} items and fluids")
