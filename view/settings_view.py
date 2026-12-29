# -*- coding: utf-8 -*-
"""
settings_view.py —— 系统设置页（科技感深色主题）
================================================================
5 大完整模块：
1. 路径配置：展示 D 盘存储目录、修改路径并迁移、打开根目录、清空临时缓存
2. 账号管理：当前账号展示、修改昵称、重置密码、切换登录
3. 主题切换：浅色/深色模式切换，本地保存
4. 打包导出：一键打包 EXE，输出至 D 盘 build_output
5. 关于系统：版本信息、技术栈、版权声明
"""
import flet as ft
import os
import subprocess

from utils.ui_style import UIStyle
from utils.path_manager import get_path_manager
from core.user_manager import UserManager


class SettingsView:
    """系统设置页（科技感深色）"""

    def __init__(self, page: ft.Page, content_container=None, on_navigate=None,
                 on_logout=None, on_toggle_theme=None, on_build_exe=None, on_pick_avatar=None):
        self.page = page
        self.style = UIStyle(page)
        self.pm = get_path_manager()
        self.user_mgr = UserManager()
        self.on_navigate = on_navigate
        self.on_logout = on_logout
        self.on_toggle_theme = on_toggle_theme
        self.on_build_exe = on_build_exe
        self.on_pick_avatar = on_pick_avatar
        self.content_container = content_container
        self._path_inputs = {}
        self._avatar_src = None
        self._build()

    def _build(self):
        self.style.apply_page_bg()

        title = ft.Text(
            "⚙️ 系统设置",
            size=self.style.FONT_TITLE + 2,
            weight=ft.FontWeight.BOLD,
            color=self.style.colors["text"])
        subtitle = ft.Text(
            "管理存储路径、账号、主题、打包与系统信息，全部数据存放在 D 盘",
            size=self.style.FONT_BODY,
            color=self.style.colors["text_secondary"])

        # ---------- 模块1：路径配置 ----------
        path_labels = {
            "model_weight": "模型权重目录",
            "db": "数据库目录",
            "temp_img": "临时图片缓存",
            "build_output": "打包成品目录",
            "user_cache": "用户缓存目录",
        }
        paths = self.pm.get_all_paths()
        path_rows = []
        for key, label in path_labels.items():
            inp = self.style.make_input(label, value=paths.get(key, ""), width=480)
            btn = ft.Text("修改", size=self.style.FONT_SMALL,
                          color=self.style.colors["primary"],
                          weight=ft.FontWeight.BOLD)
            self._path_inputs[key] = inp
            path_rows.append(ft.Row(
                [inp, ft.Container(content=btn, ink=True,
                                    on_click=lambda e, k=key: self._on_change_path(k))],
                spacing=8))

        btn_reset_paths = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.RESTORE, size=16, color=self.style.colors["warning"]),
                 ft.Text("重置全部路径", size=self.style.FONT_BODY,
                         color=self.style.colors["warning"],
                         weight=ft.FontWeight.BOLD)],
                spacing=6, alignment=ft.MainAxisAlignment.CENTER),
            bgcolor=self.style.colors["warning"],
            border_radius=self.style.RADIUS_BTN,
            padding=(14, 8, 14, 8),
            ink=True, on_click=self._on_reset_paths, width=140, alignment="center",
        )
        btn_clear_temp = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.DELETE_SWEEP, size=16, color=self.style.colors["error"]),
                 ft.Text("清空临时缓存", size=self.style.FONT_BODY,
                         color=self.style.colors["error"],
                         weight=ft.FontWeight.BOLD)],
                spacing=6, alignment=ft.MainAxisAlignment.CENTER),
            bgcolor=self.style.colors["error"],
            border_radius=self.style.RADIUS_BTN,
            padding=(14, 8, 14, 8),
            ink=True, on_click=self._on_clear_temp, width=140, alignment="center",
        )
        btn_open_root = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.FOLDER_OPEN, size=16, color=self.style.colors["primary"]),
                 ft.Text("打开项目根目录", size=self.style.FONT_BODY,
                         color=self.style.colors["primary"],
                         weight=ft.FontWeight.BOLD)],
                spacing=6, alignment=ft.MainAxisAlignment.CENTER),
            bgcolor=self.style.colors["card_bg"],
            border_radius=self.style.RADIUS_BTN,
            padding=(14, 8, 14, 8),
            ink=True, on_click=self._on_open_root, width=160, alignment="center",
        )

        card_paths = self._make_card("📁 存储路径管理（D 盘）", ft.Column(
            path_rows + [
                self.style.make_divider(),
                ft.Row([btn_reset_paths, btn_clear_temp, btn_open_root],
                       spacing=self.style.SPACING_MD, wrap=True),
            ],
            spacing=self.style.SPACING_SM))

        # ---------- 模块2：账号管理 ----------
        user = self.user_mgr.get_current_user()
        if user:
            txt_user = ft.Text(
                f"当前账号：{user.get('nickname') or user.get('username')}（{user.get('role')}）",
                size=self.style.FONT_SECTION, weight=ft.FontWeight.W_600,
                color=self.style.colors["text"])
            tf_nickname = self.style.make_input("昵称", value=user.get("nickname") or "", width=240)
            tf_new_pwd = self.style.make_input("新密码（留空不修改）", password=True, width=240)

            btn_pick_avatar = ft.Text("更换头像", size=self.style.FONT_BODY,
                                      color=self.style.colors["primary"],
                                      weight=ft.FontWeight.BOLD)
            btn_save_profile = ft.Container(
                content=ft.Row(
                    [ft.Icon(ft.Icons.SAVE, size=16, color="#0B1437"),
                     ft.Text("保存资料", size=self.style.FONT_BODY,
                             color="#0B1437",
                             weight=ft.FontWeight.BOLD)],
                    spacing=6, alignment=ft.MainAxisAlignment.CENTER),
                bgcolor=self.style.colors["primary"],
                border_radius=self.style.RADIUS_BTN,
                padding=(14, 8, 14, 8),
                ink=True,
                on_click=lambda e: self._on_save_profile(tf_nickname, tf_new_pwd),
                width=120, alignment="center")
            btn_logout = ft.Container(
                content=ft.Row(
                    [ft.Icon(ft.Icons.LOGOUT, size=16, color=self.style.colors["error"]),
                     ft.Text("退出登录", size=self.style.FONT_BODY,
                             color=self.style.colors["error"],
                             weight=ft.FontWeight.BOLD)],
                    spacing=6, alignment=ft.MainAxisAlignment.CENTER),
                bgcolor=self.style.colors["error"],
                border_radius=self.style.RADIUS_BTN,
                padding=(14, 8, 14, 8),
                ink=True, on_click=self._on_logout, width=120, alignment="center",
            )

            card_account = self._make_card("👤 账号管理", ft.Column([
                txt_user, tf_nickname, tf_new_pwd,
                ft.Row(
                    [
                        ft.Container(content=btn_pick_avatar, ink=True,
                                     on_click=self._pick_avatar),
                        btn_save_profile, btn_logout,
                    ],
                    spacing=8, wrap=True),
            ], spacing=8))
        else:
            card_account = self._make_card("👤 账号管理",
                ft.Text("未登录", size=self.style.FONT_BODY,
                        color=self.style.colors["text_secondary"]))

        # ---------- 模块3：主题切换 ----------
        theme_mode = self.style.get_theme_mode()
        icon_theme = ft.Icon(
            ft.Icons.LIGHT_MODE if theme_mode == "dark" else ft.Icons.DARK_MODE,
            size=20, color="#0B1437")
        self.btn_theme = ft.Container(
            content=ft.Row(
                [icon_theme,
                 ft.Text(f"切换为{'浅色' if theme_mode == 'dark' else '深色'}主题",
                         size=self.style.FONT_BODY,
                         color="#0B1437",
                         weight=ft.FontWeight.BOLD)],
                spacing=6, alignment=ft.MainAxisAlignment.CENTER),
            bgcolor=self.style.colors["primary"],
            border_radius=self.style.RADIUS_BTN,
            padding=(18, 10, 18, 10),
            ink=True, on_click=self._on_toggle_theme, width=200, alignment="center")
        txt_theme_hint = ft.Text(
            f"当前主题：{'深色模式' if theme_mode == 'dark' else '浅色模式'}，切换后自动保存",
            size=self.style.FONT_SMALL,
            color=self.style.colors["text_secondary"])
        card_theme = self._make_card("🎨 主题切换", ft.Column(
            [self.btn_theme, txt_theme_hint], spacing=10))

        # ---------- 模块4：打包导出 ----------
        self.btn_build_exe = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.BUILD, size=18, color="#0B1437"),
                 ft.Text("一键打包 EXE", size=self.style.FONT_BODY,
                         color="#0B1437",
                         weight=ft.FontWeight.BOLD)],
                spacing=6, alignment=ft.MainAxisAlignment.CENTER),
            bgcolor=self.style.colors["primary"],
            border_radius=self.style.RADIUS_BTN,
            padding=(18, 10, 18, 10),
            ink=True, on_click=self._on_build_exe, width=180, alignment="center")
        self.txt_build_info = ft.Text(
            "打包成品将输出到 D:/PetAI_PetEmotionSystem/build_output/，可在无 Python 环境的 Windows 设备运行",
            size=self.style.FONT_SMALL,
            color=self.style.colors["text_secondary"])
        card_build = self._make_card("📦 打包导出", ft.Column(
            [self.btn_build_exe, self.txt_build_info], spacing=10))

        # ---------- 模块5：关于系统 ----------
        card_about = self._make_card("ℹ️ 关于系统", ft.Column(
            [
                ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(ft.Icons.PETS, size=36,
                                            color=self.style.colors["primary"]),
                            bgcolor=self.style.colors["primary"],
                            width=56, height=56,
                            border_radius=14,
                            alignment="center"),
                        ft.Column(
                            [
                                ft.Text("PetAI 宠物智能识别系统",
                                        size=self.style.FONT_SECTION,
                                        weight=ft.FontWeight.BOLD,
                                        color=self.style.colors["text"]),
                                ft.Text("版本 v2.0.0 · 科技感深色主题",
                                        size=self.style.FONT_SMALL,
                                        color=self.style.colors["text_secondary"]),
                            ],
                            spacing=4),
                    ],
                    spacing=14),
                self.style.make_divider(),
                ft.Text("技术栈：", size=self.style.FONT_BODY,
                        color=self.style.colors["text"],
                        weight=ft.FontWeight.BOLD),
                ft.Text("Python 3.10+ · Flet 0.86.4 · SQLite · PyTorch · OpenCV",
                        size=self.style.FONT_BODY,
                        color=self.style.colors["text_secondary"]),
                ft.Text("功能特性：", size=self.style.FONT_BODY,
                        color=self.style.colors["text"],
                        weight=ft.FontWeight.BOLD),
                ft.Text("离线 AI 识别 · 情绪分析 · 智能养护建议 · 知识库管理 · D 盘安全存储",
                        size=self.style.FONT_BODY,
                        color=self.style.colors["text_secondary"]),
                self.style.make_divider(),
                ft.Text("© 2025 PetAI Team. All rights reserved.",
                        size=self.style.FONT_SMALL,
                        color=self.style.colors["text_muted"]),
            ],
            spacing=8))

        # 组装页面
        page_content = ft.Column(
            [
                ft.Container(
                    content=ft.Column([title, subtitle], spacing=6),
                    padding=(8, 8, 8, 12)),
                self.style.make_divider(),
                ft.ResponsiveRow(
                    [
                        ft.Column([card_paths], col={"md": 12}),
                        ft.Column([card_account, card_theme], col={"md": 6}),
                        ft.Column([card_build, card_about], col={"md": 6}),
                    ],
                    spacing=self.style.SPACING_MD),
            ],
            spacing=self.style.SPACING_MD,
            scroll=ft.ScrollMode.AUTO,
            expand=True)

        if self.content_container:
            self.content_container.content = page_content
            self.content_container.update()
        else:
            self.page.add(
                ft.Container(
                    content=page_content,
                    padding=self.style.PADDING_PAGE,
                    expand=True)
            )

    def _make_card(self, title: str, content) -> ft.Container:
        return ft.Container(
            content=ft.Column(
                [
                    ft.Container(
                        content=ft.Text(title, size=self.style.FONT_SECTION,
                                        weight=ft.FontWeight.W_600,
                                        color=self.style.colors["text"]),
                        bgcolor=self.style.colors["card_title_bg"],
                        padding=(14, 10, 14, 10),
                        border_radius=(12, 12, 0, 0)),
                    ft.Container(
                        content=content,
                        padding=(14, 12, 14, 12)),
                ],
                spacing=0),
            bgcolor=self.style.colors["card_bg"],
            border_radius=self.style.RADIUS_CARD,
        )

    # ------------------------------------------------------------------
    # 路径管理
    # ------------------------------------------------------------------
    def _on_change_path(self, key):
        new_path = self._path_inputs[key].value.strip()
        if not new_path:
            self.style.show_snackbar("路径不能为空", "warning")
            return

        def _confirm(e):
            ok = self.pm.update_path(key, new_path, migrate=True)
            self.page.close(dialog)
            if ok:
                self.style.show_snackbar(f"{key} 路径已更新并迁移文件", "success")
            else:
                self.style.show_snackbar("路径更新失败", "error")

        dialog = self.style.make_dialog(
            "确认修改路径",
            ft.Column([
                self.style.make_body_text(f"将把「{key}」目录修改为："),
                self.style.make_body_text(new_path, secondary=True),
                self.style.make_body_text("已有文件将自动迁移到新目录。"),
            ], spacing=6),
            [
                self.style.make_primary_button("确认迁移", on_click=_confirm),
                self.style.make_text_button("取消", on_click=lambda e: self.page.close(dialog)),
            ])
        self.page.open(dialog)

    def _on_reset_paths(self, e):
        def _confirm(e):
            self.pm.reset_to_default()
            self.page.close(dialog)
            paths = self.pm.get_all_paths()
            for key, inp in self._path_inputs.items():
                inp.value = paths.get(key, "")
            self.style.show_snackbar("已重置全部路径为默认值", "success")
            self.page.update()

        dialog = self.style.make_dialog(
            "重置全部路径",
            self.style.make_body_text("确定将全部子目录重置为 D 盘默认路径？已有文件不会删除。"),
            [
                self.style.make_danger_button("确认重置", on_click=_confirm),
                self.style.make_text_button("取消", on_click=lambda e: self.page.close(dialog)),
            ])
        self.page.open(dialog)

    def _on_clear_temp(self, e):
        def _confirm(e):
            n = self.pm.clear_temp_img()
            self.page.close(dialog)
            self.style.show_snackbar(f"已清理 {n} 个临时文件", "success")

        dialog = self.style.make_dialog(
            "清空临时缓存",
            self.style.make_body_text("将清空 temp_img 目录下的全部临时图片，模型与数据库不受影响。"),
            [
                self.style.make_danger_button("确认清空", on_click=_confirm),
                self.style.make_text_button("取消", on_click=lambda e: self.page.close(dialog)),
            ])
        self.page.open(dialog)

    def _on_open_root(self, e):
        try:
            subprocess.Popen(f'explorer "{self.pm.get_root()}"')
        except Exception as ex:
            self.style.show_snackbar(f"打开失败: {ex}", "error")

    # ------------------------------------------------------------------
    # 账号
    # ------------------------------------------------------------------
    def _pick_avatar(self, e):
        if not self.on_pick_avatar:
            self.style.show_snackbar("文件选择器未就绪", "error")
            return
        file_path = self.on_pick_avatar()
        if file_path:
            self._avatar_src = file_path
            self.style.show_snackbar("头像已选择，点击保存资料生效", "info")

    def _on_save_profile(self, tf_nickname, tf_new_pwd):
        nickname = tf_nickname.value.strip()
        pwd = tf_new_pwd.value.strip() or None
        avatar = getattr(self, "_avatar_src", None)
        ok, msg = self.user_mgr.update_profile(nickname=nickname, password=pwd, avatar_src=avatar)
        self.style.show_snackbar(msg, "success" if ok else "error")
        self._avatar_src = None

    def _on_logout(self, e):
        if self.on_logout:
            self.on_logout()

    # ------------------------------------------------------------------
    # 主题
    # ------------------------------------------------------------------
    def _on_toggle_theme(self, e):
        if self.on_toggle_theme:
            self.on_toggle_theme()

    # ------------------------------------------------------------------
    # 打包
    # ------------------------------------------------------------------
    def _on_build_exe(self, e):
        if self.on_build_exe:
            self.on_build_exe()

    def refresh(self):
        self.page.update()
