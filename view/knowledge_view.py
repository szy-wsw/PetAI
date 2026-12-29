# -*- coding: utf-8 -*-
"""
knowledge_view.py —— 宠物知识库管理页（科技感深色主题）
================================================================
4 大分区（按钮切换）：
1. 宠物基础信息管理（pet_knowledge）
2. 分龄喂食库（pet_diet）
3. 疾病药品库（pet_disease_medicine）
4. 情绪安抚库（pet_emotion_solution）
"""
import flet as ft

from utils.ui_style import UIStyle
from core.knowledge_manager import KnowledgeManager

PET_CATEGORIES = ["通用", "狗", "猫", "兔子", "仓鼠", "鹦鹉", "乌龟", "金鱼", "蜥蜴", "龙猫"]
AGE_GROUPS = ["幼年", "青年", "成年", "老年"]
EMOTIONS = ["开心", "平静", "紧张", "生病", "焦虑", "伤心"]

FIELD_CONFIG = {
    "pet_knowledge": [
        {"key": "pet_category", "label": "宠物类别", "type": "dropdown", "options": PET_CATEGORIES},
        {"key": "breed", "label": "品种", "type": "text"},
        {"key": "description", "label": "描述", "type": "multiline"},
    ],
    "pet_diet": [
        {"key": "pet_category", "label": "宠物类别", "type": "dropdown", "options": PET_CATEGORIES},
        {"key": "age_group", "label": "年龄段", "type": "dropdown", "options": AGE_GROUPS},
        {"key": "food_type", "label": "食物类型", "type": "text"},
        {"key": "daily_frequency", "label": "每日频次", "type": "text"},
        {"key": "forbidden_food", "label": "禁忌食物", "type": "text"},
    ],
    "pet_disease_medicine": [
        {"key": "pet_category", "label": "宠物类别", "type": "dropdown", "options": PET_CATEGORIES},
        {"key": "disease_name", "label": "疾病名称", "type": "text"},
        {"key": "symptom", "label": "症状", "type": "text"},
        {"key": "medicine", "label": "参考药物", "type": "text"},
        {"key": "remark", "label": "备注", "type": "multiline"},
    ],
    "pet_emotion_solution": [
        {"key": "pet_category", "label": "宠物类别", "type": "dropdown", "options": PET_CATEGORIES},
        {"key": "emotion", "label": "情绪", "type": "dropdown", "options": EMOTIONS},
        {"key": "behavior", "label": "行为解读", "type": "text"},
        {"key": "solution", "label": "安抚方案", "type": "multiline"},
    ],
}

DISPLAY_FIELDS = {
    "pet_knowledge": ["pet_category", "breed", "description"],
    "pet_diet": ["pet_category", "age_group", "food_type", "daily_frequency", "forbidden_food"],
    "pet_disease_medicine": ["pet_category", "disease_name", "symptom", "medicine"],
    "pet_emotion_solution": ["pet_category", "emotion", "behavior", "solution"],
}


