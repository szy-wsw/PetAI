# -*- coding: utf-8 -*-
"""
desktop_main.py —— 桌面软件启动器（增强版 v2.0）
================================================================
新特性：
1. 支持 Supabase 云端同步（多主机/多用户数据共享）
2. 自动检测数据库模式（本地 SQLite / Supabase）
3. 主机标识管理（用于追踪多主机同步状态）
4. 配置持久化（用户设置、端口偏好等）
5. 支持无头模式（服务器模式，无需 GUI）
6. 健康检查 API（用于监控和反向代理）
7. 更好的错误恢复机制

运行方式：
    python desktop_main.py                    # 标准桌面模式
    python desktop_main.py --headless         # 无头/服务器模式
    python desktop_main.py --port 8080        # 指定端口
    python desktop_main.py --mode local       # 强制本地模式
    python desktop_main.py --mode cloud       # 强制云端模式

打包：
    python build_exe.py
"""
import os
import sys
import socket
import threading
import webbrowser
import json
import time
import uuid
import argparse
from datetime import datetime
from pathlib import Path

# 窗口模式下没有控制台，避免 print 报错
if sys.stdout is None:
    sys.stdout = open(os.devnull, 'w', encoding='utf-8')
if sys.stderr is None:
    sys.stderr = open(os.devnull, 'w', encoding='utf-8')

# 控制台使用 UTF-8，避免 GBK 编码遇到特殊符号直接崩溃
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass
try:
    import ctypes
    ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    ctypes.windll.kernel32.SetConsoleCP(65001)
except Exception:
    pass

# 确保项目根目录在 sys.path 中
BASE_DIR = Path(__file__).parent.resolve()
sys.path.insert(0, str(BASE_DIR))

def _pick_runtime_root():
    """选择第一个可写的运行时目录（配置/数据/日志都放这里）"""
    candidates = []
    if getattr(sys, 'frozen', False):
        candidates.append(Path(sys.executable).parent / 'runtime')
    candidates.append(Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'PetAI_Source' / 'runtime')
    candidates.append(Path(os.environ.get('TEMP') or Path.home()) / 'PetAI_runtime')
    candidates.append(BASE_DIR)

    for root in candidates:
        try:
            root.mkdir(parents=True, exist_ok=True)
            testfile = root / '.write_test'
            testfile.write_text('ok', encoding='utf-8')
            testfile.unlink()
            return root
        except Exception:
            continue
    return Path(os.environ.get('TEMP') or '.')


_RUNTIME_ROOT = _pick_runtime_root()
CONFIG_DIR = _RUNTIME_ROOT / 'config'
DATA_DIR = _RUNTIME_ROOT / 'data'
LOG_DIR = _RUNTIME_ROOT / 'logs'

for d in [CONFIG_DIR, DATA_DIR, LOG_DIR]:
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        print(f"[Runtime] directory create failed {d}: {e}")


