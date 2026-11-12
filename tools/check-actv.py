#!/usr/bin/env python3
"""只读校验任务抽奖与关联商店配置；不导入数据库，不执行玩法。"""
from pathlib import Path
import csv
import sys
from config_source import read_config, config_records

ROOT = Path(__file__).resolve().parents[1]
TABLES = ('ActvOnlineCfg', 'ActvTaskLotteryCfg', 'ActvItemCfg', 'ActvRewardCfg',
          'ActvTaskCfg', 'ActvLotteryPoolCfg', 'ActvLotteryRewardCfg',
          'ActvShopCfg', 'ActvShopGoodsCfg', 'BattleEquipCfg')

def check(root=ROOT):
    tables = {}
    for name in TABLES:
        path = root / (name + '.tsv')
        with path.open(encoding='utf-8-sig', newline='') as stream:
            lines = list(csv.reader(stream, delimiter='\t'))
        width = len(lines[0])
        assert all(len(row) == width for row in lines if any(row)), f'{name}: 列数不一致'
        records = config_records(read_config(path))
        assert len({r['id'] for r in records}) == len(records), f'{name}: 主键重复'
        for record in records:
            assert record['id'] > 0, f'{name}: 主键必须大于零'
            for key, value in record.items():
                if type(value) is int:
                    assert -(2**63) <= value < 2**63, f'{name}.{key}: 整数越界'
        tables[name] = {r['id']: r for r in records}

    def groups(name):
        result = {}
        for row in tables[name].values():
            result.setdefault(row['group_id'], []).append(row)
        return result

    items = tables['ActvItemCfg']
    rewards = groups('ActvRewardCfg')
    tasks = groups('ActvTaskCfg')
    draws = groups('ActvLotteryRewardCfg')
    goods = groups('ActvShopGoodsCfg')
    pools = tables['ActvLotteryPoolCfg']
    for row in items.values():
        assert row['scope'] == 1 and row['expire_policy'] == 1, '活动道具策略不支持'
    for row in tables['ActvRewardCfg'].values():
        assert row['count'] > 0 and row['group_id'] > 0, '奖励数量或组编号无效'
        assert row['reward_type'] in (1, 2), '奖励类型不支持'
        target = items if row['reward_type'] == 1 else tables['BattleEquipCfg']
        assert row['reward_id'] in target, f'奖励引用不存在: {row}'
    for row in tables['ActvTaskCfg'].values():
        assert row['goal_type'] in (1, 2, 3) and row['reset_type'] in (0, 1), '任务枚举无效'
        assert row['target'] > 0 and row['reward_group_id'] in rewards, '任务目标或奖励无效'
        params = row['goal_params']
        assert isinstance(params, list) and all(type(v) is int and v > 0 for v in params), '任务条件格式无效'
        assert len(params) == len(set(params)), '任务条件重复'
        if row['goal_type'] == 1:
            assert not params, '登录任务不接受条件参数'
        else:
            target = pools if row['goal_type'] == 2 else tables['ActvShopGoodsCfg']
            assert all(v in target for v in params), '任务条件引用不存在'
    for row in pools.values():
        counts = row['draw_counts']
        assert counts and all(type(v) is int and v > 0 for v in counts), '抽奖次数无效'
        assert len(set(counts)) == len(counts), '抽奖次数重复'
        assert row['cost_count'] > 0 and row['cost_item_id'] in items, '抽奖消耗无效'
        assert row['reward_group_id'] in draws and row['draw_mode'] == 1, '奖池或模式无效'
    for row in tables['ActvLotteryRewardCfg'].values():
        assert row['weight'] > 0 and row['reward_group_id'] in rewards, '抽奖奖励无效'
    for row in tables['ActvShopGoodsCfg'].values():
        assert row['cost_count'] > 0 and row['cost_item_id'] in items, '商品消耗无效'
        assert row['reward_group_id'] in rewards, '商品奖励不存在'
        assert row['limit'] >= 0 and row['limit_reset_type'] in (0, 1), '商品限购无效'
        assert row['limit'] > 0 or row['limit_reset_type'] == 0, '不限购不能配置每日重置'
    for row in tables['ActvShopCfg'].values():
        assert row['goods_group_id'] in goods and row['close_delay'] >= 0, '商店商品组或延长时间无效'
    linked = set()
    for row in tables['ActvTaskLotteryCfg'].values():
        assert row['task_group_id'] in tasks and row['lottery_pool_id'] in pools, '主活动任务组或奖池不存在'
        assert row['unclaimed_daily_policy'] == 1, '未领奖处理规则不支持'
        parents = [a for a in tables['ActvOnlineCfg'].values() if a['type'] == 7002 and a['content_id'] == row['id']]
        assert len(parents) == 1, '玩法配置必须归属唯一主活动配置'
        parent = parents[0]
        shop = tables['ActvOnlineCfg'][row['shop_actv_cfg_id']]
        assert shop['id'] not in linked, '商店不能被多个主活动关联'
        linked.add(shop['id'])
        assert shop['type'] == 7003 and shop['trigger_type'] == 5, '商店必须由父活动触发'
        assert shop['trigger_val'] == str(parent['id']) and not shop['reopen'], '商店关联关系不一致'
        assert not shop['duration'], '关联商店时间由父活动和 CloseDelay 决定'
        assert shop['content_id'] in tables['ActvShopCfg'], '商店玩法配置不存在'
        assert parent['trigger_type'] == 0, '个人主活动应由玩家初始化触发'
        assert not shop['available'] or parent['available'], '启用关联商店前必须启用父活动'
        pool = pools[row['lottery_pool_id']]
        shop_cfg = tables['ActvShopCfg'][shop['content_id']]
        entries = goods[shop_cfg['goods_group_id']]
        item_ids = [pool['cost_item_id']] + [g['cost_item_id'] for g in entries]
        reward_ids = [t['reward_group_id'] for t in tasks[row['task_group_id']]]
        reward_ids += [d['reward_group_id'] for d in draws[pool['reward_group_id']]]
        reward_ids += [g['reward_group_id'] for g in entries]
        item_ids += [r['reward_id'] for group in reward_ids for r in rewards[group] if r['reward_type'] == 1]
        assert all(items[i]['group_id'] == row['item_group_id'] for i in item_ids), '道具不能跨主活动组引用'
        for t in tasks[row['task_group_id']]:
            if t['goal_type'] == 2:
                assert all(p == pool['id'] for p in t['goal_params']), '任务引用其他活动奖池'
            if t['goal_type'] == 3:
                assert all(g in {x['id'] for x in entries} for g in t['goal_params']), '任务引用其他活动商店'
    assert linked == {r['id'] for r in tables['ActvOnlineCfg'].values() if r['type'] == 7003}, '存在无主商店'
    print('活动配置校验通过：任务、道具、奖励、奖池、关联商店及商品引用一致；个人主活动及商店关联一致。')

if __name__ == '__main__':
    try:
        check(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT)
    except (AssertionError, KeyError, ValueError, TypeError) as error:
        raise SystemExit(f'活动配置校验失败: {error}')
