# -*- coding: utf-8 -*-
"""
周润麻 - 核心麻将逻辑 (136张标准牌)
万子1-9，筒子11-19，条子21-29，风牌31-34，箭牌35-37
"""

import random
from typing import List, Tuple, Optional, Dict
from collections import Counter

# ====================== 牌定义 ======================
TILE_NAMES = {
    1:'一万',2:'二万',3:'三万',4:'四万',5:'五万',6:'六万',7:'七万',8:'八万',9:'九万',
    11:'一筒',12:'二筒',13:'三筒',14:'四筒',15:'五筒',16:'六筒',17:'七筒',18:'八筒',19:'九筒',
    21:'一条',22:'二条',23:'三条',24:'四条',25:'五条',26:'六条',27:'七条',28:'八条',29:'九条',
    31:'东风',32:'南风',33:'西风',34:'北风',
    35:'红中',36:'发财',37:'白板',
}

# 连续索引 0-33 用于向听计算
TILE_TO_IDX = {}
IDX_TO_TILE = {}
_idx = 0
for t in range(1, 10): TILE_TO_IDX[t] = _idx; IDX_TO_TILE[_idx] = t; _idx += 1
for t in range(11, 20): TILE_TO_IDX[t] = _idx; IDX_TO_TILE[_idx] = t; _idx += 1
for t in range(21, 30): TILE_TO_IDX[t] = _idx; IDX_TO_TILE[_idx] = t; _idx += 1
for t in range(31, 38): TILE_TO_IDX[t] = _idx; IDX_TO_TILE[_idx] = t; _idx += 1

def tile_suit(tile: int) -> int:
    """0=万, 1=筒, 2=条, 3=字牌"""
    if 1 <= tile <= 9: return 0
    if 11 <= tile <= 19: return 1
    if 21 <= tile <= 29: return 2
    return 3

def tile_digit(tile: int) -> int:
    """数字牌返回1-9，字牌返回0"""
    s = tile_suit(tile)
    if s == 0: return tile
    if s == 1: return tile - 10
    if s == 2: return tile - 20
    return 0

def is_numbered(tile: int) -> bool:
    return tile_suit(tile) < 3

# 136张牌墙 (排除10,20,30无效编号)
ALL_TILES = [t for t in range(1, 38) if t not in [10, 20, 30] for _ in range(4)]

# ====================== 向听数计算 ======================
from functools import lru_cache

@lru_cache(maxsize=8192)
def _calc_shanten_cached(tiles: tuple) -> int:
    return _calc_shanten_impl(list(tiles))

@lru_cache(maxsize=65536)
def _extract_cached(counts: tuple, pos: int) -> Tuple[int, int]:
    return _extract_impl(list(counts), pos)

def calc_shanten(tiles: List[int]) -> int:
    return _calc_shanten_cached(tuple(tiles))

def _calc_shanten_impl(tiles: List[int]) -> int:
    """计算向听数 (-1=和牌, 0=听牌, 1-N=差N步)
    支持各种手牌数量，自动适配
    """
    n = len(tiles)
    # 对于14张牌，模拟打掉每张取最小向听
    if n % 3 == 2:  # 14张摸牌后
        min_s = 99
        for i, t in enumerate(tiles):
            test = tiles[:i] + tiles[i+1:]
            s = _calc_shanten_impl(test)
            if s < min_s:
                min_s = s
        return min_s
    
    # 对于非13张牌，尝试补齐或裁剪到13张再计算
    if n % 3 != 1:
        # 尝试去掉多余牌到13张
        if n > 13:
            # 去掉多余牌，取前13张
            return _calc_shanten_impl(tiles[:13])
        elif n < 13 and n > 0:
            # 少于13张，暂时返回差值（近似）
            return max(0, 8 - n)  # 粗略估计
        else:
            return 99
    counts = [0] * 34
    for t in tiles:
        if t in TILE_TO_IDX:
            counts[TILE_TO_IDX[t]] += 1
    min_s = 8
    # 4面子+1雀头
    for j in range(34):
        if counts[j] >= 2:
            counts[j] -= 2
            m, p = _extract(counts, 0)
            min_s = min(min_s, 8 - 2*m - p - 1)
            counts[j] += 2
    m, p = _extract(counts, 0)
    min_s = min(min_s, 8 - 2*m - p)
    # 七对子
    pairs = sum(1 for c in counts if c >= 2)
    min_s = min(min_s, 6 - pairs)
    return min_s

def _extract(counts: List[int], pos: int) -> Tuple[int, int]:
    return _extract_cached(tuple(counts), pos)

