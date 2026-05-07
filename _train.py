import os, sys, json, random, from datetime import datetime
import torch, torch.nn as nn, torch.optim as optim
from torch.utils.data import DataLoader, Dataset

sys.path.insert(0, r'D:\周润麻')

NUM_TILES = 34

class DiscardDataset(Dataset):
    def __init__(self, records):
        self.records = records
    def __len__(self): return len(self.records)
    def __getitem__(self, idx):
        r = self.records[idx]
        x = torch.tensor(r['features'], dtype=torch.float32)
        y = r['discard'] - 1
        return x, y

class DiscardNet(nn.Module):
    def __init__(self, input_dim=71):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, 256), nn.ReLU(), nn.BatchNorm1d(256), nn.Dropout(0.2),
            nn.Linear(256, 128), nn.ReLU(), nn.BatchNorm1d(128), nn.Dropout(0.1),
            nn.Linear(128, 34),
        )
    def forward(self, x): return self.net(x)

records = []
with open(r'D:\周润麻\data\discard_records.jsonl', encoding='utf-8') as f:
    for line in f:
        if line.strip(): records.append(json.loads(line))
print(f'Loaded {len(records)} raw records')

# Filter: discard must be 1-34, features must be 71-dim
records = [r for r in records if 1 <= r.get('discard', 0) <= 34 and len(r.get('features', [])) == 71]
print(f'After filter: {len(records)} valid records')

random.shuffle(records)
val_n = int(len(records) * 0.15)
val_ds = DiscardDataset(records[:val_n])
train_ds = DiscardDataset(records[val_n:])
train_loader = DataLoader(train_ds, batch_size=256, shuffle=True)
val_loader = DataLoader(val_ds, batch_size=256)

device = torch.device('cuda')
model = DiscardNet().to(device)
opt = optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
criterion = nn.CrossEntropyLoss()

os.environ['CUDA_LAUNCH_BLOCKING'] = '1'
epochs = 200
best_val_acc = 0

for epoch in range(1, epochs + 1):
    model.train()
    total_loss = 0
    batches = 0
    for x, y in train_loader:
        x, y = x.to(device), y.to(device)
        out = model(x)
        loss = criterion(out, y)
        opt.zero_grad()
        loss.backward()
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
            out = model(x)
            pred = out.argmax(dim=1)
            correct += (pred == y).sum().item()
            total += y.size(0)
    val_acc = correct / max(total, 1)

    if epoch <= 3 or epoch % 5 == 0 or val_acc > best_val_acc:
        print(f'Epoch {epoch:3d}/{epochs}  loss={avg_loss:.4f}  val_acc={val_acc:.3f}')

    if val_acc > best_val_acc:
        best_val_acc = val_acc
        best_epoch = epoch
        ts = datetime.now().strftime('%m%d_%H%M%S')
        save_path = rf'D:\周润麻\data\discard_model_e{epoch:03d}_{ts}_acc{val_acc:.3f}.pt'
        torch.save(model.state_dict(), save_path)
        # 同步更新默认模型文件
        torch.save(model.state_dict(), r'D:\周润麻\data\discard_model.pt')
        print(f'  [NEW BEST] val_acc={val_acc:.3f} -> {save_path}')

print(f'\nTraining complete! Best val_acc: {best_val_acc:.3f} (epoch {best_epoch})')
print(f'Model saved to: D:\\周润麻\\data\\discard_model.pt')