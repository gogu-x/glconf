#!/usr/bin/env python3
"""一次性迁移：技能配置改为父表引用子表，等级成长展开为独立的技能档位。

改动：
- BattleSkillCfg 增加 skill_id、trigger_ids，删除 max_level；每个成长等级展开为一行。
- BattleSkillTriggerCfg 增加 condition_ids、effect_ids，删除 skill_id、effects_from_id。
- BattleSkillConditionCfg 删除 trigger_id。
- BattleSkillEffectCfg 删除 trigger_id、order，执行顺序改由 effect_ids 决定。
- SoulJadeCfg 增加 level_skill_ids，按魂玉等级列出技能档位编号。
- 删除 BattleSkillGrowthCfg，数值按 base + (level - 1) × step 计算后写入各档位。

新档位编号为原编号 × 100 + 等级，只要求在本表内唯一，没有其他含义。

用法：migrate_skill_levels.py <glconf 目录>
"""

from __future__ import annotations

import copy
import csv
import json
import sys
from pathlib import Path

HEADER_ROWS = 9  # 前缀、用途、类型、Go 名、BSON 名、参数、说明和两行空行


class Table:
    """按列名读写一张 TSV，保留表头格式。"""

    def __init__(self, path: Path):
        self.path = path
        with path.open(encoding="utf-8", newline="") as source:
            rows = list(csv.reader(source, delimiter="\t"))
        self.header = rows[:HEADER_ROWS]
        self.names = self.header[4]
        self.rows = [dict(zip(self.names, r)) for r in rows[HEADER_ROWS:] if r and r[0].strip()]

    def column(self, name: str) -> list[str]:
        """返回某一列的全部表头单元。"""
        i = self.names.index(name)
        return [h[i] if i < len(h) else "" for h in self.header]

    def drop(self, name: str) -> None:
        """删除一列。"""
        i = self.names.index(name)
        for h in self.header:
            if i < len(h):
                del h[i]
        self.names = self.header[4]
        for r in self.rows:
            r.pop(name, None)

    def insert(self, after: str, cells: list[str]) -> None:
        """在指定列之后插入一列，cells 依次为前缀、用途、类型、Go 名、BSON 名、参数和说明。"""
        i = self.names.index(after) + 1
        for h, cell in zip(self.header, cells + [""] * (HEADER_ROWS - len(cells))):
            while len(h) < i:
                h.append("")
            h.insert(i, cell)
        self.names = self.header[4]

    def write(self) -> None:
        """按当前列顺序写回文件，换行使用 LF。"""
        with self.path.open("w", encoding="utf-8", newline="") as out:
            w = csv.writer(out, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
            for h in self.header:
                w.writerow(h if any(h) else [])
            for r in self.rows:
                w.writerow([r.get(n, "") for n in self.names])


def ints(text: str) -> list[int]:
    """解析 JSON 整数数组。"""
    return json.loads(text) if text.strip() else []


def arr(values: list[int]) -> str:
    """输出与原表一致的紧凑数组写法。"""
    return "[" + ",".join(str(v) for v in values) + "]"


def key(*names: str):
    """按若干整数列排序。"""
    return lambda r: tuple(int(r[n] or 0) for n in names)


def main(root: Path) -> int:
    skills = Table(root / "BattleSkillCfg.tsv")
    triggers = Table(root / "BattleSkillTriggerCfg.tsv")
    conditions = Table(root / "BattleSkillConditionCfg.tsv")
    effects = Table(root / "BattleSkillEffectCfg.tsv")
    jades = Table(root / "SoulJadeCfg.tsv")
    growth = Table(root / "BattleSkillGrowthCfg.tsv")

    # 1. 子表引用关系转为父表列表，顺序沿用原索引的排序规则。
    by_trigger_cond: dict[str, list[dict]] = {}
    for c in conditions.rows:
        by_trigger_cond.setdefault(c["trigger_id"], []).append(c)
    by_trigger_eff: dict[str, list[dict]] = {}
    for e in effects.rows:
        by_trigger_eff.setdefault(e["trigger_id"], []).append(e)
    trig_by_id = {t["id"]: t for t in triggers.rows}
    for t in triggers.rows:
        t["condition_ids"] = arr([int(c["id"]) for c in sorted(by_trigger_cond.get(t["id"], []), key=key("group_id", "id"))])
        source = t["effects_from_id"] if int(t["effects_from_id"] or 0) else t["id"]
        if source != t["id"] and (trig_by_id[source]["skill_id"] != t["skill_id"] or by_trigger_eff.get(t["id"])):
            raise SystemExit(f"触发 {t['id']} 的复用效果无效")
        t["effect_ids"] = arr([int(e["id"]) for e in sorted(by_trigger_eff.get(source, []), key=key("order", "id"))])
    for s in skills.rows:
        own = sorted((t for t in triggers.rows if t["skill_id"] == s["id"]), key=key("priority", "id"))
        s["skill_id"] = s["id"]
        s["trigger_ids"] = arr([int(t["id"]) for t in own])

    # 2. 按等级展开成长。只复制数值变化的行，其余引用沿用一级。
    skill_by_id = {s["id"]: s for s in skills.rows}
    cond_by_id = {c["id"]: c for c in conditions.rows}
    eff_by_id = {e["id"]: e for e in effects.rows}
    level_ids: dict[str, list[int]] = {}
    new_skills, new_triggers, new_conditions, new_effects = [], [], [], []
    rules_by_skill: dict[str, list[dict]] = {}
    for g in growth.rows:
        rules_by_skill.setdefault(g["skill_id"], []).append(g)
    for sid, base_skill in skill_by_id.items():
        max_level = int(base_skill["max_level"] or 0)
        if max_level <= 1:
            continue
        rules = rules_by_skill.get(sid, [])
        ids = [int(sid)]
        previous = None
        for level in range(2, max_level + 1):
            skill = copy.deepcopy(base_skill)
            changed_cond: dict[str, dict] = {}
            changed_eff: dict[str, dict] = {}
            for g in rules:
                value = int(g["base"]) + (level - 1) * int(g["step"])
                field, target = g["field"], g["target_id"]
                if g["target_type"] == "skill":
                    if target != sid or field not in ("cooldown_ms", "initial_cooldown_ms") or int(skill[field]) != int(g["base"]):
                        raise SystemExit(f"技能 {sid} 成长 {g['id']} 无效")
                    skill[field] = str(value)
                    continue
                table, changed = (cond_by_id, changed_cond) if g["target_type"] == "condition" else (eff_by_id, changed_eff)
                row = changed.setdefault(target, copy.deepcopy(table[target]))
                if field.startswith("params."):
                    names = row["param_keys"].split(",")
                    params = ints(row["params"])
                    i = names.index(field.removeprefix("params."))
                    if params[i] != int(g["base"]):
                        raise SystemExit(f"效果 {target} 参数 {field} 一级值不符")
                    params[i] = value
                    row["params"] = arr(params)
                else:
                    if int(row[field]) != int(g["base"]):
                        raise SystemExit(f"{g['target_type']} {target} 字段 {field} 一级值不符")
                    row[field] = str(value)
            signature = (json.dumps(skill, sort_keys=True), json.dumps(changed_cond, sort_keys=True), json.dumps(changed_eff, sort_keys=True))
            if previous and previous[0] == signature:
                ids.append(previous[1])
                continue
            suffix = level
            for cid, row in changed_cond.items():
                row["id"] = str(int(cid) * 100 + suffix)
                new_conditions.append(row)
            for eid, row in changed_eff.items():
                row["id"] = str(int(eid) * 100 + suffix)
                new_effects.append(row)
            trigger_list = []
            for tid in ints(base_skill["trigger_ids"]):
                t = trig_by_id[str(tid)]
                conds, effs = ints(t["condition_ids"]), ints(t["effect_ids"])
                swapped_c = [int(changed_cond[str(c)]["id"]) if str(c) in changed_cond else c for c in conds]
                swapped_e = [int(changed_eff[str(e)]["id"]) if str(e) in changed_eff else e for e in effs]
                if swapped_c == conds and swapped_e == effs:
                    trigger_list.append(tid)
                    continue
                copy_t = copy.deepcopy(t)
                copy_t["id"] = str(tid * 100 + suffix)
                copy_t["condition_ids"], copy_t["effect_ids"] = arr(swapped_c), arr(swapped_e)
                new_triggers.append(copy_t)
                trigger_list.append(int(copy_t["id"]))
            skill["id"] = str(int(sid) * 100 + suffix)
            skill["trigger_ids"] = arr(trigger_list)
            new_skills.append(skill)
            ids.append(int(skill["id"]))
            previous = (signature, int(skill["id"]))
        level_ids[sid] = ids

    # 新行紧跟原技能的一级行，便于按技能查看。
    def merged(base: list[dict], extra: list[dict], owner) -> list[dict]:
        groups: dict[str, list[dict]] = {}
        for r in extra:
            groups.setdefault(owner(r), []).append(r)
        out = []
        for r in base:
            out.append(r)
            out.extend(groups.pop(r["id"], []))
        if groups:
            raise SystemExit(f"存在无法定位的新行 {list(groups)}")
        return out

    skills.rows = merged(skills.rows, new_skills, lambda r: str(int(r["id"]) // 100))
    triggers.rows = merged(triggers.rows, new_triggers, lambda r: str(int(r["id"]) // 100))
    conditions.rows = merged(conditions.rows, new_conditions, lambda r: str(int(r["id"]) // 100))
    effects.rows = merged(effects.rows, new_effects, lambda r: str(int(r["id"]) // 100))
    for table in (skills, triggers, conditions, effects):
        seen = [r["id"] for r in table.rows]
        if len(seen) != len(set(seen)):
            raise SystemExit(f"{table.path.name} 编号重复")

    # 3. 魂玉按等级引用技能档位。
    for j in jades.rows:
        innate = j["innate_effect_id"]
        j["level_skill_ids"] = arr(level_ids.get(innate, [int(innate)] if int(innate or 0) else []))

    # 4. 调整列。
    skills.insert("id", ["A_INT_skill_id", "cs", "int", "SkillID", "skill_id", "",
                         "技能编号，同一技能各等级档位相同，战斗联动、冷却和战报使用该编号"])
    skills.insert("display_source_ids", ["S_ARR_trigger_ids", "s", "int[]", "TriggerIDs", "trigger_ids", "",
                                         "按执行顺序引用的触发规则 BattleSkillTriggerCfg.id，可与其他档位共用"])
    skills.drop("max_level")
    triggers.drop("skill_id")
    triggers.drop("effects_from_id")
    triggers.insert("counter_type", ["S_ARR_condition_ids", "s", "int[]", "ConditionIDs", "condition_ids", "",
                                     "引用的条件 BattleSkillConditionCfg.id，按 group_id 分组，同组需连续"])
    triggers.insert("condition_ids", ["S_ARR_effect_ids", "s", "int[]", "EffectIDs", "effect_ids", "",
                                      "按执行顺序引用的效果 BattleSkillEffectCfg.id"])
    conditions.drop("trigger_id")
    effects.drop("trigger_id")
    effects.drop("order")
    jades.insert("innate_effect_id", ["A_ARR_level_skill_ids", "cs", "int[]", "LevelSkillIDs", "level_skill_ids", "",
                                      "第 N 个元素为魂玉 N 级使用的 BattleSkillCfg.id，数值不变的等级填相同编号"])
    i = jades.names.index("innate_effect_id")
    jades.header[6][i] = "本玉独有战斗被动的技能编号 BattleSkillCfg.skill_id，供展示使用，战斗按 level_skill_ids 取档位"

    for table in (skills, triggers, conditions, effects, jades):
        table.write()
    growth.path.unlink()
    print(f"skills +{len(new_skills)} triggers +{len(new_triggers)} conditions +{len(new_conditions)} effects +{len(new_effects)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
