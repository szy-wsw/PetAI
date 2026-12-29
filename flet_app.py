# -*- coding: utf-8 -*-
"""
flet_app.py —— PetAI 宠物智能识别桌面应用（Flet 版）
================================================================
架构说明：
- 使用 Flet 跨平台 GUI 框架（基于 Flutter），跨 Windows/macOS/Linux
- 数据层复用 core/* 与 db/*，与原 Flask Web 版共享核心业务逻辑
- Supabase/Cloudflare 代理配置复用 db/supabase_adapter.py
- 支持多用户/多局域网/多主机场景：本地 SQLite 优先 + Supabase 双向同步
- 不重复功能：
    ① 图像识别（🔍）  ② 历史记录（📋）
    ③ 知识库（📖）   ④ 养护/医疗咨询中心（💊，代替原"宠物百科"）
    ⑤ 云端同步（☁️） ⑥ 系统设置（⚙️）

运行方式：
    python flet_app.py              # 桌面窗口模式（Flet）
    python flet_app.py --web        # 本地浏览器预览（开发调试）
    flet run flet_app.py            # Flet CLI 方式
"""
import os
import sys
import time
import json
import uuid
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List

# ============================================================
# 1. 基础路径
# ============================================================
BASE_DIR = Path(__file__).parent.resolve()
sys.path.insert(0, str(BASE_DIR))

from core.recognition_manager import RecognitionManager
from core.user_manager import UserManager
from core.history_manager import HistoryManager
from core.knowledge_manager import KnowledgeManager
from db.supabase_adapter import SupabaseAdapter
from utils.path_manager import get_path_manager

# ============================================================
# 2. Flet 导入（若缺失给出友好提示）
# ============================================================
try:
    import flet as ft
    # ---- Flet 0.2x vs 0.8x 兼容性映射 ----
    # Flet 0.86.4 使用 Colors（大写）/BoxFit 等，老代码用了 colors（小写）
    if not hasattr(ft, "colors"):
        ft.colors = ft.Colors
    if not hasattr(ft, "ImageFit"):
        ft.ImageFit = ft.BoxFit
    if not hasattr(ft, "padding"):
        ft.padding = ft.Padding
    if not hasattr(ft, "alignment"):
        # 简单兼容
        class _AL:
            top_left = ft.alignment if hasattr(ft, "alignment") else None
        ft.alignment = _AL()
    try:
        from flet import (
            Page, View, AppBar, NavigationDrawer, NavigationDrawerDestination,
            Icons, Container, Row, Column, Text, TextField, ElevatedButton,
            Image, FilePicker, Dropdown,
            DataTable, DataColumn, DataRow, DataCell, AlertDialog, Icon,
            ProgressBar, Checkbox, Tabs, Tab, TabBar, TextThemeStyle,
            Card, ListTile, Divider, Theme, ThemeMode,
            MainAxisAlignment, CrossAxisAlignment, ScrollMode,
            border_radius, margin, TextAlign, BoxShadow,
        )
        # 上面可能缺少 dropdown 对象，需要额外补
        import flet as _ft
        globals()["dropdown"] = getattr(_ft, "dropdown", None) or Dropdown
        # UserControl 在高版本叫 UserControl，低版本可回退到 Control（我们不真的继承 UserControl 的话）
        if not hasattr(_ft, "UserControl"):
            try:
                from flet import UserControl
            except ImportError:
                try:
                    from flet_core import UserControl  # type: ignore
                    _ft.UserControl = UserControl
                except Exception:
                    # 回退方案：使用普通类，build 返回 Control
                    class _UserControl:
                        def __init__(self, page=None):
                            self.page = page
                        def build(self):
                            return None
                    _ft.UserControl = _UserControl
    except ImportError as _sub:
        raise _sub
except ImportError as _e:
    print(f"[错误] 未安装 Flet 或缺少某个组件，执行: pip install flet")
    print(f"  详细信息: {_e}")
    import traceback; traceback.print_exc()
    sys.exit(1)

# ---- 兼容别名 ----
colors = ft.colors
alignment = ft.alignment
padding = ft.padding if hasattr(ft, "padding") else ft.Padding

# 一些代码中可能用到 FontWeight 字符串
_FW_MAP = {
    "BOLD": "bold", "W_500": "w500", "W_600": "w600", "NORMAL": "normal",
}
class _FW:
    def __getattr__(self, name):
        return _FW_MAP.get(name, name.lower())
FontWeight = _FW()
FilePickerResultEvent = object   # 仅在类型提示用，实际不会实例化
if not hasattr(ft, "FilePickerResultEvent"):
    ft.FilePickerResultEvent = FilePickerResultEvent


