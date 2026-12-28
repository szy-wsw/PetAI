# -*- coding: utf-8 -*-
"""
user_manager.py —— 用户业务逻辑层
================================================================
职责：
1. 本地加密登录、游客免登；
2. 注册、个人资料修改、账号状态管控；
3. 登录状态缓存（user_cache 目录）；
4. 用户头像本地存储。
"""
import os
import json
import shutil
from typing import Optional, Dict

from db.database import get_db
from utils.crypto import hash_password, verify_password
from utils.path_manager import get_path_manager


class UserManager:
    """用户业务管理器（单例）"""

    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if getattr(self, "_initialized", False):
            return
        self.pm = get_path_manager()
        self.db = get_db()
        # 登录缓存文件
        self._session_file = self.pm.get_file_path("user_cache", "session.json")
        # 当前登录用户
        self._current_user: Optional[Dict] = None
        self._initialized = True

    # ------------------------------------------------------------------
    # 登录 / 注册 / 游客
    # ------------------------------------------------------------------
    def login(self, username: str, password: str) -> tuple:
        """
        用户登录
        :return: (是否成功, 消息, 用户信息)
        """
        user = self.db.verify_user(username, password)
        if user:
            self._current_user = user
            self._save_session(user)
            return True, "登录成功", user
        return False, "用户名或密码错误", None

    def guest_login(self) -> Dict:
        """游客免登模式"""
        guest = {
            "id": 0,
            "username": "guest",
            "nickname": "游客",
            "role": "guest",
            "avatar": None,
        }
        self._current_user = guest
        self._save_session(guest)
        return guest

    def register(self, username: str, password: str, nickname: str = "") -> tuple:
        """
        用户注册
        :return: (是否成功, 消息)
        """
        if not username or not password:
            return False, "用户名和密码不能为空"
        if len(username) < 3:
            return False, "用户名至少 3 个字符"
        if len(password) < 6:
            return False, "密码至少 6 个字符"
        ok, msg = self.db.add_user(username, password, nickname)
        return ok, msg

    def logout(self):
        """退出登录"""
        self._current_user = None
        try:
            if os.path.exists(self._session_file):
                os.remove(self._session_file)
        except Exception:
            pass

    def is_logged_in(self) -> bool:
        return self._current_user is not None

    def is_guest(self) -> bool:
        return self._current_user and self._current_user.get("role") == "guest"

    def is_admin(self) -> bool:
        return self._current_user and self._current_user.get("role") == "admin"

    def get_current_user(self) -> Optional[Dict]:
        return self._current_user

    # ------------------------------------------------------------------
    # 会话缓存
    # ------------------------------------------------------------------
    def _save_session(self, user: Dict):
        """保存登录状态到 D 盘缓存"""
        try:
            with open(self._session_file, "w", encoding="utf-8") as f:
                json.dump(user, f, ensure_ascii=False)
        except Exception:
            pass

    def load_session(self) -> Optional[Dict]:
        """启动时加载上次登录状态"""
        try:
            if os.path.exists(self._session_file):
                with open(self._session_file, "r", encoding="utf-8") as f:
                    user = json.load(f)
                    self._current_user = user
                    return user
        except Exception:
            pass
        return None

    # ------------------------------------------------------------------
    # 资料管理
    # ------------------------------------------------------------------
    def update_profile(self, nickname: str = None, password: str = None,
                       avatar_src: str = None) -> tuple:
        """
        修改个人资料
        :param avatar_src: 头像源路径，会复制到 user_cache
        :return: (是否成功, 消息)
        """
        if not self._current_user or self.is_guest():
            return False, "游客无需修改资料"
        user_id = self._current_user["id"]
        avatar_path = None
        if avatar_src:
            avatar_path = self._save_avatar(avatar_src)
        self.db.update_user_profile(user_id, nickname=nickname,
                                    avatar=avatar_path, password=password)
        # 刷新当前用户信息
        updated = self.db.get_user_by_id(user_id)
        if updated:
            self._current_user = updated
            self._save_session(updated)
        return True, "资料更新成功"

    def _save_avatar(self, src_path: str) -> str:
        """复制头像到 user_cache 目录"""
        if not os.path.isfile(src_path):
            return ""
        ext = os.path.splitext(src_path)[1] or ".png"
        dst = self.pm.get_file_path("user_cache", f"avatar_{self._current_user['id']}{ext}")
        try:
            shutil.copyfile(src_path, dst)
            return dst
        except Exception:
            return ""

    # ------------------------------------------------------------------
    # 账号状态管控（管理员）
    # ------------------------------------------------------------------
    def list_users(self):
        return self.db.list_users()

    def toggle_user_status(self, user_id: int, enable: bool) -> bool:
        """启用/禁用用户账号"""
        if not self.is_admin():
            return False
        self.db.set_user_status(user_id, 1 if enable else 0)
        return True

    def delete_user(self, user_id: int) -> bool:
        """删除用户（管理员）"""
        if not self.is_admin():
            return False
        try:
            self.db.execute("DELETE FROM user WHERE id=? AND role!='admin'", (user_id,))
            return True
        except Exception:
            return False
