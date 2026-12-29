# -*- coding: utf-8 -*-
"""
main.py —— 程序入口（科技感深色主题，适配 Flet 0.86.4）
================================================================
职责：
1. 启动时自动检测并创建 D:/PetAI_PetEmotionSystem/ 全部子目录；
2. 初始化 SQLite 数据库；
3. 加载上次登录状态与主题偏好；
4. 渲染 Flet 主窗口（左侧导航 + 顶部状态栏 + 内容区）；
5. 全局异常兜底。
"""
import os
import sys
import traceback
import threading

SRC_DIR = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import flet as ft

from utils.path_manager import get_path_manager
from utils.ui_style import UIStyle
from db.database import get_db
from core.user_manager import UserManager
from core.recognition_manager import RecognitionManager


def bootstrap() -> tuple:
    pm = get_path_manager()
    ok = pm.ensure_all_dirs()
    db = get_db()
    db_ok = db.init_db()
    return pm, db, (ok and db_ok), "初始化完成" if ok and db_ok else "初始化异常"


class PetAIApp:
    """主应用控制器"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.style = UIStyle(page)
        self.user_mgr = UserManager()
        self.pm = get_path_manager()
        self.recog_mgr = RecognitionManager()
        self._current_view = None
        self._nav_index = 0

    def run(self):
        self.page.title = "宠物智能识别与情绪健康咨询系统"
        self.page.padding = 0
        self.page.spacing = 0
        self.style.apply_page_bg()

        user = self.user_mgr.load_session()
        if user:
            self._show_main(user)
        else:
            self._show_login()

    # ------------------------------------------------------------------
    # 登录
    # ------------------------------------------------------------------
    def _show_login(self):
        self.page.clean()
        self.page.appbar = None
        self.page.navigation_bar = None
        from view.login_view import LoginView
        LoginView(self.page, on_login_success=self._on_login_success)
        self.page.update()

    def _on_login_success(self, user):
        self._show_main(user)

    # ------------------------------------------------------------------
    # 主页
    # ------------------------------------------------------------------
    def _show_main(self, user):
        self.page.clean()
        self.page.padding = 0
        self.page.spacing = 0
        self.page.appbar = None
        self.page.navigation_bar = None

        nickname = user.get("nickname") or user.get("username", "用户")
        role = user.get("role", "user")
        role_text = {"admin": "管理员", "guest": "游客", "user": "用户"}.get(role, "用户")
        is_admin = role == "admin"

        # ---------- 导航定义 ----------
        nav_items = [
            {"icon": ft.Icons.AUTO_STORIES, "label": "图像识别", "index": 0},
            {"icon": ft.Icons.HISTORY, "label": "识别记录", "index": 1},
            {"icon": ft.Icons.MENU_BOOK, "label": "知识库", "index": 2},
        ]
        if is_admin:
            nav_items.append({"icon": ft.Icons.GROUP, "label": "用户管理", "index": 3})
        nav_items.append({"icon": ft.Icons.SETTINGS, "label": "系统设置",
                          "index": 4 if is_admin else 3})
        self._nav_items = nav_items

        # ---------- 侧边栏控件 ----------
        self._nav_items_ref = []
        for item in nav_items:
            nav_item = ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(item["icon"], size=22,
                                color=self.style.colors["text_secondary"]),
                        ft.Text(item["label"], size=14,
                                color=self.style.colors["text_secondary"]),
                    ],
                    spacing=14),
                padding=(14, 12, 14, 12),
                border_radius=10,
                bgcolor=self.style.colors["sidebar_bg"],
                ink=True,
                on_click=lambda e, idx=item["index"]: self._on_nav_click(idx),
                width=180)
            self._nav_items_ref.append(nav_item)

        sidebar_column = ft.Column(
            [
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Icon(ft.Icons.PETS, size=36,
                                    color=self.style.colors["primary"]),
                            ft.Text("PetAI", size=16, weight=ft.FontWeight.BOLD,
                                    color=self.style.colors["text"]),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=6),
                    padding=(16, 24, 16, 16),
                    bgcolor=self.style.colors["sidebar_bg"],
                    border_radius=12,
                    width=180,
                    alignment="center"),
                ft.Column(self._nav_items_ref, spacing=8, scroll=ft.ScrollMode.AUTO),
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("v2.0.0", size=11,
                                    color=self.style.colors["text_muted"]),
                            ft.Text("© 2025 PetAI", size=11,
                                    color=self.style.colors["text_muted"]),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=2),
                    padding=(10, 16, 10, 16),
                    width=180,
                    alignment="center"),
            ],
            spacing=12,
            width=200,
            expand=False,
            scroll=ft.ScrollMode.AUTO)

        sidebar = ft.Container(
            content=sidebar_column,
            bgcolor=self.style.colors["sidebar_bg"],
            width=200,
            padding=(10, 16, 10, 16),
            expand=False)

        # ---------- 顶部状态栏 ----------
        self._topbar_title = ft.Text(
            nav_items[0]["label"], size=22, weight=ft.FontWeight.BOLD,
            color=self.style.colors["text"])
        topbar = ft.Container(
            content=ft.Row(
                [
                    self._topbar_title,
                    ft.Container(expand=True),
                    ft.Text(f"👤 {nickname}（{role_text}）", size=14,
                            color=self.style.colors["text_secondary"]),
                    ft.IconButton(
                        ft.Icons.LIGHT_MODE if self.style.get_theme_mode() == "dark"
                        else ft.Icons.DARK_MODE,
                        on_click=self._toggle_theme, icon_size=22,
                        tooltip="切换主题"),
                    ft.IconButton(ft.Icons.LOGOUT, on_click=self._logout,
                                  icon_size=22, tooltip="退出登录"),
                ],
                spacing=16, alignment=ft.MainAxisAlignment.START),
            bgcolor=self.style.colors["card_bg"],
            padding=(20, 14, 20, 14),
        )

        # ---------- 主内容区 ----------
        self._content_area = ft.Container(
            content=ft.Column(spacing=0, expand=True, scroll=ft.ScrollMode.AUTO),
            expand=True,
            bgcolor=self.style.colors["bg"],
            padding=(24, 16, 24, 16))

        right_side = ft.Column([topbar, self._content_area], spacing=0, expand=True)

        # ---------- 整体布局 ----------
        root_row = ft.Row([sidebar, right_side], spacing=0, expand=True)
        self.page.add(root_row)

        # 默认显示识别页
        self._nav_index = 0
        self._update_nav_active()
        self._render_view(0)
        self.page.update()

    def _on_nav_click(self, idx: int):
        if self._nav_index == idx:
            return
        self._nav_index = idx
        self._update_nav_active()
        self._render_view(idx)

    def _update_nav_active(self):
        if not hasattr(self, '_nav_items_ref') or not self._nav_items_ref:
            return
        for i, item in enumerate(self._nav_items_ref):
            if i == self._nav_index:
                item.bgcolor = self.style.colors["sidebar_active"]
            else:
                item.bgcolor = self.style.colors["sidebar_bg"]
        # 顶部标题同步
        if hasattr(self, '_topbar_title') and hasattr(self, '_nav_items'):
            for nav in self._nav_items:
                if nav["index"] == self._nav_index:
                    self._topbar_title.value = nav["label"]
                    break
        self.page.update()

    def _render_view(self, idx: int):
        self._content_area.content = ft.Column(spacing=12, expand=True,
                                               scroll=ft.ScrollMode.AUTO)
        user = self.user_mgr.get_current_user()
        is_admin = user and user.get("role") == "admin"

        if idx == 0:
            from view.recognition_view import RecognitionView
            self._current_view = RecognitionView(
                self.page, content_container=self._content_area,
                on_pick_image=self._pick_image)
        elif idx == 1:
            from view.history_view import HistoryView
            self._current_view = HistoryView(
                self.page, content_container=self._content_area,
                is_admin=is_admin, current_user=user)
        elif idx == 2:
            from view.knowledge_view import KnowledgeView
            self._current_view = KnowledgeView(
                self.page, content_container=self._content_area,
                is_admin=is_admin)
        elif idx == 3 and is_admin:
            from view.user_manage_view import UserManageView
            self._current_view = UserManageView(
                self.page, content_container=self._content_area)
        elif idx == 4 or (idx == 3 and not is_admin):
            from view.settings_view import SettingsView
            self._current_view = SettingsView(
                self.page, content_container=self._content_area,
                on_logout=self._logout, on_toggle_theme=self._toggle_theme,
                on_build_exe=self._build_exe, on_pick_avatar=self._pick_avatar,
                is_admin=is_admin)
        self.page.update()

    # ------------------------------------------------------------------
    # 全局文件选择
    # ------------------------------------------------------------------
    def _pick_image(self) -> str:
        from utils.file_dialog import pick_image
        return pick_image("选择宠物图片")

    def _pick_avatar(self) -> str:
        from utils.file_dialog import pick_avatar
        return pick_avatar("选择头像图片")

    # ------------------------------------------------------------------
    # 全局动作
    # ------------------------------------------------------------------
    def _toggle_theme(self, e=None):
        self.style.toggle_theme()
        self._show_main(self.user_mgr.get_current_user())

    def _logout(self, e=None):
        self.user_mgr.logout()
        self._show_login()

    def _build_exe(self):
        self.style.show_snackbar(
            "开始打包 EXE，预计需要几分钟，成品输出至 build_output/",
            "info")

        def _run():
            try:
                from build_exe import build
                ok, msg = build()
                self.style.show_snackbar(msg, "success" if ok else "error")
            except Exception as ex:
                self.style.show_snackbar(f"打包失败: {ex}", "error")

        threading.Thread(target=_run, daemon=True).start()


# ------------------------------------------------------------------
# Flet 入口
# ------------------------------------------------------------------
def main(page: ft.Page):
    try:
        pm, db, ok, msg = bootstrap()
        if not ok:
            print(f"[启动] {msg}")
    except Exception as e:
        print(f"[启动] 初始化异常: {e}")
        traceback.print_exc()

    try:
        app = PetAIApp(page)
        app.run()
    except Exception as e:
        page.clean()
        page.padding = 40
        page.add(
            ft.Container(
                content=ft.Column([
                    ft.Icon(ft.Icons.ERROR, size=64, color=ft.Colors.RED_300),
                    ft.Text("程序启动异常", size=20, weight=ft.FontWeight.BOLD),
                    ft.Text(str(e), size=12, color=ft.Colors.GREY_600, selectable=True),
                    ft.Text("请检查 D 盘是否可写，或联系开发者。", size=12, color=ft.Colors.GREY_600),
                    ft.Text(traceback.format_exc(), size=10, color=ft.Colors.GREY_500,
                            selectable=True),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                alignment="center", expand=True, padding=40)
        )
        page.update()
        traceback.print_exc()


if __name__ == "__main__":
    ft.run(main)
