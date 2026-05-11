# -*- coding: utf-8 -*-
"""
周润麻 - 主游戏窗口（黑/金/墨绿配色）
支持136张牌、吃碰杠、向听数推荐、胡牌动画、战绩系统
牌面使用 pai_ui 图片资源
"""
import os
import sys
import random
import time
import math
import threading
import tkinter as tk
from tkinter import font as tkfont, messagebox
from collections import Counter
from PIL import Image, ImageTk

from mahjong_core import (MahjongGame, TILE_NAMES, get_tile_display, get_tile_color,
                          tile_suit, tile_digit, is_numbered, calc_shanten,
                          can_form_meld, get_chi_combos, get_wait_tiles)
from strategy_engine import StrategyEngine

# 尝试加载神经网络推荐器
try:
    from ai_trainer import NNRecommender, build_features as nn_build_features
    _NN_AVAILABLE = True
except ImportError:
    _NN_AVAILABLE = False

# 导入用户系统
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import user_system

# ====================== 资源路径 ======================
if getattr(sys, 'frozen', False):
    # PyInstaller 打包后，资源在 sys._MEIPASS 临时目录中
    if hasattr(sys, '_MEIPASS'):
        _BASE_DIR = sys._MEIPASS
    else:
        _BASE_DIR = os.path.dirname(sys.executable)
else:
    _BASE_DIR = os.path.dirname(os.path.abspath(__file__))

PAI_UI_DIR = os.path.join(_BASE_DIR, 'pai_ui')
ICON_PATH = os.path.join(_BASE_DIR, '周润麻.ico')

# ====================== 主题常量 ======================
C_DARK_BG     = '#060D08'
C_PANEL_BG    = '#0A1A12'
C_GREEN_DARK  = '#0B3D2E'
C_GREEN_DEEP  = '#072A1F'
C_GREEN_MID   = '#1B5E40'
C_GREEN_LIGHT = '#2E7D52'
C_GOLD        = '#D4AF37'
C_GOLD_BRIGHT = '#FFD700'
C_WHITE       = '#F5F5F5'
C_GRAY_LIGHT  = '#AAAAAA'
C_GRAY_MID    = '#666666'
C_TILE_BG     = '#F5F5E8'
C_TILE_BORDER = '#8B7355'

TILE_W = 48
TILE_H = 64
TILE_FONT_SIZE = 16

# 牌面图片缓存 - PIL Image对象（窗口创建前就可以加载）
_tile_pil_cache = {}
_back_pil_cache = {}
# PhotoImage缓存（需要tk窗口后才能创建）
_tile_photo_cache = {}
_back_photo_cache = {}


def _tile_to_image_name(tile_id: int) -> str:
    """将牌ID映射到 pai_ui 文件名"""
    if 1 <= tile_id <= 9:    # 万子
        return f'w/{tile_id}w.png'
    if 11 <= tile_id <= 19:  # 筒子
        return f't/{tile_id - 10}t.png'
    if 21 <= tile_id <= 29:  # 条子
        return f's/{tile_id - 20}s.png'
    if tile_id == 31: return 'z/e.png'   # 东风
    if tile_id == 32: return 'z/s.png'   # 南风
    if tile_id == 33: return 'z/w.png'   # 西风
    if tile_id == 34: return 'z/n.png'   # 北风
    if tile_id == 35: return 'z/r.png'   # 红中
    if tile_id == 36: return 'z/g.png'   # 发财
    if tile_id == 37: return 'z/wh.png'  # 白板
    return None


def _preload_all_tile_images():
    """预加载所有PIL图片（不需要tk窗口）"""
    for tile_id in range(1, 38):
        if tile_id in [10, 20, 30]:
            continue
        img_name = _tile_to_image_name(tile_id)
        if img_name is None:
            continue
        img_path = os.path.join(PAI_UI_DIR, img_name)
        if os.path.exists(img_path):
            try:
                _tile_pil_cache[tile_id] = Image.open(img_path).convert('RGBA')
            except Exception:
                pass
    # 加载牌背
    back_path = os.path.join(PAI_UI_DIR, 'back', 'back.png')
    if os.path.exists(back_path):
        try:
            _back_pil_cache['back'] = Image.open(back_path).convert('RGBA')
        except Exception:
            pass

# 启动时预加载
_preload_all_tile_images()


def _get_tile_photo(tile_id: int, width: int, height: int):
    """获取牌面PhotoImage（带缓存）"""
    key = (tile_id, width, height)
    if key in _tile_photo_cache:
        return _tile_photo_cache[key]
    pil_img = _tile_pil_cache.get(tile_id)
    if pil_img is None:
        return None
    try:
        resized = pil_img.resize((width, height), Image.LANCZOS)
        photo = ImageTk.PhotoImage(resized)
        _tile_photo_cache[key] = photo
        return photo
    except Exception:
        return None


def _get_back_photo(width: int, height: int):
    """获取牌背PhotoImage（带缓存）"""
    key = (width, height)
    if key in _back_photo_cache:
        return _back_photo_cache[key]
    pil_img = _back_pil_cache.get('back')
    if pil_img is None:
        return None
    try:
        resized = pil_img.resize((width, height), Image.LANCZOS)
        photo = ImageTk.PhotoImage(resized)
        _back_photo_cache[key] = photo
        return photo
    except Exception:
        return None


def make_font(size, weight='normal'):
    for family in ['Microsoft YaHei', 'SimHei', 'Arial']:
        try:
            return tkfont.Font(family=family, size=size, weight=weight)
        except:
            pass
    return ('Arial', size, weight)


# ====================== 麻将牌绘制 ======================
class TileDraw:
    @staticmethod
    def get_tile_style(tile_id):
        name = TILE_NAMES.get(tile_id, '')
        if '万' in name: return ('#1B5E40', '#A5D6A7', '#0D3B28')
        if '筒' in name: return ('#1A5276', '#AED6F1', '#0E3455')
        if '条' in name: return ('#2E7D32', '#C8E6C9', '#1B5E20')
        # 字牌统一红色
        if tile_id >= 31: return ('#CC0000', '#FFAAAA', '#7F0000')
        return ('#795548', '#D7CCC8', '#4E342E')

    @staticmethod
    def draw(canvas, x, y, tile_id, selected=False, selectable=True, tile_size='normal'):
        w = 38 if tile_size == 'small' else TILE_W
        h = 50 if tile_size == 'small' else TILE_H
        col_main, col_light, col_dark = TileDraw.get_tile_style(tile_id)
        tile_name = TILE_NAMES.get(tile_id, str(tile_id))
        tag = f'_tile_{tile_id}_{x}_{y}'

        # 尝试用图片绘制
        photo = _get_tile_photo(tile_id, w, h)
        if photo is not None:
            if selected:
                canvas.create_rectangle(x-3, y-3, x+w+3, y+h+3, fill='', outline=C_GOLD_BRIGHT, width=2)
            canvas.create_image(x, y, anchor='nw', image=photo, tags=(tag,))
            return

        # 图片不存在时 fallback 到文字绘制
        bg = '#FFF8DC' if selected else (C_TILE_BG if selectable else '#9E9E9E')
        if selected:
            canvas.create_rectangle(x-3, y-3, x+w+3, y+h+3, fill='', outline=C_GOLD_BRIGHT, width=2)
        canvas.create_rectangle(x, y, x+w, y+h, fill=bg, outline=col_dark, width=2, tags=(tag,))
        top_h = 6 if tile_size == 'small' else 8
        canvas.create_rectangle(x+2, y+2, x+w-2, y+top_h, fill=col_light, outline='', tags=(tag,))
        fsize = 12 if tile_size == 'small' else TILE_FONT_SIZE
        canvas.create_text(x+w//2, y+h//2+2, text=tile_name, font=make_font(fsize, 'bold'),
                          fill=col_dark, anchor='center', tags=(tag,))


