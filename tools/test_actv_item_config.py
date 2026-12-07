import unittest
from pathlib import Path

from config_source import config_records, read_config


class ActvItemConfigTest(unittest.TestCase):
    def test_server_export_preserves_item_ids(self):
        path = Path(__file__).resolve().parents[1] / "ActvItemCfg.tsv"
        fields = read_config(path)
        column = fields["lowername"].index("id")
        ids = [int(row[column]) for row in fields["rows"] if any(row)]
        self.assertTrue(ids)
        self.assertEqual([record["id"] for record in config_records(fields)], ids)
        self.assertEqual(len(set(ids)), len(ids))


if __name__ == "__main__":
    unittest.main()
