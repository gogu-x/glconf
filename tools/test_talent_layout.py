import unittest
from pathlib import Path

from config_source import config_records, read_config


class TalentLayoutTest(unittest.TestCase):
    def test_each_path_stays_in_its_column_after_the_root(self):
        table = Path(__file__).resolve().parents[1] / "TalentNodeCfg.tsv"
        nodes = config_records(read_config(table))
        self.assertTrue(nodes)
        for branch in {n["branch_id"] for n in nodes}:
            group = [n for n in nodes if n["branch_id"] == branch]
            roots = [n["id"] for n in group if n["parent_id"] < 0]
            self.assertEqual(len(roots), 1)
            remaining = [n for n in group if n["parent_id"] >= 0]
            parents = set(roots)
            columns = {}
            while remaining:
                tier = sorted((n for n in remaining if n["parent_id"] in parents),
                              key=lambda n: (n["ui_index"], n["id"]))
                self.assertTrue(tier, f"流派 {branch} 存在无法从根节点到达的天赋")
                # 天赋页每境独立换行，末排两个居中位置分别对应左右两路。
                for start in range(0, len(tier), 3):
                    row = tier[start:start + 3]
                    slots = {1: (1,), 2: (0, 2), 3: (0, 1, 2)}[len(row)]
                    for node, column in zip(row, slots):
                        parent = node["parent_id"]
                        if parent != roots[0]:
                            self.assertEqual(column, columns[parent], node["name"])
                        columns[node["id"]] = column
                parents = {n["id"] for n in tier}
                remaining = [n for n in remaining if n["id"] not in parents]


if __name__ == "__main__":
    unittest.main()
