# -*- coding: utf-8 -*-
"""
周润麻 - 封面 / 登录页面
配色：黑、金、墨绿
左侧大图 bg_big.jpg，右侧登录面板
支持记住密码、自动登录、查看战绩
"""
import os
import sys
import tkinter as tk
from tkinter import font as tkfont
from PIL import Image, ImageTk

# 导入用户系统
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import user_system

# ====================== 资源路径 ======================
if getattr(sys, 'frozen', False):
    # PyInstaller 打包后，资源在 sys._MEIPASS 临时目录中
    if hasattr(sys, '_MEIPASS'):
        ASSETS_DIR = sys._MEIPASS
    else:
        ASSETS_DIR = os.path.dirname(sys.executable)
else:
    ASSETS_DIR = os.path.dirname(os.path.abspath(__file__))

def get_bg_image_path():
    path = os.path.join(ASSETS_DIR, 'bg_big.jpg')
    if os.path.exists(path):
        return path
    # fallback: 尝试 _MEIPASS (PyInstaller 解压目录)
    if getattr(sys, 'frozen', False):
        path2 = os.path.join(sys._MEIPASS, 'bg_big.jpg')
        if os.path.exists(path2):
            return path2
    return None


# ====================== 主题色（黑/金/墨绿） ======================
C_DARK_BG     = '#060D08'
C_GOLD        = '#D4AF37'
C_GOLD_BRIGHT = '#FFD700'
C_GREEN_DARK  = '#0B3D2E'
C_GREEN_DEEP  = '#072A1F'
C_GREEN_MID   = '#1B5E40'
C_WHITE       = '#F5F5F5'
C_GRAY_LIGHT  = '#CCCCCC'
C_INPUT_BG    = '#0A1F15'
C_INPUT_BORDER= '#1B5E40'

WIN_W, WIN_H = 1200, 750


def make_font(size, weight='bold'):
    try:
        return tkfont.Font(family='Microsoft YaHei', size=size, weight=weight)
    except:
        try:
            return tkfont.Font(family='SimHei', size=size, weight=weight)
        except:
            return ('Microsoft YaHei', size, weight)


# ====================== 场次定义 ======================
ROOMS = [
    {'name': '新手场', 'stake': 100, 'desc': '底分100麻豆', 'color': '#1B5E40'},
    {'name': '初级场', 'stake': 500, 'desc': '底分500麻豆', 'color': '#1A6B3C'},
    {'name': '中级场', 'stake': 1000, 'desc': '底分1000麻豆', 'color': '#8B6914'},
    {'name': '高级场', 'stake': 5000, 'desc': '底分5000麻豆', 'color': '#8B4513'},
    {'name': '澳门风云场', 'stake': 10000, 'desc': '底分10000麻豆', 'color': '#7B1F1F'},
    {'name': '鬼神场', 'stake': 50000, 'desc': '底分50000麻豆', 'color': '#4A0A4A'},
]


