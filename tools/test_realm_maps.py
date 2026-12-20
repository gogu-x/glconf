import unittest
from collections import defaultdict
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
