# -*- coding: utf-8 -*-
"""
周润麻自我对弈数据生成器
支持完整的吃/碰/杠/和牌检测
"""
import sys, os, random, json
from collections import Counter

sys.path.insert(0, r'D:\周润麻')

from mahjong_core import MahjongGame, get_chi_combos, can_form_meld, calc_shanten
from strategy_engine import StrategyEngine, OpponentAI
from ai_trainer import build_features

DATA_PATH = r'D:\周润麻\data\discard_records.jsonl'
NUM_GAMES = 600  # 追求最佳性能：一次生成足够数据

def simulate_game(game_id, verbose=False):
    """模拟完整一局，返回弃牌记录列表"""
    game = MahjongGame(seed=game_id)
    game.deal()  # 每人13张
    engine = StrategyEngine(game)
    # 4个AI对手
    ais = [OpponentAI(game, pid, level='medium') for pid in range(4)]

    # 记录所有弃牌（跨所有玩家）用于构建特征
    all_discards = []  # [(player, tile), ...] 按时间顺序
    records = []

    def check_win(pid):
        """检查并处理和牌"""
        if can_form_meld(game.players_tiles[pid]):
            game.winner = pid
            game.game_over = True
            return True
        return False

    def try_pong_and_kong(actor_pid, source_pid, tile):
        """
        让 actor_pid 判断是否碰/明杠场上 tile（来自 source_pid）
        返回 True 表示执行了碰/杠，False 表示放弃
        """
        hand = game.players_tiles[actor_pid]
        cnt = Counter(hand)
        # 明杠：有3张
        if cnt.get(tile, 0) >= 3:
            # 执行明杠
            for _ in range(3):
                hand.remove(tile)
            game.melds[actor_pid].append(('明杠', [tile]*4))
            if tile in game.discard_history[source_pid]:
                game.discard_history[source_pid].remove(tile)
            # 杠后摸1张
            drawn = game.draw_for(actor_pid)
            if drawn is None:  # 牌墙空
                return True
            # 暗杠检测：摸到的牌凑成4张
            if game.players_tiles[actor_pid].count(drawn) == 4:
                hand = game.players_tiles[actor_pid]
                for _ in range(4):
                    hand.remove(drawn)
                game.melds[actor_pid].append(('暗杠', [drawn]*4))
                drawn = game.draw_for(actor_pid)
                if drawn is None:
                    return True
            # 和牌检测
            if check_win(actor_pid):
                return True
            return True  # 执行了杠，跳过正常出牌

        # 纯碰：只有2张
        if cnt.get(tile, 0) >= 2:
            should_pong, _ = ais[actor_pid].should_pong(tile)
            if should_pong:
                for _ in range(2):
                    hand.remove(tile)
                game.melds[actor_pid].append(('碰', [tile, tile, tile]))
                if tile in game.discard_history[source_pid]:
                    game.discard_history[source_pid].remove(tile)
                # 碰后摸1张
                drawn = game.draw_for(actor_pid)
                if drawn is None:
                    return True
                # 加杠检测
                if ais[actor_pid].should_kong(tile)[0]:
                    hand = game.players_tiles[actor_pid]
                    if drawn in hand:
                        hand.remove(drawn)
                        for i, m in enumerate(game.melds[actor_pid]):
                            if m[0] == '碰' and m[1][0] == drawn:
                                game.melds[actor_pid][i] = ('加杠', [drawn]*4)
                                break
                        drawn = game.draw_for(actor_pid)
                        if drawn is None:
                            return True
                # 和牌检测
                if check_win(actor_pid):
                    return True
                return True  # 执行了碰，跳过正常出牌
        return False

    def try_an_kong(pid):
        """检测暗杠（摸牌后发现4张）"""
        hand = game.players_tiles[pid]
        cnt = Counter(hand)
        for tile, c in cnt.items():
            if c == 4:
                should_kong, _ = ais[pid].should_kong(tile)
                if should_kong:
                    for _ in range(4):
                        hand.remove(tile)
                    game.melds[pid].append(('暗杠', [tile]*4))
                    # 暗杠后摸1张
                    drawn = game.draw_for(pid)
                    if drawn is None:
                        return None
                    # 摸到的牌可能再形成暗杠
                    if hand.count(drawn) == 4:
                        for _ in range(4):
                            hand.remove(drawn)
                        game.melds[pid].append(('暗杠', [drawn]*4))
                        drawn = game.draw_for(pid)
                        if drawn is None:
                            return None
                    return drawn
        return None

    def record_discard(pid, chosen, round_num):
        """记录一条弃牌样本（含对手副露信息）"""
        hand = game.players_tiles[pid]
        sh = engine.get_shanten(hand)
        wind = pid % 4  # 简单用 0-3 表示东南西北
        
        # 收集对手副露信息（其他三家）
        opponent_melds = []
        for opp_pid in range(4):
            if opp_pid != pid and opp_pid < len(game.melds):
                for meld in game.melds[opp_pid]:
                    opponent_melds.append({
                        'type': meld[0],  # '碰', '明杠', '暗杠', '加杠', '吃'
                        'tiles': meld[1]
                    })
        
        feat = build_features(hand, all_discards, sh, round_num, wind, opponent_melds=opponent_melds)
        won = (game.winner == pid)
        records.append({
            'features': feat.tolist(),
            'discard': chosen,
            'won': won,
            'round': round_num,
            'wind': wind,
            'game_id': game_id,
            'opponent_melds': opponent_melds,  # 记录对手副露用于后续分析
        })

    def do_discard(pid, round_num):
        """执行出牌，返回是否游戏结束"""
        hand = game.players_tiles[pid]

        # 评估出牌
        opts = engine.evaluate_all_discards(hand, strategy='safe')
        chosen = opts[0]['tile'] if opts else hand[0]

        # 记录
        record_discard(pid, chosen, round_num)

        # 执行出牌
        hand.remove(chosen)
        game.discard_history[pid].append(chosen)
        all_discards.append((pid, chosen))
        game.last_discard = chosen
        game.last_discard_player = pid

        # 检查当前玩家是否和牌
        if check_win(pid):
            return True

        # 让其他三家依次判断是否碰/明杠（优先级：下家→对家→上家）
        acted = False
        for offset in [1, 2, 3]:  # 下家、对家、上家
            check_pid = (pid + offset) % 4
            if try_pong_and_kong(check_pid, pid, chosen):
                acted = True
                break  # 有人碰/杠，该玩家摸打，不回到原牌主

        if not acted:
            # 没人碰/杠，正常进入下一轮
            game.current_player = (pid + 1) % 4
        else:
            game.current_player = check_pid  # 碰/杠的玩家继续

        return False

    # ========== 主循环 ==========
    round_num = 0
    while not game.game_over and game.remaining() > 0:
        pid = game.current_player

        # 摸牌
        drawn = game.draw_for(pid)
        if drawn is None:
            game.game_over = True
            break

        # 暗杠检测（摸到4张）
        an_drawn = try_an_kong(pid)
        if an_drawn is None and game.game_over:
            break

        # 和牌检测（暗杠后）
        if check_win(pid):
            break

        # 评估出牌（14张）
        round_num += 1
        hand = game.players_tiles[pid]

        # 吃：只允许上家吃当前牌（场上刚打出的那张）
        if game.last_discard is not None:
            prev = (pid + 3) % 4
            if game.last_discard_player == prev:
                combos = get_chi_combos(hand, game.last_discard)
                if combos:
                    # 选最优组合（打后向听降幅最大）
                    best_combo = None
                    best_s = 99
                    current_s = calc_shanten(hand)
                    for combo in combos:
                        test = hand.copy()
                        test.remove(combo[1])
                        test.remove(combo[2])
                        s = calc_shanten(test)
                        if s < best_s:
                            best_s = s
                            best_combo = combo
                    if best_s <= current_s:
                        t1, t2 = best_combo[1], best_combo[2]
                        hand.remove(t1); hand.remove(t2)
                        game.melds[pid].append(('吃', sorted(best_combo)))
                        if game.last_discard in game.discard_history[prev]:
                            game.discard_history[prev].remove(game.last_discard)
                        # 吃完后，补摸1张
                        drawn2 = game.draw_for(pid)
                        if drawn2 is None:
                            game.game_over = True
                            break
                        # 摸到可能暗杠
                        try_an_kong(pid)
                        if check_win(pid):
                            game.game_over = True
                            break
                        # 继续出牌
                        if do_discard(pid, round_num):
                            break
                        continue

        # 正常出牌
        if do_discard(pid, round_num):
            break

        # 防止死循环：牌墙快空
        if game.remaining() < 4:
            game.game_over = True
            break

    return records