# ====================== 充值窗口 ======================
class RechargeWindow:
    def __init__(self, parent, username, callback=None):
        self.win = tk.Toplevel(parent)
        self.win.title('麻豆充值')
        self.win.configure(bg=C_DARK_BG)
        self.win.geometry('420x300')
        self.win.resizable(False, False)
        self.username = username
        self.callback = callback
        # 居中
        self.win.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 420) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 300) // 2
        self.win.geometry(f'+{x}+{y}')

        tk.Label(self.win, text='💰 麻豆充值', font=make_font(20, 'bold'),
                 bg=C_DARK_BG, fg=C_GOLD_BRIGHT).pack(pady=(15, 5))
        tk.Label(self.win, text='1 CNY = 100 麻豆', font=make_font(14, 'normal'),
                 bg=C_DARK_BG, fg=C_GOLD).pack(pady=(0, 8))

        # 当前余额
        madou = user_system.get_madou(username)
        tk.Label(self.win, text=f'当前余额: {madou} 麻豆', font=make_font(13, 'normal'),
                 bg=C_DARK_BG, fg=C_WHITE).pack(pady=(0, 10))

        # 充值金额输入
        tk.Label(self.win, text='充值金额 (CNY):', font=make_font(13, 'normal'),
                 bg=C_DARK_BG, fg=C_GRAY_LIGHT).pack(pady=(0, 3))
        self.entry_amount = tk.Entry(self.win, width=15, font=make_font(16, 'normal'),
                                      bg=C_INPUT_BG, fg=C_GOLD_BRIGHT,
                                      insertbackground=C_GOLD,
                                      justify='center', highlightthickness=2,
                                      highlightcolor=C_GREEN_MID,
                                      highlightbackground=C_GREEN_DARK)
        self.entry_amount.pack(pady=(0, 8))
        self.entry_amount.insert(0, '10')

        # 快捷按钮
        quick_frame = tk.Frame(self.win, bg=C_DARK_BG)
        quick_frame.pack(pady=(0, 8))
        for amt in [10, 50, 100, 500]:
            tk.Button(quick_frame, text=f'{amt}元', font=make_font(10, 'bold'),
                      bg=C_GREEN_DARK, fg=C_GOLD_BRIGHT, relief='raised',
                      command=lambda a=amt: self.entry_amount.delete(0, 'end') or self.entry_amount.insert(0, str(a)),
                      cursor='hand2').pack(side='left', padx=3)

        # 充值按钮
        tk.Button(self.win, text='✅ 确认充值', font=make_font(14, 'bold'),
                  bg=C_GREEN_MID, fg=C_GOLD_BRIGHT, relief='raised', bd=3,
                  command=self._do_recharge, cursor='hand2').pack(pady=(5, 5), ipadx=20, ipady=4)

        # 状态
        self.status_label = tk.Label(self.win, text='', font=make_font(11, 'normal'),
                                      bg=C_DARK_BG, fg='#FF4444')
        self.status_label.pack()

    def _do_recharge(self):
        try:
            cny = float(self.entry_amount.get().strip())
            if cny <= 0:
                raise ValueError
        except ValueError:
            self.status_label.config(text='请输入有效金额', fg='#FF4444')
            return
        madou = user_system.recharge_madou(self.username, cny)
        self.status_label.config(text=f'充值成功！+{madou} 麻豆', fg='#66FF88')
        if self.callback:
            self.callback()


