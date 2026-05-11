# -*- coding: utf-8 -*-
"""
自动训练脚本 - 跑一晚上
循环：自我对弈 → 训练 → 保存
持续改进模型

使用：python auto_train_overnight.py
停止：Ctrl+C 安全退出
"""

import os
import sys
import json
import time
import random
import subprocess

import re
from datetime import datetime
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, Dataset

# ==================== 配置 ====================
GAMES_PER_ROUND = 500      # 每轮自我对弈局数（约14分钟）
EPOCHS_PER_ROUND = 50      # 每轮训练epochs
MAX_ROUNDS = 0             # 最大轮数（0=无限循环）

DATA_PATH = r'D:\周润麻\data\discard_records.jsonl'
MODEL_PATH = r'D:\周润麻\data\discard_model.pt'
LOG_PATH = r'D:\周润麻\data\training_log.txt'

# 训练参数
LR = 1e-3
BATCH_SIZE = 256
WEIGHT_DECAY = 1e-4
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

# ==================== 日志 ====================
def log(msg):
    """打印并记录日志"""
    ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, 'a', encoding='utf-8') as f:
        f.write(line + '\n')

# ==================== 模型定义 ====================
class DiscardNet(nn.Module):
    """弃牌预测网络（从 _train.py 复制）"""
    def __init__(self, input_dim=105):
        super().__init__()
        
        self.shared = nn.Sequential(
            nn.Linear(input_dim, 256),
            nn.ReLU(),
            nn.BatchNorm1d(256),
            nn.Dropout(0.2),
        )
        
        self.discard_branch = nn.Sequential(
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.BatchNorm1d(128),
            nn.Dropout(0.1),
            nn.Linear(128, 34),
        )
        
        self.opponent_branch = nn.Sequential(
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.BatchNorm1d(128),
            nn.Dropout(0.1),
            nn.Linear(128, 34),
        )
        
        self.danger_branch = nn.Sequential(
            nn.Linear(256, 64),
            nn.ReLU(),
            nn.Linear(64, 34),
            nn.Sigmoid(),
        )
    
    def forward(self, x):
        shared_feat = self.shared(x)
        discard_scores = self.discard_branch(shared_feat)
        opponent_pred = self.opponent_branch(shared_feat)
        danger_scores = self.danger_branch(shared_feat)
        return discard_scores, opponent_pred, danger_scores

class DiscardDataset(Dataset):
    def __init__(self, records):
        self.records = records
    
    def __len__(self):
        return len(self.records)
    
    def __getitem__(self, idx):
        r = self.records[idx]
        x = torch.tensor(r['features'], dtype=torch.float32)
        y = r['discard'] - 1
        return x, y

# ==================== 自我对弈 ====================
def run_selfplay(num_games):
    """运行自我对弈（修改 _selfplay.py 的 NUM_GAMES）"""
    # 读取原始文件
    with open('_selfplay.py', 'r', encoding='utf-8') as f:
        code = f.read()
    
    # 替换 NUM_GAMES
    code_new = re.sub(r'NUM_GAMES\s*=\s*\d+', f'NUM_GAMES = {num_games}', code)
    
    # 写入临时文件
    temp_path = '_selfplay_temp.py'
    with open(temp_path, 'w', encoding='utf-8') as f:
        f.write(code_new)
    
    # 运行
    start = time.time()
    result = subprocess.run([sys.executable, '-u', temp_path], 
                          capture_output=False, text=True)
    elapsed = time.time() - start
    
    # 清理
    os.remove(temp_path)
    
    if result.returncode != 0:
        raise RuntimeError(f"自我对弈失败: exit code {result.returncode}")
    
    return elapsed