# ============================================================
# 3. 全局单例业务对象
# ============================================================
class PetAIAppContext:
    def __init__(self):
        self.supabase = SupabaseAdapter()
        self.user_mgr = UserManager()
        self.history_mgr = HistoryManager()
        self.knowledge = KnowledgeManager()
        # RecognitionManager 懒加载（模型较重）
        self._rec: Optional[RecognitionManager] = None
        self.current_user: Optional[Dict[str, Any]] = None
        self.host_id = self._ensure_host_id()

    @property
    def rec(self) -> RecognitionManager:
        if self._rec is None:
            self._rec = RecognitionManager()
        return self._rec

    def _ensure_host_id(self) -> str:
        p = BASE_DIR / "config" / "host_id.json"
        p.parent.mkdir(exist_ok=True)
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                if d.get("host_id"):
                    return d["host_id"]
            except Exception:
                pass
        hid = "host-" + uuid.uuid4().hex[:10]
        p.write_text(json.dumps({"host_id": hid, "created_at": str(datetime.now())},
                                ensure_ascii=False, indent=2), encoding="utf-8")
        return hid


CTX = PetAIAppContext()


# ============================================================
# 4. 主视图 & 路由（底部 Tabs 替代 Web 版的顶部导航）
# ============================================================
APP_TABS = [
    ("识别",   Icons.IMAGE_SEARCH,    "recognition"),
    ("历史",   Icons.HISTORY,         "history"),
    ("知识库", Icons.MENU_BOOK,       "knowledge"),
    ("养护",   Icons.MEDICAL_SERVICES,"care"),   # 代替宠物百科
    ("云同步", Icons.CLOUD_SYNC,      "cloud"),
    ("设置",   Icons.SETTINGS,        "settings"),
]


def main(page: Page):
    # ---------- 页面基础设置 ----------
    page.title = "PetAI · 宠物智能识别系统（Flet桌面版）"
    page.window_width = 1280
    page.window_height = 820
    page.theme_mode = ThemeMode.DARK
    page.scroll = ScrollMode.AUTO
    page.padding = 0
    page.spacing = 0

    # ---------- 登录前占位 ----------
    def on_login_success(user):
        CTX.current_user = user
        build_main_ui()

    build_login_ui(page, on_login_success)


# ============================================================
# 5. 登录/注册 UI
# ============================================================
def build_login_ui(page: Page, on_success):
    page.clean()

    username_tf = TextField(label="用户名", width=320, autofocus=True)
    password_tf = TextField(label="密码", password=True, can_reveal_password=True, width=320)
    status_txt = Text("", color=colors.RED_400)

    def do_login(_e=None):
        u = username_tf.value.strip()
        p = password_tf.value
        if not u or not p:
            status_txt.value = "请输入用户名和密码"; page.update(); return
        ok, msg, user = CTX.user_mgr.login(u, p)
        if not ok:
            status_txt.value = msg or "登录失败"; page.update(); return
        status_txt.value = ""
        on_success(user)

    def do_register(_e=None):
        u = username_tf.value.strip()
        p = password_tf.value
        if not u or not p:
            status_txt.value = "请输入用户名和密码"; page.update(); return
        ok, msg = CTX.user_mgr.register(u, p, u, role="user")
        if not ok:
            status_txt.value = msg or "注册失败"; page.update(); return
        status_txt.value = "注册成功，正在登录..."
        page.update()
        do_login()

    def guest_entry(_e=None):
        ok, msg, user = CTX.user_mgr.login_as_guest()
        if ok:
            on_success(user)
        else:
            status_txt.value = msg

    logo = Container(
        content=Column([
            Icon(Icons.PETS, size=72, color=colors.CYAN_300),
            Text("PetAI", size=32, weight=FontWeight.BOLD,
                 color=colors.CYAN_200),
            Text("宠物智能识别 · 情绪健康 · 养护咨询",
                 size=14, color=colors.WHITE60),
        ], alignment=MainAxisAlignment.CENTER,
           horizontal_alignment=CrossAxisAlignment.CENTER, spacing=8),
        margin=margin.only(bottom=30),
    )

    panel = Card(
        content=Container(
            content=Column([
                logo,
                username_tf,
                password_tf,
                status_txt,
                Row([
                    ElevatedButton("登录", icon=Icons.LOGIN,
                                   on_click=do_login, width=140),
                    ElevatedButton("注册", icon=Icons.PERSON_ADD,
                                   on_click=do_register, width=140),
                ], alignment=MainAxisAlignment.SPACE_BETWEEN),
                Divider(),
                ElevatedButton("以游客身份使用", icon=Icons.PUBLIC,
                               on_click=guest_entry, width=320,
                               style=ft.ButtonStyle(color=colors.CYAN_200)),
                Text("项目ID: pzoaapugzruzanvjbiym · Cloudflare 代理已配置",
                     size=11, color=colors.WHITE30, text_align=TextAlign.CENTER),
            ], alignment=MainAxisAlignment.CENTER,
               horizontal_alignment=CrossAxisAlignment.CENTER, spacing=12,
               tight=True),
            padding=padding.symmetric(vertical=40, horizontal=36),
            width=440,
        ),
        elevation=10,
    )

    root = Container(
        content=Row([panel], alignment=MainAxisAlignment.CENTER,
                    vertical_alignment=CrossAxisAlignment.CENTER,
                    expand=True),
        expand=True,
        gradient=ft.LinearGradient(
            begin=alignment.top_left,
            end=alignment.bottom_right,
            colors=["#0B1B33", "#12304B", "#0F2A46"],
        ),
    )
    page.add(root)
    page.update()