def _extract_impl(counts: List[int], pos: int) -> Tuple[int, int]:
    """贪心+递归提取面子/搭子，返回 (面子数, 搭子数)"""
    while pos < 34 and counts[pos] == 0:
        pos += 1
    if pos >= 34:
        return (0, 0)
    best_m, best_p = 0, 0
    best_score = 0
    def update(m, p):
        nonlocal best_m, best_p, best_score
        s = 2*m + p
        if s > best_score:
            best_m, best_p, best_score = m, p, s
    # 刻子
    if counts[pos] >= 3:
        counts[pos] -= 3
        sm, sp = _extract(counts, pos)
        update(sm+1, sp)
        counts[pos] += 3
    # 顺子
    suit_start = (pos // 9) * 9
    if pos < 27 and pos - suit_start <= 6:
        if counts[pos+1] > 0 and counts[pos+2] > 0:
            counts[pos] -= 1; counts[pos+1] -= 1; counts[pos+2] -= 1
            sm, sp = _extract(counts, pos)
            update(sm+1, sp)
            counts[pos] += 1; counts[pos+1] += 1; counts[pos+2] += 1
    # 对子(搭子)
    if counts[pos] >= 2:
        counts[pos] -= 2
        sm, sp = _extract(counts, pos)
        update(sm, sp+1)
        counts[pos] += 2
    # 两面/边张搭子
    if pos < 27 and pos - suit_start <= 7:
        if counts[pos+1] > 0:
            counts[pos] -= 1; counts[pos+1] -= 1
            sm, sp = _extract(counts, pos)
            update(sm, sp+1)
            counts[pos] += 1; counts[pos+1] += 1
    # 嵌张搭子
    if pos < 27 and pos - suit_start <= 5:
        if counts[pos+2] > 0:
            counts[pos] -= 1; counts[pos+2] -= 1
            sm, sp = _extract(counts, pos)
            update(sm, sp+1)
            counts[pos] += 1; counts[pos+2] += 1
    # 跳过当前牌(孤张)
    saved = counts[pos]
    counts[pos] = 0
    sm, sp = _extract(counts, pos+1)
    update(sm, sp)
    counts[pos] = saved
    return (best_m, best_p)

def can_form_meld(tiles: List[int]) -> bool:
    """判断13/14张牌能否和牌"""
    if len(tiles) not in [13, 14]:
        return False
    cnt = Counter(tiles)
    # 七对
    if len(tiles) == 14:
        pairs = sum(1 for c in cnt.values() if c >= 2)
        if pairs == 7:
            return True
    # 标准形
    for pair_tile, pair_cnt in cnt.items():
        if pair_cnt >= 2:
            rest = tiles.copy()
            rest.remove(pair_tile); rest.remove(pair_tile)
            if _try_form_melds(rest):
                return True
    return False

def _try_form_melds(tiles: List[int]) -> bool:
    """递归判断能否组成面子"""
    if len(tiles) == 0:
        return True
    cnt = Counter(tiles)
    for t in sorted(cnt.keys()):
        if cnt[t] == 0:
            continue
        # 刻子
        if cnt[t] >= 3:
            new_tiles = tiles.copy()
            for _ in range(3):
                new_tiles.remove(t)
            if _try_form_melds(new_tiles):
                return True
        # 顺子
        if is_numbered(t):
            d = tile_digit(t)
            if d <= 7:
                t1 = t + 1
                t2 = t + 2
                if t1 in cnt and t2 in cnt and cnt[t1] > 0 and cnt[t2] > 0:
                    new_tiles = tiles.copy()
                    new_tiles.remove(t); new_tiles.remove(t1); new_tiles.remove(t2)
                    if _try_form_melds(new_tiles):
                        return True
        break
    return False

def get_wait_tiles(hand: List[int]) -> List[int]:
    """返回听哪些牌"""
    waits = []
    for t in range(1, 38):
        test_hand = hand + [t]
        if can_form_meld(test_hand):
            waits.append(t)
    return waits

def get_chi_combos(hand: List[int], tile: int) -> List[List[int]]:
    """返回可以吃的组合，每个组合是[吃牌, 牌1, 牌2]"""
    combos = []
    if not is_numbered(tile):
        return combos
    cnt = Counter(hand)
    d = tile_digit(tile)
    s = tile - d  # 花色基准值
    # 作为中间牌: x-1, x+1
    if d >= 2 and d <= 8:
        if cnt.get(s + d - 1, 0) >= 1 and cnt.get(s + d + 1, 0) >= 1:
            combos.append([tile, s + d - 1, s + d + 1])
    # 作为首牌: x, x+1, x+2
    if d <= 7:
        if cnt.get(s + d + 1, 0) >= 1 and cnt.get(s + d + 2, 0) >= 1:
            combos.append([tile, s + d + 1, s + d + 2])
    # 作为尾牌: x-2, x-1, x
    if d >= 3:
        if cnt.get(s + d - 2, 0) >= 1 and cnt.get(s + d - 1, 0) >= 1:
            combos.append([tile, s + d - 2, s + d - 1])
    return combos

# ====================== 游戏类 ======================
class MahjongGame:
    def __init__(self, seed=None):
        if seed:
            random.seed(seed)
        self.wall: List[int] = ALL_TILES.copy()
        random.shuffle(self.wall)
        self.tile_index = 0
        self.players_tiles: List[List[int]] = [[], [], [], []]  # 0=南(玩家),1=东,2=北,3=西
        self.melds: List[List[Tuple[str, List[int]]]] = [[], [], [], []]  # 副露面子
        self.discard_history: List[List[int]] = [[], [], [], []]
        self.current_player = 0
        self.game_over = False
        self.winner: Optional[int] = None
        self.last_discard: Optional[int] = None
        self.last_discard_player: Optional[int] = None

    def deal(self):
        for _ in range(13):
            for p in range(4):
                self.players_tiles[p].append(self.draw())

    def draw(self) -> Optional[int]:
        if self.tile_index >= len(self.wall):
            return None
        t = self.wall[self.tile_index]
        self.tile_index += 1
        return t

    def draw_for(self, player: int) -> Optional[int]:
        t = self.draw()
        if t:
            self.players_tiles[player].append(t)
        return t

    def discard(self, player: int, tile: int):
        self.players_tiles[player].remove(tile)
        self.discard_history[player].append(tile)
        self.last_discard = tile
        self.last_discard_player = player

    def remaining(self) -> int:
        return len(self.wall) - self.tile_index

    def tiles_remaining_of(self, tile: int) -> int:
        """剩余某牌还有几张没出现"""
        drawn = sum(1 for i in range(self.tile_index) if self.wall[i] == tile)
        return 4 - drawn

    def can_pong(self, player: int, tile: int) -> bool:
        return self.players_tiles[player].count(tile) >= 2

    def can_kong_ming(self, player: int, tile: int) -> bool:
        return self.players_tiles[player].count(tile) >= 3

    def can_kong_an(self, player: int, tile: int) -> bool:
        return self.players_tiles[player].count(tile) == 4

    def can_chi(self, player: int, tile: int) -> bool:
        """判断当前player能否吃上一家打出的tile"""
        prev = (player + 3) % 4
        if self.last_discard_player != prev:
            return False
        return len(get_chi_combos(self.players_tiles[player], tile)) > 0

    def do_pong(self, player: int, tile: int):
        for _ in range(2):
            self.players_tiles[player].remove(tile)
        self.melds[player].append(('碰', [tile, tile, tile]))
        self.current_player = player
        if tile in self.discard_history[self.last_discard_player]:
            self.discard_history[self.last_discard_player].remove(tile)

    def do_kong_ming(self, player: int, tile: int):
        for _ in range(3):
            self.players_tiles[player].remove(tile)
        self.melds[player].append(('明杠', [tile, tile, tile, tile]))
        self.current_player = player
        if tile in self.discard_history[self.last_discard_player]:
            self.discard_history[self.last_discard_player].remove(tile)
        self.draw_for(player)

    def do_kong_an(self, player: int, tile: int):
        for _ in range(4):
            self.players_tiles[player].remove(tile)
        self.melds[player].append(('暗杠', [tile, tile, tile, tile]))
        self.draw_for(player)

    def can_kong_jia(self, player: int, tile: int) -> bool:
        """加杠：玩家之前碰过这张牌，现在摸到第4张"""
        for m in self.melds[player]:
            if m[0] == '碰' and m[1][0] == tile:
                return True
        return False

    def do_kong_jia(self, player: int, tile: int):
        self.players_tiles[player].remove(tile)
        for i, m in enumerate(self.melds[player]):
            if m[0] == '碰' and m[1][0] == tile:
                self.melds[player][i] = ('加杠', [tile]*4)
                break
        self.draw_for(player)

    def do_chi(self, player: int, combo: List[int]):
        tile = combo[0]
        t1, t2 = combo[1], combo[2]
        self.players_tiles[player].remove(t1)
        self.players_tiles[player].remove(t2)
        self.melds[player].append(('吃', sorted(combo)))
        self.current_player = player
        if tile in self.discard_history[self.last_discard_player]:
            self.discard_history[self.last_discard_player].remove(tile)

    def can_win(self, player: int) -> bool:
        return can_form_meld(self.players_tiles[player])

    def all_discards(self) -> List[Tuple[int, int]]:
        result = []
        for p in range(4):
            for t in self.discard_history[p]:
                result.append((p, t))
        return result

def get_tile_display(tile: int) -> str:
    return TILE_NAMES.get(tile, str(tile))

def get_tile_color(tile: int) -> str:
    if tile >= 35:
        return '#CC0000'  # 箭牌红
    elif tile >= 31:
        return '#1B5E40'  # 风牌绿
    s = tile_suit(tile)
    if s == 0: return '#1B5E40'  # 万-绿
    elif s == 1: return '#1A5276'  # 筒-蓝
    elif s == 2: return '#2E7D32'  # 条-绿
    return '#795548'