# ====================== 选场窗口 ======================
class RoomSelectWindow:
    def __init__(self, parent, username, on_enter_room):
        self.username = username
        self.on_enter_room = on_enter_room
        self.win = tk.Toplevel(parent)
        self.win.title('周润麻 - 选择场次')
        self.win.configure(bg=C_DARK_BG)
        self.win.geometry('700x600')
        self.win.resizable(False, False)
        # 居中
        self.win.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 700) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 600) // 2
        self.win.geometry(f'+{x}+{y}')

        # 顶部金线
        tk.Label(self.win, text='', bg=C_GOLD, height=1).pack(fill='x')

        # 标题 + 余额
        header = tk.Frame(self.win, bg=C_DARK_BG)
        header.pack(fill='x', padx=20, pady=(10, 5))
        tk.Label(header, text='🀄 选择场次', font=make_font(24, 'bold'),
                 bg=C_DARK_BG, fg=C_GOLD_BRIGHT).pack(side='left')
        self.madou_label = tk.Label(header, text='', font=make_font(14, 'bold'),
                                     bg=C_DARK_BG, fg=C_GOLD)
        self.madou_label.pack(side='right', padx=10)
        self._update_madou()

        # 充值按钮
        tk.Button(header, text='💰 充值', font=make_font(11, 'bold'),
                  bg=C_GREEN_DARK, fg=C_GOLD_BRIGHT, relief='raised',
                  command=self._show_recharge, cursor='hand2').pack(side='right')

        # 场次卡片
        cards_frame = tk.Frame(self.win, bg=C_DARK_BG)
        cards_frame.pack(fill='both', expand=True, padx=20, pady=10)

        for i, room in enumerate(ROOMS):
            row, col = i // 2, i % 2
            self._make_room_card(cards_frame, room, row, col)

        # 底部提示
        tk.Label(self.win, text='💡 进入场次将扣除底分，获胜获得3倍底分',
                 font=make_font(10, 'normal'), bg=C_DARK_BG, fg='#4A6A5A').pack(pady=(0, 8))

        # 顶部金线
        tk.Label(self.win, text='', bg=C_GOLD, height=1).pack(fill='x', side='bottom')

    def _update_madou(self):
        madou = user_system.get_madou(self.username)
        self.madou_label.config(text=f'💰 {madou} 麻豆')

    def _show_recharge(self):
        RechargeWindow(self.win, self.username, callback=self._update_madou)

    def _make_room_card(self, parent, room, row, col):
        card = tk.Frame(parent, bg=room['color'], highlightbackground=C_GOLD, highlightthickness=2)
        card.grid(row=row, column=col, padx=8, pady=8, sticky='nsew')
        parent.grid_columnconfigure(col, weight=1)

        tk.Label(card, text=room['name'], font=make_font(20, 'bold'),
                 bg=room['color'], fg=C_GOLD_BRIGHT).pack(pady=(12, 2))
        tk.Label(card, text=room['desc'], font=make_font(12, 'normal'),
                 bg=room['color'], fg=C_WHITE).pack(pady=(0, 6))

        # 进入按钮
        btn = tk.Button(card, text='进入', font=make_font(13, 'bold'),
                        bg=C_GREEN_DARK, fg=C_GOLD_BRIGHT, relief='raised', bd=2,
                        cursor='hand2',
                        command=lambda s=room['stake'], n=room['name']: self._enter_room(s, n))
        btn.pack(pady=(0, 12), ipadx=20, ipady=4)

    def _enter_room(self, stake, room_name):
        madou = user_system.get_madou(self.username)
        if madou < stake:
            from tkinter import messagebox
            messagebox.showwarning('余额不足',
                f'进入{room_name}需要 {stake} 麻豆\n当前余额: {madou} 麻豆\n\n请先充值！')
            return
        # 扣除底分
        user_system.add_madou(self.username, -stake)
        self._update_madou()
        self.win.destroy()
        self.on_enter_room(self.username, stake, room_name)