def run():
    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    out_file = open(DATA_PATH, 'a', encoding='utf-8')

    import time
    t0 = time.time()
    total = 0
    last_flush = t0

    print(f'Starting {NUM_GAMES} self-play games...', flush=True)
    print('─' * 56, flush=True)

    for g in range(NUM_GAMES):
        # 当前局进度（每局打印一次）
        if g % 20 == 0:
            bar = '#' * (g * 50 // NUM_GAMES) + '.' * (50 - g * 50 // NUM_GAMES)
            elapsed = time.time() - t0
            speed = g / elapsed if elapsed > 0 else 0
            eta = (NUM_GAMES - g) / speed if speed > 0 else 0
            print(f'\n[{bar}] {g:4d}/{NUM_GAMES} | {total:5d} recs | {speed:.1f} g/s | eta={eta:.0f}s', flush=True)

        try:
            records = simulate_game(g)
            for rec in records:
                out_file.write(json.dumps(rec, ensure_ascii=False) + '\n')
            total += len(records)
        except Exception as e:
            print(f'\nGame {g} error: {e}', flush=True)

        # 每20局或最后1局刷新进度+进度条
        if (g + 1) % 20 == 0 or g == NUM_GAMES - 1:
            elapsed = time.time() - t0
            speed = (g + 1) / elapsed
            eta = (NUM_GAMES - g - 1) / speed if speed > 0 else 0
            bar = '#' * ((g + 1) * 50 // NUM_GAMES) + '.' * (50 - (g + 1) * 50 // NUM_GAMES)
            print(f'\r[{bar}] {(g+1):4d}/{NUM_GAMES} | {total:5d} recs | {speed:.1f} g/s | eta={eta:.0f}s', end='', flush=True)
            out_file.flush()

    out_file.close()
    elapsed = time.time() - t0
    print(f'\n\nDone! {total} records in {NUM_GAMES} games ({elapsed:.1f}s)', flush=True)


if __name__ == '__main__':
    run()
