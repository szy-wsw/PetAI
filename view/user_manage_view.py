# -*- coding: utf-8 -*-
"""
user_manage_view.py —— 用户管理页（管理员专属）
================================================================
管理员可以：查看所有用户、启用/禁用用户、删除用户
"""
import flet as ft
from typing import Optional

from utils.ui_style import UIStyle
from core.user_manager import UserManager


class UserManageView:
    """用户管理页（管理员专属）"""

    def __init__(self, page: ft.Page, content_container: ft.Container):
        self.page = page
        self.content_container = content_container
        self.style = UIStyle(page)
        self.user_mgr = UserManager()
        self._build()

    def _build(self):
        """构建用户管理页面"""
        # 页面标题
        title = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.GROUP, size=28, color=self.style.colors["primary"]),
                            ft.Text("用户管理",
                                    size=self.style.FONT_TITLE,
                                    weight=ft.FontWeight.BOLD,
                                    color=self.style.colors["text"]),
                        ],
                        spacing=10),
                    ft.Text("管理员专属 - 管理系统所有用户账号",
                            size=self.style.FONT_BODY - 2,
                            color=self.style.colors["text_secondary"]),
                ],
                spacing=4),
            padding=(0, 0, 0, 16))

        # 统计卡片
        stats_row = ft.Row(
            [
                self._make_stat_card("总用户数", "5", "👥"),
                self._make_stat_card("已启用", "4", "✅", "up"),
                self._make_stat_card("已禁用", "1", "🚫", "down"),
                self._make_stat_card("今日新增", "0", "📊"),
            ],
            spacing=14)

        # 用户列表表格
        user_table_card = ft.Container(
            content=ft.Column(
                [
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Text("用户列表",
                                        size=self.style.FONT_BODY,
                                        weight=ft.FontWeight.BOLD,
                                        color=self.style.colors["text"]),
                                ft.Container(expand=True),
                                self.style.make_primary_button("➕ 新增用户", on_click=self._on_add_user, width=120),
                            ]),
                        padding=(0, 0, 0, 12)),
                    # 表头
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Text("ID", size=12, weight=ft.FontWeight.BOLD, color=self.style.colors["primary"], width=40),
                                ft.Text("用户名", size=12, weight=ft.FontWeight.BOLD, color=self.style.colors["primary"], width=120),
                                ft.Text("昵称", size=12, weight=ft.FontWeight.BOLD, color=self.style.colors["primary"], width=120),
                                ft.Text("角色", size=12, weight=ft.FontWeight.BOLD, color=self.style.colors["primary"], width=80),
                                ft.Text("状态", size=12, weight=ft.FontWeight.BOLD, color=self.style.colors["primary"], width=80),
                                ft.Text("注册时间", size=12, weight=ft.FontWeight.BOLD, color=self.style.colors["primary"], width=120),
                                ft.Text("操作", size=12, weight=ft.FontWeight.BOLD, color=self.style.colors["primary"], width=160),
                            ]),
                        bgcolor=self.style.colors["secondary_bg"],
                        padding=(12, 10, 12, 10),
                        border_radius=ft.border.BorderRadius(8, 8, 0, 0)),
                    # 用户数据行
                    self._build_user_rows(),
                ],
                spacing=0),
            bgcolor=self.style.colors["card_bg"],
            border_radius=self.style.RADIUS_CARD,
            expand=True,
        )

        # 组装页面
        self.content_container.content = ft.Column(
            [
                title,
                stats_row,
                user_table_card,
            ],
            spacing=16,
            expand=True,
            scroll=ft.ScrollMode.AUTO)
        self.content_container.update()

    def _make_stat_card(self, label: str, value: str, icon: str, trend: str = "") -> ft.Container:
        """创建统计卡片"""
        trend_color = self.style.colors["accent_green"] if trend == "up" else (
            self.style.colors["accent_red"] if trend == "down" else self.style.colors["text_secondary"]
        )
        return ft.Container(
            content=ft.Column(
                [
                    ft.Text(label,
                            size=10,
                            color=self.style.colors["text_muted"],
                            text_align=ft.TextAlign.LEFT),
                    ft.Row(
                        [
                            ft.Text(value,
                                    size=28,
                                    weight=ft.FontWeight.BOLD,
                                    color=self.style.colors["primary"]),
                            ft.Text("人",
                                    size=12,
                                    color=self.style.colors["text_secondary"]),
                        ],
                        spacing=2),
                    ft.Text("↑ 正常使用" if trend == "up" else ("↓ 违规禁用" if trend == "down" else "暂无数据"),
                            size=11,
                            color=trend_color),
                    ft.Container(content=ft.Text(icon, size=20), alignment="center"),
                ],
                spacing=6),
            bgcolor=self.style.colors["card_bg"],
            border_radius=12,
            padding=(16, 14, 16, 14),
            width=160,
        )

    def _build_user_rows(self) -> ft.Column:
        """构建用户数据行"""
        rows = []
        users = self.user_mgr.list_users()
        
        for user in users:
            role = user.get("role", "user")
            status = user.get("status", 1)
            
            # 角色标签
            if role == "admin":
                role_badge = ft.Container(
                    content=ft.Text("ADMIN", size=10, weight=ft.FontWeight.BOLD, color=ft.Colors.BLACK),
                    bgcolor=ft.Colors.ORANGE_400,
                    border_radius=4,
                    padding=(6, 4, 6, 4),
                    width=60,
                    alignment="center")
            else:
                role_badge = ft.Container(
                    content=ft.Text("USER", size=10, weight=ft.FontWeight.BOLD, color=self.style.colors["primary"]),
                    bgcolor=self.style.colors["accent_dim"],
                    border_radius=4,
                    padding=(6, 4, 6, 4),
                    width=60,
                    alignment="center")
            
            # 状态标签
            if status == 1:
                status_badge = ft.Container(
                    content=ft.Text("启用", size=10, color=self.style.colors["accent_green"]),
                    bgcolor=self.style.colors["accent_green"],
                    border_radius=4,
                    padding=(6, 4, 6, 4),
                    width=60,
                    alignment="center")
            else:
                status_badge = ft.Container(
                    content=ft.Text("禁用", size=10, color=self.style.colors["accent_red"]),
                    bgcolor=self.style.colors["accent_red"],
                    border_radius=4,
                    padding=(6, 4, 6, 4),
                    width=60,
                    alignment="center")
            
            # 操作按钮
            if role == "admin":
                action_text = "不可操作"
                action_color = self.style.colors["text_muted"]
                action_click = None
            else:
                if status == 1:
                    action_text = "禁用"
                    action_color = self.style.colors["accent_orange"]
                    action_click = lambda e, uid=user["id"]: self._on_toggle_status(uid, 0)
                else:
                    action_text = "启用"
                    action_color = self.style.colors["accent_green"]
                    action_click = lambda e, uid=user["id"]: self._on_toggle_status(uid, 1)
            
            row = ft.Container(
                content=ft.Row(
                    [
                        ft.Text(str(user.get("id", "")), size=12, color=self.style.colors["text"], width=40),
                        ft.Text(user.get("username", ""), size=12, color=self.style.colors["text"], width=120),
                        ft.Text(user.get("nickname", ""), size=12, color=self.style.colors["text"], width=120),
                        role_badge,
                        status_badge,
                        ft.Text(user.get("created_at", "")[:10] if user.get("created_at") else "",
                                size=12, color=self.style.colors["text_secondary"], width=120),
                        ft.Row(
                            [
                                ft.Text(action_text,
                                        size=12,
                                        color=action_color,
                                        weight=ft.FontWeight.BOLD,
                                        cursor=ft.MouseCursor.CLICK,
                                        spans=[ft.TextSpan(
                                            action_text,
                                            on_click=action_click)] if action_click else []),
                            ],
                            spacing=8),
                    ]),
                padding=(12, 10, 12, 10),
                bgcolor=self.style.colors["card_bg"],
            )
            rows.append(row)
        
        if not rows:
            rows.append(ft.Container(
                content=ft.Text("暂无用户数据",
                        size=14,
                        color=self.style.colors["text_muted"]),
                alignment="center",
                padding=30))
        
        return ft.Column(rows, spacing=0)

    def _on_toggle_status(self, user_id: int, new_status: int):
        """启用/禁用用户"""
        self.user_mgr.toggle_user_status(user_id, new_status == 1)
        status_text = "启用" if new_status == 1 else "禁用"
        self.style.show_snackbar(f"已{status_text}该用户", "success")
        # 刷新页面
        self._build()

    def _on_add_user(self, e):
        """新增用户（简单弹窗）"""
        self.style.show_snackbar("请前往系统设置页面的账号管理添加用户", "info")
