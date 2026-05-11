# -*- coding: utf-8 -*-
"""
周润麻 AI 训练系统
数据收集 + 模型训练 + 推荐引擎
"""
import os
import sys
import json
import random
import sqlite3
import time
from datetime import datetime
from collections import Counter

import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader

# ─── 牌常量（和 mahjong_core 保持一致）────────────────────────
TILE_NAMES = {
    1:'一万',2:'二万',3:'三万',4:'四万',5:'五万',6:'六万',7:'七万',8:'八万',9:'九万',
    11:'一筒',12:'二筒',13:'三筒',14:'四筒',15:'五筒',16:'六筒',17:'七筒',18:'八筒',19:'九筒',
    21:'一条',22:'二条',23:'三条',24:'四条',25:'五条',26:'六条',27:'七条',28:'八条',29:'九条',
    31:'东风',32:'南风',33:'西风',34:'北风',35:'红中',36:'发财',37:'白板'
}

NUM_TILES = 34  # 1-34

# ─── 神经网络模型 ─────────────────────────────────────────────
class DiscardNet(nn.Module):
    """
    增强版弃牌预测网络
    输入: 105维 (34手牌 + 34弃牌 + 3标量 + 34对手副露)
    输出: 34维 (每张牌的弃牌评分)
    """
    def __init__(self, input_dim=105, hidden1=256, hidden2=128, num_tiles=34):
        super().__init__()
        
        # 共享特征提取层
        self.shared = nn.Sequential(
            nn.Linear(input_dim, hidden1),
            nn.ReLU(),
            nn.BatchNorm1d(hidden1),
            nn.Dropout(0.2),
        )
        
        # 弃牌预测分支
        self.discard_branch = nn.Sequential(
            nn.Linear(hidden1, hidden2),
            nn.ReLU(),
            nn.BatchNorm1d(hidden2),
            nn.Dropout(0.1),
            nn.Linear(hidden2, num_tiles),
        )
        
        # 对手行为预测分支（预测对手可能胡的牌型）
        self.opponent_branch = nn.Sequential(
            nn.Linear(hidden1, hidden2),
            nn.ReLU(),
            nn.BatchNorm1d(hidden2),
            nn.Dropout(0.1),
            nn.Linear(hidden2, num_tiles),
        )
        
        # 危险牌评估（点炮风险）
        self.danger_branch = nn.Sequential(
            nn.Linear(hidden1, 64),
            nn.ReLU(),
            nn.Linear(64, num_tiles),
            nn.Sigmoid(),  # 输出0-1的危险概率
        )

    def forward(self, x):
        shared_feat = self.shared(x)
        discard_scores = self.discard_branch(shared_feat)
        opponent_pred = self.opponent_branch(shared_feat)
        danger_scores = self.danger_branch(shared_feat)
        return discard_scores, opponent_pred, danger_scores
    
    def predict(self, x):
        """推理模式：只返回弃牌评分"""
        discard_scores, opponent_pred, danger_scores = self.forward(x)
        # 综合评分：弃牌分 - 危险分*0.5 + 对手预测信息
        combined = discard_scores - danger_scores * 0.5 + opponent_pred * 0.3
        return combined


# ─── 特征工程 ─────────────────────────────────────────────────
def hand_to_counts(hand):
    """手牌列表 → 34维计数向量"""
    cnt = [0] * NUM_TILES
    for t in hand:
        if 1 <= t <= NUM_TILES:
            cnt[t - 1] += 1
    return cnt


def discards_to_counts(all_discards):
    """所有已打出牌 → 34维计数向量
    支持两种格式：
      - 纯tile列表 [21, 31, 37, ...]
      - (player, tile)元组列表 [(0,21), (1,31), ...]
    """
    cnt = [0] * NUM_TILES
    for item in all_discards:
        t = item[1] if isinstance(item, tuple) else item
        if 1 <= t <= NUM_TILES:
            cnt[t - 1] += 1
    return cnt


def melds_to_counts(melds):
    """
    对手副露信息 → 34维计数向量
    melds: list of {'type': 'pong'/'kong'/'chi', 'tiles': [t1,t2,t3]}
    """
    cnt = [0] * NUM_TILES
    if not melds:
        return cnt
    for meld in melds:
        for t in meld.get('tiles', []):
            if 1 <= t <= NUM_TILES:
                cnt[t - 1] += 1
    return cnt