# ============================================================
# 6. 主 UI（登录后进入）
# ============================================================
def build_main_ui(page: Page):
    page.clean()

    # ----------- 动态生成 Tab 内容 -----------
    tab_views: Dict[str, ft.Control] = {}

    # ① 识别页
    tab_views["recognition"] = RecognitionTab(page)
    # ② 历史页
    tab_views["history"] = HistoryTab(page)
    # ③ 知识库页
    tab_views["knowledge"] = KnowledgeTab(page)
    # ④ 养护/医疗咨询（替代原宠物百科，不重复）
    tab_views["care"] = CareCenterTab(page)
    # ⑤ 云同步
    tab_views["cloud"] = CloudTab(page)
    # ⑥ 设置
    tab_views["settings"] = SettingsTab(page)

    tabs = Tabs(
        selected_index=0,
        label_color=colors.CYAN_300,
        divider_color=colors.CYAN_900,
        indicator_color=colors.CYAN_300,
        tabs=[
            Tab(
                tab_content=Row([Icon(ic, size=18), Text(lbl, size=13)],
                                spacing=4, alignment=MainAxisAlignment.CENTER),
                content=Container(content=tab_views[key], padding=padding.all(16)),
            ) for lbl, ic, key in APP_TABS
        ],
        expand=True,
    )

    user_label = f"{CTX.current_user.get('nickname') or CTX.current_user.get('username')}"
    role = CTX.current_user.get("role", "user")
    if role == "admin":
        user_label += "（管理员）"
    if CTX.current_user.get("is_guest"):
        user_label = "👤 游客模式"

    appbar = AppBar(
        leading=Icon(Icons.PETS, color=colors.CYAN_300),
        title=Text("PetAI · 宠物智能识别系统（Flet 桌面版）",
                   color=colors.WHITE, size=15, weight=FontWeight.BOLD),
        center_title=False,
        bgcolor="#0B2447",
        actions=[
            Container(
                content=Row([
                    Icon(Icons.ACCOUNT_CIRCLE, color=colors.CYAN_200, size=18),
                    Text(user_label, size=13, color=colors.WHITE70),
                ], spacing=6),
                padding=padding.only(right=20),
            ),
        ],
    )

    page.appbar = appbar
    page.add(tabs)
    page.update()


