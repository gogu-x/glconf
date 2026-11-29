import unittest
from pathlib import Path

from config_source import config_records, read_config


class TowerMonsterGroupTest(unittest.TestCase):
    def test_first_twenty_floors_keep_their_lead_monster(self):
        source = Path(__file__).resolve().parents[1] / "BattleMonsterGroupCfg.tsv"
        groups = {row["id"]: row["members"] for row in config_records(read_config(source))}
        for floor in range(1, 21):
            with self.subTest(floor=floor):
                self.assertEqual(
                    [(m["typ"], m["id"], m["val"]) for m in groups[floor]],
                    [("battle_monster", floor, 1)],
                )
        self.assertEqual([m["id"] for m in groups[21]], [21, 22, 23])


if __name__ == "__main__":
    unittest.main()
