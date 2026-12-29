# -*- coding: utf-8 -*-
"""
login_view.py —— 登录注册页（科技感深色主题）
================================================================
支持账号登录、角色选择、游客免登、注册
管理员账号不可注册，只能使用默认账号登录
"""
import flet as ft

from utils.ui_style import UIStyle
from core.user_manager import UserManager


class LoginView:
    """登录注册页"""

    def __init__(self, page: ft.Page, on_login_success=None):
        self.page = page
        self.style = UIStyle(page)
        self.user_mgr = UserManager()
        self.on_login_success = on_login_success
        self._mode = "login"  # login or register
        self._role = "user"  # user or admin
        self._build()

    def _build(self):
        self.style.apply_page_bg()

        # 背景装饰
        bg_decoration = ft.Container(
            content=ft.Column(
                [
                    ft.Container(height=30),
                    ft.Container(
                        content=ft.Icon(ft.Icons.PETS, size=72, color=self.style.colors["primary"]),
                        bgcolor=self.style.colors["primary"],
                        width=110, height=110,
                        border_radius=55,
                        alignment="center"),
                    ft.Text("宠物智能识别系统",
                            size=self.style.FONT_TITLE + 2,
                            weight=ft.FontWeight.BOLD,
                            color=self.style.colors["text"]),
                    ft.Text("PET AI · EMOTION ANALYSIS",
                            size=self.style.FONT_BODY - 2,
                            color=self.style.colors["primary"]),
                    ft.Container(height=10),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=10),
            alignment="center")

        # 角色选择器
        self.role_user_btn = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.PERSON, size=16), ft.Text("普通用户", size=13, weight=ft.FontWeight.BOLD)],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=6),
            bgcolor=self.style.colors["primary"],
            border_radius=8,
            padding=(10, 8, 10, 8),
            ink=True,
            on_click=lambda e: self._select_role("user"),
            expand=True)
        self.role_admin_btn = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.SHIELD, size=16), ft.Text("管理员", size=13, weight=ft.FontWeight.BOLD)],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=6),
            bgcolor=self.style.colors["secondary_bg"],
            border_radius=8,
            padding=(10, 8, 10, 8),
            ink=True,
            on_click=lambda e: self._select_role("admin"),
            expand=True)

        role_selector = ft.Container(
            content=ft.Row(
                [self.role_user_btn, self.role_admin_btn],
                spacing=4),
            bgcolor=self.style.colors["secondary_bg"],
            border_radius=10,
            padding=4,
        )

        # 表单
        self.tf_username = self.style.make_input("用户名", width=320)
        self.tf_password = self.style.make_input("密码", password=True, width=320)
        self.tf_nickname = self.style.make_input("昵称（注册时填写）", width=320, visible=False)
        self.tf_confirm = self.style.make_input("确认密码", password=True, width=320, visible=False)

        self.btn_submit = self.style.make_primary_button(
            "登录", icon=ft.Icons.LOGIN, on_click=self._on_submit, width=320
        )
        self.btn_guest = self.style.make_ghost_button(
            "游客免登体验", icon=ft.Icons.PERSON, on_click=self._on_guest, width=160
        )
        self.btn_switch = self.style.make_text_button(
            "没有账号？去注册", on_click=self._switch_mode
        )

        # 用户角色提示
        self.txt_hint = ft.Text(
            "💡 普通用户可注册新账号，或使用游客模式体验",
            size=11,
            color=self.style.colors["text_secondary"])

        # 管理员提示（选择管理员时显示）
        self.admin_hint = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [ft.Icon(ft.Icons.WARNING, size=16, color=ft.Colors.ORANGE_400),
                         ft.Text("🛡️ 管理员账号信息", size=12, weight=ft.FontWeight.BOLD, color=ft.Colors.ORANGE_400)],
                        spacing=6),
                    ft.Text("• 管理员账号不可注册，需使用系统预置账号", size=11, color=self.style.colors["text_secondary"]),
                    ft.Text("• 默认账号：admin", size=11, color=self.style.colors["primary"]),
                    ft.Text("• 默认密码：admin123", size=11, color=self.style.colors["primary"]),
                    ft.Text("• 管理员拥有全部功能权限", size=11, color=self.style.colors["text_secondary"]),
                ],
                spacing=4),
            bgcolor=ft.Colors.ORANGE_400,
            border_radius=8,
            padding=12,
            visible=False,
        )

        # 数据存储路径提示
        storage_info = ft.Container(
            content=ft.Column(
                [
                    ft.Text("📁 数据存储位置", size=10, color=self.style.colors["primary"], weight=ft.FontWeight.BOLD),
                    ft.Text("所有数据存储在本地 D 盘：", size=10, color=self.style.colors["text_secondary"]),
                    ft.Text("D:/PetAI_PetEmotionSystem/db/pet_emotion.db", size=10,
                            color=self.style.colors["primary"]),
                    ft.Text("包含：用户账号、识别记录、宠物知识库等", size=9, color=self.style.colors["text_muted"]),
                ],
                spacing=2),
            bgcolor=self.style.colors["primary"],
            border_radius=8,
            padding=10,
        )

        # 登录卡片
        form_card = ft.Container(
            content=ft.Column(
                [
                    role_selector,
                    ft.Container(height=8),
                    self.tf_username, self.tf_password,
                    self.tf_nickname, self.tf_confirm,
                    ft.Container(height=8),
                    self.txt_hint,
                    self.admin_hint,
                    ft.Container(height=4),
                    self.btn_submit,
                    ft.Row(
                        [self.btn_guest, self.btn_switch],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        wrap=True),
                    storage_info,
                ],
                spacing=self.style.SPACING_MD,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=self.style.colors["card_bg"],
            border_radius=self.style.RADIUS_CARD,
            padding=(24, 28, 24, 28),
            width=440,
        )

        self.page.add(
            ft.Container(
                content=ft.Column(
                    [
                        bg_decoration,
                        ft.Container(content=form_card, alignment="center"),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.CENTER,
                    scroll=ft.ScrollMode.AUTO),
                alignment="center",
                padding=self.style.PADDING_PAGE,
                expand=True)
        )

    def _select_role(self, role: str):
        """选择角色"""
        self._role = role
        if role == "user":
            self.role_user_btn.bgcolor = self.style.colors["primary"]
            self.role_admin_btn.bgcolor = self.style.colors["secondary_bg"]
            self.admin_hint.visible = False
            self.txt_hint.value = "💡 普通用户可注册新账号，或使用游客模式体验"
            # 用户可以注册
            if self._mode == "register":
                self.btn_switch.text = "已有账号？去登录"
            else:
                self.btn_switch.text = "没有账号？去注册"
            self.btn_switch.visible = True
        else:  # admin
            self.role_admin_btn.bgcolor = self.style.colors["primary"]
            self.role_user_btn.bgcolor = self.style.colors["secondary_bg"]
            self.admin_hint.visible = True
            self.txt_hint.value = "🛡️ 请使用管理员账号登录"
            # 管理员不能注册，强制回到登录模式
            if self._mode == "register":
                self._mode = "login"
                self.btn_submit.text = "登录"
                self.btn_submit.icon = ft.Icons.LOGIN
                self.tf_nickname.visible = False
                self.tf_confirm.visible = False
            self.btn_switch.text = "管理员不可注册"
            self.btn_switch.visible = False
        self.page.update()

    def _switch_mode(self, e):
        """切换登录/注册模式"""
        if self._role == "admin":
            self.style.show_snackbar("管理员账号不可注册，请使用默认账号登录", "warning")
            return
            
        if self._mode == "login":
            self._mode = "register"
            self.btn_submit.text = "注册"
            self.btn_submit.icon = ft.Icons.PERSON_ADD
            self.tf_nickname.visible = True
            self.tf_confirm.visible = True
            self.btn_switch.text = "已有账号？去登录"
            self.txt_hint.value = "请填写注册信息，密码至少 6 位"
        else:
            self._mode = "login"
            self.btn_submit.text = "登录"
            self.btn_submit.icon = ft.Icons.LOGIN
            self.tf_nickname.visible = False
            self.tf_confirm.visible = False
            self.btn_switch.text = "没有账号？去注册"
            self.txt_hint.value = "💡 普通用户可注册新账号，或使用游客模式体验"
        self.page.update()

    def _on_submit(self, e):
        username = self.tf_username.value.strip()
        password = self.tf_password.value.strip()
        if not username or not password:
            self.style.show_snackbar("请输入用户名和密码", "warning")
            return
            
        if self._mode == "login":
            # 检查角色匹配
            user = self.user_mgr.db.verify_user(username, password)
            if user:
                user_role = user.get("role", "user")
                if self._role == "admin" and user_role != "admin":
                    self.style.show_snackbar("该账号不是管理员，请选择普通用户登录", "error")
                    return
                if self._role == "user" and user_role == "admin":
                    self.style.show_snackbar("管理员账号请选择管理员登录", "warning")
                    return
                    
                ok, msg, user_data = self.user_mgr.login(username, password)
                if ok:
                    role_text = "管理员" if user_data.get("role") == "admin" else "用户"
                    self.style.show_snackbar(f"欢迎回来，{user_data.get('nickname') or username}！({role_text})", "success")
                    if self.on_login_success:
                        self.on_login_success(user_data)
                else:
                    self.style.show_snackbar(msg, "error")
            else:
                self.style.show_snackbar("用户名或密码错误", "error")
        else:
            # 注册模式
            if self._role == "admin":
                self.style.show_snackbar("管理员账号不可注册", "warning")
                return
                
            confirm = self.tf_confirm.value.strip()
            if password != confirm:
                self.style.show_snackbar("两次密码不一致", "error")
                return
            nickname = self.tf_nickname.value.strip()
            ok, msg = self.user_mgr.register(username, password, nickname)
            self.style.show_snackbar(msg, "success" if ok else "error")
            if ok:
                ok2, msg2, user = self.user_mgr.login(username, password)
                if ok2 and self.on_login_success:
                    self.on_login_success(user)

    def _on_guest(self, e):
        if self._role == "admin":
            self.style.show_snackbar("管理员模式不支持游客登录", "warning")
            return
        guest = self.user_mgr.guest_login()
        self.style.show_snackbar("已进入游客模式，部分功能受限", "info")
        if self.on_login_success:
            self.on_login_success(guest)