# ============================================================
# 7. 识别 Tab
# ============================================================
class RecognitionTab(ft.UserControl):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.result_cols: List[DataColumn] = [
            DataColumn(Text("项目")), DataColumn(Text("结果")),
        ]
        self.result_rows: List[DataRow] = []
        self.img_src = ""
        self.progress_visible = False

    def build(self):
        self.img_widget = Image(src="", width=420, height=320,
                                border_radius=border_radius.all(12),
                                fit=ft.ImageFit.CONTAIN if hasattr(ft.ImageFit, "CONTAIN") else ft.BoxFit.CONTAIN,
                                error_content=Text("请选择图片"))

        self.pick_dialog = FilePicker(on_result=self._on_pick)
        self.page.overlay.append(self.pick_dialog)

        self.pick_btn = ElevatedButton(
            "选择宠物图片", icon=Icons.PHOTO_LIBRARY,
            on_click=lambda _e: self.pick_dialog.pick_files(
                allow_multiple=False,
                allowed_extensions=["jpg", "jpeg", "png", "bmp", "webp"],
            ),
            width=200,
        )
        self.recognize_btn = ElevatedButton(
            "开始识别", icon=Icons.SEARCH,
            on_click=self._do_recognize, disabled=True,
            width=200,
            bgcolor=colors.CYAN_800, color=colors.WHITE,
        )
        self.reset_btn = ElevatedButton(
            "重置", icon=Icons.REFRESH,
            on_click=self._do_reset, width=120,
            bgcolor=colors.GREY_800, color=colors.WHITE,
        )
        self.status = Text("等待选择图片...", color=colors.WHITE60, size=13)
        self.progress = ProgressBar(width=620, visible=False, color=colors.CYAN_400)

        self.result_table = DataTable(
            columns=self.result_cols, rows=self.result_rows,
            horizontal_lines=ft.border.BorderSide(1, colors.WHITE12),
            heading_row_color=colors.with_opacity(0.2, colors.CYAN_900),
        )

        advice_cols = [
            DataColumn(Text("类别")), DataColumn(Text("建议内容"))
        ]
        self.advice_table = DataTable(columns=advice_cols, rows=[],
                                      horizontal_lines=ft.border.BorderSide(1, colors.WHITE12),
                                      heading_row_color=colors.with_opacity(0.2, colors.CYAN_900))

        left_col = Container(
            content=Column([
                self.img_widget,
                Divider(height=8, color=colors.TRANSPARENT),
                Row([self.pick_btn, self.recognize_btn, self.reset_btn],
                    alignment=MainAxisAlignment.START, spacing=10),
                Divider(height=4, color=colors.TRANSPARENT),
                self.progress,
                self.status,
            ], tight=True),
        )

        right_col = Container(
            content=Column([
                Card(content=Container(Column([
                    Text("🔍 识别结果", weight=FontWeight.BOLD, size=15,
                         color=colors.CYAN_200),
                    self.result_table,
                ], tight=True), padding=12), elevation=3),
                Divider(height=12, color=colors.TRANSPARENT),
                Card(content=Container(Column([
                    Text("💡 养护建议 / 疾病提醒 / 情绪安抚", weight=FontWeight.BOLD,
                         size=15, color=colors.CYAN_200),
                    self.advice_table,
                ], tight=True), padding=12), elevation=3),
            ], tight=True),
        )

        return Row([
            left_col,
            Container(width=24),
            Container(content=right_col, expand=True),
        ], expand=True, vertical_alignment=CrossAxisAlignment.START)

    def _on_pick(self, e: FilePickerResultEvent):
        if not e.files:
            return
        f = e.files[0]
        self.img_src = f.path
        self.img_widget.src = self.img_src
        self.recognize_btn.disabled = False
        self.status.value = f"已选择: {f.name}"
        self.update()

    def _do_reset(self, _e=None):
        self.img_src = ""
        self.img_widget.src = ""
        self.recognize_btn.disabled = True
        self.result_rows.clear()
        self.advice_table.rows.clear()
        self.status.value = "已重置，请重新选择图片"
        self.progress.visible = False
        self.update()

    def _do_recognize(self, _e=None):
        if not self.img_src:
            self.status.value = "请先选择图片"
            self.update(); return

        self.progress.visible = True
        self.recognize_btn.disabled = True
        self.status.value = "AI 识别中，请稍候..."
        self.update()

        def worker():
            try:
                result = CTX.rec.recognize(self.img_src, save_record=True)
                time.sleep(0.15)  # 让进度条展示一下
                if not result.get("success"):
                    self.page.run_thread(lambda: self._show_error(result.get("message", "识别失败")))
                    return
                self.page.run_thread(lambda: self._populate_result(result))
            except Exception as ex:
                self.page.run_thread(lambda: self._show_error(f"识别异常: {ex}"))
                raise
            finally:
                self.page.run_thread(self._done_ui)
        threading.Thread(target=worker, daemon=True).start()

    def _populate_result(self, result: Dict):
        self.result_rows.clear()
        mapping = [
            ("宠物品类", "pet_category"),
            ("品种",     "breed"),
            ("年龄段",   "age_group"),
            ("性别",     "gender"),
            ("情绪",     "emotion"),
            ("置信度",   lambda r: f"{r.get('confidence', 0):.2%}"),
        ]
        for label, key in mapping:
            v = key(result) if callable(key) else result.get(key, "")
            self.result_rows.append(DataRow(cells=[
                DataCell(Text(label, color=colors.WHITE70, weight=FontWeight.W_600)),
                DataCell(Text(str(v), color=colors.CYAN_200, weight=FontWeight.W_500)),
            ]))
        self.advice_table.rows.clear()
        for label, key in [
            ("🍖 喂食方案", "feeding_advice"),
            ("🏥 疾病提醒", "disease_advice"),
            ("😌 情绪安抚", "emotion_advice"),
        ]:
            self.advice_table.rows.append(DataRow(cells=[
                DataCell(Text(label, color=colors.WHITE70, weight=FontWeight.W_600)),
                DataCell(Text(str(result.get(key, "") or "-"), color=colors.WHITE)),
            ]))
        self.status.value = "✅ 识别完成，记录已保存（本地 + 若配置Supabase将同步）"
        self.update()

    def _show_error(self, msg: str):
        dlg = AlertDialog(title=Text("⚠️ 识别失败"), content=Text(msg),
                          actions=[ElevatedButton("确定", on_click=lambda _e: (setattr(dlg, 'open', False), self.page.update()))])
        self.page.dialog = dlg
        dlg.open = True
        self.page.update()

    def _done_ui(self):
        self.progress.visible = False
        self.recognize_btn.disabled = False
        self.update()


