import unittest
from collections import Counter, defaultdict
from pathlib import Path

from config_source import config_records, read_config


def rows(name):
    return config_records(read_config(Path(__file__).resolve().parents[1] / f"{name}.tsv"))


def near(point, x, y, radius):
    return (point["x"] - x) ** 2 + (point["y"] - y) ** 2 <= radius ** 2


class RealmMapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.maps = rows("RealmMapCfg")
        cls.layouts = defaultdict(list)
        for point in rows("RealmPointCfg"):
            cls.layouts[point["layout_id"]].append(point)

    def test_entry_requirements(self):
        entries = {m["realm_id"]: m for m in self.maps}
        levels = {r["id"] for r in rows("CultivationRealmCfg")}
        self.assertTrue(entries)
        self.assertEqual(len(entries), len(self.maps))
        self.assertEqual(len({m["id"] for m in self.maps}), len(self.maps))
        self.assertEqual({m["layout_id"] for m in self.maps}, set(self.layouts))
        for name, entry in entries.items():
            with self.subTest(entry=name):
                self.assertRegex(name, r"^[a-zA-Z0-9_-]+$")
                self.assertIn(entry["min_realm_id"], levels | {0})
                visited = {name}
                while required := entry["require_boss_realm_id"]:
                    self.assertNotIn(required, visited, "前置首领形成循环")
                    visited.add(required)
                    entry = entries[required]
                    self.assertTrue(any(p["kind"] == "boss" for p in self.layouts[entry["layout_id"]]))

    def test_gated_realms_match_monster_realm_floor(self):
        groups = {r["id"]: r["members"] for r in rows("BattleMonsterGroupCfg")}
        monsters = {r["id"]: r for r in rows("BattleMonsterCfg")}
        for entry in self.maps:
            gated = bool(entry["require_boss_realm_id"] or entry["min_realm_id"])
            if not gated:
                continue
            mob_realms = [
                monsters[m["id"]]["cultivation_realm_id"]
                for p in self.layouts[entry["layout_id"]]
                if p["kind"] != "chest"
                for m in groups[p["monster_group_id"]]
            ]
            with self.subTest(entry=entry["realm_id"]):
                self.assertGreaterEqual(
                    entry["min_realm_id"],
                    min(mob_realms) - 1,
                    f"{entry['realm_id']} 门槛境界 {entry['min_realm_id']} 远低于图内最低怪物境界 {min(mob_realms)}",
                )

    def test_point_references(self):
        groups = {r["id"]: r["members"] for r in rows("BattleMonsterGroupCfg")}
        monsters = {r["id"] for r in rows("BattleMonsterCfg")}
        ids = set()
        for layout, points in self.layouts.items():
            self.assertGreater(layout, 0)
            self.assertEqual(len(points), len({p["point_id"] for p in points}))
            self.assertEqual(len(points), len({(p["x"], p["y"]) for p in points}))
            for p in points:
                with self.subTest(layout=layout, point=p["point_id"]):
                    self.assertNotIn(p["id"], ids)
                    ids.add(p["id"])
                    self.assertGreater(p["point_id"], 0)
                    self.assertTrue(p["name"].strip())
                    self.assertTrue(0 <= p["x"] <= 1024 and 0 <= p["y"] <= 1024)
                    if p["kind"] == "chest":
                        self.assertEqual(p["monster_group_id"], 0)
                        continue
                    self.assertIn(p["kind"], {"monster", "boss"})
                    members = groups[p["monster_group_id"]]
                    self.assertEqual(sum(m["val"] == 1 for m in members), 1)
                    for member in members:
                        self.assertEqual(member["typ"], "battle_monster")
                        self.assertIn(member["id"], monsters)

    def test_point_rewards(self):
        item_types = {r["id"]: r["type"] for r in rows("ItemCfg")}
        instances = {
            2: {r["id"] for r in rows("BattleEquipCfg")},
            3: {r["id"] for r in rows("SoulJadeCfg")},
        }
        for layout, points in self.layouts.items():
            for point in points:
                with self.subTest(layout=layout, point=point["point_id"]):
                    item_id, count = point["reward_id"], point["count"]
                    self.assertGreater(item_id, 0)
                    self.assertIn(item_id, item_types)
                    self.assertGreater(count, 0)
                    self.assertLessEqual(count, 2**63 - 1)
                    kind = item_types[item_id]
                    if kind != 1:
                        self.assertIn(kind, instances)
                        self.assertIn(item_id, instances[kind])
                        self.assertLessEqual(count, 10_000)  # Game 的 assets.MaxRewardInstances

    def test_soul_jade_first_win_distribution(self):
        rarity = {r["id"]: r["rarity"] for r in rows("ItemCfg") if r["type"] == 3}
        self.assertEqual(Counter(rarity.values()), {"极品": 39, "神品": 41})
        self.assertEqual({r["id"] for r in rows("SoulJadeCfg")}, set(rarity))
        extreme_drops = Counter()
        divine_drops = Counter()
        gates = Counter()
        # 首胜记录按入口保存：前期怪点与各图宝箱大量投放极品魂玉供配装与洗练，41 种神品魂玉全服唯一孤品且仅由中高难战斗/首领产出。
        for entry in self.maps:
            with self.subTest(entry=entry["realm_id"]):
                gated = bool(entry["require_boss_realm_id"] or entry["min_realm_id"])
                gates[gated] += 1
                points = self.layouts[entry["layout_id"]]
                self.assertEqual({p["point_id"] for p in points if p["kind"] == "boss"}, {26})
                combat_jade_ids = []
                chest_jade_boxes = 0
                map_divine_count = 0
                for point in points:
                    rid = point["reward_id"]
                    if rid not in rarity:
                        continue
                    qual = rarity[rid]
                    if point["kind"] == "chest":
                        # 宝箱只投放低/中阶（极品）魂玉作为洗练材料，不投放稀有神品。
                        self.assertEqual(qual, "极品")
                        self.assertIn(point["count"], (1, 2))
                        chest_jade_boxes += 1
                        extreme_drops[rid] += point["count"]
                    else:
                        self.assertEqual(point["count"], 1)
                        combat_jade_ids.append(rid)
                        if qual == "神品":
                            map_divine_count += 1
                            divine_drops[rid] += 1
                        else:
                            extreme_drops[rid] += 1
                self.assertEqual(len(combat_jade_ids), len(set(combat_jade_ids)))
                self.assertIn(chest_jade_boxes, (4, 5))
                if not gated:
                    self.assertLessEqual(map_divine_count, 1)
                else:
                    self.assertGreaterEqual(map_divine_count, 2)
                    boss = next(p for p in points if p["kind"] == "boss")
                    self.assertEqual(rarity[boss["reward_id"]], "神品")
        self.assertEqual(gates, {False: 14, True: 10})
        # 41 种神品魂玉全部覆盖，且每种在全服 24 张地图中仅投放 1 枚孤品。
        self.assertEqual(set(divine_drops), {i for i, q in rarity.items() if q == "神品"})
        self.assertEqual(set(divine_drops.values()), {1})
        # 39 种极品魂玉全部覆盖，且每种至少投放 4 枚以上供前期配装与洗练消耗。
        self.assertEqual(set(extreme_drops), {i for i, q in rarity.items() if q == "极品"})
        for item_id, cnt in extreme_drops.items():
            with self.subTest(item_id=item_id):
                self.assertGreaterEqual(cnt, 4)

    def test_non_jade_reward_totals(self):
        jades = {r["id"] for r in rows("SoulJadeCfg")}
        for entry in self.maps:
            with self.subTest(entry=entry["realm_id"]):
                first_wins = Counter()
                chests = Counter()
                for point in self.layouts[entry["layout_id"]]:
                    if point["reward_id"] not in jades:
                        rewards = chests if point["kind"] == "chest" else first_wins
                        rewards[point["reward_id"]] += point["count"]
                # 每张图保留固定修炼丹药投放，玉髓随地图难度梯度递增。
                self.assertEqual(first_wins[3001], 2)
                self.assertEqual(first_wins[3002], 2)
                self.assertGreaterEqual(first_wins[2001], 400)
                self.assertEqual(chests[3001], 2)
                self.assertEqual(chests[3002], 2)
                self.assertEqual(chests[3003], 1)
                self.assertGreaterEqual(chests[2001], 90)

    def test_hidden_boss_and_all_rewards_are_reachable(self):
        for entry in self.maps:
            with self.subTest(entry=entry["realm_id"]):
                x, y = entry["center_x"], entry["center_y"]
                self.assertTrue(0 <= x <= 1024 and 0 <= y <= 1024)
                self.assertGreater(min(entry[k] for k in ("initial_radius", "reveal_radius", "chest_radius")), 0)
                points = self.layouts[entry["layout_id"]]
                enemies = [p for p in points if p["kind"] != "chest"]
                frontier = [p for p in enemies if near(p, x, y, entry["initial_radius"])]
                self.assertTrue(frontier)
                self.assertTrue(any(p["kind"] == "boss" for p in enemies))
                self.assertFalse(any(p["kind"] == "boss" for p in frontier))
                # 只有击杀能扩展视野。宝箱不能用作下一轮的起点。
                seen = set()
                while frontier:
                    source = frontier.pop()
                    if source["point_id"] in seen:
                        continue
                    seen.add(source["point_id"])
                    for p in points:
                        if p["point_id"] in seen:
                            continue
                        chest = p["kind"] == "chest"
                        radius = entry["chest_radius" if chest else "reveal_radius"]
                        if near(p, source["x"], source["y"], radius):
                            if chest:
                                seen.add(p["point_id"])
                            else:
                                frontier.append(p)
                self.assertEqual({p["point_id"] for p in points}, seen)


if __name__ == "__main__":
    unittest.main()
