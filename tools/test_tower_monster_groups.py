import unittest
from pathlib import Path

from config_source import config_records, read_config


def load_table(name):
    return config_records(read_config(Path(__file__).resolve().parents[1] / (name + ".tsv")))


class TowerMonsterGroupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = {row["id"]: row["members"] for row in load_table("BattleMonsterGroupCfg")}
        cls.monsters = {row["id"]: row for row in load_table("BattleMonsterCfg")}

    def test_group_size_ramps_up_without_long_uniform_blocks(self):
        sizes = [len(self.groups[f]) for f in range(1, 101)]
        self.assertEqual(sizes[0], 1)
        for floor, (before, after) in enumerate(zip(sizes, sizes[1:]), start=2):
            self.assertLessEqual(abs(after - before), 1, f"floor {floor}")
        for start in range(0, 100, 10):
            self.assertGreater(len(set(sizes[start:start + 10])), 1)
        self.assertLess(sum(sizes[:20]), sum(sizes[40:60]))
        self.assertLess(sum(sizes[40:60]), sum(sizes[80:]))

    def test_groups_use_the_current_realm_and_stagger_attacks(self):
        self.assertTrue(set(range(1, 101)) <= self.groups.keys())
        for floor in range(1, 101):
            with self.subTest(floor=floor):
                members = self.groups[floor]
                ids = [m["id"] for m in members]
                self.assertIn(len(ids), (1, 2, 3))
                self.assertEqual(ids[0], floor)
                self.assertEqual(len(ids), len(set(ids)))
                self.assertEqual([m["val"] for m in members], list(range(1, len(ids) + 1)))
                self.assertTrue(all(m["typ"] == "battle_monster" for m in members))
                mobs = [self.monsters[i] for i in ids]
                self.assertEqual({m["cultivation_realm_id"] for m in mobs}, {(floor - 1) // 5 + 1})
                for helper in mobs[1:]:
                    self.assertLess(helper["max_hp"], mobs[0]["max_hp"])
                    self.assertLess(helper["attack"], mobs[0]["attack"])
                delays = sorted(m["ai_first_delay_ms"] for m in mobs)
                self.assertGreater(delays[0], 0)
                for earlier, later in zip(delays, delays[1:]):
                    self.assertGreaterEqual(later - earlier, 200)

    def test_reinforcements_do_not_multiply_team_health(self):
        def total_hp(floor):
            return sum(self.monsters[m["id"]]["max_hp"] for m in self.groups[floor])

        for floor in range(2, 101):
            if len(self.groups[floor]) > len(self.groups[floor - 1]):
                self.assertLessEqual(total_hp(floor), total_hp(floor - 1) * 1.15, f"floor {floor}")

    def test_every_fifth_floor_has_a_guardable_leader(self):
        # 服务端只为这五档重击提供举刀预警和格挡反击。
        heavy_strikes = {3, 23, 43, 63, 83}
        for floor in range(5, 101, 5):
            with self.subTest(floor=floor):
                monster = self.monsters[self.groups[floor][0]["id"]]
                self.assertTrue(heavy_strikes.intersection(monster["active_skill_ids"]))

    def test_active_skills_are_reachable_by_the_selected_policy(self):
        for monster in self.monsters.values():
            with self.subTest(monster=monster["id"]):
                # 有条件规则时机器人不会再回退到轮转序列。
                rules = monster["ai_cast_rules"]
                if rules:
                    self.assertTrue(any(r["typ"] != "enemy_count" or r["val"] == 1 for r in rules))
                    used = {rule["id"] for rule in rules}
                else:
                    used = set(monster["ai_skill_sequence"])
                self.assertEqual(used - {monster["basic_skill_id"]}, set(monster["active_skill_ids"]))

    def test_monster_offense_and_defense_avoid_subtractive_cliffs(self):
        # 减法公式 max(1, attack - defense) 下，开局怪必须能稳定破开新手防御（默认剑+法宝+凡品装约 103 防），
        # 且全部怪物的防攻比需保持在合理区间，避免高阶怪防御贴近攻击导致同境/轻养角色打成 1 点保底伤害。
        self.assertGreaterEqual(self.monsters[1]["attack"], 150)
        for monster in self.monsters.values():
            with self.subTest(monster=monster["id"]):
                self.assertGreater(monster["attack"], 0)
                self.assertLessEqual(
                    monster["defense"] / monster["attack"],
                    0.45,
                    f"monster {monster['id']} defense/attack ratio too high: {monster['defense']}/{monster['attack']}",
                )
        # 秘境普通怪组（201..300）统一为单怪，且 4001..4100 血量严格递增并与对应层总血量对齐。
        prev_hp = 0
        for floor in range(1, 101):
            realm_group = self.groups[200 + floor]
            self.assertEqual(len(realm_group), 1, f"realm normal group {200 + floor} must be solo")
            solo_id = realm_group[0]["id"]
            self.assertEqual(solo_id, 4000 + floor)
            solo_hp = self.monsters[solo_id]["max_hp"]
            tower_hp = sum(self.monsters[m["id"]]["max_hp"] for m in self.groups[floor])
            self.assertEqual(solo_hp, tower_hp, f"solo monster {solo_id} HP must match tower floor {floor} total HP")
            self.assertGreater(solo_hp, prev_hp, f"solo monster {solo_id} HP must strictly increase")
            prev_hp = solo_hp
        # 秘境首领怪组（301..312）统一为 2~3 只多人怪，且与基础首领（101..112）数值一致。
        for boss_idx in range(1, 13):
            boss_group = self.groups[300 + boss_idx]
            self.assertIn(len(boss_group), (2, 3), f"realm boss group {300 + boss_idx} must have 2-3 monsters")
        # 秘境首领/随从克隆（4101+、5007+、6037+）与天梯克隆（3101..3139）需与基础表数值严格一致。
        for mid, monster in self.monsters.items():
            if 4001 <= mid <= 4100:
                continue
            base_id = mid - 4000 if mid >= 4101 else (mid - 100 if 3101 <= mid <= 3139 else None)
            if base_id is None:
                continue
            base = self.monsters[base_id]
            for field in ("max_hp", "attack", "defense", "speed"):
                self.assertEqual(monster[field], base[field], f"clone {mid} mismatch base {base_id} on {field}")


if __name__ == "__main__":
    unittest.main()