# ============================================================
# 8. 历史记录 Tab
# ============================================================
class HistoryTab(ft.UserControl):
    def __init__(self, page):
        super().__init__()
        self.page = page

    def build(self):
        self.cols = [
            DataColumn(Text("时间")),
            DataColumn(Text("品类")),
            DataColumn(Text("品种")),
            DataColumn(Text("年龄段")),
            DataColumn(Text("性别")),
            DataColumn(Text("情绪")),
            DataColumn(Text("置信度")),
        ]
        self.rows = []
        self.tbl = DataTable(columns=self.cols, rows=self.rows,
                             horizontal_lines=ft.border.BorderSide(1, colors.WHITE12),
                             heading_row_color=colors.with_opacity(0.2, colors.CYAN_900))
        self.status = Text("加载中...", color=colors.WHITE60)
        self.refresh_btn = ElevatedButton("刷新", icon=Icons.REFRESH, on_click=self._load)
        self.search = TextField(label="搜索品种/品类", width=300, on_submit=self._load,
                                prefix_icon=Icons.SEARCH)

        root = Column([
            Row([self.search, self.refresh_btn, self.status],
                alignment=MainAxisAlignment.SPACE_BETWEEN),
            Container(content=self.tbl, expand=True),
        ], expand=True)
        # 首次加载
        self._load()
        return root

    def _load(self, _e=None):
        try:
            user_id = None if CTX.current_user.get("is_guest") else CTX.current_user.get("id")
            kw = (self.search.value or "").strip()
            recs = CTX.history_mgr.get_records(user_id=user_id, limit=200)
            if kw:
                recs = [r for r in recs if kw in f"{r.get('pet_category','')}{r.get('breed','')}"]
            self.rows.clear()
            for r in recs[:100]:
                self.rows.append(DataRow(cells=[
                    DataCell(Text(str(r.get("created_at", ""))[:19])),
                    DataCell(Text(str(r.get("pet_category", "")))),
                    DataCell(Text(str(r.get("breed", "")), color=colors.CYAN_200)),
                    DataCell(Text(str(r.get("age_group", "")))),
                    DataCell(Text(str(r.get("gender", "")))),
                    DataCell(Text(str(r.get("emotion", "")))),
                    DataCell(Text(f"{r.get('confidence', 0):.2%}" if r.get("confidence") else "-")),
                ]))
            self.status.value = f"共 {len(recs)} 条记录"
        except Exception as ex:
            self.status.value = f"加载失败: {ex}"
        self.update()


# ============================================================
# 9. 知识库 Tab（支持搜索更快捷）
# ============================================================
class KnowledgeTab(ft.UserControl):
    def __init__(self, page):
        super().__init__()
        self.page = page

    def build(self):
        self.search_tf = TextField(label="搜索（品种/习性/疾病，Ctrl+K聚焦）",
                                   width=500, prefix_icon=Icons.SEARCH,
                                   on_submit=self._apply_filter, autofocus=True)
        self.cat_dd = Dropdown(
            label="品类筛选", width=200,
            options=[dropdown.Option("全部")] + [
                dropdown.Option(c) for c in ["犬类","猫类","鸟类","兔类","仓鼠","爬行类","鱼类","宠物甲虫","两栖类","龙猫"]
            ], value="全部", on_change=self._apply_filter,
        )
        self.grid_view = ft.GridView(
            runs_count=3, max_extent=360, spacing=10, run_spacing=10,
            expand=True, child_aspect_ratio=1.2,
        )
        self.status = Text("已加载: 0 条", color=colors.WHITE60)

        root = Column([
            Row([self.search_tf, self.cat_dd, self.status],
                alignment=MainAxisAlignment.START, spacing=16),
            Divider(color=colors.WHITE12),
            self.grid_view,
        ], expand=True, spacing=8)
        self._apply_filter()
        return root

    def _apply_filter(self, _e=None):
        kw = (self.search_tf.value or "").strip().lower()
        cat = self.cat_dd.value
        try:
            items = CTX.knowledge.list_breeds() or []
        except Exception:
            items = []
        if cat and cat != "全部":
            items = [i for i in items if i.get("category") == cat]
        if kw:
            items = [i for i in items if
                     kw in f"{i.get('name','')}{i.get('category','')}{i.get('description','')}{i.get('habitat','')}{i.get('diseases','')}".lower()]
        self.grid_view.controls.clear()
        for it in items[:120]:
            tags_html = "  ".join([f"🏷️ {t}" for t in (it.get("tags") or [])[:4]])
            c = Card(
                content=Container(
                    content=Column([
                        Row([
                            Icon(Icons.PETS, color=colors.CYAN_300, size=22),
                            Text(str(it.get("name", "")), size=16,
                                 weight=FontWeight.BOLD, color=colors.CYAN_100),
                        ]),
                        Text(f"【{it.get('category','')}】 {tags_html}", size=11,
                             color=colors.CYAN_300),
                        Divider(height=6, color=colors.TRANSPARENT),
                        Text(str(it.get("description") or it.get("habitat") or "")[:140],
                             size=12, color=colors.WHITE70, max_lines=3),
                    ], tight=True),
                    padding=14,
                ),
                elevation=2,
            )
            self.grid_view.controls.append(c)
        self.status.value = f"已加载 {len(items)} 条"
        self.update()


