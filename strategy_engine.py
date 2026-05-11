# -*- coding: utf-8 -*-
"""
周润麻 - 出牌策略引擎
基于向听数的精确计算 + 吃碰杠效率评估
"""
import random
from collections import Counter
from typing import List, Tuple, Optional, Dict
from mahjong_core import (MahjongGame, TILE_NAMES, tile_suit, tile_digit, 
                          is_numbered, calc_shanten, can_form_meld, 
                          get_chi_combos, get_wait_tiles, TILE_TO_IDX)

class StrategyEngine:
    def __init__(self, game: MahjongGame):
        self.game = game
        self.player = 0

    # ─── 向听分析 ─────────────────────────────────────
    def get_shanten(self, hand: List[int]) -> int:
        """获取当前手牌向听数"""
        return calc_shanten(hand)

    def get_shanten_after_discard(self, hand: List[int], discard_tile: int) -> int:
        """打出某张牌后的向听数"""
        test_hand = hand.copy()
        test_hand.remove(discard_tile)
        return calc_shanten(test_hand)

    def get_improvement_tiles(self, hand: List[int]) -> Dict[int, int]:
        """返回每张可能的进张牌能降低多少向听"""
        improvements = {}
        current_shanten = calc_shanten(hand)
        for tile in range(1, 38):
            test_hand = hand + [tile]
            new_shanten = calc_shanten(test_hand)
            improvement = current_shanten - new_shanten
            if improvement > 0:
                improvements[tile] = improvement
        return improvements

    def get_effective_tiles(self, hand: List[int]) -> List[int]:
        """返回有效进张牌列表"""
        waits = get_wait_tiles(hand)
        return waits if waits else []

    # ─── 吃碰杠评估 ─────────────────────────────────────
    def should_pong(self, hand: List[int], tile: int, shanten_before: int) -> Tuple[bool, str]:
        """评估是否应该碰"""
        # 碰后减少手牌数量，看向听变化
        test_hand = hand.copy()
        test_hand.remove(tile)
        test_hand.remove(tile)
        shanten_after = calc_shanten(test_hand)
        # 碰后增加了副露，向听低的更值得碰
        if shanten_after < shanten_before:
            return True, f"碰后向听{shanten_after}，比之前的{shanten_before}低"
        elif shanten_after == shanten_before:
            # 向听相同，判断是否是字牌或边张
            if not is_numbered(tile) or tile_digit(tile) in [1, 9]:
                return False, "字牌或边张碰后进张少"
            return True, "碰后向听不变，保持灵活性"
        else:
            return False, f"碰后向听{shanten_after}升高，不碰"

    def should_kong(self, hand: List[int], tile: int, shanten_before: int) -> Tuple[bool, str]:
        """评估是否应该杠（明杠）"""
        # 杠能摸一张牌，通常利大于弊
        test_hand = hand.copy()
        for _ in range(3):
            test_hand.remove(tile)
        shanten_after = calc_shanten(test_hand)
        # 杠后还能摸一张，所以实际可能更好
        if shanten_after <= shanten_before:
            return True, "杠后向听不升，还能摸牌"
        elif shanten_before <= 1:
            # 快听牌了不敢杠
            return False, "快听牌了，杠可能放炮"
        else:
            return True, "向听较高可杠"

    def should_chi(self, hand: List[int], combo: List[int], shanten_before: int) -> Tuple[bool, str]:
        """评估是否应该吃"""
        tile, t1, t2 = combo[0], combo[1], combo[2]
        test_hand = hand.copy()
        test_hand.remove(t1)
        test_hand.remove(t2)
        shanten_after = calc_shanten(test_hand)
        if shanten_after < shanten_before:
            return True, f"吃{combo}后向听{shanten_after}，比{shanten_before}低"
        elif shanten_after == shanten_before:
            return True, "吃后向听不变，保持手牌数量"
        else:
            return False, f"吃后向听{shanten_after}升高"

    # ─── 出牌推荐 ─────────────────────────────────────
    def get_best_discard(self, hand: List[int], strategy: str = 'safe') -> Dict:
        """获取最佳出牌建议"""
        options = self.evaluate_all_discards(hand, strategy)
        if not options:
            return None
        return options[0]

    def evaluate_all_discards(self, hand: List[int], strategy: str = 'safe') -> List[Dict]:
        """评估所有可能的出牌"""
        if len(hand) % 3 != 2:  # 14张才能出牌
            return []
        current_shanten = calc_shanten(hand)
        results = []
        cnt = Counter(hand)
        evaluated = set()
        for tile in hand:
            if tile in evaluated:
                continue
            evaluated.add(tile)
            # 打出后的向听
            test_hand = hand.copy()
            test_hand.remove(tile)
            new_shanten = calc_shanten(test_hand)
            # 进张数（多少张牌能让手牌变成更低向听）
            effective = self._count_effective(test_hand)
            # 安全度评估
            danger = self._estimate_danger(tile)
            # 拆搭价值惩罚：如果这张牌关联价值高，打出会拆搭子，扣分
            relation_value = self._tile_relation_value(tile, hand)
            # 计算综合分数
            if strategy == 'safe':
                score = self._safe_score(new_shanten, current_shanten, effective, danger, relation_value)
            else:
                score = self._aggressive_score(new_shanten, current_shanten, effective, danger, relation_value)
            tile_name = TILE_NAMES.get(tile, str(tile))
            results.append({
                'tile': tile,
                'tile_name': tile_name,
                'score': round(score, 1),
                'shanten': new_shanten,
                'effective': effective,
                'danger': danger,
                'relation_value': relation_value,
                'reason': self._make_reason(tile, new_shanten, current_shanten, effective, danger, relation_value),
            })
        results.sort(key=lambda x: x['score'], reverse=True)
        return results

    def _count_effective(self, hand: List[int]) -> int:
        """计算有效进张数"""
        effective = 0
        current_shanten = calc_shanten(hand)
        for tile in range(1, 38):
            test_hand = hand + [tile]
            if calc_shanten(test_hand) < current_shanten:
                effective += self.game.tiles_remaining_of(tile)
        return effective

    def _estimate_danger(self, tile: int) -> int:
        """估算放炮危险度 0-3"""
        suit = tile_suit(tile)
        digit = tile_digit(tile)
        # 字牌相对安全
        if suit == 3:
            return 1
        # 边张安全
        if digit in [1, 9]:
            return 1
        # 中张危险
        if digit in [4, 5, 6]:
            return 3
        return 2

    def _safe_score(self, new_shanten, current_shanten, effective, danger, relation_value=0) -> float:
        """安全策略综合分"""
        score = 0
        # 向听不变最优，降低次之，升高要扣分
        if new_shanten < current_shanten:
            score += 50
        elif new_shanten == current_shanten:
            score += 30
        else:
            score -= 30 * (new_shanten - current_shanten)
        # 进张多加分
        score += effective * 2
        # 安全加分
        score += (4 - danger) * 10
        # 拆搭惩罚：关联价值越高，打出越扣分
        score -= relation_value * 1.5
        return max(0, score)

    def _aggressive_score(self, new_shanten, current_shanten, effective, danger, relation_value=0) -> float:
        """激进策略综合分"""
        score = 0
        if new_shanten < current_shanten:
            score += 80
        elif new_shanten == current_shanten:
            score += 40
        else:
            score -= 20 * (new_shanten - current_shanten)
        # 进张权重更高
        score += effective * 3
        # 危险扣分少些
        score -= danger * 5
        # 拆搭惩罚
        score -= relation_value * 1.2
        return max(0, score)

    def _tile_relation_value(self, tile: int, hand: List[int]) -> int:
        """计算一张牌在手牌中的关联价值（越高越不该打）"""
        from collections import Counter
        cnt = Counter(hand)
        value = 0
        c = cnt.get(tile, 0)
        # 对子/刻子/杠子价值
        if c >= 2:
            value += 25  # 对子
        if c >= 3:
            value += 35  # 刻子
        # 数牌相邻关系（两面/边张/嵌张搭子）
        if is_numbered(tile):
            suit = tile - tile_digit(tile)
            d = tile_digit(tile)
            left = suit + (d - 1)
            right = suit + (d + 1)
            left2 = suit + (d - 2)
            right2 = suit + (d + 2)
            # 直接相邻 → 两面或边张搭
            if left in cnt:
                value += 20
            if right in cnt:
                value += 20
            # 隔一张 → 嵌张搭
            if left2 in cnt and left not in cnt:
                value += 12
            if right2 in cnt and right not in cnt:
                value += 12
        return value

    def _make_reason(self, tile, new_shanten, current_shanten, effective, danger, relation_value=0) -> str:
        if new_shanten < current_shanten:
            shanten_info = f"降至{new_shanten}向听"
        elif new_shanten == current_shanten:
            shanten_info = f"保持{new_shanten}向听"
        else:
            shanten_info = f"升到{new_shanten}向听"
        danger_texts = ['安全', '低危', '中危', '高危']
        danger_text = danger_texts[danger] if danger < 4 else '高危'
        # 加上拆搭提示
        if relation_value >= 20:
            extra = "（注意：可能拆搭）"
        elif relation_value >= 12:
            extra = "（略拆搭）"
        else:
            extra = ""
        return f"{shanten_info} 进张{effective}张 {danger_text}{extra}"

    # ─── 和牌判断 ─────────────────────────────────────
    def can_win(self, hand: List[int], tile: Optional[int] = None) -> bool:
        if tile:
            return can_form_meld(hand + [tile])
        return can_form_meld(hand)