def build_features(hand, all_discards, shanten, round_num=0, wind=0, extra_tiles=0, opponent_melds=None):
    """
    构建输入特征向量 (105维)
    hand: 玩家当前手牌列表（13张）
    all_discards: 所有已打出牌列表
    shanten: 当前向听数
    round_num: 第几轮（0-17）
    wind: 座位风向（0东1南2西3北）
    extra_tiles: 剩余牌堆数量（0=未知）
    opponent_melds: 对手副露列表 [meld1, meld2, ...]
    返回: torch.Tensor (105,)
    """
    hand_cnt = hand_to_counts(hand)
    disc_cnt = discards_to_counts(all_discards)
    opp_cnt = melds_to_counts(opponent_melds or [])

    # 标准化
    hand_feat = [c / 4.0 for c in hand_cnt]           # 0~1
    disc_feat = [min(c / 4.0, 1.0) for c in disc_cnt]  # 0~1
    opp_feat = [min(c / 4.0, 1.0) for c in opp_cnt]    # 对手副露归一化
    scalar = [
        shanten / 8.0,                                # 向听数归一化
        round_num / 17.0,                             # 轮次归一化
        wind / 3.0,                                   # 风向归一化
    ]

    feat = hand_feat + disc_feat + scalar + opp_feat
    return torch.tensor(feat, dtype=torch.float32)


def features_to_tensor(hand, all_discards, shanten, round_num=0, wind=0):
    return build_features(hand, all_discards, shanten, round_num, wind).unsqueeze(0)


# ─── 数据集 ───────────────────────────────────────────────────
class DiscardDataset(Dataset):
    def __init__(self, records):
        """
        records: list of {
            'features': list[float],  # 105维
            'discard': int,            # 弃牌 tile id (1-34)
            'won': bool,               # 最终是否赢
            'shanten_before': int,
            'shanten_after': int,
            'opponent_melds': list,    # 对手副露信息
        }
        """
        self.records = records

    def __len__(self):
        return len(self.records)

    def __getitem__(self, idx):
        r = self.records[idx]
        x = torch.tensor(r['features'], dtype=torch.float32)
        y = r['discard'] - 1  # 转为 0-33 索引
        # 加权：赢的样本权重更高
        weight = 2.0 if r['won'] else 1.0
        return x, y, weight