class KnowledgeView:
    """宠物知识库管理页（科技感深色）"""

    def __init__(self, page: ft.Page, content_container=None, on_navigate=None, is_admin: bool = False):
        self.page = page
        self.style = UIStyle(page)
        self.kb_mgr = KnowledgeManager()
        self.on_navigate = on_navigate
        self.content_container = content_container
        self.is_admin = is_admin
        self._list_containers = {}
        self._tab_buttons = {}
        self._current_tab = KnowledgeManager.TABLES[0]
        self._build()

    def _build(self):
        self.style.apply_page_bg()

        title = ft.Text(
            "📖 宠物知识库管理",
            size=self.style.FONT_TITLE + 2,
            weight=ft.FontWeight.BOLD,
            color=self.style.colors["text"])
        subtitle = ft.Text(
            "管理宠物基础信息、分龄喂食、疾病药品、情绪安抚四大知识库",
            size=self.style.FONT_BODY,
            color=self.style.colors["text_secondary"])

        # 构建 4 个标签按钮和对应的内容
        tab_button_row = ft.Row(
            spacing=8,
            alignment=ft.MainAxisAlignment.START)
        
        self._tab_contents = {}
        for tbl in KnowledgeManager.TABLES:
            label = KnowledgeManager.LABELS[tbl]
            
            # 创建标签按钮
            btn = ft.Container(
                content=ft.Text(
                    label,
                    size=self.style.FONT_BODY,
                    color=self.style.colors["text"],
                    weight=ft.FontWeight.BOLD if tbl == self._current_tab else ft.FontWeight.NORMAL),
                bgcolor=self.style.colors["primary"] if tbl == self._current_tab else self.style.colors["card_bg"],
                border_radius=self.style.RADIUS_BTN,
                padding=(16, 10, 16, 10),
                ink=True,
                on_click=lambda e, t=tbl: self._switch_tab(t))
            self._tab_buttons[tbl] = btn
            tab_button_row.controls.append(btn)

            # 创建内容容器
            container = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO)
            self._list_containers[tbl] = container

            # 新增按钮（仅管理员可用）
            btn_add = ft.Container(
                content=ft.Row(
                    [ft.Icon(ft.Icons.ADD, size=18, color=self.style.colors["primary"]),
                     ft.Text(f"新增{label}" if self.is_admin else "管理员权限", size=self.style.FONT_BODY,
                             color=self.style.colors["primary"] if self.is_admin else self.style.colors["text_muted"],
                             weight=ft.FontWeight.BOLD)],
                    spacing=6, alignment=ft.MainAxisAlignment.CENTER),
                bgcolor=self.style.colors["card_bg"],
                border_radius=self.style.RADIUS_BTN,
                padding=(16, 8, 16, 8),
                ink=True if self.is_admin else False, 
                on_click=lambda e, t=tbl: self._on_add(t) if self.is_admin else self.style.show_snackbar("仅管理员可新增条目", "warning"),
                width=140, alignment="center",
            )

            tab_content = ft.Column(
                [
                    ft.Row([btn_add], spacing=self.style.SPACING_SM),
                    container,
                ],
                spacing=self.style.SPACING_SM,
                scroll=ft.ScrollMode.AUTO,
                expand=True)
            self._tab_contents[tbl] = tab_content

        # 创建内容显示区域（只显示当前选中的标签内容）
        self._content_display = ft.Column(
            spacing=self.style.SPACING_SM,
            scroll=ft.ScrollMode.AUTO,
            expand=True)
        self._content_display.controls.append(self._tab_contents[self._current_tab])

        page_content = ft.Column(
            [
                ft.Container(
                    content=ft.Column([title, subtitle], spacing=6),
                    padding=(8, 8, 8, 12)),
                self.style.make_divider(),
                ft.Container(
                    content=tab_button_row,
                    padding=(8, 8, 8, 8)),
                ft.Container(
                    content=self._content_display,
                    expand=True,
                    padding=(8, 8, 8, 8)),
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

        for tbl in KnowledgeManager.TABLES:
            self._load_list(tbl)

    def _switch_tab(self, table: str):
        """切换标签"""
        self._current_tab = table
        
        # 更新按钮样式
        for tbl, btn in self._tab_buttons.items():
            if tbl == table:
                btn.bgcolor = self.style.colors["primary"]
                for ctrl in btn.content.controls:
                    if isinstance(ctrl, ft.Text):
                        ctrl.weight = ft.FontWeight.BOLD
            else:
                btn.bgcolor = self.style.colors["card_bg"]
                for ctrl in btn.content.controls:
                    if isinstance(ctrl, ft.Text):
                        ctrl.weight = ft.FontWeight.NORMAL
        
        # 更新内容显示
        self._content_display.controls.clear()
        self._content_display.controls.append(self._tab_contents[table])
        self.page.update()

    # ------------------------------------------------------------------
    # 列表加载
    # ------------------------------------------------------------------
    def _load_list(self, table: str):
        container = self._list_containers[table]
        container.controls.clear()
        rows, total = self.kb_mgr.list(table, page=1, page_size=200)

        if not rows:
            container.controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Container(
                                content=ft.Icon(ft.Icons.INBOX, size=36,
                                                color=self.style.colors["text_secondary"]),
                                bgcolor=self.style.colors["card_bg_alt"],
                                width=60, height=60,
                                border_radius=30,
                                alignment="center"),
                            ft.Text(f"暂无{KnowledgeManager.LABELS[table]}条目，点击上方按钮新增",
                                    size=self.style.FONT_BODY,
                                    color=self.style.colors["text_secondary"]),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=10),
                    padding=24,
                    alignment="center")
            )
            self.page.update()
            return

        display_fields = DISPLAY_FIELDS.get(table, [])
        for row in rows:
            parts = []
            for f in display_fields:
                val = row.get(f)
                if val:
                    label = self._get_field_label(table, f)
                    parts.append(f"{label}：{val}")
            summary = "  |  ".join(parts) if parts else "（空条目）"

            item_row = ft.Container(
                content=ft.Row(
                    [
                        ft.Container(
                            content=ft.Text(summary, size=self.style.FONT_BODY,
                                            color=self.style.colors["text"]),
                            expand=True),
                        ft.Container(
                            content=ft.Text("编辑" if self.is_admin else "只读", size=self.style.FONT_SMALL,
                                            color=self.style.colors["primary"] if self.is_admin else self.style.colors["text_muted"],
                                            weight=ft.FontWeight.BOLD),
                            ink=True if self.is_admin else False,
                            on_click=lambda e, r=row, t=table: self._on_edit(t, r) if self.is_admin else self.style.show_snackbar("仅管理员可编辑", "warning")),
                        ft.Container(
                            content=ft.Text("删除" if self.is_admin else "", size=self.style.FONT_SMALL,
                                            color=self.style.colors["error"],
                                            weight=ft.FontWeight.BOLD),
                            ink=True if self.is_admin else False,
                            on_click=lambda e, rid=row["id"], t=table: self._on_delete(t, rid) if self.is_admin else None) if self.is_admin else ft.Container(width=0),
                    ],
                    spacing=12),
                padding=(12, 10, 12, 10),
                bgcolor=self.style.colors["card_bg"],
                border_radius=10,
            )
            container.controls.append(item_row)

        self.page.update()

    def _get_field_label(self, table: str, field_key: str) -> str:
        for f in FIELD_CONFIG.get(table, []):
            if f["key"] == field_key:
                return f["label"]
        return field_key

    # ------------------------------------------------------------------
    # 新增/编辑
    # ------------------------------------------------------------------
    def _on_add(self, table: str):
        self._show_edit_dialog(table, row=None)

    def _on_edit(self, table: str, row: dict):
        self._show_edit_dialog(table, row=row)

    def _show_edit_dialog(self, table: str, row: dict = None):
        is_edit = row is not None
        title_text = f"{'编辑' if is_edit else '新增'}{KnowledgeManager.LABELS[table]}"
        fields_config = FIELD_CONFIG.get(table, [])

        inputs = {}
        form_controls = []
        for fc in fields_config:
            key = fc["key"]
            label = fc["label"]
            ftype = fc["type"]
            current_val = row.get(key, "") if is_edit else ""

            if ftype == "dropdown":
                options = fc.get("options", [])
                inp = self.style.make_dropdown(
                    label=label, width=400, options=options,
                    value=current_val or options[0] if options else "")
            elif ftype == "multiline":
                inp = self.style.make_input(label, value=current_val, width=400, multiline=True)
            else:
                inp = self.style.make_input(label, value=current_val, width=400)

            inputs[key] = inp
            form_controls.append(inp)

        def _save(e):
            data = {}
            for key, inp in inputs.items():
                data[key] = inp.value.strip() if hasattr(inp, "value") and inp.value else ""
            if not data.get("pet_category"):
                self.style.show_snackbar("宠物类别不能为空", "warning")
                return
            if is_edit:
                ok, msg = self.kb_mgr.update(table, row["id"], **data)
            else:
                ok, msg = self.kb_mgr.add(table, **data)
            self.page.close(dialog)
            self.style.show_snackbar(msg, "success" if ok else "error")
            self._load_list(table)

        dialog = self.style.make_dialog(
            title_text,
            ft.Column(form_controls, spacing=8, scroll=ft.ScrollMode.AUTO, tight=True),
            [
                self.style.make_primary_button("保存", icon=ft.Icons.SAVE, on_click=_save),
                self.style.make_text_button("取消", on_click=lambda e: self.page.close(dialog)),
            ])
        self.page.open(dialog)

    # ------------------------------------------------------------------
    # 删除
    # ------------------------------------------------------------------
    def _on_delete(self, table: str, kid: int):
        def _confirm(e):
            ok, msg = self.kb_mgr.delete(table, kid)
            self.page.close(dialog)
            self.style.show_snackbar(msg, "success" if ok else "error")
            self._load_list(table)

        dialog = self.style.make_dialog(
            "确认删除",
            self.style.make_body_text("确定删除该条知识库条目？此操作不可恢复。"),
            [
                self.style.make_danger_button("删除", on_click=_confirm),
                self.style.make_text_button("取消", on_click=lambda e: self.page.close(dialog)),
            ])
        self.page.open(dialog)

    def refresh(self):
        for tbl in KnowledgeManager.TABLES:
            self._load_list(tbl)
