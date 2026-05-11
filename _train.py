import os
import sys
import json
import random
import time
from datetime import datetime

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader, Dataset

sys.path.insert(0, r'D:\周润麻')

NUM_TILES = 34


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


class DiscardNet(nn.Module):
    """增强版弃牌预测网络（含对手行为预测）"""
    def __init__(self, input_dim=105):
        super().__init__()
        
        # 共享特征提取层
        self.shared = nn.Sequential(
            nn.Linear(input_dim, 256),
            nn.ReLU(),
            nn.BatchNorm1d(256),
            nn.Dropout(0.2),
        )
        
        # 弃牌预测分支
        self.discard_branch = nn.Sequential(
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.BatchNorm1d(128),
            nn.Dropout(0.1),
            nn.Linear(128, 34),
        )
        
        # 对手行为预测分支
        self.opponent_branch = nn.Sequential(
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.BatchNorm1d(128),
            nn.Dropout(0.1),
            nn.Linear(128, 34),
        )
        
        # 危险牌评估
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
    
    def predict(self, x):
        """推理模式：返回综合评分"""
        discard_scores, opponent_pred, danger_scores = self.forward(x)
        combined = discard_scores - danger_scores * 0.5 + opponent_pred * 0.3
        return combined


records = []
with open(r'D:\周润麻\data\discard_records.jsonl', encoding='utf-8') as f:
    for line in f:
        if line.strip():
            records.append(json.loads(line))
print(f'Loaded {len(records)} raw records')

# Filter: discard must be 1-34, features must be 105-dim (new) or 71-dim (old)
# 兼容旧数据：如果特征是71维，自动补34维零向量
valid_records = []
for r in records:
    if 1 <= r.get('discard', 0) <= 34:
        feat = r.get('features', [])
        if len(feat) == 71:
            # 旧数据：补34维对手副露零向量
            feat = feat + [0.0] * 34
            r['features'] = feat
            valid_records.append(r)
        elif len(feat) == 105:
            valid_records.append(r)

records = valid_records
print(f'After filter: {len(records)} valid records (105-dim features)')

random.shuffle(records)
val_n = int(len(records) * 0.15)
val_ds = DiscardDataset(records[:val_n])
train_ds = DiscardDataset(records[val_n:])
train_loader = DataLoader(train_ds, batch_size=256, shuffle=True)
val_loader = DataLoader(val_ds, batch_size=256)

device = torch.device('cuda')
model = DiscardNet(input_dim=105).to(device)

# 从最佳模型继续训练
model.load_state_dict(torch.load(r'D:\周润麻\data\discard_model.pt'))
print(f'Loaded best model from discard_model.pt')

# 微调时降低学习率
opt = optim.AdamW(model.parameters(), lr=5e-4, weight_decay=1e-4)
criterion = nn.CrossEntropyLoss()
opponent_criterion = nn.MSELoss()

epochs = 300
best_val_acc = 0.818  # 从当前最佳开始，只有超过才会保存
best_epoch = 118
start_time = time.time()
bar_width = 20

for epoch in range(1, epochs + 1):
    epoch_start = time.time()

    model.train()
    total_loss = 0
    batches = 0
    for x, y in train_loader:
        x, y = x.to(device), y.to(device)
        discard_scores, opponent_pred, danger_scores = model(x)
        
        # 主损失：弃牌预测
        loss = criterion(discard_scores, y)
        
        # 辅助损失：对手行为预测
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

    # validation
    model.eval()
    correct = 0
    total = 0
    with torch.no_grad():
        for x, y in val_loader:
            x, y = x.to(device), y.to(device)
            discard_scores, opponent_pred, danger_scores = model(x)
            pred = discard_scores.argmax(dim=1)
            correct += (pred == y).sum().item()
            total += y.size(0)
    val_acc = correct / max(total, 1)

    epoch_time = time.time() - epoch_start
    elapsed = time.time() - start_time
    remaining = epoch_time * (epochs - epoch)
    eta_str = f'{int(remaining)//60}m{int(remaining)%60:02d}s' if remaining < 3600 else f'{int(remaining/60)}m'

    filled = bar_width * epoch // epochs
    bar = '#' * filled + '-' * (bar_width - filled)
    progress = f'{epoch:3d}/{epochs}'
    pct_str = f'{val_acc*100:5.1f}%'
    best_str = f'{best_val_acc*100:5.1f}%'
    is_best = val_acc > best_val_acc

    # Single-line progress bar (overwrites itself)
    sys.stdout.write(f'\r[{bar}] {progress}  {pct_str}  loss={avg_loss:.4f}  best={best_str}  eta={eta_str}    ')
    sys.stdout.flush()

    if is_best:
        best_val_acc = val_acc
        best_epoch = epoch
        ts = datetime.now().strftime('%m%d_%H%M%S')
        save_path = rf'D:\周润麻\data\discard_model_e{epoch:03d}_{ts}_acc{val_acc:.3f}.pt'
        torch.save(model.state_dict(), save_path)
        torch.save(model.state_dict(), r'D:\周润麻\data\discard_model.pt')

    if epoch <= 3 or epoch % 20 == 0 or is_best:
        sys.stdout.write('\n')
        print(f'Epoch {epoch:3d}/{epochs}  loss={avg_loss:.4f}  val_acc={val_acc:.3f}' + ('  [NEW BEST!]' if is_best else ''))
        sys.stdout.write(f'\r[{bar}] {progress}  {pct_str}  loss={avg_loss:.4f}  best={best_str}  eta={eta_str}    ')
        sys.stdout.flush()

print(f'\n\nTraining complete! Best val_acc: {best_val_acc:.3f} (epoch {best_epoch})')
print(f'Model saved to: D:\\周润麻\\data\\discard_model.pt')
