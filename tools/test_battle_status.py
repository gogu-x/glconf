import unittest
from pathlib import Path

from config_source import config_records, read_config

EVENT_BASIC_COMMAND, EVENT_ACTIVE_COMMAND = 1, 2
EFFECT_STATUS = 3
CONDITION_HAS_STATUS, CONDITION_COUNTER, CONDITION_COUNT, CONDITION_SLOWED = 57, 61, 62, 97
SCOPE_TRIGGER, SCOPE_COUNTER = 0, 1


def load(name):
    table = Path(__file__).resolve().parents[1] / (name + ".tsv")
    return config_records(read_config(table))


def trigger_conditions(trigger_id):
    """按触发规则的 condition_ids 顺序取出它引用的条件行。"""
    trigger = next(r for r in load("BattleSkillTriggerCfg") if r["id"] == trigger_id)
    conditions = {r["id"]: r for r in load("BattleSkillConditionCfg")}
    return trigger, [conditions[cid] for cid in trigger["condition_ids"]]


class BattleStatusTimingTest(unittest.TestCase):
    def test_all_statuses_progress_while_idle(self):
        rows = load("BattleStatusCfg")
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


class SkillConditionTest(unittest.TestCase):
    def test_shatter_accepts_any_one_debuff(self):
        # 碎冰只要求眩晕、沉默、减速其中之一，合并任意两个组都会改变触发条件。
        _, rows = trigger_conditions(10040)
        self.assertEqual(len({r["group_id"] for r in rows}), 3)
        self.assertTrue(all(r["scope"] == SCOPE_TRIGGER and not r["negate"] for r in rows))
        self.assertCountEqual([(r["condition_type"], r["ref_id"]) for r in rows], [
            (CONDITION_HAS_STATUS, 1), (CONDITION_HAS_STATUS, 2), (CONDITION_SLOWED, 0),
        ])

    def test_break_line_counterattack_triggers_without_advancing_combo(self):
        # 破阵反击可直接触发，只有非反击才参与同一目标的四连击计数。
        trigger, rows = trigger_conditions(11010)
        self.assertEqual(trigger["counter_type"], 2)
        filters = [r for r in rows if r["scope"] == SCOPE_COUNTER]
        checks = [r for r in rows if r["scope"] == SCOPE_TRIGGER]
        self.assertEqual([(r["condition_type"], r["negate"]) for r in filters], [(CONDITION_COUNTER, 1)])
        self.assertEqual(len({r["group_id"] for r in checks}), 2)
        self.assertCountEqual([(r["condition_type"], r["negate"], r["compare"], r["value"]) for r in checks], [
            (CONDITION_COUNTER, 0, 0, 0), (CONDITION_COUNT, 0, 4, 4),
        ])


class MonsterSkillTest(unittest.TestCase):
    def test_monster_attacks_cannot_apply_stun(self):
        skills = {row["id"]: row for row in load("BattleSkillCfg")}
        triggers = {row["id"]: row for row in load("BattleSkillTriggerCfg")}
        effects = {}
        for row in load("BattleSkillEffectCfg"):
            self.assertIs(type(row["effect_type"]), int, f"技能效果 {row['id']} 需要使用枚举编号")
            effects[row["id"]] = row
        stuns = {row["id"] for row in load("BattleStatusCfg") if row["kind"] == 1}
        for monster in load("BattleMonsterCfg"):
            carried = {monster["basic_skill_id"], *monster["active_skill_ids"]}
            with self.subTest(monster=monster["id"]):
                self.assertTrue(set(monster["ai_skill_sequence"]) <= carried)
                self.assertTrue(all(rule["id"] in carried for rule in monster["ai_cast_rules"]))
                for skill_id in carried:
                    (trigger_id,) = skills[skill_id]["trigger_ids"]
                    trigger = triggers[trigger_id]
                    self.assertIn(trigger["event_type"], (EVENT_BASIC_COMMAND, EVENT_ACTIVE_COMMAND))
                    self.assertEqual(skills[skill_id]["cast_rule"],
                                     "basic" if skill_id == monster["basic_skill_id"] else "active")
                    for effect in (effects[eid] for eid in trigger["effect_ids"]):
                        if effect["effect_type"] == EFFECT_STATUS:
                            self.assertNotIn(effect["status_id"], stuns)


if __name__ == "__main__":
    unittest.main()