class WinAnimation:
    """胡牌动画：翠绿/白色粒子爆炸 + “胡”字放大"""

    def __init__(self, parent, callback=None):
        self.parent = parent
        self.callback = callback
        self.particles = []
        self.hu_scale = 0
        self.running = True

        # 全屏透明Canvas
        self.canvas = tk.Canvas(parent, width=1280, height=800, bg='', highlightthickness=0)
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.canvas.lift()

        # 粒子颜色：翠绿 + 白色
        self.colors = ['#1B5E40', '#2E7D52', '#3CB371', '#90EE90', '#FFFFFF', '#F5F5F5']

        # 创建粒子
        cx, cy = 640, 400
        for _ in range(60):
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(3, 12)
            self.particles.append({
                'x': cx, 'y': cy,
                'vx': math.cos(angle) * speed,
                'vy': math.sin(angle) * speed,
                'size': random.randint(4, 12),
                'color': random.choice(self.colors),
                'alpha': 1.0
            })

        self._animate()

    def _animate(self):
        if not self.running:
            return

        self.canvas.delete('all')

        # 绘制粒子
        for p in self.particles:
            if p['alpha'] > 0:
                x, y = p['x'], p['y']
                s = p['size']
                self.canvas.create_oval(x-s, y-s, x+s, y+s, fill=p['color'], outline='')
                p['x'] += p['vx']
                p['y'] += p['vy']
                p['vy'] += 0.15  # 重力
                p['alpha'] -= 0.008

        # 绘制“胡”字（放大效果）
        if self.hu_scale < 120:
            self.hu_scale += 4
        cx, cy = 640, 400
        fsize = int(self.hu_scale)
        if fsize > 0:
            self.canvas.create_text(cx, cy, text='胡', font=make_font(fsize, 'bold'),
                                    fill='#FFD700', anchor='center')

        self.parent.after(30, self._animate)

    def stop(self):
        self.running = False
        self.canvas.destroy()
        if self.callback:
            self.callback()


class MahjongGameAdapter:
    """游戏适配层"""

    def __init__(self):
        self.game = MahjongGame()
        self.player_hand = []
        self.ai_hands = {}
        self.ai_melds = {}  # AI副露 {'east': [], 'north': [], 'west': []}
        self.melds = [[], [], [], []]  # 副露
        self.discard_pile = []
        self.discard_pools = {'east': [], 'north': [], 'west': []}
        self.wall = []

    def start_game(self):
        self.game = MahjongGame()
        self.game.deal()
        self.player_hand = sorted(self.game.players_tiles[0])
        self.ai_hands = {
            'north': sorted(self.game.players_tiles[2]),
            'east':  sorted(self.game.players_tiles[1]),
            'west':  sorted(self.game.players_tiles[3]),
        }
        self.ai_melds = {'east': [], 'north': [], 'west': []}
        self.melds = [[], [], [], []]
        self.discard_pile = []
        self.discard_pools = {'east': [], 'north': [], 'west': []}
        self.wall = self.game.wall if hasattr(self.game, 'wall') else []
        self.game.discard_history = [[] for _ in range(4)]

    def draw_player_tile(self):
        t = self.game.draw_for(0)
        if t:
            self.player_hand.append(t)
            self.player_hand.sort()
        return t

    def player_discard(self, tile_idx):
        tile = self.player_hand.pop(tile_idx)
        self.game.discard(0, tile)
        return tile

    def ai_discard(self, position):
        pos_map = {'north': 2, 'east': 1, 'west': 3}
        pid = pos_map.get(position, 0)
        hand = self.ai_hands.get(position, [])
        if not hand:
            return None
        tile = hand[0]
        hand.remove(tile)
        self.game.discard(pid, tile)
        return tile

    def can_pong(self, tile: int) -> bool:
        """玩家能否碰"""
        return self.player_hand.count(tile) >= 2

    def can_kong(self, tile: int) -> bool:
        """玩家能否杠"""
        return self.player_hand.count(tile) >= 3

    def can_chi(self, tile: int) -> list:
        """玩家能吃的组合列表"""
        return get_chi_combos(self.player_hand, tile)

    def do_pong(self, tile: int):
        self.player_hand.remove(tile)
        self.player_hand.remove(tile)
        self.melds[0].append(('碰', [tile]*3))
        self.discard_pile = [t for t in self.discard_pile if t != tile]

    def do_kong(self, tile: int):
        for _ in range(3):
            self.player_hand.remove(tile)
        self.melds[0].append(('明杠', [tile]*4))
        self.discard_pile = [t for t in self.discard_pile if t != tile]

    def do_chi(self, combo: list):
        t1, t2 = combo[1], combo[2]
        self.player_hand.remove(t1)
        self.player_hand.remove(t2)
        self.melds[0].append(('吃', sorted(combo)))
        self.discard_pile = [t for t in self.discard_pile if combo[0] not in self.discard_pile or t != combo[0]]

    def can_win(self) -> bool:
        return can_form_meld(self.player_hand)

    def remaining(self) -> int:
        return self.game.remaining()