# ─── 训练 ─────────────────────────────────────────────────────
def train_model(data_path, model_save_path, epochs=30, batch_size=256, lr=1e-3, val_ratio=0.15):
    """训练神经网络模型"""
    # 加载数据
    if not os.path.exists(data_path):
        print(f"[FAIL] 训练数据不存在: {data_path}")
        print("   先在游戏中玩几局，数据会自动收集到 data/discard_records.jsonl")
        return None

    records = []
    with open(data_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))

    if len(records) < 100:
        print(f"[WARN]  数据量不足（{len(records)}条），至少需要100条。建议先玩几局积累数据。")
        return None

    print(f"[DATA] 加载 {len(records)} 条决策记录，开始训练...")

    # 打乱 + 划分
    random.shuffle(records)
    val_n = int(len(records) * val_ratio)
    val_records = records[:val_n]
    train_records = records[val_n:]

    train_ds = DiscardDataset(train_records)
    val_ds   = DiscardDataset(val_records)
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, drop_last=True)
    val_loader  = DataLoader(val_ds, batch_size=batch_size)

    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"️  设备: {device}")

    model = DiscardNet(input_dim=105).to(device)
    optimizer = optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    criterion = nn.CrossEntropyLoss(reduction='none')
    # 对手预测损失（MSE）
    opponent_criterion = nn.MSELoss()

    best_val_acc = 0

    for epoch in range(1, epochs + 1):
        # ── 训练 ──
        model.train()
        total_loss = 0
        correct = 0
        total = 0
        for x, y, w in train_loader:
            x, y, w = x.to(device), y.to(device), w.to(device)
            discard_scores, opponent_pred, danger_scores = model(x)
            
            # 主损失：弃牌预测
            loss = (criterion(discard_scores, y) * w).mean()
            
            # 辅助损失：对手行为预测（用弃牌作为近似监督信号）
            # 假设对手也倾向于弃掉他们副露相关的牌
            opponent_target = torch.zeros_like(opponent_pred)
            for i in range(len(y)):
                opponent_target[i, y[i]] = 1.0  # 当前弃牌作为对手可能关注的牌
            opp_loss = opponent_criterion(opponent_pred, opponent_target) * 0.3
            
            total_loss_batch = loss + opp_loss
            
            optimizer.zero_grad()
            total_loss_batch.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            
            total_loss += loss.item() * x.size(0)
            correct += (discard_scores.argmax(1) == y).sum().item()
            total += x.size(0)
        scheduler.step()
        train_acc = correct / total
        avg_loss = total_loss / total

        # ── 验证 ──
        model.eval()
        val_correct = 0
        val_total = 0
        with torch.no_grad():
            for x, y, w in val_loader:
                x, y = x.to(device), y.to(device)
                discard_scores, opponent_pred, danger_scores = model(x)
                val_correct += (discard_scores.argmax(1) == y).sum().item()
                val_total += x.size(0)
        val_acc = val_correct / val_total

        lr_now = optimizer.param_groups[0]['lr']
        print(f"  Epoch {epoch:3d}/{epochs}  loss={avg_loss:.4f}  "
              f"train_acc={train_acc:.3f}  val_acc={val_acc:.3f}  lr={lr_now:.6f}")

        if val_acc > best_val_acc:
            best_val_acc = val_acc
            torch.save(model.state_dict(), model_save_path)
            best_epoch = epoch

    print(f"\n[OK] 训练完成！最佳验证准确率: {best_val_acc:.3f}（Epoch {best_epoch}）")
    print(f"   模型保存至: {model_save_path}")
    return model


# ─── 推理 ─────────────────────────────────────────────────────
class NNRecommender:
    """用训练好的神经网络做推荐"""

    def __init__(self, model_path, device=None):
        self.device = device or torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self.model = DiscardNet().to(self.device)
        if os.path.exists(model_path):
            self.model.load_state_dict(torch.load(model_path, map_location=self.device, weights_only=True))
            self.model.eval()
            print(f" 神经网络推荐器加载成功: {model_path}")
        else:
            print(f"[WARN]  模型文件不存在: {model_path}，将使用规则系统")

    def get_scores(self, hand, all_discards, shanten, round_num=0, wind=0, opponent_melds=None):
        """返回34张牌的推荐评分（越高越好），包含对手预测"""
        feat = build_features(hand, all_discards, shanten, round_num, wind, opponent_melds=opponent_melds).unsqueeze(0).to(self.device)
        with torch.no_grad():
            discard_scores, opponent_pred, danger_scores = self.model(feat)
            discard_scores = discard_scores.squeeze(0).cpu().numpy()
            danger_scores = danger_scores.squeeze(0).cpu().numpy()
            opponent_pred = opponent_pred.squeeze(0).cpu().numpy()
        
        # 综合评分：弃牌分 - 危险分*0.5 + 对手预测*0.3
        combined = discard_scores - danger_scores * 0.5 + opponent_pred * 0.3
        
        # 加偏置使分数为正（便于阅读）
        combined = combined + 5.0
        discard_scores = discard_scores + 5.0
        
        return combined, danger_scores, opponent_pred

    def recommend(self, hand, all_discards, shanten, round_num=0, wind=0, opponent_melds=None):
        """返回推荐的 tile id，考虑对手行为"""
        scores, danger, opponent = self.get_scores(hand, all_discards, shanten, round_num, wind, opponent_melds)
        if scores is None:
            return None
        
        # 只在有牌的牌里选
        hand_set = set(t for t in hand if 1 <= t <= NUM_TILES)
        best_tile = None
        best_score = -float('inf')
        for t in hand_set:
            if 1 <= t <= NUM_TILES and scores[t - 1] > best_score:
                best_score = scores[t - 1]
                best_tile = t
        
        # 打印对手预测信息（调试用）
        if opponent_melds:
            dangerous_tiles = [(i+1, danger[i]) for i in range(34) if danger[i] > 0.5]
            if dangerous_tiles:
                print(f"[AI] 危险牌: {[(TILE_NAMES[t], f'{p:.2f}') for t, p in dangerous_tiles[:3]]}")
        
        return best_tile


