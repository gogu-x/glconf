import unittest
from pathlib import Path

from config_source import config_records, read_config


class BattleStatusTimingTest(unittest.TestCase):
    def test_all_statuses_progress_while_idle(self):
        table = Path(__file__).resolve().parents[1] / "BattleStatusCfg.tsv"
        rows = config_records(read_config(table))
        self.assertTrue(rows)
        for row in rows:
            with self.subTest(status=row["id"]):
                self.assertEqual(row["duration_turns"], 0)
                self.assertGreater(row["duration_ms"], 0)
                if row["kind"] in (3, 4):  # 持续伤害、持续治疗
                    self.assertGreater(row["interval_ms"], 0)
                    self.assertLess(row["interval_ms"], row["duration_ms"])
                else:
                    self.assertEqual(row["interval_ms"], 0)


class MonsterSkillTest(unittest.TestCase):
    def test_monster_attacks_cannot_apply_stun(self):
        def load(name):
            table = Path(__file__).resolve().parents[1] / (name + ".tsv")
            return config_records(read_config(table))

        skills = {row["id"]: row for row in load("BattleSkillCfg")}
        stuns = {row["id"] for row in load("BattleStatusCfg") if row["kind"] == 1}
        for monster in load("BattleMonsterCfg"):
            carried = {monster["basic_skill_id"], *monster["active_skill_ids"]}
            with self.subTest(monster=monster["id"]):
                self.assertTrue(set(monster["ai_skill_sequence"]) <= carried)
                self.assertTrue(all(rule["id"] in carried for rule in monster["ai_cast_rules"]))
                for skill_id in carried:
                    for effect in skills[skill_id]["effects"]:
                        if effect["typ"] == "battle_status":
                            self.assertNotIn(effect["id"], stuns)


if __name__ == "__main__":
    unittest.main()