# ====================== 主窗口 ======================
class GameWindow:
    def __init__(self, username, on_logout=None, stake=0, room_name=''):
        self.username = username
        self.on_logout = on_logout
        self.stake = stake
        self.room_name = room_name
        # 随机座位
        self.player_wind = random.choice(['东', '南', '西', '北'])
        wind_order = ['东', '南', '西', '北']
        pidx = wind_order.index(self.player_wind)
        self.ai_winds = {
            'east':  wind_order[(pidx + 1) % 4],   # 下家
            'north': wind_order[(pidx + 2) % 4],   # 对家
            'west':  wind_order[(pidx + 3) % 4],   # 上家
        }
        self.root = tk.Tk()
        self.root.title(f'周润麻 - {username} [{room_name}] 底分{stake}')
        self.root.configure(bg=C_DARK_BG)
        # 设置窗口图标（红中）
        if os.path.exists(ICON_PATH):
            try:
                self.root.iconbitmap(ICON_PATH)
            except Exception:
                pass
        W, H = 1280, 800
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f'{W}x{H}+{(sw-W)//2}+{(sh-H)//2}')
        self.root.resizable(False, False)

        self.game = MahjongGameAdapter()
        self.game_core = self.game.game
        self.strategy = StrategyEngine(self.game_core)
        self.strategy_mode = 'safe'

        # ── 神经网络推荐器 ──────────────────────────────────
        self.nn_rec = None
        if _NN_AVAILABLE:
            try:
                model_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'discard_model.pt')
                self.nn_rec = NNRecommender(model_path)
                print('[NN] 神经网络推荐器已加载')
            except Exception as e:
                print(f'[NN] 加载失败，回退规则系统: {e}')
        self.game_started = False
        self.my_turn = False
        self.waiting_claim = False
        self.selected_tile_idx = None
        self.stats = {'discards': 0, 'draws': 0, 'wins': 0, 'losses': 0}
        self._claim_from_pos_idx = -1
        self._discarding = False  # 出牌锁，防止一回合多次出牌

        # ── 神经网络数据收集 ──────────────────────────────────
        self._data_records = []   # 当前局决策记录
        self._current_round = 0   # 当前轮次
        self._game_won = False   # 本局是否赢
        self._data_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'discard_records.jsonl')
        self._data_dir = os.path.dirname(self._data_path)

        # ── 神经网络数据记录 ──────────────────────────────────
        self._record_count = 0   # 累计局数（用于估算轮次）

        def _build_features(hand, all_discs, shanten):
            """构建71维特征向量（兼容ai_trainer.py）"""
            cnt34 = [0] * 34
            for t in hand:
                if 1 <= t <= 34: cnt34[t - 1] += 1
            disc_cnt = [0] * 34
            for t in all_discs:
                if 1 <= t <= 34: disc_cnt[t - 1] += 1
            hand_f = [c / 4.0 for c in cnt34]
            disc_f = [min(c / 4.0, 1.0) for c in disc_cnt]
            scalar = [shanten / 8.0, self._current_round / 17.0, 0.0]
            return hand_f + disc_f + scalar

        def _record_discard(hand_before, all_discs, shanten_before, chosen):
            """记录一次弃牌决策"""
            import json
            feat = _build_features(hand_before, all_discs, shanten_before)
            test_hand = [t for t in hand_before if t != chosen]
            record = {
                'features': feat,
                'discard': chosen,
                'won': False,
                'shanten_before': shanten_before,
                'shanten_after': self.strategy.get_shanten(test_hand),
                'round': self._current_round,
                'wind': 0,
            }
            self._data_records.append(record)
            self._current_round += 1

        def _flush_game_data(won):
            """当局结束时，回填won字段并写入文件"""
            import json, os
            os.makedirs(self._data_dir, exist_ok=True)
            for r in self._data_records:
                r['won'] = won
            with open(self._data_path, 'a', encoding='utf-8') as f:
                for r in self._data_records:
                    f.write(json.dumps(r, ensure_ascii=False) + '\n')
            self._data_records = []
            self._current_round = 0

        # 绑定到实例
        self._record_discard = _record_discard
        self._flush_game_data = _flush_game_data

        self._build_ui()
        self.root.mainloop()

    def _set_bg_image(self):
        try:
            from PIL import Image, ImageTk
            base_dir = sys._MEIPASS if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
            bg_path = os.path.join(base_dir, 'bg_big.jpg')
            if not os.path.exists(bg_path):
                bg_path = os.path.join(os.path.dirname(sys.executable), 'bg_big.jpg')
            if os.path.exists(bg_path):
                img = Image.open(bg_path).convert('RGB').resize((1280, 800), Image.LANCZOS)
                self._bg_photo = ImageTk.PhotoImage(img)
                self.main_canvas.create_image(0, 0, anchor='nw', image=self._bg_photo, tags='bg')
                self.main_canvas.tag_lower('bg')
        except:
            pass

    def _build_ui(self):
        self.main_canvas = tk.Canvas(self.root, bg=C_GREEN_DEEP, highlightthickness=0)
        self.main_canvas.pack(fill='both', expand=True)
        self._set_bg_image()
        self.main_canvas.create_rectangle(0, 0, 1280, 3, fill=C_GOLD, outline='')
        self.main_canvas.create_rectangle(0, 797, 1280, 800, fill=C_GOLD, outline='')

        # 左侧面板
        left_frame = tk.Frame(self.root, bg=C_PANEL_BG, width=220)
        left_frame.place(x=5, y=8, width=218, height=784)
        self._build_left_panel(left_frame)

        # 右侧面板
        right_frame = tk.Frame(self.root, bg=C_PANEL_BG, width=220)
        right_frame.place(x=1057, y=8, width=218, height=784)
        self._build_right_panel(right_frame)

        # 中央牌桌
        cx, cy, cw, ch = 228, 8, 826, 784

        # 北家手牌
        self.north_canvas = tk.Canvas(self.root, width=550, height=50, bg=C_GREEN_DEEP, highlightthickness=0)
        self.main_canvas.create_window(cx + cw//2, cy + 38, window=self.north_canvas, anchor='center')
        self._north_label_id = self.main_canvas.create_text(cx + cw//2, cy + 10, text=f'{self.ai_winds["north"]}（对家）', font=make_font(10), fill=C_GRAY_MID, anchor='n')
        # 北家副露区
        self.north_meld_canvas = tk.Canvas(self.root, width=550, height=55, bg=C_GREEN_DEEP, highlightthickness=0)
        self.main_canvas.create_window(cx + cw//2, cy + 92, window=self.north_meld_canvas, anchor='center')

        # 西家手牌（增大尺寸）
        self.west_canvas = tk.Canvas(self.root, width=80, height=300, bg=C_GREEN_DEEP, highlightthickness=0)
        self.main_canvas.create_window(cx + 50, cy + 280, window=self.west_canvas, anchor='center')
        self._west_label_id = self.main_canvas.create_text(cx + 50, cy + 120, text=f'{self.ai_winds["west"]}（上家）', font=make_font(10), fill=C_GRAY_MID, anchor='n')
        # 西家副露区（增大）
        self.west_meld_canvas = tk.Canvas(self.root, width=80, height=120, bg=C_GREEN_DEEP, highlightthickness=0)
        self.main_canvas.create_window(cx + 50, cy + 500, window=self.west_meld_canvas, anchor='center')

        # 东家手牌（增大尺寸）
        self.east_canvas = tk.Canvas(self.root, width=80, height=300, bg=C_GREEN_DEEP, highlightthickness=0)
        self.main_canvas.create_window(cx + cw - 50, cy + 280, window=self.east_canvas, anchor='center')
        self._east_label_id = self.main_canvas.create_text(cx + cw - 50, cy + 120, text=f'{self.ai_winds["east"]}（下家）', font=make_font(10), fill=C_GRAY_MID, anchor='n')
        # 东家副露区（增大）
        self.east_meld_canvas = tk.Canvas(self.root, width=80, height=120, bg=C_GREEN_DEEP, highlightthickness=0)
        self.main_canvas.create_window(cx + cw - 50, cy + 500, window=self.east_meld_canvas, anchor='center')

        # 弃牌池（上移避免与副露重叠）
        self.table_canvas = tk.Canvas(self.root, width=640, height=340, bg=C_GREEN_DEEP, highlightthickness=0)
        self.main_canvas.create_window(cx + cw//2, cy + 240, window=self.table_canvas, anchor='center')
        self.main_canvas.create_rectangle(cx + cw//2 - 282, cy + 108, cx + cw//2 + 282, cy + 372, outline=C_GOLD, width=2)

        # 状态标签
        self.table_label = tk.Label(self.root, text='点击「新游戏」开始', font=make_font(11, 'bold'), bg=C_GREEN_DEEP, fg=C_GOLD)
        self.main_canvas.create_window(cx + cw//2, cy + 395, window=self.table_label, anchor='center')

        # 吃碰杠胡 按钮——用 place 直接定位，绕过 canvas 事件拦截
        self.claim_frame = tk.Frame(self.root, bg=C_GREEN_DEEP)
        self.claim_frame.place(x=cx + cw//2, y=cy + 430, anchor='n')
        self.btn_hu = tk.Button(self.claim_frame, text='胡', font=make_font(14, 'bold'), width=6, bg='#CC0000', fg='white',
                               command=lambda: self._on_claim('hu'), state='disabled')
        self.btn_kong = tk.Button(self.claim_frame, text='杠', font=make_font(14, 'bold'), width=6, bg='#1A5276', fg='white',
                                 command=lambda: self._on_claim('kong'), state='disabled')
        self.btn_pong = tk.Button(self.claim_frame, text='碰', font=make_font(14, 'bold'), width=6, bg='#0B3D2E', fg='white',
                                 command=lambda: self._on_claim('pong'), state='disabled')
        self.btn_chi = tk.Button(self.claim_frame, text='吃', font=make_font(14, 'bold'), width=6, bg='#2E7D32', fg='white',
                               command=lambda: self._on_claim('chi'), state='disabled')
        self.btn_skip_claim = tk.Button(self.claim_frame, text='跳过', font=make_font(12), width=6, bg=C_GRAY_MID, fg='white',
                                        command=lambda: self._on_claim('skip'), state='disabled')
        for btn in [self.btn_hu, self.btn_kong, self.btn_pong, self.btn_chi, self.btn_skip_claim]:
            btn.pack(side='left', padx=4, pady=4)
        # 手牌区（按钮下方，上移）
        self.hand_canvas = tk.Canvas(self.root, width=820, height=105, bg=C_GREEN_DEEP, highlightthickness=0, cursor='hand2')
        self.hand_canvas.place(x=cx + cw//2, y=cy + 530, anchor='center')
        self.hand_canvas.bind('<Button-1>', self._on_hand_click)
        self.hand_canvas.bind('<Double-Button-1>', self._on_hand_double_click)

        # 玩家副露区（手牌下方）——用 place 绕过 canvas 事件拦截
        self.player_meld_canvas = tk.Canvas(self.root, width=820, height=60, bg=C_GREEN_DEEP, highlightthickness=0)
        self.player_meld_canvas.place(x=cx + cw//2, y=cy + 620, anchor='center')

        # 金色边框（覆盖手牌+副露）
        self.main_canvas.create_rectangle(cx + 10, cy + 480, cx + cw - 10, cy + 655, outline=C_GOLD, width=2)
        self.main_canvas.create_text(cx + 30, cy + 485, text='🀄 你的手牌', font=make_font(13, 'bold'), fill=C_GOLD, anchor='w')
        self.hand_info_label = tk.Label(self.root, text='', font=make_font(10), bg=C_GREEN_DEEP, fg=C_GRAY_LIGHT)
        self.main_canvas.create_window(cx + cw - 30, cy + 485, window=self.hand_info_label, anchor='e')

    def _build_left_panel(self, parent):
        parent.columnconfigure(0, weight=1)

        tk.Label(parent, text='出牌策略', font=make_font(12, 'bold'), bg=C_PANEL_BG, fg=C_GOLD).pack(pady=(8, 4))
        btn_frame = tk.Frame(parent, bg=C_PANEL_BG)
        btn_frame.pack()
        self.btn_safe = tk.Button(btn_frame, text='🛡 安全', font=make_font(11, 'bold'), bg=C_GREEN_DARK, fg=C_GOLD_BRIGHT,
                                  relief='sunken', bd=2, command=lambda: self._set_strategy('safe'))
        self.btn_safe.pack(side='left', padx=3)
        self.btn_aggressive = tk.Button(btn_frame, text='⚔ 激进', font=make_font(11, 'bold'), bg=C_GREEN_DEEP, fg=C_GRAY_LIGHT,
                                        relief='raised', bd=2, command=lambda: self._set_strategy('aggressive'))
        self.btn_aggressive.pack(side='left', padx=3)

        tk.Label(parent, text='📊 出牌分析', font=make_font(12, 'bold'), bg=C_PANEL_BG, fg=C_GOLD).pack(pady=(10, 2))
        analysis_frame = tk.Frame(parent, bg=C_GREEN_DEEP, highlightbackground=C_GREEN_DARK, highlightthickness=2)
        analysis_frame.pack(fill='both', expand=True, padx=5, pady=2)
        scroll = tk.Scrollbar(analysis_frame)
        scroll.pack(side='right', fill='y')
        self.analysis_text = tk.Text(analysis_frame, width=24, height=18, bg=C_PANEL_BG, fg='#DDDDDD',
                                     font=make_font(10), wrap='word', yscrollcommand=scroll.set, relief='flat', bd=0)
        self.analysis_text.pack(side='left', fill='both', expand=True, padx=5, pady=3)
        scroll.config(command=self.analysis_text.yview)

        btn_frame2 = tk.Frame(parent, bg=C_PANEL_BG)
        btn_frame2.pack(fill='x', padx=5, pady=(5, 0))
        self.btn_discard = tk.Button(btn_frame2, text='出牌', font=make_font(14, 'bold'), bg=C_GREEN_MID, fg=C_GOLD_BRIGHT,
                                     relief='raised', bd=3, command=self._player_discard, state='disabled')
        self.btn_discard.pack(fill='x', pady=2, ipady=6)
        self.btn_skip = tk.Button(btn_frame2, text='跳过摸牌', font=make_font(12), bg=C_GREEN_DEEP, fg=C_GRAY_LIGHT,
                                  relief='raised', bd=2, command=self._skip_draw, state='disabled')
        self.btn_skip.pack(fill='x', pady=2, ipady=4)
        self.btn_new = tk.Button(btn_frame2, text='🎴 新游戏', font=make_font(12, 'bold'), bg=C_GREEN_DEEP, fg=C_GOLD,
                                 relief='raised', bd=2, command=self._start_new_game)
        self.btn_new.pack(fill='x', pady=2, ipady=4)

        self.status_bar = tk.Label(parent, text='等待开始...', font=make_font(10), bg=C_PANEL_BG, fg=C_GOLD, anchor='w', padx=5)
        self.status_bar.pack(fill='x', pady=(3, 0))

        # 麻豆 + 座位信息
        info_frame = tk.Frame(parent, bg=C_PANEL_BG)
        info_frame.pack(fill='x', padx=5, pady=(4, 0))
        madou = user_system.get_madou(self.username) if self.username else 9191
        self.madou_label = tk.Label(info_frame, text=f'💰 {madou}', font=make_font(11, 'bold'), bg=C_PANEL_BG, fg=C_GOLD, anchor='w')
        self.madou_label.pack(side='left')
        self.wind_label = tk.Label(info_frame, text=f'🧭 {self.player_wind}', font=make_font(11, 'bold'), bg=C_PANEL_BG, fg=C_GOLD, anchor='e')
        self.wind_label.pack(side='right')

        # 退出登录按钮
        self.btn_logout = tk.Button(parent, text='🚪 退出登录', font=make_font(11, 'normal'),
                                    bg=C_GREEN_DEEP, fg=C_GRAY_LIGHT,
                                    activebackground='#1A1A1A', activeforeground='#FF6666',
                                    relief='raised', bd=2, cursor='hand2',
                                    command=self._logout)
        self.btn_logout.pack(fill='x', padx=5, pady=(6, 4))

    def _build_right_panel(self, parent):
        tk.Label(parent, text='📜 操作日志', font=make_font(12, 'bold'), bg=C_PANEL_BG, fg=C_GOLD).pack(pady=(8, 5))
        log_frame = tk.Frame(parent, bg=C_GREEN_DEEP, highlightbackground=C_GREEN_DARK, highlightthickness=2)
        log_frame.pack(fill='both', expand=True, padx=5, pady=(0, 5))
        scroll = tk.Scrollbar(log_frame)
        scroll.pack(side='right', fill='y')
        self.log_text = tk.Text(log_frame, width=24, height=22, bg=C_PANEL_BG, fg='#CCCCCC',
                                font=make_font(10), wrap='word', yscrollcommand=scroll.set, relief='flat', bd=0)
        self.log_text.pack(side='left', fill='both', expand=True, padx=5, pady=3)
        scroll.config(command=self.log_text.yview)

    # ─── 游戏逻辑 ────────────────────────────────────────
    def _start_new_game(self):
        self.log('[系统] 🎴 开始新游戏，发牌中...')
        # 每局随机座位
        self.player_wind = random.choice(['东', '南', '西', '北'])
        wind_order = ['东', '南', '西', '北']
        pidx = wind_order.index(self.player_wind)
        self.ai_winds = {
            'east':  wind_order[(pidx + 1) % 4],
            'north': wind_order[(pidx + 2) % 4],
            'west':  wind_order[(pidx + 3) % 4],
        }
        # 更新UI标签
        self.wind_label.config(text=f'🧭 {self.player_wind}')
        self.main_canvas.itemconfigure(self._north_label_id, text=f'{self.ai_winds["north"]}（对家）')
        self.main_canvas.itemconfigure(self._west_label_id, text=f'{self.ai_winds["west"]}（上家）')
        self.main_canvas.itemconfigure(self._east_label_id, text=f'{self.ai_winds["east"]}（下家）')
        self.game.start_game()
        self.game_started = True
        self.my_turn = True
        self.selected_tile_idx = None
        self.stats = {'discards': 0, 'draws': 0, 'wins': 0, 'losses': 0}
        # 发牌动画
        self._animate_deal(callback=self._after_deal)
        self.status_bar.config(text='发牌中...')

    def _after_deal(self):
        self._refresh_all()
        self.btn_discard.config(state='disabled')
        self.btn_skip.config(state='normal')
        self._disable_claims()
        self.table_label.config(text='你的回合 - 请选择手牌打出')
        self.status_bar.config(text='新游戏已开始')

    def _refresh_all(self):
        self._refresh_hand_canvas()
        self._refresh_analysis()
        self._update_table()
        self._draw_ai_hands()
        self._draw_melds()

    # ─── 飞行动画方法 ──────────────────────────────────
    def _clear_flying_tiles(self):
        """清除所有飞行中的牌（用tag批量删除）"""
        if hasattr(self, '_flying_ids') and self._flying_ids:
            for fid in self._flying_ids:
                try:
                    self.hand_canvas.delete(fid)
                except:
                    pass
            self._flying_ids = []
        if hasattr(self, '_anim_photos'):
            self._anim_photos = []

    def _fly_tile_to_hand(self, tile, target_x, start_x, callback=None):
        """单张牌飞行动画（在hand_canvas上从start_x飞到target_x）"""
        tw = TILE_W
        y = 22
        photo = _get_tile_photo(tile, tw, TILE_H)
        if not photo:
            print(f'[FLY] tile {tile} photo is None!')
            if callback: callback()
            return
        fly_id = self.hand_canvas.create_image(start_x, y, anchor='nw', image=photo)
        print(f'[FLY] tile={tile} start={start_x} target={target_x} fid={fly_id}')
        if not hasattr(self, '_anim_photos'): self._anim_photos = []
        self._anim_photos.append(photo)
        if not hasattr(self, '_flying_ids'): self._flying_ids = []
        self._flying_ids.append(fly_id)
        self.hand_canvas.addtag_withtag('flying_tile', fly_id)
        steps = 12
        dx = (target_x - start_x) / steps
        # 用局部状态变量避免闭包歧义
        state = {'s': 0, 'fid': fly_id}
        def move():
            if state['s'] >= steps:
                print(f'[FLY] done, tile={tile}')
                # 不删除飞行牌，让外层统一刷新（避免闪烁和竞争）
                if callback: callback()
                return
            self.hand_canvas.move(state['fid'], dx, 0)
            state['s'] += 1
            self.root.after(20, move)
        move()

    def _animate_deal(self, callback=None):
        """发牌动画：13张牌从右侧逐张飞入手牌区"""
        hand = self.game.player_hand
        if not hand: 
            print('[DEAL] hand empty!')
            if callback: callback()
            return
        n = len(hand)
        print(f'[DEAL] Starting deal animation, n={n}')
        tw = TILE_W
        canvas_w = 820
        total_w = n * tw + (n - 1) * 4
        start_x = max(10, (canvas_w - total_w) // 2)
        self.hand_canvas.delete('all')
        # 用状态变量彻底避免闭包歧义
        state = {'i': 0}
        def show_next():
            print(f'[DEAL] show_next i={state["i"]} n={n}')
            if state['i'] >= n:
                print('[DEAL] all done, clearing flying tiles')
                self._clear_flying_tiles()
                self._refresh_hand_canvas()
                if callback: callback()
                return
            target = start_x + state['i'] * (tw + 4)
            def on_fly_done():
                print(f'[DEAL] fly done i={state["i"]}')
                state['i'] += 1
                self.root.after(60, show_next)
            self._fly_tile_to_hand(hand[state['i']], target, canvas_w + 20, on_fly_done)
        show_next()

    def _animate_draw(self, tile, callback=None):
        """摸牌动画：一张牌飞到手牌最右侧，与手牌间隔一张牌距离"""
        hand = self.game.player_hand[:-1]  # 除新牌外的手牌
        tw, gap = TILE_W, 4
        canvas_w = 820
        n = len(hand)
        total_w = (n+1) * tw + n * gap
        start_x = max(10, (canvas_w - total_w) // 2)
        # 新牌落点：最右侧 + 间隔一张牌
        target_x = start_x + n * (tw + gap) + (tw + gap)
        # 先刷新已有手牌
        self._refresh_hand_canvas()
        # 延迟后飞入新牌
        def fly_new():
            def on_fly_done():
                print('[DRAW] fly done, clearing and refreshing')
                self._clear_flying_tiles()
                self._refresh_hand_canvas()
                if callback: callback()
            self._fly_tile_to_hand(tile, target_x, canvas_w + 20, on_fly_done)
        self.root.after(80, fly_new)

    def _refresh_hand_canvas(self):
        self.hand_canvas.delete('all')
        hand = self.game.player_hand
        n = len(hand)
        if n == 0:
            return
        canvas_w = 820
        tw, gap = TILE_W, 4
        total_w = n * tw + (n - 1) * gap
        start_x = max(10, (canvas_w - total_w) // 2)

        # 推荐牌 - 14张时实时给出推荐
        recommend_idx = None
        recommend_source = ''
        if self.game_started and self.my_turn and len(hand) % 3 == 2:
            # 优先使用神经网络推荐
            if self.nn_rec is not None:
                try:
                    all_discs = []
                    for pos_discs in self.game_core.discard_history:
                        all_discs.extend(pos_discs)
                    nn_tile = self.nn_rec.recommend(hand, all_discs, calc_shanten(hand),
                                                     round_num=self._current_round, wind=0)
                    if nn_tile is not None:
                        for i, t in enumerate(hand):
                            if t == nn_tile:
                                recommend_idx = i
                                break
                        recommend_source = '🧠AI'
                except Exception as e:
                    print(f'[NN] recommend error: {e}')
            # fallback到规则推荐
            if recommend_idx is None:
                try:
                    if hasattr(self, 'current_options') and self.current_options:
                        best_tile = self.current_options[0]['tile']
                        for i, t in enumerate(hand):
                            if t == best_tile:
                                recommend_idx = i
                                break
                        recommend_source = '📋规则'
                except:
                    pass

        for i, tile_id in enumerate(hand):
            x = start_x + i * (tw + gap)
            y = 22
            TileDraw.draw(self.hand_canvas, x, y, tile_id, selected=(i == self.selected_tile_idx))
            if i == recommend_idx:
                label = f'⭐{recommend_source}' if recommend_source else '⭐推荐'
                self.hand_canvas.create_text(x + tw//2, y - 4, text=label, anchor='s', font=make_font(9, 'bold'), fill=C_GOLD_BRIGHT)

        self.hand_info_label.config(text=f'{n}张 向听:{calc_shanten(hand)}')

    def _refresh_analysis(self):
        self.analysis_text.delete('1.0', 'end')
        if not self.game_started:
            self.analysis_text.insert('end', '点击「新游戏」开始')
            return
        hand = self.game.player_hand
        if len(hand) == 0:
            self.analysis_text.insert('end', '等待操作...')
            return
        # 只有轮到玩家出牌时才显示分析（手牌数符合出牌条件）
        if not self.my_turn:
            self.analysis_text.insert('end', f'等待你的回合（{len(hand)}张）...')
            return
        # 手牌数过少无法出牌时跳过
        if len(hand) <= 1:
            self.analysis_text.insert('end', f'手牌不足（{len(hand)}张）')
            return
        # 尝试出牌分析-模拟打出每张牌的效果
        try:
            # 手牌14张(摸后)、12张(碰/吃/杠后)等情况都能分析
            test_hand = hand.copy()
            current_shanten = calc_shanten(test_hand)
            if len(test_hand) % 3 == 2:
                options = self.strategy.evaluate_all_discards(hand, self.strategy_mode)
            else:
                # 手牌不是14张时，手动评估每张牌
                options = []
                evaluated = set()
                for tile in hand:
                    if tile in evaluated:
                        continue
                    evaluated.add(tile)
                    test = hand.copy()
                    test.remove(tile)
                    new_s = calc_shanten(test)
                    eff = 0
                    for t_check in range(1, 38):
                        test2 = test + [t_check]
                        if calc_shanten(test2) < new_s:
                            eff += 1
                    # 改进评分算法，让分数有区分度
                    # 1. 向听数权重最高（尽快听牌）
                    # 2. 进张数次之（多听口）
                    # 3. 危险度惩罚（避免点炮）
                    # 4. 牌型奖励（保留搭子、顺子潜力）
                    danger = 1 if tile_suit(tile) == 3 else (3 if tile_digit(tile) in [4, 5, 6] else 2)
                    
                    # 【增强】搭子评分系统
                    suit = tile_suit(tile)
                    num = tile_digit(tile)
                    pair_bonus = 0
                    
                    # 检测顺子潜力（三连张）
                    if suit < 3 and 1 <= num <= 7:  # 数牌才检测顺子
                        if tile in test and tile + 1 in test and tile + 2 in test:
                            pair_bonus += 15  # 三连张，顺子雏形
                        elif tile in test and tile + 1 in test:
                            pair_bonus += 10  # 两面搭
                        elif tile - 1 in test and tile + 1 in test:
                            pair_bonus += 8   # 嵌张搭
                        elif tile - 2 in test and tile - 1 in test:
                            pair_bonus += 10  # 两面搭（位置不同）
                    
                    # 对子评分
                    if tile in test:
                        pair_count = test.count(tile)
                        if pair_count >= 2:
                            pair_bonus += 12  # 刻子潜力
                        else:
                            pair_bonus += 7   # 对子
                    
                    # 两面搭补充检测
                    if suit < 3 and num >= 2 and num <= 8:
                        if tile - 1 in test:
                            pair_bonus += 5
                        if tile + 1 in test:
                            pair_bonus += 5
                    
                    # 边张搭（1-2, 8-9）
                    if suit < 3:
                        if num == 1 and tile + 1 in test:
                            pair_bonus += 6
                        elif num == 9 and tile - 1 in test:
                            pair_bonus += 6
                    
                    # 安全模式：增加危险惩罚
                    if self.strategy_mode == 'safe':
                        danger_penalty = danger * 20
                    else:
                        danger_penalty = danger * 8
                    
                    # 【改进】新评分公式：提高搭子权重
                    score = -new_s * 50 + eff * 15 + pair_bonus - danger_penalty
                    
                    # 向听数相同的情况下，用进张数和搭子数区分
                    if new_s == current_shanten:
                        score += eff * 5 + pair_bonus * 2
                    options.append({
                        'tile': tile,
                        'tile_name': TILE_NAMES.get(tile, str(tile)),
                        'score': round(score, 1),
                        'shanten': new_s,
                        'effective': eff,
                        'danger': danger,
                        'reason': f"预计{new_s}向听 进张{eff}张",
                    })
                options.sort(key=lambda x: x['score'], reverse=True)
        except Exception as e:
            self.analysis_text.insert('end', f'分析出错: {e}')
            return
        if not options:
            self.analysis_text.insert('end', '无法分析')
            self.current_options = []
            return
        # 保存推荐结果供手牌高亮使用
        self.current_options = options
        mode_str = '🛡安全' if self.strategy_mode == 'safe' else '⚔激进'

        # 神经网络评分（如果可用）
        nn_scores = None
        if self.nn_rec is not None and len(hand) % 3 == 2:
            try:
                all_discs = []
                for pos_discs in self.game_core.discard_history:
                    all_discs.extend(pos_discs)
                nn_scores = self.nn_rec.get_scores(hand, all_discs, calc_shanten(hand),
                                                     round_num=self._current_round, wind=0)
            except Exception as e:
                print(f'[NN] get_scores error: {e}')

        if nn_scores is not None:
            # NN可用：用NN分数排序，规则分数作为参考
            for item in options:
                tile_id = item['tile']
                item['nn_score'] = nn_scores[tile_id - 1] if tile_id - 1 < len(nn_scores) else 0
            # 按NN分数降序排序
            options.sort(key=lambda x: x['nn_score'], reverse=True)
            self.current_options = options  # 更新为NN排序结果
            
            self.analysis_text.insert('end', f'【🧠AI推荐 + {mode_str}】\n\n')
            for i, item in enumerate(options[:8]):
                marker = '⭐' if i == 0 else '  '
                line = f"{marker}【{item['tile_name']}】AI:{item['nn_score'] + 5.0:.1f} 规则:{item['score']:.0f}\n  {item['shanten']}向听 进张{item['effective']}张\n  {item['reason']}\n\n"
                self.analysis_text.insert('end', line)
        else:
            # NN不可用：用规则分数排序（后备）
            self.analysis_text.insert('end', f'【{mode_str}】\n\n')
            for i, item in enumerate(options[:8]):
                marker = '⭐' if i == 0 else '  '
                line = f"{marker}【{item['tile_name']}】评分:{item['score']:.0f}\n  {item['shanten']}向听 进张{item['effective']}张\n  {item['reason']}\n\n"
                self.analysis_text.insert('end', line)

    def _update_table(self):
        self.table_canvas.delete('all')
        # 显示各玩家弃牌（canvas已增大为640x340）
        tw_s = 28
        # 北家弃牌（上方）
        for i, t in enumerate(self.game.game.discard_history[2]):
            col, row = i % 19, i // 19
            TileDraw.draw(self.table_canvas, 10 + col * 32, 10 + row * 36, t, tile_size='small')
        # 玩家弃牌（下方）
        for i, t in enumerate(self.game.game.discard_history[0]):
            col, row = i % 19, i // 19
            TileDraw.draw(self.table_canvas, 10 + col * 32, 230 + row * 36, t, tile_size='small')
        # 西家弃牌（左下）
        for i, t in enumerate(self.game.game.discard_history[3]):
            row = i % 9
            col = i // 9
            TileDraw.draw(self.table_canvas, 10 + col * 34, 70 + row * 38, t, tile_size='small')
        # 东家弃牌（右下）
        for i, t in enumerate(self.game.game.discard_history[1]):
            row = i % 9
            col = i // 9
            TileDraw.draw(self.table_canvas, 340 + col * 34, 70 + row * 38, t, tile_size='small')

    def _draw_ai_hands(self):
        for pos, canvas in [('north', self.north_canvas), ('west', self.west_canvas), ('east', self.east_canvas)]:
            canvas.delete('all')
            hand = self.game.ai_hands.get(pos, [])
            n = len(hand)
            if pos == 'north':
                tw, th = 36, 46
                back_photo = _get_back_photo(tw, th)
                for i in range(n):
                    if back_photo:
                        canvas.create_image(i * (tw + 2) + 2, 4, anchor='nw', image=back_photo)
                    else:
                        canvas.create_rectangle(i * (tw + 2) + 2, 4, i * (tw + 2) + tw, th, fill=C_GREEN_DARK, outline=C_GREEN_MID)
            else:
                tw, th = 28, 36
                back_photo = _get_back_photo(tw, th)
                for i in range(n):
                    if back_photo:
                        canvas.create_image(4, i * (th + 2) + 2, anchor='nw', image=back_photo)
                    else:
                        canvas.create_rectangle(4, i * (th + 2) + 2, tw, i * (th + 2) + th, fill=C_GREEN_DARK, outline=C_GREEN_MID)

    def _draw_melds(self):
        """绘制所有玩家的副露（吃碰杠明牌）"""
        # 玩家副露 (player=0)
        self.player_meld_canvas.delete('all')
        player_melds = self.game.melds[0] if self.game.melds else []
        if player_melds:
            tw_s, th_s = 28, 38  # 小牌尺寸
            x_offset = 10
            for meld in player_melds:
                mtype, tiles = meld
                for i, t in enumerate(tiles):
                    photo = _get_tile_photo(t, tw_s, th_s)
                    if photo:
                        self.player_meld_canvas.create_image(x_offset + i * (tw_s + 2), 5, anchor='nw', image=photo)
                    else:
                        self.player_meld_canvas.create_rectangle(x_offset + i * (tw_s + 2), 5, x_offset + i * (tw_s + 2) + tw_s, 5 + th_s, fill=C_TILE_BG, outline=C_TILE_BORDER)
                        self.player_meld_canvas.create_text(x_offset + i * (tw_s + 2) + tw_s//2, 5 + th_s//2, text=get_tile_display(t), font=make_font(9), fill=get_tile_color(t))
                # 副露类型标记
                type_label = {'碰': '碰', '明杠': '杠', '暗杠': '暗杠', '加杠': '加杠', '吃': '吃'}.get(mtype, '')
                x_offset += len(tiles) * (tw_s + 2) + 14
                if type_label:
                    self.player_meld_canvas.create_text(x_offset - 10, 5 + th_s // 2, text=type_label, font=make_font(8), fill=C_GOLD, anchor='e')
                    x_offset += 4

        # AI位置到player_id的映射
        pos_pid = {'north': 2, 'east': 1, 'west': 3}
        # 北家副露 (水平排列)
        self.north_meld_canvas.delete('all')
        north_melds = self.game.game.melds[2] if hasattr(self.game.game, 'melds') else []
        if north_melds:
            tw_s, th_s = 22, 30
            x_offset = 10
            for meld in north_melds:
                mtype, tiles = meld
                for i, t in enumerate(tiles):
                    photo = _get_tile_photo(t, tw_s, th_s)
                    if photo:
                        self.north_meld_canvas.create_image(x_offset + i * (tw_s + 1), 4, anchor='nw', image=photo)
                    else:
                        self.north_meld_canvas.create_rectangle(x_offset + i * (tw_s + 1), 4, x_offset + i * (tw_s + 1) + tw_s, 4 + th_s, fill=C_TILE_BG, outline=C_TILE_BORDER)
                        self.north_meld_canvas.create_text(x_offset + i * (tw_s + 1) + tw_s//2, 4 + th_s//2, text=get_tile_display(t), font=make_font(8), fill=get_tile_color(t))
                x_offset += len(tiles) * (tw_s + 1) + 10

        # 西家副露 (垂直排列)
        self.west_meld_canvas.delete('all')
        west_melds = self.game.game.melds[3] if hasattr(self.game.game, 'melds') else []
        if west_melds:
            tw_s, th_s = 22, 28
            y_offset = 4
            for meld in west_melds:
                mtype, tiles = meld
                for i, t in enumerate(tiles):
                    col = i // 2
                    row = i % 2
                    photo = _get_tile_photo(t, tw_s, th_s)
                    if photo:
                        self.west_meld_canvas.create_image(4 + col * (tw_s + 1), y_offset + row * (th_s + 1), anchor='nw', image=photo)
                    else:
                        self.west_meld_canvas.create_rectangle(4 + col * (tw_s + 1), y_offset + row * (th_s + 1), 4 + col * (tw_s + 1) + tw_s, y_offset + row * (th_s + 1) + th_s, fill=C_TILE_BG, outline=C_TILE_BORDER)
                y_offset += (th_s + 1) * 2 + 4

        # 东家副露 (垂直排列)
        self.east_meld_canvas.delete('all')
        east_melds = self.game.game.melds[1] if hasattr(self.game.game, 'melds') else []
        if east_melds:
            tw_s, th_s = 22, 28
            y_offset = 4
            for meld in east_melds:
                mtype, tiles = meld
                for i, t in enumerate(tiles):
                    col = i // 2
                    row = i % 2
                    photo = _get_tile_photo(t, tw_s, th_s)
                    if photo:
                        self.east_meld_canvas.create_image(4 + col * (tw_s + 1), y_offset + row * (th_s + 1), anchor='nw', image=photo)
                    else:
                        self.east_meld_canvas.create_rectangle(4 + col * (tw_s + 1), y_offset + row * (th_s + 1), 4 + col * (tw_s + 1) + tw_s, y_offset + row * (th_s + 1) + th_s, fill=C_TILE_BG, outline=C_TILE_BORDER)
                y_offset += (th_s + 1) * 2 + 4

    def _on_hand_click(self, event):
        if not self.my_turn or not self.game_started or self.waiting_claim:
            return
        hand = self.game.player_hand
        n = len(hand)
        tw, gap = TILE_W, 4
        start_x = max(10, (820 - (n * tw + (n - 1) * gap)) // 2)
        clicked_idx = None
        for i in range(n):
            x = start_x + i * (tw + gap)
            if x <= event.x <= x + tw:
                clicked_idx = i
                break
        if clicked_idx is not None:
            if self.selected_tile_idx == clicked_idx:
                self.selected_tile_idx = None
            else:
                self.selected_tile_idx = clicked_idx
            self._refresh_hand_canvas()
            self.btn_discard.config(state='normal' if self.selected_tile_idx is not None else 'disabled')

    def _player_discard(self):
        if self.selected_tile_idx is None or not self.my_turn or self._discarding:
            return
        # 加锁，防止重入（双击/按钮同时触发）
        self._discarding = True
        self.btn_discard.config(state='disabled')
        # 记录弃牌前的手牌（14张）
        hand_before = self.game.player_hand.copy()
        all_discs = [t for disc_list in self.game.game.discard_history for t in disc_list]
        shanten_before = self.strategy.get_shanten(hand_before)
        tile = self.game.player_discard(self.selected_tile_idx)
        tile_name = TILE_NAMES.get(tile, str(tile))
        self.log(f'你打出: {tile_name}')
        self.stats['discards'] += 1
        # ── 记录决策数据 ──
        self._record_discard(hand_before, all_discs, shanten_before, tile)
        self.my_turn = False  # 出牌完成，标记回合结束
        self._discarding = False  # 解锁
        self.selected_tile_idx = None
        self._refresh_all()
        self.btn_discard.config(state='disabled')
        # 检查是否是吃碰杠后的出牌，恢复AI序列
        if self._claim_from_pos_idx >= 0:
            nxt = self._claim_from_pos_idx + 1
            self._claim_from_pos_idx = -1
            if nxt < 3:
                self.root.after(500, lambda n=nxt: self._ai_turn_sequence(['east', 'north', 'west'], n))
            else:
                self.root.after(500, self._player_draw_phase)
        else:
            # 正常出牌，开始AI回合
            self._ai_turns()

    def _check_player_claims(self, tile: int, discard_from=None) -> bool:
        """检查玩家能否对这张牌吃碰杠胡"""
        can_chi = bool(self.game.can_chi(tile)) and discard_from == 'west'
        return (self.game.can_win() or
                self.game.can_pong(tile) or
                self.game.can_kong(tile) or
                can_chi)

    def _ai_turns(self):
        self.my_turn = False
        self.btn_skip.config(state='disabled')
        self.table_label.config(text='对手回合...')
        self._ai_turn_sequence(['east', 'north', 'west'], 0)

    def _ai_turn_sequence(self, pos_list: list, idx: int):
        """按顺序处理AI出牌，每次出牌后检查玩家是否能吃碰杠"""
        if idx >= len(pos_list) or not self.game_started:
            # 所有AI出完牌，轮到玩家摸牌
            if self.game_started:
                self._player_draw_phase()
            return

        pos = pos_list[idx]
        tile = self.game.ai_discard(pos)
        if tile:
            tile_name = TILE_NAMES.get(tile, str(tile))
            self.log(f'【{pos}】出牌: {tile_name}')
            self._update_table()
            self._draw_ai_hands()

            # 检查玩家是否能吃碰杠胡
            if self._check_player_claims(tile, discard_from=pos):
                self._claim_from_pos_idx = idx
                self.waiting_claim = True
                self._enable_claim('all', discard_from=pos)
                self._show_claim_hint()
                # 保存继续函数，玩家点「跳过」后继续下一个AI
                self._claim_continue = lambda: self._do_skip_claim(pos_list, idx + 1)
                self.table_label.config(text=f'【{pos}】出牌：可选择操作')
                return

            # 检查其他 AI 是否能吃碰杠
            ai_claimed = self._check_ai_claims(pos, tile)
            if ai_claimed:
                # 有AI吃了/碰了/杠了，会自己出牌，然后继续
                self.root.after(1200, lambda: self._ai_turn_sequence(pos_list, idx + 1))
            else:
                # 无人可操作，800ms后下一个AI
                self.root.after(800, lambda: self._ai_turn_sequence(pos_list, idx + 1))
        else:
            self.root.after(100, lambda: self._ai_turn_sequence(pos_list, idx + 1))

    def _do_skip_claim(self, pos_list, next_idx):
        """跳过后的继续逻辑"""
        self._disable_claims()
        self.root.after(500, lambda: self._ai_turn_sequence(pos_list, next_idx))

    def _player_draw_phase(self):
        self.my_turn = True
        tile = self.game.draw_player_tile()
        if tile:
            tile_name = TILE_NAMES.get(tile, str(tile))
            self.log(f'[系统] 摸牌: {tile_name}')
            self.stats['draws'] += 1
            # 摸牌动画
            self._animate_draw(tile, callback=self._after_draw)
        else:
            # 【新增】牌墙用完，流局处理
            self.log('【系统】牌墙已空，流局！')
            self._handle_draw_game()

    def _after_draw(self):
        self._refresh_all()
        self.btn_skip.config(state='normal')
        self.table_label.config(text='你的回合 - 选择手牌打出')
        if self.game.can_win():
            self._enable_claim('hu')

    def _handle_draw_game(self):
        """流局处理"""
        self.game_started = False
        self.my_turn = False
        self.stats['losses'] += 1
        user_system.record_game(self.username, won=False, stake=self.stake)
        self._disable_claims()
        self.btn_discard.config(state='disabled')
        self.btn_skip.config(state='disabled')
        self.table_label.config(text='流局 - 牌墙已空')
        messagebox.showinfo('流局', '牌墙已空，本局流局！')
        self._refresh_all()

    def _on_claim(self, action: str):
        print(f'[DEBUG] _on_claim called with action={action}')
        if action == 'hu':
            self._disable_claims()
            self.log('🎉 你和牌了！')
            self.stats['wins'] += 1
            user_system.record_game(self.username, won=True, stake=self.stake)
            self._show_win_animation()
        elif action == 'pong':
            self._disable_claims()
            tile = self.game.game.last_discard
            print(f'[DEBUG] Pong tile={tile}, hand={self.game.player_hand}')
            self.game.do_pong(tile)
            self.log(f'你碰了 {TILE_NAMES.get(tile)}')
            self.my_turn = True
            self._refresh_all()
            self.table_label.config(text='碰牌后请出牌')
        elif action == 'kong':
            self._disable_claims()
            tile = self.game.game.last_discard
            self.game.do_kong(tile)
            self.log(f'你杠了 {TILE_NAMES.get(tile)}')
            draw_tile = self.game.draw_player_tile()
            if draw_tile is not None:
                self.log(f'杠上摸牌: {TILE_NAMES.get(draw_tile)}')
            else:
                # 【修复】杠后牌墙空，流局
                self.log('【系统】杠后牌墙已空，流局！')
                self._handle_draw_game()
                return
            self.my_turn = True
            self._refresh_all()
            self.table_label.config(text='杠后请出牌')
        elif action == 'chi':
            self._disable_claims()
            tile = self.game.game.last_discard
            combos = self.game.can_chi(tile)
            if combos:
                self.game.do_chi(combos[0])
                self.log(f'你吃了 {TILE_NAMES.get(combos[0][0])}')
                self.my_turn = True
                self._refresh_all()
                self.table_label.config(text='吃牌后请出牌')
        elif action == 'skip':
            self._disable_claims()
            if hasattr(self, '_claim_continue') and self._claim_continue:
                self._claim_continue()

    def _on_pong(self):
        """碰按钮的 bind 回调，直接调用 _on_claim"""
        self._on_claim('pong')

    def _enable_claim(self, tp='all', discard_from=None):
        self.waiting_claim = True
        tile = self.game.game.last_discard
        print(f'[DEBUG] _enable_claim: tile={tile}, tp={tp}')
        if tp == 'all':
            can_pong = self.game.can_pong(tile)
            print(f'[DEBUG] can_pong={can_pong}, player_hand={self.game.player_hand}')
            if self.game.can_win():
                self.btn_hu.config(state='normal')
                print('[DEBUG] Hu button enabled')
            if self.game.can_kong(tile):
                self.btn_kong.config(state='normal')
                print('[DEBUG] Kong button enabled')
            if can_pong:
                self.btn_pong.config(state='normal')
                print('[DEBUG] Pong button ENABLED!')
            # 吃仅限上家（西家）
            if discard_from == 'west' and self.game.can_chi(tile):
                self.btn_chi.config(state='normal')
        elif tp == 'hu':
            self.btn_hu.config(state='normal')
        self.btn_skip_claim.config(state='normal')

    def _disable_claims(self):
        self.waiting_claim = False
        for btn in [self.btn_hu, self.btn_kong, self.btn_pong, self.btn_chi, self.btn_skip_claim]:
            btn.config(state='disabled')
        self._hide_claim_hint()

    def _show_claim_hint(self):
        """吃碰杠提示已由按钮状态表示，无需额外标签"""
        pass

    def _hide_claim_hint(self):
        pass

    def _on_hand_double_click(self, event):
        """双击手牌直接出牌"""
        if not self.my_turn or not self.game_started or self.waiting_claim or self._discarding:
            return
        hand = self.game.player_hand
        n = len(hand)
        if n == 0:
            return
        tw, gap = TILE_W, 4
        start_x = max(10, (820 - (n * tw + (n - 1) * gap)) // 2)
        clicked_idx = None
        for i in range(n):
            x = start_x + i * (tw + gap)
            if x <= event.x <= x + tw:
                clicked_idx = i
                break
        if clicked_idx is not None:
            self.selected_tile_idx = clicked_idx
            self._player_discard()

    def _skip_draw(self):
        if not self.my_turn:
            return
        self.log('[系统] 跳过摸牌')
        self._ai_turns()

    def _set_strategy(self, mode):
        self.strategy_mode = mode
        if mode == 'safe':
            self.btn_safe.config(bg=C_GREEN_DARK, fg=C_GOLD_BRIGHT, relief='sunken')
            self.btn_aggressive.config(bg=C_GREEN_DEEP, fg=C_GRAY_LIGHT, relief='raised')
        else:
            self.btn_aggressive.config(bg=C_GREEN_DARK, fg=C_GOLD_BRIGHT, relief='sunken')
            self.btn_safe.config(bg=C_GREEN_DEEP, fg=C_GRAY_LIGHT, relief='raised')
        self._refresh_analysis()

    def log(self, msg):
        self.log_text.insert('end', f'{msg}\n')
        self.log_text.see('end')

    def _game_over(self, player_won=False):
        self.game_started = False
        self.btn_discard.config(state='disabled')
        self.btn_skip.config(state='disabled')
        self._disable_claims()
        # ── 写入本局决策数据 ──
        self._flush_game_data(won=player_won)
        # 更新麻豆显示
        madou = user_system.get_madou(self.username)
        self.madou_label.config(text=f'💰 {madou}')
        if not player_won:
            # 记录败局
            user_system.record_game(self.username, won=False, stake=self.stake)
            self.table_label.config(text='本局结束，点击「新游戏」重新开始')
        else:
            self.table_label.config(text='🎉 恭喜和牌！点击「新游戏」继续')

    def _show_win_animation(self):
        """显示胡牌动画"""
        self.game_started = False
        self.btn_discard.config(state='disabled')
        self.btn_skip.config(state='disabled')
        self._disable_claims()
        # 启动动画
        self.win_anim = WinAnimation(self.root, callback=lambda: self._game_over(player_won=True))
        # 3秒后自动关闭动画
        self.root.after(3000, self._stop_win_anim)

    def _stop_win_anim(self):
        if hasattr(self, 'win_anim') and self.win_anim:
            self.win_anim.stop()
            self.win_anim = None

    def _logout(self):
        """退出登录，返回登录界面"""
        if self.game_started:
            if not messagebox.askyesno('退出登录', '游戏进行中，确定退出吗？'):
                return
            # 记录败局
            user_system.record_game(self.username, won=False, stake=self.stake)
        # 清除自动登录（因为用户主动退出）
        user_system.clear_auto_login()
        self.root.destroy()
        if self.on_logout:
            self.on_logout()

    # ========== AI 吃碰杠 ==========
    def _check_ai_claims(self, discarder_pos, tile):
        """检查其他 AI 玩家是否能对 discarder_pos 打出的 tile 进行吃碰杠"""
        for pos in ['east', 'north', 'west']:
            if pos == discarder_pos:
                continue
            hand = self.game.ai_hands[pos]
            if not hand:
                continue
            
            # 检查杠（需要手牌有3张）
            if hand.count(tile) >= 3:
                self._ai_kong(pos, tile, discarder_pos)
                return True
            
            # 检查碰（需要手牌有2张）
            if hand.count(tile) >= 2:
                import random
                if random.random() < 0.8:
                    self._ai_pong(pos, tile, discarder_pos)
                    return True
            
            # 检查吃（仅下家可以）
            if pos == self._next_pos(discarder_pos):
                chi_options = self._find_chi_options(hand, tile)
                if chi_options:
                    self._ai_chi(pos, tile, chi_options[0], discarder_pos)
                    return True
        return False

    def _next_pos(self, pos):
        """返回 pos 的下家"""
        order = ['east', 'south', 'west', 'north']
        idx = order.index(pos)
        return order[(idx + 1) % 4]

    def _find_chi_options(self, hand, tile):
        """找出所有可以吃 tile 的选项"""
        options = []
        suit = tile // 9
        num = tile % 9
        if suit >= 3:  # 字牌不能吃
            return options
        if num >= 2 and (tile-2) in hand and (tile-1) in hand:
            options.append([tile-2, tile-1, tile])
        if num >= 1 and num <= 7 and (tile-1) in hand and (tile+1) in hand:
            options.append([tile-1, tile, tile+1])
        if num <= 6 and (tile+1) in hand and (tile+2) in hand:
            options.append([tile, tile+1, tile+2])
        return options

    def _ai_kong(self, pos, tile, from_pos):
        """AI 执行明杠"""
        hand = self.game.ai_hands[pos]
        for _ in range(3):
            hand.remove(tile)
        if pos not in self.game.ai_melds:
            self.game.ai_melds[pos] = []
        self.game.ai_melds[pos].append({'type': 'kong', 'tiles': [tile, tile, tile, tile], 'from': from_pos, 'claimed': tile})
        if self.game.discard_pools[from_pos] and self.game.discard_pools[from_pos][-1] == tile:
            self.game.discard_pools[from_pos].pop()
        # 【修复】牌墙摸牌，添加流局检测
        if self.game.wall:
            drawn = self.game.wall.pop()
            hand.append(drawn)
            self.log(f'【{pos}】杠上摸牌 {TILE_NAMES.get(drawn)}')
        else:
            self.log('【系统】牌墙已空，流局！')
            self._handle_draw_game()
            return
        self._refresh_all()
        self._draw_ai_hands()
        self.table_label.config(text=f'{self.ai_winds[pos]} 杠了 {TILE_NAMES[tile]}！')
        self.log(f'【{pos}】明杠 {TILE_NAMES[tile]}')
        self.root.after(800, lambda: self._ai_discard_and_continue(pos))

    def _ai_pong(self, pos, tile, from_pos):
        """AI 执行碰"""
        hand = self.game.ai_hands[pos]
        for _ in range(2):
            hand.remove(tile)
        if pos not in self.game.ai_melds:
            self.game.ai_melds[pos] = []
        self.game.ai_melds[pos].append({'type': 'pong', 'tiles': [tile, tile, tile], 'from': from_pos, 'claimed': tile})
        if self.game.discard_pools[from_pos] and self.game.discard_pools[from_pos][-1] == tile:
            self.game.discard_pools[from_pos].pop()
        self._refresh_all()
        self._draw_ai_hands()
        self.table_label.config(text=f'{self.ai_winds[pos]} 碰了 {TILE_NAMES[tile]}！')
        self.log(f'【{pos}】碰 {TILE_NAMES[tile]}')
        self.root.after(800, lambda: self._ai_discard_and_continue(pos))

    def _ai_chi(self, pos, tile, chi_tiles, from_pos):
        """AI 执行吃"""
        hand = self.game.ai_hands[pos]
        for t in chi_tiles:
            if t != tile and t in hand:
                hand.remove(t)
        if pos not in self.game.ai_melds:
            self.game.ai_melds[pos] = []
        self.game.ai_melds[pos].append({'type': 'chi', 'tiles': sorted(chi_tiles), 'from': from_pos, 'claimed': tile})
        if self.game.discard_pools[from_pos] and self.game.discard_pools[from_pos][-1] == tile:
            self.game.discard_pools[from_pos].pop()
        self._refresh_all()
        self._draw_ai_hands()
        self.table_label.config(text=f'{self.ai_winds[pos]} 吃了 {TILE_NAMES[tile]}！')
        self.log(f'【{pos}】吃 {TILE_NAMES[tile]}')
        self.root.after(800, lambda: self._ai_discard_and_continue(pos))

    def _ai_discard_and_continue(self, pos):
        """AI 吃碰杠后出牌"""
        tile = self.game.ai_discard(pos)
        if tile:
            tile_name = TILE_NAMES.get(tile, str(tile))
            self.log(f'【{pos}】出牌: {tile_name}')
            self._update_table()
            self._draw_ai_hands()
            self._refresh_all()
            
            # 【修复】检查玩家是否能吃碰杠胡
            if self._check_player_claims(tile, discard_from=pos):
                self._claim_from_pos_idx = ['east', 'north', 'west'].index(pos)
                self.waiting_claim = True
                self._enable_claim('all', discard_from=pos)
                self._show_claim_hint()
                self._claim_continue = lambda: self._do_skip_claim(['east', 'north', 'west'], ['east', 'north', 'west'].index(pos) + 1)
                self.table_label.config(text=f'【{pos}】出牌：可选择操作')
                return
            
            # 【修复】检查其他AI是否能吃碰杠
            ai_claimed = self._check_ai_claims(pos, tile)
            if ai_claimed:
                return  # 其他AI碰杠后会调用自己的出牌逻辑
            
            # 【修复】继续下一个AI或回到玩家回合
            pos_list = ['east', 'north', 'west']
            idx = pos_list.index(pos)
            if idx < len(pos_list) - 1:
                self.root.after(800, lambda: self._ai_turn_sequence(pos_list, idx + 1))
            else:
                # 所有AI出完牌，轮到玩家摸牌
                self.root.after(500, self._player_draw_phase)



def launch_game(username, on_logout=None, stake=0, room_name=''):
    user_system.init_db()
    GameWindow(username, on_logout, stake, room_name)

if __name__ == '__main__':
    launch_game('Player')




