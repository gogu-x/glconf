import unittest
from collections import defaultdict
from pathlib import Path

from config_source import config_records, read_config


def rows(name):
    return config_records(read_config(Path(__file__).resolve().parents[1] / f"{name}.tsv"))


class MultiRealmLootConfigTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.maps = rows("RealmMapCfg")
        cls.rules = rows("MultiRealmDropRuleCfg")
        cls.pools = rows("MultiRealmLootPoolCfg")
        cls.items = {r["id"]: r for r in rows("ItemCfg")}
        cls.equips = {r["id"]: r for r in rows("BattleEquipCfg")}
        cls.jades = {r["id"]: r for r in rows("SoulJadeCfg")}

    def test_ticket_item_exists(self):
        ticket = self.items.get(8001)
        self.assertIsNotNone(ticket, "ItemCfg 缺少 8001 多人秘境令")
        self.assertEqual(ticket["type"], 1)
        self.assertGreaterEqual(ticket["initial_count"], 0)
        by_realm = {m["realm_id"]: m for m in self.maps}
        for m in self.maps:
            costs = m["multi_entry_costs"]
            self.assertIsInstance(costs, list, f"{m['realm_id']} 的 multi_entry_costs 必须是 TypIDVal[] 列表")
            for entry in costs:
                self.assertEqual(entry.get("typ"), "item", f"{m['realm_id']} 消耗项 typ 必须为 item: {entry}")
                item_id = entry.get("id")
                self.assertIn(item_id, self.items, f"{m['realm_id']} 消耗道具不存在: {entry}")
                self.assertEqual(self.items[item_id]["type"], 1, f"{m['realm_id']} 消耗道具必须为普通可堆叠资源: {entry}")
                self.assertGreater(entry.get("val", 0), 0, f"{m['realm_id']} 消耗数量必须大于 0: {entry}")
        self.assertEqual(by_realm["bamboo"]["multi_entry_costs"], [], "第一个多人秘境 bamboo 应配置为空消耗 []（免费进入）")
        for realm_id, m in by_realm.items():
            if realm_id != "bamboo":
                self.assertTrue(m["multi_entry_costs"], f"{realm_id} 应配置非空的 TypIDVal[] 入场消耗")
            for col in ("monster_bonus_drops", "boss_bonus_drops"):
                drops = m[col]
                self.assertIsInstance(drops, list, f"{realm_id}.{col} 必须是 TypIDVal[] 列表")
                self.assertTrue(drops, f"{realm_id}.{col} 应配置普通秘境随机额外掉落")
                for entry in drops:
                    self.assertEqual(entry.get("typ"), "item", f"{realm_id}.{col} typ 必须为 item: {entry}")
                    self.assertIn(entry.get("id"), self.items, f"{realm_id}.{col} 道具不存在: {entry}")
                    self.assertGreater(entry.get("val", 0), 0, f"{realm_id}.{col} 数量必须大于 0: {entry}")
                    self.assertTrue(1 <= entry.get("pro", 0) <= 1000, f"{realm_id}.{col} 概率千分比必须在 1~1000: {entry}")

    def test_weekly_tasks_supply_tickets(self):
        tasks = rows("TaskCfg")
        weekly_tickets = 0
        for row in tasks:
            rewards = row["rewards"]
            self.assertTrue(rewards, f"TaskCfg {row['id']} 奖励不能为空")
            self.assertLessEqual(len(rewards), 4, f"TaskCfg {row['id']} 奖励项超过 UI 最大 4 格展示上限")
            for r in rewards:
                self.assertIn(r["id"], self.items, f"TaskCfg {row['id']} 引用不存在道具 {r['id']}")
                self.assertGreater(r["count"], 0)
                if row["category"] == 3 and r["id"] == 8001:
                    weekly_tickets += r["count"]
        self.assertEqual(weekly_tickets, 7, "周任务合计应稳定投放 7 张 8001 多人秘境令")

    def test_drop_rules_cover_all_realm_zones(self):
        self.assertTrue(self.rules)
        zones = {m["min_realm_id"] for m in self.maps}
        by_key = {}
        pool_map = defaultdict(list)
        for p in self.pools:
            pool_map[p["pool_id"]].append(p)

        for rule in self.rules:
            key = (rule["zone_min_realm"], rule["point_kind"])
            self.assertNotIn(key, by_key, f"重复的掉落规则: {key}")
            by_key[key] = rule
            self.assertIn(rule["point_kind"], {"monster", "boss"})
            if rule["base_kill_reward_id"] != 0:
                self.assertIn(rule["base_kill_reward_id"], self.items)
                self.assertGreater(rule["base_kill_reward_count"], 0)
            self.assertTrue(0 < rule["spawn_chance_permille"] <= 1000)
            self.assertGreater(rule["pity_spawn_max"], 0)
            weights = rule["tier_weights"]
            self.assertEqual(len(weights), 4)
            self.assertGreater(sum(weights), 0)
            self.assertTrue(all(w >= 0 for w in weights))
            self.assertTrue(0 <= rule["highlight_upgrade_permille"] <= 1000)
            self.assertGreater(rule["pity_gold_max"], 0)
            self.assertTrue(0 <= rule["crit_chance_permille"] <= 1000)
            for col in ("wood_main_pool_id", "jade_main_pool_id", "gold_main_pool_id", "divine_main_pool_id", "sub_pool_id"):
                pid = rule[col]
                self.assertIn(pid, pool_map, f"规则 {rule['id']} 引用的掉落池 {col}={pid} 不存在")
                self.assertTrue(pool_map[pid])

        for z in zones:
            self.assertIn((z, "monster"), by_key, f"大区 min_realm_id={z} 缺少 monster 掉落规则")
            self.assertIn((z, "boss"), by_key, f"大区 min_realm_id={z} 缺少 boss 掉落规则")
            self.assertEqual(by_key[(z, "boss")]["spawn_chance_permille"], 1000, "首领必须 100% 爆个人宝箱")

    def test_loot_pool_entries_valid(self):
        valid_categories = {"equip", "souljade", "sword_shard", "fabao_shard", "pill", "material"}
        seen_ids = set()
        for entry in self.pools:
            self.assertNotIn(entry["id"], seen_ids)
            seen_ids.add(entry["id"])
            self.assertGreater(entry["pool_id"], 0)
            self.assertIn(entry["item_id"], self.items)
            self.assertGreater(entry["min_count"], 0)
            self.assertGreaterEqual(entry["max_count"], entry["min_count"])
            self.assertGreater(entry["weight"], 0)
            self.assertIn(entry["category"], valid_categories)
            item = self.items[entry["item_id"]]
            if item["type"] == 2:
                self.assertIn(entry["item_id"], self.equips)
                self.assertEqual(entry["category"], "equip")
            elif item["type"] == 3:
                self.assertIn(entry["item_id"], self.jades)
                self.assertEqual(entry["category"], "souljade")


if __name__ == "__main__":
    unittest.main()