# ============================================================
# 10. 养护/医疗咨询中心 Tab（替代原"宠物百科"，功能不重复）
# ============================================================
class CareCenterTab(ft.UserControl):
    """
    功能目标：不与知识库/识别重复，提供
      ① 智能问答（基于品类/品种的医疗/养护知识推荐）
      ② 疫苗 & 驱虫日程提醒
      ③ 常见症状自查 → 建议处理
    """
    def __init__(self, page):
        super().__init__()
        self.page = page

    def build(self):
        self.cat_dd = Dropdown(label="宠物类型", width=220,
                               options=[dropdown.Option(c) for c in
                                        ["犬类","猫类","鸟类","兔类","仓鼠","爬行类","鱼类","两栖类","龙猫"]],
                               value="犬类", on_change=self._refresh_recommend)
        self.breed_tf = TextField(label="品种（可选）", width=220, on_submit=self._refresh_recommend)
        self.symptoms = TextField(label="主诉症状（如：呕吐、拉稀、掉毛、咳嗽、食欲减退...）",
                                  width=520, multiline=True, min_lines=2, max_lines=3,
                                  on_submit=self._on_consult)
        self.consult_btn = ElevatedButton("获取建议", icon=Icons.HEALTH_AND_SAFETY,
                                          on_click=self._on_consult,
                                          bgcolor=colors.CYAN_800, color=colors.WHITE, width=180)

        # 疫苗日历
        self.vaccine_lv = ft.ListView(expand=True, spacing=6)

        # 输出面板
        self.advice_output = Column([], expand=True, spacing=8, scroll=ScrollMode.ALWAYS)

        root = Row([
            Container(
                content=Column([
                    Card(content=Container(Column([
                        Text("💊 养护 / 医疗咨询", size=16, weight=FontWeight.BOLD,
                             color=colors.CYAN_200),
                        Row([self.cat_dd, self.breed_tf], spacing=10),
                        self.symptoms,
                        self.consult_btn,
                    ], tight=True, spacing=10), padding=14), elevation=4),
                    Divider(color=colors.TRANSPARENT),
                    Card(content=Container(Column([
                        Text("💉 推荐疫苗 / 驱虫日程", size=15, weight=FontWeight.BOLD,
                             color=colors.CYAN_200),
                        self.vaccine_lv,
                    ], tight=True), padding=14, height=320), elevation=3),
                ], tight=True, expand=True),
                width=560,
            ),
            Container(
                content=Card(
                    content=Container(Column([
                        Text("📄 建议内容", size=15, weight=FontWeight.BOLD,
                             color=colors.CYAN_200),
                        self.advice_output,
                    ], tight=True), padding=14),
                    elevation=4,
                ),
                expand=True,
            ),
        ], expand=True, vertical_alignment=CrossAxisAlignment.START)
        self._refresh_recommend()
        return root

    _VACCINE_MAP = {
        "犬类": [("幼犬2/4/6/8联苗", "6周龄起，每2-3周一次"),
                ("狂犬疫苗", "3月龄以上，每年一次"),
                ("体内驱虫", "每1-3个月一次"),
                ("体外驱虫", "每月一次，夏季加强")],
        "猫类": [("猫三联（猫瘟/鼻支/嵌杯）", "8周龄起，两针间隔3-4周"),
                ("狂犬疫苗", "3月龄以上，每年一次"),
                ("体内驱虫", "每1-3个月一次"),
                ("体外驱虫", "每月一次")],
        "鸟类": [("新城疫疫苗", "按兽医建议"),
                ("驱虫（羽虱/螨虫）", "发现即处理，季度检查")],
        "兔类": [("兔瘟疫苗", "30-40日龄首免，半年后二免"),
                ("球虫预防", "幼兔期口服抗球虫药")],
        "仓鼠": [("日常驱虫", "环境清洁优先"),
                ("体检", "每年一次基础检查")],
        "鱼类": [("水质检测", "每周一次 pH/氨氮/亚硝酸盐"),
                ("检疫新鱼", "单独观察2-4周再合缸")],
        "爬行类": [("寄生虫筛查", "新购入或半年一次"),
                ("UVB 灯更换", "每6-12个月更换灯管")],
        "两栖类": [("水质管理", "每日/隔日换水"),
                ("温度监控", "20-28°C区间")],
        "龙猫": [("体检", "半年一次，重点关注牙齿/毛发"),
                ("洗澡沙", "每周2-3次沙浴")],
    }
    _DEFAULT = [("基础体检", "每年一次，含体重、毛发、粪便检查")]

    def _refresh_recommend(self, _e=None):
        self.vaccine_lv.controls.clear()
        for title, desc in self._VACCINE_MAP.get(self.cat_dd.value, self._DEFAULT):
            self.vaccine_lv.controls.append(
                ListTile(
                    leading=Icon(Icons.VACCINES, color=colors.CYAN_300),
                    title=Text(title, weight=FontWeight.W_600),
                    subtitle=Text(desc, color=colors.WHITE70, size=12),
                )
            )
        self.update()

    _SYMPTOM_RULES = [
        (["呕吐", "拉稀", "腹泻"], "⚠️ 疑似急性肠胃炎 / 寄生虫 / 传染病，建议：① 禁食8h补水；② 观察粪便性状带图片就医；③ 若伴随体温异常尽快就诊。"),
        (["咳嗽", "喷嚏", "鼻涕"], "⚠️ 疑似上呼吸道感染 / 猫鼻支 / 犬窝咳，建议：① 保暖、避免吹风；② 若体温>39.5°C尽快就医；③ 鸟类需排查支原体。"),
        (["掉毛", "脱毛", "毛发差"], "ℹ️ 排查：换毛期 / 饮食过咸 / 皮肤病 / 真菌感染。建议：① 增加Omega-3；② 定期梳毛驱虫；③ 局部红斑/结痂需做皮肤刮片。"),
        (["食欲减退", "不吃"], "⚠️ 常见原因：应激、发热、口炎、内脏问题。建议：① 提供饮水+适口食物；② 24h不食或伴随精神萎靡立即就医。"),
        (["精神差", "嗜睡"], "⚠️ 建议测量体温，猫狗>39.5°C为发热；若持续超过12h伴随其它症状建议血检。"),
        (["抓耳", "耳臭"], "ℹ️ 疑似外耳炎/耳螨，建议用宠物专用滴耳液清洁，3天无改善就医。"),
    ]

    def _on_consult(self, _e=None):
        sym = (self.symptoms.value or "").strip()
        cat = self.cat_dd.value or "宠物"
        breed = (self.breed_tf.value or "").strip() or cat
        self.advice_output.controls.clear()

        # 标题
        self.advice_output.controls.append(Card(content=Container(Column([
            Text(f"🔎 {breed}（{cat}）咨询结论", weight=FontWeight.BOLD, size=15,
                 color=colors.CYAN_200),
            Text(f"主诉：{sym or '（未填写症状，显示基础养护建议）'}", color=colors.WHITE70),
        ], tight=True), padding=12)))

        matched_any = False
        if sym:
            for keywords, advice in self._SYMPTOM_RULES:
                if any(k in sym for k in keywords):
                    matched_any = True
                    self.advice_output.controls.append(
                        Card(content=Container(Text(advice, size=13), padding=12),
                             color=colors.with_opacity(0.1, colors.RED_900))
                    )
        if not matched_any:
            self.advice_output.controls.append(Card(content=Container(Column([
                Text("🌿 基础养护原则（无匹配症状时）", weight=FontWeight.W_600, color=colors.CYAN_200),
                Text("• 提供清洁饮水，每日更换；\n"
                     "• 定时定量喂食，避免人类高盐/高糖/含洋葱葡萄等毒食材；\n"
                     "• 保持环境温度稳定（鸟类 20-26°C，猫狗 18-26°C）；\n"
                     "• 观察粪便、饮水、精神三项日常指标，异常及时记录。",
                     color=colors.WHITE70, size=12),
            ], tight=True), padding=12)))

        # 联动知识库
        try:
            items = CTX.knowledge.find_by_breed(breed) if breed else None
            if items and isinstance(items, list):
                for it in items[:2]:
                    d = it.get("description") or it.get("diseases") or ""
                    self.advice_output.controls.append(
                        Card(content=Container(Column([
                            Text(f"📖 知识库 · {it.get('name', breed)}", weight=FontWeight.W_600,
                                 color=colors.CYAN_200),
                            Text(str(d)[:260], color=colors.WHITE70, size=12),
                        ], tight=True), padding=12),
                             color=colors.with_opacity(0.08, colors.CYAN_900))
                    )
        except Exception:
            pass
        self.update()


