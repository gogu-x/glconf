#!/usr/bin/env python3
"""一次性迁移：把按技能命名的效果改为通用效果，作用对象写入 target_rule，参数改为通用参数名。

用法：migrate_generic_effects.py <glconf 目录>
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

HEADER_ROWS = 9
TARGET_CURRENT, TARGET_ALLY_LOWEST, TARGET_SELF = 0, 3, 4

# 旧效果编号 → (新效果编号, 目标规则, 原参数名, 新参数名与取值函数, 参数说明)
MAPPING = {
    57: (85, TARGET_CURRENT, "attack,duration_ms", lambda p: [-p["attack"], p["duration_ms"]], "value,duration_ms", "攻击增减,持续毫秒"),  # 封穴
    44: (86, TARGET_CURRENT, "defense,duration_ms", lambda p: [p["defense"], p["duration_ms"]], "value,duration_ms", "防御增减,持续毫秒"),  # 龙鳞
    76: (86, TARGET_ALLY_LOWEST, "defense,duration_ms", lambda p: [p["defense"], p["duration_ms"]], "value,duration_ms", "防御增减,持续毫秒"),  # 雷衣
    81: (88, TARGET_CURRENT, "coefficient", lambda p: [p["coefficient"], 1], "coefficient,crit", "攻防差千分比,可暴击"),  # 余烬
    80: (88, TARGET_CURRENT, "coefficient", lambda p: [p["coefficient"], 1], "coefficient,crit", "攻防差千分比,可暴击"),  # 追命
    78: (88, TARGET_CURRENT, "coefficient", lambda p: [p["coefficient"], 1], "coefficient,crit", "攻防差千分比,可暴击"),  # 趁隙
    60: (88, TARGET_CURRENT, "coefficient", lambda p: [p["coefficient"], 1], "coefficient,crit", "攻防差千分比,可暴击"),  # 归月
    43: (88, TARGET_CURRENT, "coefficient", lambda p: [p["coefficient"], 0], "coefficient,crit", "攻防差千分比,不暴击"),  # 剑影
    64: (89, TARGET_CURRENT, "duration_ms,heal_ratio", lambda p: [p["heal_ratio"], p["duration_ms"]], "value,duration_ms", "受疗加成千分比,持续毫秒"),  # 清商
    72: (90, TARGET_SELF, "duration_ms,bonus_ratio", lambda p: [p["bonus_ratio"], p["duration_ms"]], "value,duration_ms", "普攻增伤千分比,持续毫秒"),  # 借势
    50: (91, TARGET_CURRENT, "duration_ms,reduction_ratio", lambda p: [p["reduction_ratio"], p["duration_ms"]], "value,duration_ms", "减伤千分比,持续毫秒"),  # 护元
    62: (92, TARGET_SELF, "duration_ms", lambda p: [p["duration_ms"]], "duration_ms", "持续毫秒"),  # 避尘
}


def main(root: Path) -> int:
    path = root / "BattleSkillEffectCfg.tsv"
    with path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.reader(source, delimiter="\t"))
    names = rows[4]
    col = {n: names.index(n) for n in ("effect_type", "target_rule", "param_keys", "param_notes", "params")}
    changed = 0
    for row in rows[HEADER_ROWS:]:
        if not row or not row[0].strip():
            continue
        old = int(row[col["effect_type"]])
        if old not in MAPPING:
            continue
        new, target, keys, convert, new_keys, notes = MAPPING[old]
        if row[col["param_keys"]] != keys or int(row[col["target_rule"]] or 0) != 0:
            raise SystemExit(f"效果 {row[0]} 的参数布局或目标规则与预期不符")
        params = dict(zip(keys.split(","), json.loads(row[col["params"]])))
        row[col["effect_type"]] = str(new)
        row[col["target_rule"]] = str(target)
        row[col["param_keys"]] = new_keys
        row[col["param_notes"]] = notes
        row[col["params"]] = "[" + ",".join(str(v) for v in convert(params)) + "]"
        changed += 1
    with path.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        for row in rows:
            writer.writerow(row)
    print(f"effects changed {changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
