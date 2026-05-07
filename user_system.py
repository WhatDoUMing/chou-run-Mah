# -*- coding: utf-8 -*-
"""
周润麻 - 登录 & 用户系统
使用 SQLite 保存用户数据、战绩、记住密码、自动登录
"""
import sqlite3
import hashlib
import os
import sys
import json
import base64

# PyInstaller 打包后，数据库和配置放在 exe 同级目录
if getattr(sys, 'frozen', False):
    _BASE_DIR = os.path.dirname(sys.executable)
else:
    _BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_PATH = os.path.join(_BASE_DIR, 'users.db')
CONFIG_PATH = os.path.join(_BASE_DIR, 'login_config.json')


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            last_login TEXT,
            wins INTEGER DEFAULT 0,
            games INTEGER DEFAULT 0,
            madou INTEGER DEFAULT 9191
        )
    ''')
    # 添加新列（如果不存在）
    try:
        cur.execute('ALTER TABLE users ADD COLUMN wins INTEGER DEFAULT 0')
    except:
        pass
    try:
        cur.execute('ALTER TABLE users ADD COLUMN games INTEGER DEFAULT 0')
    except:
        pass
    try:
        cur.execute('ALTER TABLE users ADD COLUMN madou INTEGER DEFAULT 9191')
    except:
        pass
    # 创建默认管理员
    pw_hash = hashlib.sha256('admin123'.encode()).hexdigest()
    try:
        cur.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', ('admin', pw_hash))
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    conn.close()


def register_user(username: str, password: str) -> tuple[bool, str]:
    if not username or len(username) < 2:
        return False, '用户名至少2个字符'
    if len(password) < 4:
        return False, '密码至少4个字符'
    pw_hash = hashlib.sha256(password.encode()).hexdigest()
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)',
                    (username, pw_hash))
        conn.commit()
        conn.close()
        return True, f'用户 {username} 注册成功！'
    except sqlite3.IntegrityError:
        conn.close()
        return False, '用户名已存在'


def login_user(username: str, password: str) -> tuple[bool, str]:
    pw_hash = hashlib.sha256(password.encode()).hexdigest()
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute('SELECT * FROM users WHERE username=? AND password_hash=?',
                      (username, pw_hash)).fetchone()
    if row:
        cur.execute('UPDATE users SET last_login=CURRENT_TIMESTAMP WHERE id=?', (row['id'],))
        conn.commit()
        conn.close()
        return True, f'欢迎回来，{username}！'
    conn.close()
    return False, '用户名或密码错误'


def get_user_stats(username: str) -> dict:
    """获取用户战绩"""
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute('SELECT wins, games FROM users WHERE username=?', (username,)).fetchone()
    conn.close()
    if row:
        wins = row['wins'] or 0
        games = row['games'] or 0
        rate = wins / games if games > 0 else 0
        return {'wins': wins, 'games': games, 'rate': rate}
    return {'wins': 0, 'games': 0, 'rate': 0}


def record_game(username: str, won: bool, stake: int = 0):
    """记录一局游戏，won=True赢+3倍底分，won=False输-底分"""
    conn = get_db()
    cur = conn.cursor()
    if won:
        cur.execute('UPDATE users SET wins=wins+1, games=games+1, madou=madou+? WHERE username=?', (stake * 3, username))
    else:
        cur.execute('UPDATE users SET games=games+1, madou=MAX(0, madou-?) WHERE username=?', (stake, username))
    conn.commit()
    conn.close()


def get_madou(username: str) -> int:
    """获取用户麻豆余额"""
    conn = get_db()
    cur = conn.cursor()
    row = cur.execute('SELECT madou FROM users WHERE username=?', (username,)).fetchone()
    conn.close()
    return row['madou'] if row and row['madou'] is not None else 9191


def add_madou(username: str, amount: int):
    """增减麻豆（amount正为加，负为扣）"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute('UPDATE users SET madou = MAX(0, madou + ?) WHERE username=?', (amount, username))
    conn.commit()
    conn.close()


def recharge_madou(username: str, cny_amount: float):
    """充值：1CNY = 100麻豆"""
    madou_amount = int(cny_amount * 100)
    add_madou(username, madou_amount)
    return madou_amount


def get_rankings(limit: int = 20) -> list:
    """获取排行榜：胜场70% + 胜率30%"""
    conn = get_db()
    cur = conn.cursor()
    rows = cur.execute('SELECT username, wins, games FROM users WHERE games > 0 ORDER BY id').fetchall()
    conn.close()
    rankings = []
    for row in rows:
        wins = row['wins'] or 0
        games = row['games'] or 0
        rate = wins / games if games > 0 else 0
        # 胜场权重70%，胜率权重30%
        score = wins * 0.7 + rate * 100 * 0.3
        rankings.append({
            'username': row['username'],
            'wins': wins,
            'games': games,
            'rate': rate,
            'score': score
        })
    # 按score降序
    rankings.sort(key=lambda x: x['score'], reverse=True)
    return rankings[:limit]


def get_all_users():
    conn = get_db()
    rows = conn.execute('SELECT username, created_at, last_login, wins, games FROM users ORDER BY id').fetchall()
    conn.close()
    return rows


# ─── 记住密码 & 自动登录 ─────────────────────────────────────

def _load_config() -> dict:
    """加载登录配置"""
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return {'remember': {}, 'auto_login': None}


def _save_config(cfg: dict):
    """保存登录配置"""
    with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def save_password(username: str, password: str):
    """保存密码（记住密码）"""
    cfg = _load_config()
    # 简单base64编码（非加密，仅混淆）
    cfg['remember'][username] = base64.b64encode(password.encode()).decode()
    _save_config(cfg)


def get_saved_password(username: str) -> str:
    """获取保存的密码"""
    cfg = _load_config()
    encoded = cfg['remember'].get(username)
    if encoded:
        try:
            return base64.b64decode(encoded).decode()
        except:
            pass
    return ''


def set_auto_login(username: str, password: str):
    """设置自动登录"""
    cfg = _load_config()
    cfg['auto_login'] = username
    save_password(username, password)
    _save_config(cfg)


def get_auto_login() -> tuple:
    """获取自动登录信息: (username, password) 或 (None, None)"""
    cfg = _load_config()
    username = cfg.get('auto_login')
    if username:
        password = get_saved_password(username)
        if password:
            return username, password
    return None, None


def clear_auto_login():
    """取消自动登录"""
    cfg = _load_config()
    cfg['auto_login'] = None
    _save_config(cfg)
