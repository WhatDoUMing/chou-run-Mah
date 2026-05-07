# -*- coding: utf-8 -*-
import sys
sys.path.insert(0, r'D:\周润麻')
from mahjong_core import MahjongGame
from strategy_engine import StrategyEngine

g = MahjongGame()
g.deal()
e = StrategyEngine(g)
p0 = g.players_tiles[0]
print('p0 tiles after deal:', len(p0))

# 摸到13
while len(p0) < 13:
    d = g.draw_for(0)
    if d is None: break

# 摸14
drawn = g.draw_for(0)
p0_now = g.players_tiles[0]
print('drawn:', drawn, 'p0 now:', len(p0_now), 'tiles:', p0_now)

# 计算向听
shanten = e.get_shanten(p0_now)
print('shanten:', shanten)

# 评估
ops = e.evaluate_all_discards(p0_now)
print('options count:', len(ops))
if ops:
    print('top:', ops[0])
    print('can win check:', e.can_win(p0_now))

# 测试保存一条记录
import json
from ai_trainer import build_features
feat = build_features(p0_now, [], shanten, 1, 0).tolist()
print('feature len:', len(feat))
record = {'features': feat, 'discard': ops[0]['tile'], 'won': False, 'shanten_before': shanten, 'shanten_after': shanten}
with open(r'D:\周润麻\data\discard_records.jsonl', 'w', encoding='utf-8') as f:
    f.write(json.dumps(record, ensure_ascii=False) + '\n')
print('OK wrote one record')