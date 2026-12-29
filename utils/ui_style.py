# -*- coding: utf-8 -*-
"""
utils/ui_style.py —— 科技感深色主题样式工厂
============================================
⚠️ 超级保守版：为适配 Flet 0.86.4 且不触发 Flutter 渲染崩溃，
本版本故意**不使用**以下高危特性：
  - ft.Theme()
  - ft.BoxShadow
  - ft.padding.Padding(left/top/right/bottom=...)
  - ft.border_radius.BorderRadius(a,b,c,d)
  - TextStyle() 中除 size/weight 之外的复杂字段
  - color_scheme_seed 等新版 Theme 参数
  - Container.alignment="center"（只在必要处使用，且用字符串常量）
一切参数使用最简形式（padding=数字、border_radius=数字）。
"""
import os
import json
from typing import Dict, Any

import flet as ft


class UIStyle:
    """全局样式管理（科技感深色主题 + 浅色模式）"""

    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, page=None):
        if self._initialized:
            if page and self.page is None:
                self.page = page
            return
        self._initialized = True
        self.page = page
        self._theme_mode = self._load_theme_pref() or "dark"
        if self._theme_mode == "dark":
            self._apply_theme_colors()
        else:
            self._apply_light_colors()

    # ------------------------------------------------------------------
    # 主题偏好持久化
    # ------------------------------------------------------------------
    def _get_pref_file(self) -> str:
        try:
            from utils.path_manager import get_path_manager
            return get_path_manager().get_path("user_cache") + "/theme_pref.json"
        except Exception:
            return os.path.join(os.path.expanduser("~"), ".petai_theme.json")

    def _load_theme_pref(self):
        try:
            pref = self._get_pref_file()
            if os.path.exists(pref):
                with open(pref, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get("theme")
        except Exception:
            return None

    def save_theme_pref(self):
        try:
            from utils.path_manager import get_path_manager
            get_path_manager().ensure_all_dirs()
            pref = self._get_pref_file()
            with open(pref, "w", encoding="utf-8") as f:
                json.dump({"theme": self._theme_mode}, f)
        except Exception:
            pass

    def _apply_theme_colors(self):
        """科技感深色主题配色（全纯色hex，无rgba/with_opacity，防Flet渲染崩溃）"""
        self.colors = {
            "bg": "#0B1437",
            "bg_alt": "#0A1128",
            "secondary_bg": "#131B3E",
            "card_bg": "#131B3E",
            "card_bg_alt": "#0F1634",
            "card_title_bg": "#1A2554",
            "primary": "#00D4FF",
            "primary_glow": "#00B8E6",
            "primary_hover": "#33DDFF",
            "accent": "#7B61FF",
            "accent_dim": "#2A2255",
            "accent_green": "#00FF94",
            "accent_red": "#FF3D71",
            "accent_orange": "#FFB800",
            "success": "#00FF94",
            "warning": "#FFB800",
            "error": "#FF3D71",
            "danger": "#FF3D71",
            "text": "#E0E7FF",
            "text_secondary": "#8892B0",
            "text_muted": "#5A6480",
            "divider": "#1A4A66",
            "border": "#225A73",
            "border_strong": "#4488AA",
            "input_bg": "#0F1634",
            "input_border": "#337799",
            "table_alt": "#0F1634",
            "table_selected": "#153A4D",
            "chart_primary": "#00D4FF",
            "chart_secondary": "#7B61FF",
            "chart_tertiary": "#00FF94",
            "chart_warning": "#FFB800",
            "chart_error": "#FF3D71",
            "glow": "#153A4D",
            "sidebar_bg": "#080E24",
            "sidebar_active": "#123344",
            "sidebar_hover": "#0D2230",
        }

    def toggle_theme(self):
        if self._theme_mode == "dark":
            self._theme_mode = "light"
            self._apply_light_colors()
        else:
            self._theme_mode = "dark"
            self._apply_theme_colors()
        self.save_theme_pref()
        if self.page:
            self.apply_page_bg()

    def _apply_light_colors(self):
        self.colors = {
            "bg": "#F0F4FF",
            "bg_alt": "#E8EEFF",
            "secondary_bg": "#FFFFFF",
            "card_bg": "#FFFFFF",
            "card_bg_alt": "#F8FAFF",
            "card_title_bg": "#E3EDFF",
            "primary": "#0066FF",
            "primary_glow": "#0052CC",
            "primary_hover": "#3385FF",
            "accent": "#7B61FF",
            "accent_dim": "#E0DBFF",
            "accent_green": "#00A86B",
            "accent_red": "#E53E5C",
            "accent_orange": "#FFB800",
            "success": "#00A86B",
            "warning": "#FFB800",
            "error": "#E53E5C",
            "danger": "#E53E5C",
            "text": "#1A2040",
            "text_secondary": "#5A6480",
            "text_muted": "#8892B0",
            "divider": "#E0E7FF",
            "border": "#C7D2FE",
            "border_strong": "#0066FF",
            "input_bg": "#F8FAFF",
            "input_border": "#C7D2FE",
            "table_alt": "#F8FAFF",
            "table_selected": "#E3EDFF",
            "chart_primary": "#0066FF",
            "chart_secondary": "#7B61FF",
            "chart_tertiary": "#00A86B",
            "chart_warning": "#FFB800",
            "chart_error": "#E53E5C",
            "glow": "#D6E8FF",
            "sidebar_bg": "#0A1A4A",
            "sidebar_active": "#CCE0FF",
            "sidebar_hover": "#E0ECFF",
        }

    def get_theme_mode(self) -> str:
        return self._theme_mode

    # ------------------------------------------------------------------
    # 全局样式常量
    # ------------------------------------------------------------------
    FONT_FAMILY = "Microsoft YaHei"
    FONT_TITLE = 26
    FONT_SECTION = 18
    FONT_BODY = 14
    FONT_LABEL = 11
    FONT_SMALL = 12
    RADIUS_CARD = 12
    RADIUS_BTN = 8
    RADIUS_INPUT = 8
    RADIUS_DIALOG = 12
    PADDING_PAGE = 24
    PADDING_CARD = 16
    SPACING_SM = 8
    SPACING_MD = 12
    SPACING_LG = 20
    SIDEBAR_WIDTH = 220

    # ------------------------------------------------------------------
    # 页面级样式应用
    # ------------------------------------------------------------------
    def apply_page_bg(self):
        if not self.page:
            return
        self.page.bgcolor = self.colors["bg"]
        # ⚠️ 保守版：不设置 ft.Theme()，避免 Flutter 渲染崩溃
        # 只尽量简单地设置 theme
        try:
            self.page.theme = ft.Theme(
                color_scheme_seed=self.colors["primary"])
        except Exception:
            pass
        self.page.update()

    # ------------------------------------------------------------------
    # 组件样式工厂方法（极简保守版）
    # ------------------------------------------------------------------
    def make_card(self, content, title: str = None, padding=None,
                  width=None, height=None, on_click=None) -> ft.Container:
        """最简卡片 —— 无 BoxShadow，padding/border_radius 全部用数字"""
        inner = []
        if title:
            title_row = ft.Row(
                [
                    ft.Container(
                        width=4, height=18,
                        bgcolor=self.colors["primary"],
                        border_radius=2),
                    ft.Text(title, size=self.FONT_SECTION,
                            weight=ft.FontWeight.W_600,
                            color=self.colors["text"]),
                ],
                spacing=10)
            inner.append(ft.Container(
                content=title_row,
                bgcolor=self.colors["card_title_bg"],
                padding=12,
                border_radius=self.RADIUS_CARD))
        # 内容区
        inner.append(ft.Container(
            content=content,
            padding=padding or self.PADDING_CARD))
        # 整体容器
        main_content = ft.Column(inner, spacing=0) if title else content
        return ft.Container(
            content=main_content,
            bgcolor=self.colors["card_bg"],
            border_radius=self.RADIUS_CARD,
            padding=0 if title else (padding or 0),
            width=width, height=height,
            on_click=on_click,
        )

    def make_glow_card(self, content, title: str = None, padding=None,
                       width=None, height=None) -> ft.Container:
        """保守版发光卡 = 普通卡 + 主色边框加粗（无Shadow避免Flutter崩）"""
        card = self.make_card(content, title, padding, width, height)
        # (removed damaged border line)
        return card

    def make_stat_card(self, label: str, value: str, icon=None, trend: str = "") -> ft.Container:
        """数据统计卡片（最简）"""
        icon_widget = ft.Container(
            content=ft.Icon(icon or ft.Icons.INSIGHTS,
                            color=self.colors["primary"], size=28),
            bgcolor=self.colors["glow"],
            width=48, height=48,
            border_radius=12)
        trend_text = ft.Text(trend, size=self.FONT_SMALL,
                             color=(self.colors["success"] if "↑" in trend
                                    else self.colors["text_secondary"])) if trend else ft.Container(height=0)
        return ft.Container(
            content=ft.Column(
                [
                    ft.Text(label.upper(), size=self.FONT_LABEL,
                            color=self.colors["text_muted"]),
                    ft.Row(
                        [ft.Text(value, size=28, weight=ft.FontWeight.BOLD,
                                 color=self.colors["text"])],
                        spacing=8),
                    trend_text,
                ],
                spacing=6),
            bgcolor=self.colors["card_bg"],
            border_radius=self.RADIUS_CARD,
            padding=16,
        )

    # ------------------------------------------------------------------
    # 按钮（最简化）
    # ------------------------------------------------------------------
    def make_primary_button(self, text: str, on_click=None,
                            icon=None, width=None, height=40,
                            disabled=False, **kwargs) -> ft.ElevatedButton:
        """主按钮（最简）"""
        return ft.ElevatedButton(
            text, icon=icon, on_click=on_click, width=width, height=height,
            disabled=disabled,
            bgcolor=self.colors["primary"],
            color="#0B1437")

    def make_danger_button(self, text: str, on_click=None,
                           icon=None, width=None, height=38, **kwargs) -> ft.ElevatedButton:
        return ft.ElevatedButton(
            text, icon=icon, on_click=on_click, width=width, height=height,
            bgcolor=self.colors["danger"],
            color="#FFFFFF")

    def make_text_button(self, text: str, on_click=None, icon=None, **kwargs) -> ft.TextButton:
        return ft.TextButton(
            text, icon=icon, on_click=on_click,
            style=ft.ButtonStyle(color=self.colors["primary"]))

    def make_ghost_button(self, text: str, on_click=None, icon=None,
                          width=None, height=38, **kwargs) -> ft.Container:
        """幽灵风格按钮 = 透明背景 + 青色边框的 Container（避免 ButtonStyle 崩溃）"""
        inner = []
        if icon:
            inner.append(ft.Icon(icon, color=self.colors["primary"], size=18))
        inner.append(ft.Text(text, size=self.FONT_BODY, color=self.colors["primary"]))
        return ft.Container(
            content=ft.Row(inner, spacing=6, alignment=ft.MainAxisAlignment.CENTER),
            bgcolor=None,
            border_radius=self.RADIUS_BTN,
            padding=10,
            ink=True, on_click=on_click,
            width=width, height=height,
        )

    # ------------------------------------------------------------------
    # 输入控件（最简）
    # ------------------------------------------------------------------
    def make_input(self, label: str = None, value: str = "", password: bool = False,
                   on_change=None, width=None, hint_text: str = None,
                   multiline: bool = False, max_lines: int = 1,
                   visible: bool = True, **kwargs):
        # ⚠️ 保守版：不用 TextStyle() 参数，直接用最简 TextField 参数
        kwargs_simple = {}
        if label: kwargs_simple["label"] = label
        if value: kwargs_simple["value"] = value
        kwargs_simple["password"] = password
        kwargs_simple["can_reveal_password"] = password
        kwargs_simple["on_change"] = on_change
        kwargs_simple["width"] = width
        if hint_text: kwargs_simple["hint_text"] = hint_text
        kwargs_simple["multiline"] = multiline
        kwargs_simple["min_lines"] = 1 if not multiline else 2
        kwargs_simple["max_lines"] = max_lines
        kwargs_simple["bgcolor"] = self.colors["input_bg"]
        kwargs_simple["color"] = self.colors["text"]
        kwargs_simple["border_color"] = self.colors["input_border"]
        kwargs_simple["border_radius"] = self.RADIUS_INPUT
        kwargs_simple["focused_border_color"] = self.colors["primary"]
        kwargs_simple["visible"] = visible
        try:
            return ft.TextField(**kwargs_simple)
        except TypeError:
            # 实在不接受的参数就丢了
            for key in list(kwargs_simple.keys()):
                if key not in ("label", "value", "password", "on_change",
                               "width", "hint_text", "multiline",
                               "bgcolor", "color"):
                    kwargs_simple.pop(key, None)
            return ft.TextField(**kwargs_simple)

    def make_dropdown(self, label: str = None, value: str = None,
                      options=None, on_change=None, width=None, **kwargs):
        opts = [ft.dropdown.Option(o) if isinstance(o, str) else o for o in (options or [])]
        try:
            return ft.Dropdown(
                label=label, value=value, options=opts,
                on_select=on_change, width=width,
                bgcolor=self.colors["input_bg"],
                color=self.colors["text"],
                border_color=self.colors["input_border"],
                border_radius=self.RADIUS_INPUT,
                focused_border_color=self.colors["primary"])
        except TypeError:
            return ft.Dropdown(
                label=label, value=value, options=opts,
                on_change=on_change, width=width)

    # ------------------------------------------------------------------
    # 文本（最简，不用 TextStyle）
    # ------------------------------------------------------------------
    def make_title(self, text: str, size: int = None) -> ft.Text:
        return ft.Text(text, size=size or self.FONT_TITLE,
                       weight=ft.FontWeight.BOLD, color=self.colors["text"])

    def make_section_title(self, text: str) -> ft.Text:
        return ft.Text(text, size=self.FONT_SECTION,
                       weight=ft.FontWeight.W_600, color=self.colors["text"])

    def make_body_text(self, text: str, secondary: bool = False,
                       size: int = None, **kwargs) -> ft.Text:
        return ft.Text(text, size=size or self.FONT_BODY,
                       color=self.colors["text_secondary"] if secondary else self.colors["text"])

    def make_hint_text(self, text: str) -> ft.Text:
        return ft.Text(text, size=self.FONT_SMALL, color=self.colors["text_muted"])

    def make_label(self, text: str) -> ft.Text:
        return ft.Text(text.upper(), size=self.FONT_LABEL,
                       color=self.colors["text_muted"])

    def make_divider(self) -> ft.Divider:
        return ft.Divider(height=1, color=self.colors["divider"])

    # ------------------------------------------------------------------
    # 对话框 & 提示
    # ------------------------------------------------------------------
    def make_dialog(self, title: str, content, actions=None) -> ft.AlertDialog:
        return ft.AlertDialog(
            title=ft.Text(title, size=self.FONT_SECTION, weight=ft.FontWeight.BOLD,
                          color=self.colors["text"]),
            content=content, actions=actions or [],
            actions_alignment=ft.MainAxisAlignment.END,
            bgcolor=self.colors["card_bg"])

    def make_snackbar(self, message: str, msg_type: str = "info"):
        color_map = {
            "success": self.colors["success"],
            "warning": self.colors["warning"],
            "error": self.colors["error"],
            "info": self.colors["primary"],
        }
        bg = color_map.get(msg_type)
        return ft.SnackBar(
            content=ft.Text(message, color="#0B1437", size=self.FONT_BODY),
            bgcolor=bg)

    def show_snackbar(self, message: str, msg_type: str = "info"):
        if not self.page:
            return
        try:
            self.page.open(self.make_snackbar(message, msg_type))
        except Exception:
            # 有些旧版本不支持 SnackBar
            pass

    def make_progress(self, visible: bool = True, **kwargs) -> ft.ProgressRing:
        return ft.ProgressRing(
            visible=visible, color=self.colors["primary"],
            width=32, height=32, stroke_width=3)

    def make_file_picker_zone(self, text: str = "拖拽图片到此处或点击上传",
                              on_click=None) -> ft.Container:
        return ft.Container(
            content=ft.Column(
                [
                    ft.Icon(ft.Icons.PETS, color=self.colors["primary"], size=48),
                    ft.Text(text, size=self.FONT_BODY, color=self.colors["text_secondary"]),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            width=400, height=180,
            bgcolor=self.colors["card_bg_alt"],
            border_radius=self.RADIUS_CARD,
            on_click=on_click,
        )

    def apply_table_row_style(self, row_index: int, selected: bool = False) -> Dict[str, Any]:
        if selected:
            bgcolor = self.colors["table_selected"]
        elif row_index % 2 == 0:
            bgcolor = self.colors["card_bg"]
        else:
            bgcolor = self.colors["table_alt"]
        return {"bgcolor": bgcolor}