# ====================== 战绩窗口 ======================
class StatsWindow:
    def __init__(self, parent, username):
        self.win = tk.Toplevel(parent)
        self.win.title('战绩查看')
        self.win.configure(bg=C_DARK_BG)
        self.win.geometry('500x620')
        self.win.resizable(False, False)
        # 居中
        self.win.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 500) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 620) // 2
        self.win.geometry(f'+{x}+{y}')

        # 顶部金线
        tk.Label(self.win, text='', bg=C_GOLD, height=1).pack(fill='x')

        # 标题
        tk.Label(self.win, text='🏆 战绩总览', font=make_font(22, 'bold'),
                 bg=C_DARK_BG, fg=C_GOLD_BRIGHT).pack(pady=(12, 4))

        # 个人战绩
        stats = user_system.get_user_stats(username)
        win_rate = f"{stats['rate']*100:.1f}%"
        personal_frame = tk.Frame(self.win, bg=C_GREEN_DEEP, highlightbackground=C_GOLD, highlightthickness=2)
        personal_frame.pack(fill='x', padx=20, pady=8)

        tk.Label(personal_frame, text=f'👤 {username} 的战绩', font=make_font(16, 'bold'),
                 bg=C_GREEN_DEEP, fg=C_GOLD_BRIGHT).pack(pady=(8, 4))
        tk.Label(personal_frame, text=f'总对局: {stats["games"]}    胜场: {stats["wins"]}    胜率: {win_rate}',
                 font=make_font(14, 'normal'), bg=C_GREEN_DEEP, fg=C_WHITE).pack(pady=(0, 8))

        # 全服排行
        tk.Label(self.win, text='🏅 全服排行', font=make_font(18, 'bold'),
                 bg=C_DARK_BG, fg=C_GOLD_BRIGHT).pack(pady=(8, 4))

        rank_frame = tk.Frame(self.win, bg=C_GREEN_DEEP, highlightbackground=C_GOLD, highlightthickness=2)
        rank_frame.pack(fill='both', expand=True, padx=20, pady=(0, 8))

        # 表头
        header = tk.Frame(rank_frame, bg=C_GREEN_DARK)
        header.pack(fill='x')
        for col, (text, w) in enumerate([('排名', 5), ('用户', 10), ('胜场', 6), ('对局', 6), ('胜率', 7), ('积分', 7)]):
            tk.Label(header, text=text, font=make_font(11, 'bold'), bg=C_GREEN_DARK,
                     fg=C_GOLD, width=w, anchor='center').grid(row=0, column=col, padx=2, pady=4)

        # 排行数据
        rankings = user_system.get_rankings()
        scroll_canvas = tk.Canvas(rank_frame, bg=C_GREEN_DEEP, highlightthickness=0)
        scrollbar = tk.Scrollbar(rank_frame, orient='vertical', command=scroll_canvas.yview)
        inner = tk.Frame(scroll_canvas, bg=C_GREEN_DEEP)
        inner.bind('<Configure>', lambda e: scroll_canvas.configure(scrollregion=scroll_canvas.bbox('all')))
        scroll_canvas.create_window((0, 0), window=inner, anchor='nw')
        scroll_canvas.configure(yscrollcommand=scrollbar.set)
        scroll_canvas.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')

        for i, r in enumerate(rankings):
            bg = C_GREEN_DARK if i % 2 == 0 else C_GREEN_DEEP
            fg_name = C_GOLD_BRIGHT if r['username'] == username else C_WHITE
            medal = ['🥇', '🥈', '🥉'][i] if i < 3 else f' {i+1}'
            values = [medal, r['username'], str(r['wins']), str(r['games']),
                      f"{r['rate']*100:.1f}%", f"{r['score']:.1f}"]
            widths = [5, 10, 6, 6, 7, 7]
            for col, (val, w) in enumerate(zip(values, widths)):
                tk.Label(inner, text=val, font=make_font(10, 'normal'), bg=bg,
                         fg=fg_name, width=w, anchor='center').grid(row=i, column=col, padx=2, pady=1)

        # 算法说明
        tk.Label(self.win, text='排名算法：胜场×70% + 胜率×100×30% = 综合积分',
                 font=make_font(9, 'normal'), bg=C_DARK_BG, fg='#4A6A5A').pack(pady=(0, 4))

        # 关闭按钮
        tk.Button(self.win, text='关闭', font=make_font(12, 'bold'),
                  bg=C_GREEN_DARK, fg=C_GOLD_BRIGHT, relief='raised', bd=2,
                  command=self.win.destroy, cursor='hand2').pack(pady=(0, 10), ipadx=20, ipady=4)