# ============================================================
# 11. 云同步 Tab（Supabase + Cloudflare 代理状态 + 手动同步）
# ============================================================
class CloudTab(ft.UserControl):
    def __init__(self, page):
        super().__init__()
        self.page = page

    def build(self):
        self.url_tf = TextField(label="Supabase URL", width=520,
                                value=CTX.supabase._url,
                                hint_text="https://pzoaapugzruzanvjbiym.supabase.co")
        self.key_tf = TextField(label="anon/service_role key", width=520,
                                password=True, can_reveal_password=True,
                                hint_text="从 Supabase 控制台 Project Settings → API 获取")
        self.cf_tf = TextField(label="Cloudflare Worker 代理 Endpoint（可选）",
                               width=520, value=CTX.supabase._cf_worker_endpoint,
                               hint_text="如: https://sb-proxy.yourname.workers.dev")
        self.status = Text("状态: -", color=colors.WHITE70)
        self.save_btn = ElevatedButton("保存配置", icon=Icons.SAVE, on_click=self._save)
        self.test_btn = ElevatedButton("测试连接", icon=Icons.PING, on_click=self._test,
                                       bgcolor=colors.CYAN_800, color=colors.WHITE)
        self.sync_btn = ElevatedButton("立即同步（本地→云端）", icon=Icons.CLOUD_UPLOAD,
                                       on_click=self._sync_now)

        pid_hint = Text("已绑定 Supabase 项目 ID: pzoaapugzruzanvjbiym",
                        color=colors.CYAN_300, size=12)

        self.sync_log = ft.ListView(height=260, spacing=3)
        self.sync_log.controls.append(Text("（同步日志将显示在此）", color=colors.WHITE30, size=12))

        root = Column([
            Card(content=Container(Column([
                Text("☁️ Supabase / Cloudflare 代理设置", size=16,
                     weight=FontWeight.BOLD, color=colors.CYAN_200),
                pid_hint,
                Divider(height=4, color=colors.TRANSPARENT),
                self.url_tf, self.key_tf, self.cf_tf,
                Row([self.save_btn, self.test_btn, self.sync_btn, self.status], spacing=10),
            ], tight=True), padding=16), elevation=4),
            Card(content=Container(Column([
                Text("📜 同步日志", weight=FontWeight.BOLD, color=colors.CYAN_200),
                self.sync_log,
            ], tight=True), padding=16), elevation=3),
        ], expand=True, spacing=10)
        self._ping_status()
        return root

    def _log(self, msg: str):
        t = datetime.now().strftime("%H:%M:%S")
        self.sync_log.controls.insert(0, Text(f"[{t}] {msg}", size=12, color=colors.WHITE70))
        self.update()

    def _ping_status(self):
        ok = CTX.supabase.is_ready()
        if ok:
            self.status.value = "✅ Supabase 就绪"
            self.status.color = colors.GREEN_400
        else:
            self.status.value = f"⚠️ 未就绪（请填写 key 并保存；当前URL={CTX.supabase._url or '空'}）"
            self.status.color = colors.ORANGE_300
        self.update()

    def _save(self, _e=None):
        ok = CTX.supabase.save_config(self.url_tf.value, self.key_tf.value, self.cf_tf.value)
        self._log("保存配置: " + ("成功" if ok else "失败"))
        self._ping_status()

    def _test(self, _e=None):
        res = CTX.supabase.test_connection()
        self.status.value = ("✅ " if res.get("success") else "❌ ") + res.get("message", "")
        self.status.color = colors.GREEN_400 if res.get("success") else colors.RED_400
        self._log(f"测试连接 → {res}")

    def _sync_now(self, _e=None):
        def worker():
            self.page.run_thread(lambda: self._log("▶️ 开始手动同步..."))
            time.sleep(0.2)
            try:
                # 简化：本地记录数 -> 云端插入（演示级别双向同步可扩展）
                count = 0
                try:
                    records = CTX.history_mgr.get_records(limit=500)
                except Exception:
                    records = []
                for r in records:
                    if CTX.supabase.is_ready():
                        try:
                            CTX.supabase._client.table("recognition_record").insert({
                                "user_id": r.get("user_id"),
                                "host_id": CTX.host_id,
                                "pet_category": r.get("pet_category"),
                                "breed": r.get("breed"),
                                "age_group": r.get("age_group"),
                                "gender": r.get("gender"),
                                "emotion": r.get("emotion"),
                                "confidence": r.get("confidence"),
                                "image_path": r.get("image_path"),
                                "feeding_advice": r.get("feeding_advice"),
                                "disease_advice": r.get("disease_advice"),
                                "emotion_advice": r.get("emotion_advice"),
                                "created_at": str(r.get("created_at")),
                            }).execute()
                            count += 1
                        except Exception:
                            pass
                self.page.run_thread(lambda: (
                    self._log(f"✅ 同步完成：上传 {count} 条识别记录至 Supabase"),
                    self._ping_status(),
                ))
            except Exception as ex:
                self.page.run_thread(lambda: self._log(f"❌ 同步异常: {ex}"))
        threading.Thread(target=worker, daemon=True).start()


