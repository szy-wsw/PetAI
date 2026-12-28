# -*- coding: utf-8 -*-
"""
history_manager.py —— 识别历史记录业务逻辑层
================================================================
职责：识别历史记录的分页查询、筛选、单条/批量删除、一键清空
"""
import os
from typing import List, Dict, Tuple

from db.database import get_db
from utils.path_manager import get_path_manager


class HistoryManager:
    """历史记录管理器（单例）"""

    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if getattr(self, "_initialized", False):
            return
        self.db = get_db()
        self.pm = get_path_manager()
        self._initialized = True

    def list(self, user_id: int = None, page: int = 1, page_size: int = 10,
             pet_category: str = None, emotion: str = None,
             date_from: str = None, date_to: str = None, keyword: str = None) -> Tuple[List[Dict], int]:
        return self.db.list_records(user_id, page, page_size, pet_category, emotion, date_from, date_to, keyword)

    def delete(self, record_id: int) -> bool:
        """删除单条记录（同步清理缓存图片）"""
        rec = self.db.query_one("SELECT image_path FROM recognition_record WHERE id=?", (record_id,))
        if rec and rec["image_path"]:
            try:
                temp_dir = self.pm.get_path("temp_img")
                if rec["image_path"].startswith(temp_dir) and os.path.isfile(rec["image_path"]):
                    os.remove(rec["image_path"])
            except Exception:
                pass
        self.db.delete_record(record_id)
        return True

    def delete_batch(self, ids: List[int]) -> int:
        """批量删除，返回删除条数"""
        if not ids:
            return 0
        for rid in ids:
            rec = self.db.query_one("SELECT image_path FROM recognition_record WHERE id=?", (rid,))
            if rec and rec["image_path"]:
                try:
                    temp_dir = self.pm.get_path("temp_img")
                    if rec["image_path"].startswith(temp_dir) and os.path.isfile(rec["image_path"]):
                        os.remove(rec["image_path"])
                except Exception:
                    pass
        return self.db.delete_records_batch(ids)

    def clear_all(self, user_id: int = None) -> int:
        """一键清空全部记录，返回删除条数"""
        # 清理全部缓存图片
        temp_dir = self.pm.get_path("temp_img")
        import shutil
        try:
            for item in os.listdir(temp_dir):
                item_path = os.path.join(temp_dir, item)
                if os.path.isfile(item_path):
                    try:
                        os.remove(item_path)
                    except Exception:
                        pass
        except Exception:
            pass
        return self.db.clear_all_records(user_id)

    def get_detail(self, record_id: int) -> Dict:
        """获取单条记录详情"""
        return self.db.query_one("SELECT * FROM recognition_record WHERE id=?", (record_id,))