# ====================== 封面窗口类 ======================
class CoverWindow:
    def __init__(self, root, on_login_success):
        self.on_login_success = on_login_success
        self.root = root
        self.root.title('周润麻 - 登录')
        self.root.configure(bg=C_DARK_BG)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - WIN_W) // 2
        y = (sh - WIN_H) // 2
        self.root.geometry(f'{WIN_W}x{WIN_H}+{x}+{y}')
        self.root.resizable(False, False)
        self.root.attributes('-alpha', 0.0)

        # 初始化用户数据库
        try:
            user_system.init_db()
        except:
            pass

        # 记住密码 & 自动登录变量
        self.remember_var = tk.BooleanVar(value=False)
        self.auto_login_var = tk.BooleanVar(value=False)

        self._build_ui()
        self._fade_in()

        # 检查自动登录
        self.root.after(600, self._check_auto_login)

    def _check_auto_login(self):
        """自动登录：如果用户之前勾选了自动登录，直接进入选场"""
        username, password = user_system.get_auto_login()
        if username and password:
            ok, _ = user_system.login_user(username, password)
            if ok:
                self.entry_username.delete(0, 'end')
                self.entry_username.insert(0, username)
                self.entry_password.delete(0, 'end')
                self.entry_password.insert(0, password)
                self.remember_var.set(True)
                self.auto_login_var.set(True)
                # 自动登录也显示选场
                RoomSelectWindow(self.root, username, self._on_room_selected)
                return
        # 没有自动登录，尝试填入记住的密码
        self._load_remembered()

    def _load_remembered(self):
        """尝试加载记住的用户名和密码"""
        cfg = user_system._load_config()
        remember = cfg.get('remember', {})
        if remember:
            # 取第一个记住的用户
            first_user = list(remember.keys())[0]
            pw = user_system.get_saved_password(first_user)
            if pw:
                self.entry_username.delete(0, 'end')
                self.entry_username.insert(0, first_user)
                self.entry_password.delete(0, 'end')
                self.entry_password.insert(0, pw)
                self.remember_var.set(True)

    def _fade_in(self, alpha=0.0):
        if alpha >= 1.0:
            self.root.attributes('-alpha', 1.0)
            return
        self.root.attributes('-alpha', alpha)
        self.root.after(25, lambda: self._fade_in(alpha + 0.07))

    def _build_ui(self):
        self.canvas = tk.Canvas(self.root, width=WIN_W, height=WIN_H,
                                bg=C_DARK_BG, highlightthickness=0, cursor='arrow')
        self.canvas.pack(fill='both', expand=True)

        # 全屏背景图
        bg_img_path = get_bg_image_path()
        self.bg_photo = None
        if bg_img_path:
            try:
                bg = Image.open(bg_img_path).convert('RGBA')
                bg = bg.resize((WIN_W, WIN_H), Image.LANCZOS)
                self.bg_photo = ImageTk.PhotoImage(bg)
                self.canvas.create_image(0, 0, anchor='nw', image=self.bg_photo)
            except:
                pass

        # 右侧区域
        right_x = int(WIN_W * 0.55)
        self.canvas.create_line(right_x, 0, right_x, WIN_H, fill=C_GOLD, width=2)
        self.canvas.create_line(right_x+4, 0, right_x+4, WIN_H, fill=C_GREEN_DARK, width=1)

        # 顶部/底部金线
        self.canvas.create_rectangle(0, 0, WIN_W, 4, fill=C_GOLD, outline='')
        self.canvas.create_rectangle(0, WIN_H-4, WIN_W, WIN_H, fill=C_GOLD, outline='')

        # 左侧标题
        self.canvas.create_text(right_x//2 + 3, WIN_H - 83,
                                text='周润麻', font=make_font(64, 'bold'),
                                fill='#0A1F15', anchor='center')
        self.canvas.create_text(right_x//2, WIN_H - 85,
                                text='周润麻', font=make_font(64, 'bold'),
                                fill=C_GOLD_BRIGHT, anchor='center')
        self.canvas.create_text(right_x//2 + 2, WIN_H - 38 + 2,
                                text='赌神降临 · 智者为王',
                                font=make_font(20, 'normal'),
                                fill='#0A1F15', anchor='center')
        self.canvas.create_text(right_x//2, WIN_H - 38,
                                text='赌神降临 · 智者为王',
                                font=make_font(20, 'normal'),
                                fill=C_GOLD, anchor='center')

        # 右侧登录面板
        self._build_login_panel(right_x)

        # 绑定 Enter 键
        self.root.bind('<Return>', lambda e: self._do_login())

    def _build_login_panel(self, right_x):
        panel_w = WIN_W - right_x - 40
        panel_x = right_x + 20
        panel_y = 80
        panel_h = 600

        # 面板背景
        self.canvas.create_rectangle(
            panel_x, panel_y, panel_x + panel_w, panel_y + panel_h,
            fill=C_GREEN_DEEP, outline=C_GOLD, width=2)
        self.canvas.create_rectangle(
            panel_x+5, panel_y+5, panel_x+panel_w-5, panel_y+panel_h-5,
            fill='', outline=C_GREEN_DARK, width=1)

        # 标题
        self.canvas.create_text(
            panel_x + panel_w//2, panel_y + 40,
            text='🀄 牌局登录', font=make_font(28, 'bold'),
            fill=C_GOLD_BRIGHT, anchor='center')

        self.canvas.create_line(
            panel_x+30, panel_y+72, panel_x+panel_w-30, panel_y+72,
            fill=C_GOLD, width=1)

        # 用户名
        self.canvas.create_text(
            panel_x+25, panel_y+100,
            text='用户名', font=make_font(14, 'normal'),
            fill=C_GRAY_LIGHT, anchor='w')

        self.entry_username = tk.Entry(self.root, width=22,
                                        font=make_font(15, 'normal'),
                                        bg=C_INPUT_BG, fg=C_GOLD_BRIGHT,
                                        insertbackground=C_GOLD,
                                        relief='flat', bd=0,
                                        highlightthickness=2,
                                        highlightcolor=C_GREEN_MID,
                                        highlightbackground=C_GREEN_DARK,
                                        justify='center')
        self.canvas.create_window(
            panel_x+15, panel_y+120, width=panel_w-30, height=40,
            window=self.entry_username, anchor='nw')

        # 密码
        self.canvas.create_text(
            panel_x+25, panel_y+178,
            text='密码', font=make_font(14, 'normal'),
            fill=C_GRAY_LIGHT, anchor='w')

        self.entry_password = tk.Entry(self.root, width=22, show='*',
                                        font=make_font(15, 'normal'),
                                        bg=C_INPUT_BG, fg=C_GOLD_BRIGHT,
                                        insertbackground=C_GOLD,
                                        relief='flat', bd=0,
                                        highlightthickness=2,
                                        highlightcolor=C_GREEN_MID,
                                        highlightbackground=C_GREEN_DARK,
                                        justify='center')
        self.canvas.create_window(
            panel_x+15, panel_y+198, width=panel_w-30, height=40,
            window=self.entry_password, anchor='nw')

        # ─── 记住密码 & 自动登录 复选框 ───
        cb_frame = tk.Frame(self.root, bg=C_GREEN_DEEP)
        self.canvas.create_window(
            panel_x + panel_w//2, panel_y + 258,
            window=cb_frame, anchor='center')

        self.cb_remember = tk.Checkbutton(
            cb_frame, text='记住密码', variable=self.remember_var,
            font=make_font(11, 'normal'), bg=C_GREEN_DEEP, fg=C_GRAY_LIGHT,
            selectcolor=C_GREEN_DARK, activebackground=C_GREEN_DEEP,
            activeforeground=C_GOLD_BRIGHT, cursor='hand2')
        self.cb_remember.pack(side='left', padx=8)

        self.cb_auto = tk.Checkbutton(
            cb_frame, text='自动登录', variable=self.auto_login_var,
            font=make_font(11, 'normal'), bg=C_GREEN_DEEP, fg=C_GRAY_LIGHT,
            selectcolor=C_GREEN_DARK, activebackground=C_GREEN_DEEP,
            activeforeground=C_GOLD_BRIGHT, cursor='hand2')
        self.cb_auto.pack(side='left', padx=8)

        # 登录按钮
        self.btn_login = tk.Button(
            self.root, text='🔓  登 录', width=18,
            font=make_font(16, 'bold'),
            bg=C_GREEN_DARK, fg=C_GOLD_BRIGHT,
            activebackground=C_GREEN_MID, activeforeground=C_GOLD_BRIGHT,
            relief='raised', bd=3, cursor='hand2',
            command=self._do_login)
        self.canvas.create_window(
            panel_x+15, panel_y+286, width=panel_w-30, height=48,
            window=self.btn_login, anchor='nw')

        # 注册按钮
        self.btn_register = tk.Button(
            self.root, text='📝  注册账号', width=18,
            font=make_font(14, 'normal'),
            bg='#0A1F15', fg=C_GRAY_LIGHT,
            activebackground=C_GREEN_DARK, activeforeground=C_WHITE,
            relief='raised', bd=2, cursor='hand2',
            command=self._do_register)
        self.canvas.create_window(
            panel_x+15, panel_y+348, width=panel_w-30, height=40,
            window=self.btn_register, anchor='nw')

        # 分隔线
        self.canvas.create_line(
            panel_x+30, panel_y+400, panel_x+panel_w-30, panel_y+400,
            fill=C_GREEN_DARK, width=1)

        # 查看战绩按钮
        self.btn_stats = tk.Button(
            self.root, text='📊 查看战绩', width=18,
            font=make_font(13, 'bold'),
            bg='#0A1F15', fg=C_GOLD,
            activebackground=C_GREEN_DARK, activeforeground=C_GOLD_BRIGHT,
            relief='raised', bd=2, cursor='hand2',
            command=self._show_stats)
        self.canvas.create_window(
            panel_x+15, panel_y+414, width=panel_w-30, height=40,
            window=self.btn_stats, anchor='nw')

        # 开始游戏按钮
        self.btn_start = tk.Button(
            self.root, text='🎴 开始游戏', width=18,
            font=make_font(17, 'bold'),
            bg=C_GREEN_MID, fg=C_GOLD_BRIGHT,
            activebackground='#2E7D52', activeforeground=C_GOLD_BRIGHT,
            relief='raised', bd=4, cursor='hand2',
            command=self._start_game)
        self.canvas.create_window(
            panel_x+15, panel_y+468, width=panel_w-30, height=50,
            window=self.btn_start, anchor='nw')

        # 默认账号提示
        self.canvas.create_text(
            panel_x+panel_w//2, panel_y+538,
            text='💡 默认账号：admin / admin123', font=make_font(11, 'normal'),
            fill='#4A6A5A', anchor='center')

        # 状态标签
        self.status_label = self.canvas.create_text(
            panel_x+panel_w//2, panel_y+panel_h-18,
            text='', font=make_font(12, 'normal'),
            fill='#FF6666', anchor='center')

        self.entry_username.focus_set()

    def _do_login(self):
        username = self.entry_username.get().strip()
        password = self.entry_password.get()
        if not username or not password:
            self._show_status('请输入用户名和密码', False)
            return
        ok, msg = user_system.login_user(username, password)
        self._show_status(msg, ok)
        if ok:
            # 保存记住密码 / 自动登录
            if self.auto_login_var.get():
                user_system.set_auto_login(username, password)
            elif self.remember_var.get():
                user_system.save_password(username, password)
            else:
                # 都没勾选，清除保存
                user_system.clear_auto_login()
            self._start_game()

    def _do_register(self):
        username = self.entry_username.get().strip()
        password = self.entry_password.get()
        if not username or not password:
            self._show_status('请输入用户名和密码', False)
            return
        ok, msg = user_system.register_user(username, password)
        self._show_status(msg, ok)

    def _show_stats(self):
        """打开战绩窗口"""
        username = self.entry_username.get().strip()
        if not username:
            # 没登录也展示排行榜（用空用户名）
            username = ''
        StatsWindow(self.root, username)

    def _show_status(self, msg, success=True):
        self.canvas.itemconfigure(self.status_label, text=msg,
                                  fill='#66FF88' if success else '#FF4444')

    def _start_game(self):
        username = self.entry_username.get().strip()
        if not username:
            self._show_status('请先输入用户名登录', False)
            return
        # 显示选场窗口
        RoomSelectWindow(self.root, username, self._on_room_selected)

    def _on_room_selected(self, username, stake, room_name):
        """用户选择了场次，启动游戏"""
        self.on_login_success(username, stake, room_name)


def launch_cover(on_login_success, root=None):
    if root is None:
        root = tk.Tk()
    # on_login_success 现在接收 (username, stake, room_name)
    CoverWindow(root, on_login_success)
