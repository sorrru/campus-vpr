"""One-command campus demo launcher for Windows/macOS/Linux."""
import argparse
import importlib.metadata
from pathlib import Path
import subprocess
import sys
import threading
import webbrowser

D = Path(__file__).resolve().parent
B = D.parent / 'direction-b'
VENV = D / '.venv'
PY = VENV / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')


def run(*args):
    subprocess.run([str(a) for a in args], check=True, cwd=D)


def ensure_packages(specs, optional=False):
    missing = []
    for dependency in specs:
        name, version = dependency.split('==')
        try:
            if importlib.metadata.version(name) == version:
                continue
        except importlib.metadata.PackageNotFoundError:
            pass
        missing.append(dependency)
    if not missing:
        return
    try:
        run(PY, '-m', 'pip', 'install', *specs)
    except subprocess.CalledProcessError:
        if not optional:
            raise
        print('可选几何依赖（opencv-python-headless）安装失败，系统将自动使用全局检索与离线几何回放。')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8501)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--replay', action='store_true', help='不下载模型，仅准备回放环境')
    args = parser.parse_args()
    if not (B / 'retrieval.py').is_file():
        raise SystemExit('请先把 direction-d 放在校园项目根目录，与 direction-a、direction-b 和 direction-c 并列。')
    if sys.version_info < (3, 12):
        raise SystemExit('请使用 Python 3.12 或 3.13 启动。')
    if Path(sys.prefix).resolve() != VENV.resolve():
        if not PY.exists():
            run(sys.executable, '-m', 'venv', VENV)
        run(PY, D / 'start.py', *sys.argv[1:])
        return
    deps = [s.strip() for s in (B / 'requirements.txt').read_text().splitlines()
            if '==' in s and (not args.replay or s.startswith('Pillow'))]
    ensure_packages(deps, optional=False)

    opt_req = B / 'optimization/requirements.txt'
    if not args.replay and opt_req.is_file():
        opt_deps = [s.strip() for s in opt_req.read_text().splitlines() if '==' in s]
        if opt_deps:
            ensure_packages(opt_deps, optional=True)

    if not args.replay:
        try:
            run(PY, D / 'download_model.py')
        except subprocess.CalledProcessError:
            print('权重准备失败，仍可回放候选。下载方法见 README.md。')
    from app import build_server
    with build_server('127.0.0.1', args.port) as server:
        url = 'http://127.0.0.1:' + str(server.server_port) + '/'
        print('校园视觉定位已启动。按 Ctrl+C 停止。', url, flush=True)
        if not args.no_browser:
            threading.Timer(.6, webbrowser.open, (url,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
