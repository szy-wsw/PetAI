# -*- coding: utf-8 -*-
"""
history_view.py —— 历史识别记录页（科技感深色主题）
================================================================
表头固定 10 列（严格对应，每行必须生成 10 个 DataCell）：
识别时间、宠物品类、年龄、性别、情绪、置信度、喂食方案、疾病参考、安抚建议、操作

页面控件：
1. 统计卡片（总记录数 / 今日新增 / 高情绪记录）
2. 筛选区：下拉框筛选宠物、情绪
3. DataTable 表格（分页展示）
4. 操作按钮组：单条删除、一键清空全部记录
5. 点击单行弹出详情弹窗
"""
import math
import flet as ft

from utils.ui_style import UIStyle
from core.history_manager import HistoryManager
from core.user_manager import UserManager


class HistoryView:
    """历史识别记录页（科技感深色）"""

    def __init__(self, page: ft.Page, content_container=None, on_navigate=None, 
                 is_admin: bool = False, current_user: dict = None):
        self.page = page
        self.style = UIStyle(page)
        self.history_mgr = HistoryManager()
        self.user_mgr = UserManager()
        self.on_navigate = on_navigate
        self.content_container = content_container
        self.is_admin = is_admin
        self.current_user = current_user
        self._page_num = 1
        self._page_size = 10
        self._total = 0
        self.dt = None
        self._build()

    def _build(self):
        self.style.apply_page_bg()

        title = ft.Text(
            "📚 历史识别记录",
            size=self.style.FONT_TITLE + 2,
            weight=ft.FontWeight.BOLD,
            color=self.style.colors["text"])
        subtitle = ft.Text(
            "查看全部识别记录，支持分页、筛选、详情查看与清空操作",
            size=self.style.FONT_BODY,
            color=self.style.colors["text_secondary"])

        # 1. 统计卡片
        self.card_total = self._make_stat_card("总记录数", "0", ft.Icons.LIBRARY_BOOKS)
        self.card_today = self._make_stat_card("今日新增", "0", ft.Icons.TODAY)
        self.card_high = self._make_stat_card("高情绪记录", "0", ft.Icons.TRENDING_UP)

        # 2. 筛选区
        self.dd_pet = self.style.make_dropdown(
            label="宠物类别", width=160,
            options=["全部", "狗", "猫", "兔子", "仓鼠", "鹦鹉", "乌龟", "金鱼", "蜥蜴", "龙猫"],
            value="全部")
        self.dd_emotion = self.style.make_dropdown(
            label="情绪", width=140,
            options=["全部", "开心", "平静", "紧张", "生病"],
            value="全部")
        self.btn_filter = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.FILTER_ALT, size=18, color=self.style.colors["primary"]),
                 ft.Text("查询", size=self.style.FONT_BODY,
                         color=self.style.colors["primary"],
                         weight=ft.FontWeight.BOLD)],
                spacing=6, alignment=ft.MainAxisAlignment.CENTER),
            bgcolor=self.style.colors["card_bg"],
            border_radius=self.style.RADIUS_BTN,
            padding=(18, 8, 18, 8),
            ink=True, on_click=self._on_filter, width=100, alignment="center",
        )

        # 3. 表格容器
        self.table_container = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO)

        # 4. 分页控件
        self.txt_page_info = ft.Text(
            "第 1 页 / 共 1 页",
            size=self.style.FONT_SMALL,
            color=self.style.colors["text_secondary"])
        self.btn_prev = self.style.make_text_button("← 上一页", on_click=self._on_prev)
        self.btn_next = self.style.make_text_button("下一页 →", on_click=self._on_next)

        # 5. 一键清空
        self.btn_clear_all = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.DELETE_SWEEP, size=18, color=self.style.colors["error"]),
                 ft.Text("一键清空", size=self.style.FONT_BODY,
                         color=self.style.colors["error"],
                         weight=ft.FontWeight.BOLD)],
                spacing=6, alignment=ft.MainAxisAlignment.CENTER),
            bgcolor=self.style.colors["error"],
            border_radius=self.style.RADIUS_BTN,
            padding=(14, 8, 14, 8),
            ink=True, on_click=self._on_clear_all, width=120, alignment="center",
        )

        # 组装页面
        page_content = ft.Column(
            [
                # 标题
                ft.Container(
                    content=ft.Column([title, subtitle], spacing=6),
                    padding=(8, 8, 8, 12)),
                self.style.make_divider(),
                # 统计卡片
                ft.ResponsiveRow(
                    [
                        ft.Column([self.card_total], col={"md": 4}),
                        ft.Column([self.card_today], col={"md": 4}),
                        ft.Column([self.card_high], col={"md": 4}),
                    ],
                    spacing=self.style.SPACING_MD),
                # 筛选区
                ft.Container(
                    content=ft.Row(
                        [self.dd_pet, self.dd_emotion, self.btn_filter,
                         ft.Container(expand=True), self.btn_clear_all],
                        spacing=self.style.SPACING_SM, wrap=True),
                    padding=(12, 8, 12, 8),
                    bgcolor=self.style.colors["card_bg"],
                    border_radius=self.style.RADIUS_CARD,
                ),
                # 表格
                self.table_container,
                # 分页
                ft.Row(
                    [self.btn_prev, self.txt_page_info, self.btn_next],
                    alignment=ft.MainAxisAlignment.CENTER,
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

        self._load_data()
        self._update_stats()

    # ------------------------------------------------------------------
    # 统计卡片
    # ------------------------------------------------------------------
    def _make_stat_card(self, label: str, value: str, icon) -> ft.Container:
        return ft.Container(
            content=ft.Column(
                [
                    ft.Container(
                        content=ft.Icon(icon, size=24, color=self.style.colors["primary"]),
                        bgcolor=self.style.colors["primary"],
                        width=44, height=44,
                        border_radius=10,
                        alignment="center"),
                    ft.Text(label, size=self.style.FONT_LABEL,
                            color=self.style.colors["text_muted"],
                            letter_spacing=1),
                    ft.Text(value, size=26, weight=ft.FontWeight.BOLD,
                            color=self.style.colors["text"]),
                ],
                spacing=6),
            bgcolor=self.style.colors["card_bg"],
            border_radius=self.style.RADIUS_CARD,
            padding=14,
        )

    def _update_stats(self):
        """更新统计卡片"""
        user = self.user_mgr.get_current_user()
        user_id = None
        if user and not self.user_mgr.is_guest():
            user_id = user["id"]
        if self.user_mgr.is_admin():
            user_id = None

        rows, total = self.history_mgr.list(
            user_id=user_id, page=1, page_size=1)
        self._total = total
        self.card_total.content.controls[-1].value = str(total)

        # 今日记录
        today_rows, _ = self.history_mgr.list(
            user_id=user_id, page=1, page_size=100)
        from datetime import datetime
        today = datetime.now().strftime("%Y-%m-%d")
        today_count = sum(1 for r in today_rows if r.get("created_at", "").startswith(today))
        self.card_today.content.controls[-1].value = str(today_count)

        # 高置信度记录（>0.9）
        high_count = sum(1 for r in today_rows if (r.get("confidence") or 0) > 0.9)
        self.card_high.content.controls[-1].value = str(high_count)

    # ------------------------------------------------------------------
    # 数据加载
    # ------------------------------------------------------------------
    def _safe_text(self, row, key, secondary=False):
        val = row.get(key)
        if val is None or val == "":
            text = "暂无"
        elif key == "confidence":
            try:
                text = f"{float(val)*100:.1f}%"
            except Exception:
                text = "暂无"
        else:
            text = str(val)
        size = self.style.FONT_SMALL if secondary else self.style.FONT_BODY
        color = self.style.colors["text_secondary"] if secondary else self.style.colors["text"]
        return ft.Text(text, size=size, color=color)

    def _load_data(self):
        user = self.user_mgr.get_current_user()
        user_id = None
        if user and not self.user_mgr.is_guest():
            user_id = user["id"]
        if self.user_mgr.is_admin():
            user_id = None

        pet = self.dd_pet.value if self.dd_pet.value != "全部" else None
        emo = self.dd_emotion.value if self.dd_emotion.value != "全部" else None

        rows, total = self.history_mgr.list(
            user_id=user_id, page=self._page_num, page_size=self._page_size,
            pet_category=pet, emotion=emo)
        self._total = total
        self._render_table(rows)
        total_pages = max(1, math.ceil(total / self._page_size))
        self.txt_page_info.value = f"第 {self._page_num} 页 / 共 {total_pages} 页（共 {total} 条）"
        self.page.update()

    def _render_table(self, rows):
        self.table_container.controls.clear()
        self.dt = None

        if not rows:
            self.table_container.controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Container(
                                content=ft.Icon(ft.Icons.INBOX, size=48,
                                                color=self.style.colors["text_secondary"]),
                                bgcolor=self.style.colors["card_bg_alt"],
                                width=80, height=80,
                                border_radius=40,
                                alignment="center"),
                            ft.Text("暂无识别记录，去识别页试试吧～",
                                    size=self.style.FONT_BODY,
                                    color=self.style.colors["text_secondary"]),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=12),
                    bgcolor=self.style.colors["card_bg"],
                    border_radius=self.style.RADIUS_CARD,
                    padding=40,
                    alignment="center",
                )
            )
            return

        col_titles = [
            "识别时间", "宠物品类", "年龄", "性别", "情绪",
            "置信度", "喂食方案", "疾病参考", "安抚建议", "操作",
        ]
        columns = [
            ft.DataColumn(
                ft.Text(c, size=self.style.FONT_BODY, weight=ft.FontWeight.BOLD,
                        color=self.style.colors["text"])
            )
            for c in col_titles
        ]

        rows_ui = []
        for idx, row in enumerate(rows):
            cells = [
                ft.DataCell(self._safe_text(row, "created_at", secondary=True)),
                ft.DataCell(self._safe_text(row, "pet_category")),
                ft.DataCell(self._safe_text(row, "age_group")),
                ft.DataCell(self._safe_text(row, "gender")),
                ft.DataCell(self._safe_text(row, "emotion")),
                ft.DataCell(self._safe_text(row, "confidence")),
                ft.DataCell(self._safe_text(row, "feeding_advice", secondary=True)),
                ft.DataCell(self._safe_text(row, "disease_advice", secondary=True)),
                ft.DataCell(self._safe_text(row, "emotion_advice", secondary=True)),
                ft.DataCell(
                    ft.Row([
                        ft.Container(
                            content=ft.Text("详情", size=self.style.FONT_SMALL,
                                            color=self.style.colors["primary"],
                                            weight=ft.FontWeight.BOLD),
                            ink=True,
                            on_click=lambda e, r=row: self._show_detail(r)),
                        ft.Container(
                            content=ft.Text("删除", size=self.style.FONT_SMALL,
                                            color=self.style.colors["error"],
                                            weight=ft.FontWeight.BOLD),
                            ink=True,
                            on_click=lambda e, rid=row["id"]: self._on_delete_one(rid)),
                    ], spacing=12)
                ),
            ]
            bgcolor = self.style.colors["card_bg"] if idx % 2 == 0 else self.style.colors["table_alt"]
            rows_ui.append(ft.DataRow(cells=cells, color=bgcolor))

        self.dt = ft.DataTable(
            columns=columns,
            rows=rows_ui,
            column_spacing=20,
            horizontal_margin=10,
            border_radius=self.style.RADIUS_CARD,
            heading_row_color=self.style.colors["card_title_bg"],
            heading_row_height=44)
        self.table_container.controls.append(
            ft.Container(
                content=self.dt,
                bgcolor=self.style.colors["card_bg"],
                border_radius=self.style.RADIUS_CARD,
                padding=(8, 4, 8, 4),
            )
        )

    # ------------------------------------------------------------------
    # 分页与筛选
    # ------------------------------------------------------------------
    def _on_filter(self, e):
        self._page_num = 1
        self._load_data()
        self._update_stats()

    def _on_prev(self, e):
        if self._page_num > 1:
            self._page_num -= 1
            self._load_data()

    def _on_next(self, e):
        total_pages = max(1, math.ceil(self._total / self._page_size))
        if self._page_num < total_pages:
            self._page_num += 1
            self._load_data()

    # ------------------------------------------------------------------
    # 删除
    # ------------------------------------------------------------------
    def _on_delete_one(self, rid):
        def _confirm(e):
            self.history_mgr.delete(rid)
            self.page.close(dialog)
            self.style.show_snackbar("已删除", "success")
            self._load_data()
            self._update_stats()

        dialog = self.style.make_dialog(
            "确认删除",
            self.style.make_body_text("确定删除该条识别记录？关联的缓存图片也会一并清理。"),
            [
                self.style.make_danger_button("删除", on_click=_confirm),
                self.style.make_text_button("取消", on_click=lambda e: self.page.close(dialog)),
            ])
        self.page.open(dialog)

    def _on_clear_all(self, e):
        def _confirm(e):
            user = self.user_mgr.get_current_user()
            uid = None
            if user and not self.user_mgr.is_admin():
                uid = user["id"]
            n = self.history_mgr.clear_all(user_id=uid)
            self.page.close(dialog)
            self.style.show_snackbar(f"已清空 {n} 条记录", "success")
            self._page_num = 1
            self._load_data()
            self._update_stats()

        dialog = self.style.make_dialog(
            "一键清空全部记录",
            self.style.make_body_text("确定清空全部识别记录？此操作不可恢复，关联缓存图片也会一并清理。"),
            [
                self.style.make_danger_button("确认清空", on_click=_confirm),
                self.style.make_text_button("取消", on_click=lambda e: self.page.close(dialog)),
            ])
        self.page.open(dialog)

    # ------------------------------------------------------------------
    # 详情弹窗
    # ------------------------------------------------------------------
    def _show_detail(self, row):
        img_path = row.get("image_path") or ""
        img_preview = ft.Image(
            src=img_path, width=240, height=180, fit=ft.BoxFit.CONTAIN, border_radius=8
        ) if img_path else ft.Text("无图片", size=self.style.FONT_BODY,
                                    color=self.style.colors["text_secondary"])

        content = ft.Column(
            [
                ft.Container(
                    content=ft.Row([img_preview], alignment=ft.MainAxisAlignment.CENTER),
                    padding=(0, 8, 0, 8)),
                self.style.make_divider(),
                ft.Text(f"宠物品类：{row.get('pet_category', '-')}",
                        size=self.style.FONT_BODY, color=self.style.colors["text"]),
                ft.Text(f"品种：{row.get('breed', '-')}  年龄：{row.get('age_group', '-')}  性别：{row.get('gender', '-')}",
                        size=self.style.FONT_BODY, color=self.style.colors["text"]),
                ft.Text(f"情绪：{row.get('emotion', '-')}  置信度：{(row.get('confidence') or 0)*100:.1f}%",
                        size=self.style.FONT_BODY, color=self.style.colors["text"]),
                ft.Text(f"识别时间：{row.get('created_at', '-')}",
                        size=self.style.FONT_SMALL, color=self.style.colors["text_secondary"]),
                self.style.make_divider(),
                ft.Text("🍽️ 喂食推荐", size=self.style.FONT_SECTION,
                        weight=ft.FontWeight.W_600, color=self.style.colors["primary"]),
                ft.Text(row.get("feeding_advice") or "无",
                        size=self.style.FONT_BODY, color=self.style.colors["text"]),
                ft.Text("💊 疾病用药", size=self.style.FONT_SECTION,
                        weight=ft.FontWeight.W_600, color=self.style.colors["primary"]),
                ft.Text(row.get("disease_advice") or "无",
                        size=self.style.FONT_BODY, color=self.style.colors["text"]),
                ft.Text("😊 情绪安抚", size=self.style.FONT_SECTION,
                        weight=ft.FontWeight.W_600, color=self.style.colors["primary"]),
                ft.Text(row.get("emotion_advice") or "无",
                        size=self.style.FONT_BODY, color=self.style.colors["text"]),
            ],
            spacing=8, scroll=ft.ScrollMode.AUTO, tight=True)
        dialog = self.style.make_dialog(
            f"📋 记录详情 #{row['id']}", content,
            [self.style.make_text_button("关闭", on_click=lambda e: self.page.close(dialog))])
        self.page.open(dialog)

    def refresh(self):
        self._page_num = 1
        self._load_data()
        self._update_stats()