class OpponentAI:
    """AI对手 - 支持吃碰杠决策"""

    def __init__(self, game: MahjongGame, player_id: int, level: str = 'medium'):
        self.game = game
        self.player_id = player_id
        self.level = level

    def decide_discard(self, hand: List[int]) -> int:
        if not hand:
            return None
        # 基于向听的出牌决策
        if len(hand) % 3 == 1:
            options = self._evaluate_discards(hand)
            if options:
                return options[0]['tile']
        # 简单AI：打孤张或关系少的牌
        cnt = Counter(hand)
        for t in hand:
            if not self._has_relation(t, hand):
                return t
        for t, c in cnt.items():
            if c == 1:
                return t
        return hand[0]

    def _evaluate_discards(self, hand: List[int]) -> List[Dict]:
        """评估出牌选项"""
        options = []
        current_s = calc_shanten(hand)
        for tile in set(hand):
            test = hand.copy()
            test.remove(tile)
            new_s = calc_shanten(test)
            eff = self._count_effective(test)
            options.append({'tile': tile, 'shanten': new_s, 'effective': eff, 'score': -new_s * 10 + eff})
        options.sort(key=lambda x: x['score'], reverse=True)
        return options

    def _count_effective(self, hand: List[int]) -> int:
        count = 0
        current_s = calc_shanten(hand)
        for t in range(1, 38):
            test = hand + [t]
            if calc_shanten(test) < current_s:
                count += 1
        return count

    def _has_relation(self, tile: int, hand: List[int]) -> bool:
        cnt = Counter(hand)
        if cnt[tile] >= 2:
            return True
        if is_numbered(tile):
            d = tile_digit(tile)
            s = tile - d
            if d >= 2 and (s + d - 1) in cnt:
                return True
            if d <= 8 and (s + d + 1) in cnt:
                return True
        return False

    def should_pong(self, tile: int) -> Tuple[bool, str]:
        hand = self.game.players_tiles[self.player_id]
        cnt = Counter(hand)
        if cnt.get(tile, 0) < 2:
            return False, "没有两张"
        shanten_before = calc_shanten(hand)
        test = hand.copy()
        test.remove(tile)
        test.remove(tile)
        shanten_after = calc_shanten(test)
        # 【改进】碰的决策更积极
        # 1. 向听不升就碰（原来就支持）
        if shanten_after <= shanten_before:
            return True, f"碰后向听{shanten_after}"
        # 2. 向听升高1但手牌少于6张（快听牌了），可以碰
        if shanten_after == shanten_before + 1 and len(hand) <= 7:
            return True, "手牌少，碰后加速听牌"
        # 3. 字牌边张不再一律拒绝，向听不高时也碰
        if not is_numbered(tile) or tile_digit(tile) in [1, 9]:
            if shanten_before <= 3:
                return True, "向听不高，字牌/边张也碰"
            return False, "字牌边张少碰"
        # 4. 数牌中张，向听升高1也碰（加快做牌速度）
        if shanten_after == shanten_before + 1:
            return True, "数牌中张，碰后加快做牌"
        return self.level != 'hard', "根据难度决定"

    def should_kong(self, tile: int) -> Tuple[bool, str]:
        hand = self.game.players_tiles[self.player_id]
        cnt = Counter(hand)
        if cnt.get(tile, 0) < 3:
            return False, "没有三张"
        # 杠能摸牌，通常利大于弊
        shanten_before = calc_shanten(hand)
        test = hand.copy()
        for _ in range(3):
            test.remove(tile)
        shanten_after = calc_shanten(test)
        # 【改进】杠的决策更积极
        # 1. 杠后向听不升超过1就杠（原来就支持）
        if shanten_after <= shanten_before + 1:
            return True, "杠后摸牌有利"
        # 2. 快听牌时（向听<=1），如果杠后向听升高2，风险太大，不杠
        if shanten_before <= 1 and shanten_after >= shanten_before + 2:
            return False, "快听牌，杠风险太大"
        # 3. 其他情况（向听较高），摸牌机会多，可以杠
        return True, "向听较高，杠后摸牌机会多"

    def should_chi(self, tile: int) -> Tuple[bool, Optional[List[int]]]:
        hand = self.game.players_tiles[self.player_id]
        combos = get_chi_combos(hand, tile)
        if not combos:
            return False, None
        # 选择向听降低最多的组合
        best_combo = None
        best_shanten = 99
        for combo in combos:
            test = hand.copy()
            test.remove(combo[1])
            test.remove(combo[2])
            s = calc_shanten(test)
            if s < best_shanten:
                best_shanten = s
                best_combo = combo
        shanten_before = calc_shanten(hand)
        # 【改进】吃的决策更积极
        # 1. 吃后向听不升就吃（原来就支持）
        if best_shanten <= shanten_before:
            return True, best_combo
        # 2. 吃后向听升高1但手牌少于7张，也吃
        if best_shanten == shanten_before + 1 and len(hand) <= 7:
            return True, best_combo
        # 3. 向听较高（>=3），吃后加快做牌
        if shanten_before >= 3:
            return True, best_combo
        return self.level == 'easy', best_combo

    def check_win(self) -> bool:
        return can_form_meld(self.game.players_tiles[self.player_id])