# ==================== 训练 ====================
def train_model(epochs, data_path, model_path):
    """训练模型"""
    # 加载数据
    records = []
    with open(data_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    
    # 过滤有效记录
    valid_records = []
    for r in records:
        if 1 <= r.get('discard', 0) <= 34:
            feat = r.get('features', [])
            if len(feat) == 71:
                feat = feat + [0.0] * 34
                r['features'] = feat
            if len(feat) == 105:
                valid_records.append(r)
    
    if len(valid_records) < 100:
        log(f"⚠️ 数据不足({len(valid_records)}条)，跳过训练")
        return 0.0
    
    random.shuffle(valid_records)
    
    # 划分训练/验证集
    val_n = int(len(valid_records) * 0.15)
    val_records = valid_records[:val_n]
    train_records = valid_records[val_n:]
    
    train_ds = DiscardDataset(train_records)
    val_ds = DiscardDataset(val_records)
    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE)
    
    # 模型
    model = DiscardNet(input_dim=105).to(DEVICE)
    opt = optim.AdamW(model.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
    criterion = nn.CrossEntropyLoss()
    opponent_criterion = nn.MSELoss()
    
    best_val_acc = 0.0
    start_time = time.time()
    
    for epoch in range(1, epochs + 1):
        # 训练
        model.train()
        total_loss = 0
        batches = 0
        for x, y in train_loader:
            x, y = x.to(DEVICE), y.to(DEVICE)
            discard_scores, opponent_pred, danger_scores = model(x)
            
            loss = criterion(discard_scores, y)
            
            # 对手行为预测辅助损失
            opponent_target = torch.zeros_like(opponent_pred)
            for i in range(len(y)):
                opponent_target[i, y[i]] = 1.0
            opp_loss = opponent_criterion(opponent_pred, opponent_target) * 0.3
            
            total_loss_batch = loss + opp_loss
            
            opt.zero_grad()
            total_loss_batch.backward()
            opt.step()
            
            total_loss += loss.item()
            batches += 1
        
        avg_loss = total_loss / max(batches, 1)
        
        # 验证
        model.eval()
        correct = 0
        total = 0
        with torch.no_grad():
            for x, y in val_loader:
                x, y = x.to(DEVICE), y.to(DEVICE)
                discard_scores, _, _ = model(x)
                pred = discard_scores.argmax(dim=1)
                correct += (pred == y).sum().item()
                total += y.size(0)
        
        val_acc = correct / max(total, 1)
        
        # 保存最佳模型
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            os.makedirs(os.path.dirname(model_path), exist_ok=True)
            torch.save(model.state_dict(), model_path)
        
        # 进度显示（每10 epoch）
        if epoch % 10 == 0 or epoch == 1:
            elapsed = time.time() - start_time
            eta = elapsed / epoch * (epochs - epoch)
            log(f"  Epoch {epoch:3d}/{epochs}  loss={avg_loss:.4f}  val_acc={val_acc:.3f}  best={best_val_acc:.3f}  eta={int(eta)}s")
    
    return best_val_acc

# ==================== 统计 ====================
def count_records():
    """统计数据条数"""
    if not os.path.exists(DATA_PATH):
        return 0
    with open(DATA_PATH, 'r', encoding='utf-8') as f:
        return sum(1 for _ in f)

# ==================== 主循环 ====================
def main():
    log("=" * 60)
    log("🚀 自动训练脚本启动")
    log(f"配置: 每轮 {GAMES_PER_ROUND} 局, {EPOCHS_PER_ROUND} epochs")
    log(f"设备: {DEVICE}")
    log("=" * 60)
    
    # 如果数据文件已存在，继续追加（支持中断后继续）
    if os.path.exists(DATA_PATH):
        existing = count_records()
        log(f"📦 发现已有数据 {existing} 条，将继续追加")
    else:
        log("📦 从零开始收集数据")
    
    round_num = 0
    best_acc = 0.0
    
    try:
        while MAX_ROUNDS == 0 or round_num < MAX_ROUNDS:
            round_num += 1
            
            log("")
            log("=" * 60)
            log(f"📊 第 {round_num} 轮开始")
            log("=" * 60)
            
            # 1. 自我对弈
            log(f"🎮 自我对弈 {GAMES_PER_ROUND} 局...")
            try:
                elapsed = run_selfplay(GAMES_PER_ROUND)
                log(f"✅ 完成，耗时 {elapsed:.1f}s")
            except Exception as e:
                log(f"❌ 失败: {e}")
                continue
            
            # 2. 统计数据
            records = count_records()
            log(f"📈 当前数据总量: {records} 条")
            
            # 3. 训练
            log(f"🧠 训练模型 {EPOCHS_PER_ROUND} epochs...")
            try:
                val_acc = train_model(EPOCHS_PER_ROUND, DATA_PATH, MODEL_PATH)
                if val_acc > 0:
                    log(f"✅ 验证准确率: {val_acc:.3f}")
                    if val_acc > best_acc:
                        best_acc = val_acc
                        log(f"🏆 新最佳模型！准确率 {best_acc:.3f}")
            except Exception as e:
                log(f"❌ 训练失败: {e}")
                continue
            
            # 4. 短暂休息
            time.sleep(5)
    
    except KeyboardInterrupt:
        log("")
        log("=" * 60)
        log("🛑 用户中断，安全退出")
        log(f"📊 完成轮数: {round_num}")
        log(f"📊 数据总量: {count_records()} 条")
        log(f"🏆 最佳准确率: {best_acc:.3f}")
        log("=" * 60)
    
    log("🏁 脚本结束")

if __name__ == '__main__':
    main()
