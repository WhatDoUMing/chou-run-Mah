# -*- coding: utf-8 -*-
"""周润麻 - 程序入口
显示封面登录页，登录成功后进入游戏，退出登录后返回登录页"""
import os
import sys
import tkinter as tk

if getattr(sys, 'frozen', False):
    _BASE_DIR = os.path.dirname(sys.executable)
else:
    _BASE_DIR = os.path.dirname(os.path.abspath(__file__))

sys.path.insert(0, _BASE_DIR)
import cover_page
import main as game_main

ICON_PATH = os.path.join(_BASE_DIR, '周润麻.ico')


def main():
    while True:
        root = tk.Tk()
        root.attributes('-alpha', 0.0)
        # 设置程序图标
        if os.path.exists(ICON_PATH):
            try:
                root.iconbitmap(ICON_PATH)
            except Exception:
                pass

        result = {'username': None, 'stake': 0, 'room_name': ''}

        def on_login_success(username, stake=0, room_name=''):
            result['username'] = username
            result['stake'] = stake
            result['room_name'] = room_name
            root.quit()

        cover_page.launch_cover(on_login_success, root)
        root.mainloop()
        try:
            root.destroy()
        except tk.TclError:
            pass

        if result['username']:
            # 进入游戏，传入logout回调
            should_exit = {'value': False}

            def on_logout():
                should_exit['value'] = True

            game_main.launch_game(result['username'], on_logout,
                                   stake=result['stake'], room_name=result['room_name'])

            if not should_exit['value']:
                # 用户直接关闭窗口，退出程序
                break
        else:
            # 用户关闭登录窗口
            break


if __name__ == '__main__':
    main()
