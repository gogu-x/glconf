import unittest
from pathlib import Path

from config_source import config_records, read_config


def rows(name):
    return config_records(read_config(Path(__file__).resolve().parents[1] / f"{name}.tsv"))


class SoulJadeRefineConfigTest(unittest.TestCase):
    def test_buff_902_renamed_to_yuyun(self):
        buffs = {r["id"]: r for r in rows("BuffCfg")}
        self.assertIn(902, buffs)
        self.assertEqual(buffs[902]["name"], "玉蕴")
        self.assertNotEqual(buffs[902]["name"], "合道")

    def test_low_new_affix_rates_and_yuyun_weights(self):
        levels = rows("SoulJadeLevelCfg")
        self.assertTrue(levels)
        for row in levels:
            lvl = row["id"]
            allowed = row["allowed_attributes"]
            rates = row["new_affix_rates"]
            weights = row["attribute_weights"]
            if row["affix_count"] == 1:
                self.assertEqual(rates, [], f"等级 {lvl} 仅 1 词条上限，new_affix_rates 应为空")
            else:
                self.assertEqual(
                    len(rates),
                    row["affix_count"] - 1,
                    f"等级 {lvl} new_affix_rates 长度应为 affix_count-1",
                )
                self.assertTrue(all(0 < r <= 100 for r in rates), f"等级 {lvl} 开新词条概率应保持低位: {rates}")
                for a, b in zip(rates, rates[1:]):
                    self.assertGreater(a, b, f"等级 {lvl} 词条越多开新词条概率应越低: {rates}")

            by_id = {w["id"]: w for w in weights}
            self.assertEqual(set(by_id), set(allowed), f"等级 {lvl} attribute_weights 应完整覆盖 allowed_attributes")
            for w in weights:
                self.assertEqual(w["typ"], "buff")
                self.assertGreater(w["val"], 0)
                self.assertGreaterEqual(w["pro"], 0)

            yuyun = by_id[902]
            normal_min = min(by_id[a]["val"] for a in allowed if a != 902)
            self.assertLessEqual(yuyun["val"] * 10, normal_min, f"等级 {lvl} 玉蕴重置权重应远低于普通属性")
            self.assertTrue(0 < yuyun["pro"] < yuyun["val"], f"等级 {lvl} 玉蕴开新词条权重应低于重置权重")


if __name__ == "__main__":
    unittest.main()
