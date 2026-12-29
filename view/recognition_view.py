# -*- coding: utf-8 -*-
"""
recognition_view.py —— 综合图像识别页（科技感深色主题）
================================================================
布局规范（从上至下）：
1. 页面标题 + 副标题
2. 图片预览卡片（大号上传区）
3. 操作按钮行（选择图片 / 开始识别）
4. 识别结果 4 卡片（基础信息 / 情绪分析 / 喂食推荐 / 疾病用药）

FilePicker 规范：
- 全局仅 1 个 FilePicker，在 main 主程序实例化挂载至 page.overlay
- 本视图不创建 FilePicker，仅通过 on_pick_image 回调由主程序分发
"""
import flet as ft
import threading

from utils.ui_style import UIStyle
from utils.image_utils import ImageUtils
from core.recognition_manager import RecognitionManager
from core.user_manager import UserManager


class RecognitionView:
    """综合图像识别页（科技感深色）"""

    def __init__(self, page: ft.Page, content_container=None,
                 on_pick_image=None, on_navigate=None):
        self.page = page
        self.style = UIStyle(page)
        self.recog_mgr = RecognitionManager()
        self.user_mgr = UserManager()
        self.on_navigate = on_navigate
        self.on_pick_image = on_pick_image
        self.content_container = content_container
        self._selected_file = None
        self._build()

    def _build(self):
        self.style.apply_page_bg()

        # 1. 页面标题
        title = ft.Text(
            "🐾 宠物智能识别",
            size=self.style.FONT_TITLE + 4,
            weight=ft.FontWeight.BOLD,
            color=self.style.colors["text"])
        subtitle = ft.Text(
            "上传图片，AI 自动识别品种/年龄/性别/情绪，生成专属养护方案",
            size=self.style.FONT_BODY,
            color=self.style.colors["text_secondary"])

        # 2. 图片预览区（科技感上传卡片）
        self.preview_image = ft.Image(
            src="", width=380, height=280, fit=ft.BoxFit.CONTAIN,
            border_radius=12)
        self.preview_hint_icon = ft.Icon(
            ft.Icons.CLOUD_UPLOAD, size=48, color=self.style.colors["primary"]
        )
        self.preview_hint_text = ft.Text(
            "点击下方按钮上传宠物图片\n支持 JPG / PNG / BMP 格式",
            size=self.style.FONT_BODY,
            color=self.style.colors["text_secondary"],
            text_align=ft.TextAlign.CENTER)

        self.preview_zone = ft.Container(
            content=ft.Column(
                [self.preview_hint_icon, self.preview_hint_text],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=12),
            width=420, height=300,
            bgcolor=self.style.colors["card_bg_alt"],
            border_radius=16,
            alignment="center",
            ink=True,
            on_click=self._pick_file,
        )
        self.preview_image_zone = ft.Container(
            content=ft.Column(
                [self.preview_image],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER),
            width=420, height=300,
            bgcolor=self.style.colors["card_bg_alt"],
            border_radius=16,
            alignment="center",
            visible=False,
        )

        # 3. 按钮行
        self.btn_pick = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.UPLOAD_FILE, size=18, color=self.style.colors["primary"]),
                 ft.Text("选择图片", size=self.style.FONT_BODY,
                         color=self.style.colors["primary"],
                         weight=ft.FontWeight.BOLD)],
                spacing=8, alignment=ft.MainAxisAlignment.CENTER),
            bgcolor=self.style.colors["card_bg"],
            border_radius=self.style.RADIUS_BTN,
            padding=(24, 12, 24, 12),
            ink=True, on_click=self._pick_file,
            width=160, alignment="center",
        )
        self.btn_recognize = ft.Container(
            content=ft.Row(
                [ft.Icon(ft.Icons.AUTO_STORIES, size=18, color="#0B1437"),
                 ft.Text("开始识别", size=self.style.FONT_BODY,
                         color="#0B1437",
                         weight=ft.FontWeight.BOLD)],
                spacing=8, alignment=ft.MainAxisAlignment.CENTER),
            bgcolor=self.style.colors["primary"],
            border_radius=self.style.RADIUS_BTN,
            padding=(24, 12, 24, 12),
            ink=True, on_click=self._on_recognize,
            width=160, alignment="center")
        self.btn_recognize.disabled_state = False  # 标记状态

        # 加载动画
        self.loading_ring = ft.ProgressRing(
            visible=False, color=self.style.colors["primary"],
            width=36, height=36, stroke_width=3)
        self.loading_text = ft.Text(
            "🤖 AI 正在识别中...",
            size=self.style.FONT_BODY,
            color=self.style.colors["text_secondary"])
        self.loading_row = ft.Row(
            [self.loading_ring, self.loading_text],
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=12, visible=False)

        # 4. 识别结果卡片
        self.card_basic = self._make_result_card("📋 基础信息", self._make_basic_content())
        self.card_emotion = self._make_result_card("😊 情绪分析", self._make_emotion_content())
        self.card_feeding = self._make_result_card("🍽️ 喂食推荐", self._make_feeding_content())
        self.card_disease = self._make_result_card("💊 疾病用药", self._make_disease_content())

        self.result_area = ft.Column(
            spacing=self.style.SPACING_LG,
            visible=False,
            controls=[
                ft.Row(
                    [
                        ft.Container(content=self.card_basic, expand=1,
                                     padding=(0, 0, 6, 0)),
                        ft.Container(content=self.card_emotion, expand=1,
                                     padding=(6, 0, 0, 0)),
                    ],
                    spacing=0, alignment=ft.MainAxisAlignment.START),
                ft.Row(
                    [
                        ft.Container(content=self.card_feeding, expand=1,
                                     padding=(0, 0, 6, 0)),
                        ft.Container(content=self.card_disease, expand=1,
                                     padding=(6, 0, 0, 0)),
                    ],
                    spacing=0, alignment=ft.MainAxisAlignment.START),
            ])

        # 组装页面内容
        page_content = ft.Column(
            [
                # 标题区
                ft.Container(
                    content=ft.Column(
                        [title, subtitle],
                        spacing=6),
                    padding=(8, 8, 8, 16)),
                self.style.make_divider(),
                # 预览区
                ft.Container(
                    content=ft.Row(
                        [self.preview_zone, self.preview_image_zone],
                        alignment=ft.MainAxisAlignment.CENTER,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    padding=(0, 24, 0, 16)),
                # 按钮行
                ft.Row(
                    [self.btn_pick, self.btn_recognize],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=self.style.SPACING_LG),
                self.loading_row,
                self.style.make_divider(),
                # 结果区
                self.result_area,
            ],
            spacing=self.style.SPACING_MD,
            scroll=ft.ScrollMode.AUTO,
            expand=True)

        # 输出到 content_container 或 page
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

    # ------------------------------------------------------------------
    # 结果卡片工厂
    # ------------------------------------------------------------------
    def _make_result_card(self, title: str, content) -> ft.Container:
        return ft.Container(
            content=ft.Column(
                [
                    # 卡片标题
                    ft.Container(
                        content=ft.Row(
                            [ft.Text(title, size=self.style.FONT_SECTION,
                                     weight=ft.FontWeight.W_600,
                                     color=self.style.colors["text"])],
                            spacing=8),
                        bgcolor=self.style.colors["card_title_bg"],
                        padding=(14, 10, 14, 10),
                        border_radius=(12, 12, 0, 0)),
                    # 卡片内容
                    ft.Container(
                        content=content,
                        padding=(14, 12, 14, 12)),
                ],
                spacing=0),
            bgcolor=self.style.colors["card_bg"],
            border_radius=self.style.RADIUS_CARD,
        )

    # ------------------------------------------------------------------
    # 结果卡片内容占位
    # ------------------------------------------------------------------
    def _make_basic_content(self):
        self.txt_category = ft.Text("宠物品类：待识别", size=self.style.FONT_BODY,
                                    color=self.style.colors["text"])
        self.txt_conf = ft.Text("识别置信度：-", size=self.style.FONT_SMALL,
                                color=self.style.colors["text_secondary"])
        self.txt_age = ft.Text("年龄阶段：待识别", size=self.style.FONT_BODY,
                               color=self.style.colors["text"])
        self.txt_gender = ft.Text("性别：待识别", size=self.style.FONT_BODY,
                                  color=self.style.colors["text"])
        return ft.Column(
            [self.txt_category, self.txt_conf, self.txt_age, self.txt_gender],
            spacing=8)

    def _make_emotion_content(self):
        self.txt_emotion = ft.Text("待识别", size=self.style.FONT_SECTION,
                                   weight=ft.FontWeight.BOLD,
                                   color=self.style.colors["primary"])
        self.txt_emotion_advice = ft.Text("", size=self.style.FONT_BODY,
                                          color=self.style.colors["text_secondary"])
        return ft.Column([self.txt_emotion, self.txt_emotion_advice], spacing=8)

    def _make_feeding_content(self):
        self.txt_feeding = ft.Text("识别后将给出针对性喂食建议。",
                                   size=self.style.FONT_BODY,
                                   color=self.style.colors["text_secondary"])
        return ft.Column([self.txt_feeding], spacing=8)

    def _make_disease_content(self):
        self.txt_disease = ft.Text("识别后将给出常见疾病预防建议。",
                                   size=self.style.FONT_BODY,
                                   color=self.style.colors["text_secondary"])
        return ft.Column([self.txt_disease], spacing=8)

    # ------------------------------------------------------------------
    # 交互事件
    # ------------------------------------------------------------------
    def _pick_file(self, e):
        if not self.on_pick_image:
            self.style.show_snackbar("文件选择器未就绪", "error")
            return
        file_path = self.on_pick_image()
        if not file_path:
            return
        self._selected_file = file_path
        # 显示图片预览
        self.preview_zone.visible = False
        self.preview_image.src = file_path
        self.preview_image_zone.visible = True
        # 点亮识别按钮
        self.btn_recognize.disabled_state = False
        self._update_recognize_button()
        self.page.update()

    def _update_recognize_button(self):
        """更新识别按钮的可用状态"""
        if self.btn_recognize.disabled_state:
            self.btn_recognize.bgcolor = self.style.colors["text_muted"]
            self.btn_recognize.shadow = None
            # 修改文字颜色
            for ctrl in self.btn_recognize.content.controls:
                if isinstance(ctrl, ft.Text):
                    ctrl.color = self.style.colors["text_muted"]
        else:
            self.btn_recognize.bgcolor = self.style.colors["primary"]
            for ctrl in self.btn_recognize.content.controls:
                if isinstance(ctrl, ft.Text):
                    ctrl.color = "#0B1437"

    def _on_recognize(self, e):
        if not self._selected_file:
            self.style.show_snackbar("请先上传图片", "warning")
            return
        if self.btn_recognize.disabled_state:
            return
        # 显示加载
        self.loading_row.visible = True
        self.btn_recognize.disabled_state = True
        self._update_recognize_button()
        self.result_area.visible = False
        self.page.update()

        def _run():
            if not self.recog_mgr.is_model_ready():
                self.recog_mgr.load_model()
            result = self.recog_mgr.recognize(self._selected_file)
            try:
                self._show_result(result)
            except Exception as ex:
                print(f"[识别] UI更新异常: {ex}")

        threading.Thread(target=_run, daemon=True).start()

    def _show_result(self, result):
        self.loading_row.visible = False
        self.btn_recognize.disabled_state = False
        self._update_recognize_button()
        if not result["success"]:
            self.style.show_snackbar(result["message"], "error")
            self.page.update()
            return

        # 填充结果
        self.txt_category.value = f"宠物品类：{result['pet_category']}"
        self.txt_conf.value = f"识别置信度：{result['confidence']*100:.1f}%"
        self.txt_age.value = f"年龄阶段：{result['age_group']}"
        self.txt_gender.value = f"性别：{result['gender']}"
        self.txt_emotion.value = f"情绪：{result['emotion']}"
        self.txt_emotion_advice.value = result["emotion_advice"]
        self.txt_feeding.value = result["feeding_advice"]
        self.txt_disease.value = result["disease_advice"]
        self.result_area.visible = True
        self.style.show_snackbar("✅ 识别完成，结果已保存到历史记录", "success")
        self.page.update()

    def refresh(self):
        self.page.update()
