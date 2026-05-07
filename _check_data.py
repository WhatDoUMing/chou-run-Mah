import json, os
path = r'D:\周润麻\data\discard_records.jsonl'
if not os.path.exists(path):
    print("数据文件不存在!")
else:
    with open(path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    print(f'总记录数: {len(lines)}')
    if lines:
        r = json.loads(lines[-1])
        print(f'最新记录字段: {list(r.keys())}')
        print(f'shanten_before: {r.get("shanten_before")}')
        print(f'won: {r.get("won")}')