# ============================================================
# 12. 设置 Tab（基础配置 + 主机ID + 数据库模式）
# ============================================================
class SettingsTab(ft.UserControl):
    def __init__(self, page):
        super().__init__()
        self.page = page

    def build(self):
        cfg = CTX.supabase.get_config()
        hid = CTX.host_id
        root = Column([
            Card(content=Container(Column([
                Text("⚙️ 系统设置", size=16, weight=FontWeight.BOLD, color=colors.CYAN_200),
                ListTile(leading=Icon(Icons.COMPUTER, color=colors.CYAN_300),
                         title=Text("本机主机 ID"), subtitle=Text(hid, color=colors.WHITE70)),
                ListTile(leading=Icon(Icons.CLOUD_DONE, color=colors.CYAN_300),
                         title=Text("Supabase 连接状态"),
                         subtitle=Text(
                             f"启用: {'是' if cfg['enabled'] else '否'} | URL: {cfg['url'] or '未配置'} | Key: {cfg['key_masked'] or '未配置'}",
                             color=colors.WHITE70)),
                ListTile(leading=Icon(Icons.DB, color=colors.CYAN_300),
                         title=Text("数据库模式"),
                         subtitle=Text("本地 SQLite 优先 + Supabase 云端同步（多主机/多局域网共享）",
                                      color=colors.WHITE70)),
                ListTile(leading=Icon(Icons.CONTACT_SUPPORT, color=colors.CYAN_300),
                         title=Text("技术栈：Flet + Python + Supabase + Cloudflare Worker 代理",
                                    color=colors.WHITE70)),
            ], tight=True), padding=16), elevation=4),
        ], expand=True, spacing=10)
        return root


# ============================================================
# 13. 启动入口
# ============================================================
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--web", action="store_true",
                        help="以浏览器 Web 模式启动（开发调试）")
    parser.add_argument("--port", type=int, default=0,
                        help="Web 模式端口，0 由系统分配")
    args = parser.parse_args()

    if args.web:
        kwargs = {"view": ft.AppView.WEB_BROWSER}
        if args.port: kwargs["port"] = args.port
        ft.app(target=main, **kwargs)
    else:
        ft.app(target=main)