def get_or_create_host_id():
    """获取或创建主机唯一标识"""
    host_id_file = CONFIG_DIR / 'host_id.json'
    
    if host_id_file.exists():
        try:
            with open(host_id_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get('host_id', '')
        except (json.JSONDecodeError, IOError):
            pass
    
    # 生成新的主机ID
    host_id = f"host-{uuid.uuid4().hex[:8]}"
    hostname = socket.gethostname()
    created_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    data = {
        'host_id': host_id,
        'hostname': hostname,
        'created_at': created_at,
        'last_active': created_at
    }
    
    with open(host_id_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    
    print(f"[Host] 主机ID: {host_id}")
    print(f"[Host] 主机名: {hostname}")
    return host_id


def load_user_config():
    """加载用户配置"""
    config_file = CONFIG_DIR / 'user_config.json'
    
    defaults = {
        'language': 'zh-CN',
        'theme': 'dark',
        'sync_enabled': True,
        'auto_sync_interval': 300,
        'port_preference': 0,
        'max_upload_size_mb': 10,
        'confidence_threshold': 0.3
    }
    
    if config_file.exists():
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                saved = json.load(f)
                defaults.update(saved)
        except (json.JSONDecodeError, IOError):
            pass
    
    return defaults


def save_user_config(config):
    """保存用户配置"""
    config_file = CONFIG_DIR / 'user_config.json'
    with open(config_file, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=2, ensure_ascii=False)


def detect_database_mode():
    """检测数据库模式"""
    env_file = BASE_DIR / '.env.supabase'
    mode = 'local'  # 默认本地模式
    
    if env_file.exists():
        try:
            config = {}
            with open(env_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, value = line.split('=', 1)
                        config[key.strip()] = value.strip()
            
            enable = config.get('ENABLE_SUPABASE', 'false').lower()
            url = config.get('SUPABASE_URL', '')
            key = config.get('SUPABASE_ANON_KEY', '')
            
            if enable == 'true' and url and key:
                if 'your-project' not in url and 'your-anon' not in key:
                    mode = 'cloud'
                    print("[Database] 检测到 Supabase 配置，启用云端模式")
                else:
                    print("[Database] Supabase 配置不完整，使用本地模式")
            else:
                print("[Database] 未启用 Supabase，使用本地模式")
        except Exception as e:
            print(f"[Database] 配置读取失败: {e}，使用本地模式")
    
    return mode


def find_free_port(start=5000, end=65535):
    """查找可用端口"""
    for port in range(start, min(end, start + 200)):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("0.0.0.0", port))
                return port
        except OSError:
            continue
    raise RuntimeError("未找到可用端口")


def get_lan_ips():
    """获取本机可用的 IPv4 地址列表"""
    ips = []
    try:
        hostname = socket.gethostname()
        _, _, addrs = socket.gethostbyname_ex(hostname)
        for ip in addrs:
            if not ip.startswith("127."):
                ips.append(ip)
    except Exception:
        pass

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127.") and ip not in ips:
                ips.insert(0, ip)
    except Exception:
        pass

    seen = set()
    result = []
    for ip in ips:
        if ip in seen:
            continue
        seen.add(ip)
        result.append(ip)
    return result if result else ["127.0.0.1"]


def start_flask_server(host="0.0.0.0", port=5000, db_mode='local'):
    """在独立线程中启动 Flask 服务"""
    try:
        # 注入数据库模式到环境变量
        os.environ['PETAI_DB_MODE'] = db_mode
        
        from web_app import app
        app.run(host=host, port=port, threaded=True, debug=False, use_reloader=False)
    except Exception as e:
        print(f"[Desktop] Flask 启动失败: {e}")
        import traceback
        traceback.print_exc()


def wait_for_server(host, port, timeout=20):
    """等待 Flask 服务就绪"""
    start = time.time()
    while time.time() - start < timeout:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(1)
                s.connect((host, port))
                return True
        except Exception:
            time.sleep(0.3)
    return False


def print_banner(port, lan_ips, db_mode, host_id, headless=False):
    """打印启动信息横幅"""
    mode_name = "☁️ 云端模式 (Supabase)" if db_mode == 'cloud' else "💾 本地模式 (SQLite)"
    
    print()
    print("=" * 65)
    print("  AI 宠物智能识别与情绪健康咨询系统 v2.0")
    print("=" * 65)
    print(f"  数据库模式: {mode_name}")
    print(f"  主机ID:     {host_id}")
    print(f"  主机名:     {socket.gethostname()}")
    print()
    print(f"  📍 本机访问:  http://127.0.0.1:{port}/login")
    
    if len(lan_ips) > 1 or lan_ips[0] != '127.0.0.1':
        print(f"  🌐 局域网访问:")
        for ip in lan_ips:
            print(f"     → http://{ip}:{port}/login")
    
    print()
    
    if headless:
        print("  ⚙️  无头模式: 运行于后台服务模式")
        print("     使用 Ctrl+C 停止服务")
    else:
        print("  🖥️  桌面模式: 窗口即将打开...")
    
    print()
    print("  💡 提示:")
    print("     - 同一局域网的其他设备可通过局域网IP访问")
    print("     - 数据会自动同步到 Supabase 云端")
    print("     - 按 Ctrl+C 可停止服务")
    print("=" * 65)
    print()


LOADING_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>AI 宠物智能识别系统</title>
<style>
html,body{margin:0;height:100%;background:#0b1220;color:#e8f0ff;
font-family:"Microsoft YaHei",system-ui,sans-serif;overflow:hidden}
.wrap{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:22px}
.logo{width:76px;height:76px;border-radius:20px;background:linear-gradient(135deg,#22d3ee,#6366f1);
display:flex;align-items:center;justify-content:center;font-size:38px;
box-shadow:0 0 42px rgba(56,189,248,.45)}
h1{font-size:21px;font-weight:600;margin:0;letter-spacing:1px}
p{margin:0;color:#7e93b5;font-size:13px}
.bar{width:260px;height:4px;border-radius:99px;background:rgba(255,255,255,.08);overflow:hidden}
.bar i{display:block;height:100%;width:40%;border-radius:99px;
background:linear-gradient(90deg,#22d3ee,#6366f1);animation:mv 1.25s ease-in-out infinite}
@keyframes mv{0%{transform:translateX(-100%)}100%{transform:translateX(350%)}}
</style></head><body><div class="wrap">
<div class="logo">🐾</div><h1>AI 宠物智能识别与情绪健康咨询系统</h1>
<p>正在加载识别模型，请稍候…</p><div class="bar"><i></i></div>
</div></body></html>"""


def _run_desktop_window(local_url, port):
    """创建独立桌面窗口（不显示浏览器界面）"""
    import logging
    try:
        handler = logging.FileHandler(str(LOG_DIR / 'pywebview.log'), encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
        root_logger = logging.getLogger('pywebview')
        root_logger.addHandler(handler)
        root_logger.setLevel(logging.DEBUG)
    except Exception:
        pass

    try:
        import webview
    except Exception as e:
        print(f"[Desktop] 内置窗口不可用: {e}")
        return False

    try:
        window = webview.create_window(
            "AI 宠物智能识别与情绪健康咨询系统",
            html=LOADING_HTML,
            width=1400,
            height=900,
            min_size=(1100, 700),
            background_color='#0b1220',
        )

        def _boot():
            if wait_for_server("127.0.0.1", port, timeout=240):
                try:
                    window.evaluate_js(f"window.location.replace('{local_url}')")
                except Exception as e:
                    print(f"[Desktop] 界面跳转失败: {e}")
                    try:
                        window.load_url(local_url)
                    except Exception as e2:
                        print(f"[Desktop] 界面加载失败: {e2}")

        threading.Thread(target=_boot, daemon=True).start()
        webview.start(debug=False)
        return True
    except Exception as e:
        import traceback
        try:
            with open(LOG_DIR / 'desktop_error.log', 'a', encoding='utf-8') as f:
                f.write(traceback.format_exc() + '\n')
        except Exception:
            pass
        print(f"[Desktop] 内置窗口启动失败: {e}")
        return False


def _open_app_window(url):
    """用 Edge/Chrome 应用模式打开（无地址栏、无标签页）"""
    import subprocess
    pf = os.environ.get('ProgramFiles', '')
    pf86 = os.environ.get('ProgramFiles(x86)', '')
    candidates = [
        os.path.join(pf86, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
        os.path.join(pf, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
        os.path.join(pf, 'Google', 'Chrome', 'Application', 'chrome.exe'),
        os.path.join(pf86, 'Google', 'Chrome', 'Application', 'chrome.exe'),
    ]
    profile = str(DATA_DIR / 'browser_profile')
    for exe in candidates:
        if not exe or not os.path.exists(exe):
            continue
        try:
            proc = subprocess.Popen([
                exe, f'--app={url}', '--window-size=1400,900',
                f'--user-data-dir={profile}', '--no-first-run',
            ])
            proc.wait()
            return True
        except Exception:
            continue
    return False


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description='AI宠物识别系统 - 桌面启动器',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python desktop_main.py                        # 标准启动
  python desktop_main.py --headless              # 服务器模式
  python desktop_main.py --port 8080 --mode local
  python desktop_main.py --mode cloud            # 强制云端模式
        """
    )
    
    parser.add_argument(
        '--headless', '-s',
        action='store_true',
        help='无头模式（服务器模式，不打开GUI窗口）'
    )
    
    parser.add_argument(
        '--port', '-p',
        type=int,
        default=0,
        help='指定端口号（0表示自动选择）'
    )
    
    parser.add_argument(
        '--mode', '-m',
        choices=['auto', 'local', 'cloud'],
        default='auto',
        help='数据库模式: auto(自动检测), local(本地SQLite), cloud(Supabase)'
    )
    
    parser.add_argument(
        '--host',
        type=str,
        default='0.0.0.0',
        help='绑定地址（默认 0.0.0.0 允许局域网访问）'
    )
    
    parser.add_argument(
        '--no-open',
        action='store_true',
        help='不自动打开浏览器'
    )
    
    return parser.parse_args()


def main():
    # 解析命令行参数
    args = parse_args()
    
    # 1. 获取主机标识
    host_id = get_or_create_host_id()
    
    # 2. 加载用户配置
    user_config = load_user_config()
    
    # 3. 确定端口
    if args.port > 0:
        port = args.port
    elif user_config.get('port_preference', 0) > 0:
        port = user_config['port_preference']
    else:
        port = find_free_port()
    
    # 4. 确定数据库模式
    if args.mode == 'auto':
        db_mode = detect_database_mode()
    else:
        db_mode = args.mode
        print(f"[Database] 使用指定模式: {db_mode}")
    
    # 5. 启动 Flask 服务
    host = args.host
    server_thread = threading.Thread(
        target=start_flask_server,
        args=(host, port, db_mode),
        daemon=True
    )
    server_thread.start()
    
    local_url = f"http://127.0.0.1:{port}/login"
    lan_ips = get_lan_ips()

    # 6. 无头 / 调试模式：只提供本地服务，不弹窗
    if args.headless or args.no_open:
        if not wait_for_server("127.0.0.1", port, timeout=180):
            print("[Desktop] 服务启动超时，请检查 logs 目录")
            return
        print_banner(port, lan_ips, db_mode, host_id, args.headless)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n[Desktop] 正在关闭...")
        return

    # 7. 独立桌面窗口（内置 Edge WebView2 内核，无浏览器地址栏）
    if _run_desktop_window(local_url, port):
        return

    # 8. 兜底：Edge/Chrome 应用窗口 -> 系统浏览器
    if not wait_for_server("127.0.0.1", port, timeout=240):
        print("[Desktop] 服务启动超时，请检查 logs 目录")
        return
    print_banner(port, lan_ips, db_mode, host_id, False)
    if _open_app_window(local_url):
        return
    webbrowser.open(local_url)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[Desktop] 正在关闭...")


def _fatal_report(exc):
    """启动失败时写日志并弹窗提示"""
    import traceback
    detail = traceback.format_exc()
    try:
        log_file = LOG_DIR / 'app_error.log'
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n{detail}\n")
    except Exception:
        pass
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, detail[-1500:], "AI 宠物识别系统 启动失败", 0x10)
    except Exception:
        print(detail)


if __name__ == "__main__":
    try:
        main()
    except Exception as _err:
        _fatal_report(_err)
