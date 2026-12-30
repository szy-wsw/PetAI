# -*- coding: utf-8 -*-
"""
build_exe.py —— 桌面应用打包脚本
================================================================
使用 PyInstaller 将应用打包成 Windows 可执行文件

使用方法：
    python build_exe.py                    # 标准打包
    python build_exe.py --onefile          # 单文件打包
    python build_exe.py --onedir           # 目录模式打包
    python build_exe.py --clean            # 清理后打包
    python build_exe.py --icon app.ico     # 自定义图标
"""
import os
import sys
import shutil
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).parent.resolve()
DIST_DIR = BASE_DIR / 'dist'
BUILD_DIR = BASE_DIR / 'build'


def check_pyinstaller():
    """检查 PyInstaller 是否安装"""
    try:
        import PyInstaller
        print(f"✅ PyInstaller {PyInstaller.__version__} 已安装")
        return True
    except ImportError:
        print("❌ 未安装 PyInstaller")
        print("   安装命令: pip install pyinstaller")
        return False


def check_dependencies():
    """检查必要的依赖"""
    required = ['flask', 'pillow', 'numpy', 'opencv-python']
    optional = ['webview', 'supabase', 'cryptography']
    
    print("\n📦 检查依赖...")
    
    missing_required = []
    for pkg in required:
        try:
            __import__(pkg.replace('-', '_'))
            print(f"  ✅ {pkg}")
        except ImportError:
            print(f"  ❌ {pkg} (必需)")
            missing_required.append(pkg)
    
    for pkg in optional:
        try:
            __import__(pkg)
            print(f"  ✅ {pkg} (可选)")
        except ImportError:
            print(f"  ⚠️  {pkg} (可选，未安装)")
    
    if missing_required:
        print(f"\n❌ 缺少必要依赖: {', '.join(missing_required)}")
        print("   安装命令: pip install " + " ".join(missing_required))
        return False
    
    return True


def get_pyinstaller_command(onefile=True, icon_path=None):
    """构建 PyInstaller 命令"""
    
    cmd = [
        sys.executable, '-m', 'PyInstaller',
        '--name', 'PetAI',
        '--noconfirm',
        '--clean',
    ]
    
    if onefile:
        cmd.append('--onefile')
    else:
        cmd.append('--onedir')
    
    # 添加图标
    if icon_path and Path(icon_path).exists():
        cmd.extend(['--icon', icon_path])
    
    # 添加隐藏导入
    hidden_imports = [
        'flask',
        'flask_cors',
        'PIL',
        'cv2',
        'numpy',
        'sqlite3',
        'json',
        'socket',
        'threading',
        'argparse',
        'pathlib',
        'uuid',
        'datetime',
        'base64',
        'io',
        'os',
        'sys',
        're',
        'hashlib',
        'time',
        'traceback',
        'webbrowser',
        'cryptography',
    ]
    
    # 可选导入
    try:
        import webview
        hidden_imports.append('webview')
    except ImportError:
        pass
    
    try:
        import supabase
        hidden_imports.extend(['supabase', 'supabase.client'])
    except ImportError:
        pass
    
    for imp in hidden_imports:
        cmd.extend(['--hidden-import', imp])
    
    # 添加数据文件
    data_dirs = [
        ('templates', 'templates'),
        ('static', 'static'),
        ('core', 'core'),
        ('db', 'db'),
    ]
    
    for src, dst in data_dirs:
        src_path = BASE_DIR / src
        if src_path.exists():
            cmd.extend(['--add-data', f'{src_path};{dst}'])
    
    # 主脚本
    cmd.append(str(BASE_DIR / 'desktop_main.py'))
    
    return cmd