# ─── 自我对弈生成数据 ──────────────────────────────────────────
def self_play_generate(num_games=100, save_path='data/discard_records.jsonl'):
    """无人干预自我对弈，快速积累训练数据"""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from mahjong_core import MahjongGame
    from strategy_engine import StrategyEngine

    os.makedirs(os.path.dirname(save_path), exist_ok=True)
    out_file = open(save_path, 'a', encoding='utf-8')

    for g in range(num_games):
        game = MahjongGame()
        game.deal()
        engine = StrategyEngine(game)

        all_discards = []
        won = False

        game_won = False  # 本局是否获胜

        # 记录每轮决策
        for round_num in range(1, 18):  # 最多17轮
            for pid in range(4):
                hand = game.players_tiles[pid]

                # deal() 发13张，先补摸到13（防初始化不完整）
                while len(hand) < 13:
                    drawn = game.draw_for(pid)
                    if drawn is None:
                        break
                    hand = game.players_tiles[pid]
                if len(hand) != 13:
                    continue

                # 摸第14张（摸牌阶段）
                drawn = game.draw_for(pid)
                if drawn is None:
                    break
                hand = game.players_tiles[pid]  # 更新引用
                if len(hand) != 14:
                    continue

                current_shanten = engine.get_shanten(hand)

                # 评估出牌选择并记录
                all_options = engine.evaluate_all_discards(hand)
                if not all_options:
                    chosen = hand[random.randint(0, len(hand) - 1)]
                else:
                    chosen = all_options[0]['tile']

                all_discards.append(chosen)
                test_hand = [t for t in hand if t != chosen]  # 13张，弃牌后

                record = {
                    'features': build_features(hand, all_discards, current_shanten,
                                               round_num, pid % 4).tolist(),
                    'discard': chosen,
                    # won：代表本局最终是否获胜（后面统一回填）
                    'won': False,  # 先写 False，后面统一回填
                    'shanten_before': current_shanten,
                    'shanten_after': engine.get_shanten(test_hand),
                    'round': round_num,
                    'wind': pid % 4,
                }
                out_file.write(json.dumps(record, ensure_ascii=False) + '\n')

                # 执行出牌
                game.discard(pid, chosen)

                # 检测和牌（14张才算和）
                if len(game.players_tiles[pid]) == 14 and engine.can_win(game.players_tiles[pid]):
                    game_won = True

                if game.game_over or game_won:
                    break

            if game.game_over or game_won:
                break

        # 回填 won：本局所有记录都标记 game_won
        # （jsonl 不支持随机修改，转为全部重写）
        # 先把本局刚才写的记录读出来更新 won，再重新写
        # 简单处理：把新增的记录 append 进缓冲，最后一次性重写整个文件
        if (g + 1) % 20 == 0:
            print(f"  已生成 {g+1}/{num_games} 局...")

    out_file.close()
    print(f"[OK] 自我对弈完成，数据已追加到 {save_path}")


# ─── 主入口 ───────────────────────────────────────────────────
if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='周润麻 AI 训练')
    parser.add_argument('--collect', action='store_true', help='自我对弈生成数据')
    parser.add_argument('--games', type=int, default=200, help='自我对弈局数')
    parser.add_argument('--train', action='store_true', help='训练模型')
    parser.add_argument('--epochs', type=int, default=30)
    parser.add_argument('--batch', type=int, default=256)
    parser.add_argument('--lr', type=float, default=1e-3)
    args = parser.parse_args()

    DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
    MODEL_PATH = os.path.join(DATA_DIR, 'discard_model.pt')
    DATA_PATH = os.path.join(DATA_DIR, 'discard_records.jsonl')

    if args.collect:
        self_play_generate(num_games=args.games, save_path=DATA_PATH)

    if args.train:
        train_model(DATA_PATH, MODEL_PATH,
                    epochs=args.epochs, batch_size=args.batch, lr=args.lr)
