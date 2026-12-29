"""Validate AlchemyPillCfg.tsv and its ItemCfg.tsv references without database access."""
from pathlib import Path
import re
import unittest

import config_source

GLCONF = Path(__file__).resolve().parents[1]
ATLAS_META = GLCONF.parent / "xxClient/Assets/Art/Resources/UI/Alchemy/AlchemyUIAtlas.png.meta"


class AlchemyConfigTest(unittest.TestCase):
    def test_alchemy_pill_cfg_and_item_references(self):
        items = {
            row["id"]: row
            for row in config_source.config_records(config_source.read_config(GLCONF / "ItemCfg.tsv"))
        }
        pills = config_source.config_records(config_source.read_config(GLCONF / "AlchemyPillCfg.tsv"))
        self.assertGreater(len(pills), 0, "AlchemyPillCfg.tsv must contain at least one pill recipe")

        atlas_slices = set()
        if ATLAS_META.is_file():
            atlas_slices = set(re.findall(r"^      name: (.+)$", ATLAS_META.read_text("utf-8"), re.M))

        seen_pills = set()
        seen_materials = set()
        for row in pills:
            pill_id = row["id"]
            mat_id = row["material_item_id"]
            self.assertNotIn(pill_id, seen_pills, f"duplicate pill id {pill_id}")
            seen_pills.add(pill_id)
            self.assertNotIn(mat_id, seen_materials, f"duplicate material_item_id {mat_id}")
            seen_materials.add(mat_id)

            self.assertIn(pill_id, items, f"pill id {pill_id} missing from ItemCfg.tsv")
            self.assertEqual(items[pill_id]["type"], 1, f"pill item {pill_id} must be normal item type=1")
            self.assertIn(mat_id, items, f"material id {mat_id} missing from ItemCfg.tsv")
            self.assertEqual(items[mat_id]["type"], 1, f"material item {mat_id} must be normal item type=1")

            self.assertTrue(row["name"].strip())
            self.assertTrue(row["icon_key"].strip())
            self.assertGreater(row["cultivation_gain"], 0)
            self.assertGreater(row["material_cost"], 0)
            self.assertGreater(row["pity_add"], 0)
            self.assertGreater(row["pity_max"], 0)

            rates = row["grade_rates"]
            self.assertEqual(len(rates), 6, f"pill {pill_id}: grade_rates must have 6 entries")
            self.assertTrue(all(v >= 0 for v in rates))
            self.assertEqual(sum(rates), 100, f"pill {pill_id}: grade_rates must sum to 100")
            self.assertGreater(rates[4] + rates[5], 0, f"pill {pill_id}: supreme+immortal rate must be > 0")

            mults = row["grade_effect_permille"]
            self.assertEqual(len(mults), 6, f"pill {pill_id}: grade_effect_permille must have 6 entries")
            self.assertTrue(all(v > 0 for v in mults))

            if atlas_slices:
                self.assertIn(row["icon_key"], atlas_slices, f"missing pill atlas slice {row['icon_key']}")
                mat_icon = items[mat_id]["icon_key"]
                self.assertIn(mat_icon, atlas_slices, f"missing material atlas slice {mat_icon}")


if __name__ == "__main__":
    unittest.main()