def build(onefile=True, clean=False, icon_path=None):
    """执行打包"""
    
    if clean:
        print("\n🧹 清理旧构建...")
        for d in [DIST_DIR, BUILD_DIR]:
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
                print(f"  已删除: {d}")
        
        spec_file = BASE_DIR / 'PetAI.spec'
        if spec_file.exists():
            spec_file.unlink()
            print(f"  已删除: {spec_file}")
    
    print("\n🔨 开始打包...")
    cmd = get_pyinstaller_command(onefile, icon_path)
    
    print(f"  命令: {' '.join(cmd[:5])} ...")
    print()
    
    try:
        result = subprocess.run(
            cmd,
            cwd=BASE_DIR,
            capture_output=False,
            text=True
        )
        
        if result.returncode == 0:
            print("\n✅ 打包成功！")
            
            # 显示输出路径
            if onefile:
                exe_path = DIST_DIR / 'PetAI.exe'
                if exe_path.exists():
                    size_mb = exe_path.stat().st_size / 1024 / 1024
                    print(f"\n  📦 可执行文件: {exe_path}")
                    print(f"  📏 文件大小: {size_mb:.1f} MB")
            else:
                print(f"\n  📦 输出目录: {DIST_DIR / 'PetAI'}")
            
            print(f"\n  💡 使用方法:")
            print(f"     双击 PetAI.exe 运行")
            print(f"     或命令行: PetAI.exe --headless --port 8080")
            return True
        else:
            print("\n❌ 打包失败")
            return False
            
    except Exception as e:
        print(f"\n❌ 打包错误: {e}")
        return False


def create_release_info():
    """创建发布说明文件"""
    release_dir = DIST_DIR
    if not release_dir.exists():
        release_dir.mkdir(parents=True)
    
    readme = """
AI 宠物智能识别系统 v2.0 - 发布说明
========================================

功能特性：
  1. AI 图像识别（支持犬类、猫类、鸟类、爬行类、鱼类、仓鼠、甲虫、兔类等）
  2. 宠物情绪识别与建议
  3. 历史记录管理
  4. 知识库查询
  5. 云端同步（支持多主机、多用户）
  6. 桌面应用模式

系统要求：
  - Windows 7/10/11 (64位)
  - 内存：至少 2GB
  - 磁盘空间：至少 200MB
  - 网络：局域网访问需要网络连接

安装说明：
  1. 将 PetAI.exe 复制到任意目录
  2. 双击运行即可
  3. 如需云端同步，请配置 .env.supabase 文件

局域网访问：
  启动后在命令行窗口查看局域网IP
  其他设备通过 http://<IP>:<端口> 访问

Supabase 云端配置：
  1. 访问 https://supabase.com 创建账号
  2. 创建 .env.supabase 文件，填写：
     SUPABASE_URL=https://your-project.supabase.co
     SUPABASE_ANON_KEY=your-anon-key
     ENABLE_SUPABASE=true
  3. 在 Supabase SQL Editor 中执行建表 SQL

技术支持：
  - 本地模式: 使用 SQLite 数据库
  - 云端模式: 使用 Supabase 数据库
  - 数据同步: 自动同步识别记录和用户数据

版本历史：
  v2.0 - 多主机支持、Supabase 同步、桌面应用
  v1.0 - 基础识别功能
"""
    
    readme_path = release_dir / 'README.txt'
    with open(readme_path, 'w', encoding='utf-8') as f:
        f.write(readme.strip())
    
    print(f"  📄 发布说明: {readme_path}")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description='AI宠物识别系统 - 打包工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python build_exe.py                          # 单文件打包
  python build_exe.py --onedir                 # 目录模式
  python build_exe.py --clean                  # 清理后打包
  python build_exe.py --icon my_icon.ico       # 自定义图标
        """
    )
    
    parser.add_argument(
        '--onedir', '-d',
        action='store_true',
        help='目录模式打包（便于调试）'
    )
    
    parser.add_argument(
        '--clean', '-c',
        action='store_true',
        help='清理旧构建文件'
    )
    
    parser.add_argument(
        '--icon', '-i',
        type=str,
        default=None,
        help='指定图标文件 (.ico)'
    )
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("AI宠物识别系统 - 打包工具 v2.0")
    print("=" * 60)
    
    # 检查环境
    if not check_pyinstaller():
        return
    
    if not check_dependencies():
        return
    
    # 执行打包
    success = build(
        onefile=not args.onedir,
        clean=args.clean,
        icon_path=args.icon
    )
    
    if success:
        create_release_info()
        print("\n" + "=" * 60)
        print("🎉 打包完成！")
        print("=" * 60)


if __name__ == '__main__':
    main()
