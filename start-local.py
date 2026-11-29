"""Local Windows/macOS/Linux setup. Python 3.12+ and Node 22.12+ required.

python start-local.py             # install, migrate, seed, then start both apps
python start-local.py --skip-install  # subsequent runs
"""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time
import venv

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / 'sdu-research-backend'
FRONTEND = ROOT / 'sdu-research-frontend'


def run(command, cwd):
    subprocess.run(command, cwd=cwd, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skip-install', action='store_true')
    args = parser.parse_args()
    npm = shutil.which('npm.cmd' if os.name == 'nt' else 'npm')
    if not npm:
        raise SystemExit('Install Node.js 22.12+ first (including npm).')
    if sys.version_info < (3, 12):
        raise SystemExit('Python 3.12+ is required.')
    env_dir = BACKEND / '.venv'
    python = env_dir / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not python.exists():
        venv.create(env_dir, with_pip=True)
    env_file = BACKEND / '.env'
    if not env_file.exists():
        content = (BACKEND / '.env.example').read_text()
        lines = []
        for line in content.splitlines():
            if line.startswith('DATABASE_URL='):
                line = 'DATABASE_URL=sqlite:///./research.db'
            if line.startswith('JWT_SECRET='):
                line = 'JWT_SECRET=' + secrets.token_urlsafe(48)
            lines.append(line)
        env_file.write_text('\n'.join(lines) + '\n')
        print('Created local configuration with SQLite and a random JWT secret.')
    if not args.skip_install:
        run([str(python), '-m', 'pip', 'install', '-r', 'requirements.txt'], BACKEND)
        run([npm, 'ci'], FRONTEND)
    run([str(python), '-m', 'alembic', 'upgrade', 'head'], BACKEND)
    run([str(python), '-m', 'app.scripts.seed'], BACKEND)
    processes = []
    try:
        processes.append(subprocess.Popen([str(python), '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000'], cwd=BACKEND))
        frontend_env = {**os.environ, 'VITE_API_URL': 'http://localhost:8000/api/v1'}
        processes.append(subprocess.Popen([npm, 'run', 'dev', '--', '--host', '127.0.0.1', '--port', '5173', '--strictPort'], cwd=FRONTEND, env=frontend_env))
        print('\nOpen http://localhost:5173 and create an account. API docs: http://localhost:8000/docs\nPress Ctrl+C to stop both services.\n')
        while all(p.poll() is None for p in processes):
            time.sleep(.5)
        raise SystemExit('A service stopped. Check the output above (ports 8000/5173 may already be in use).')
    except KeyboardInterrupt:
        print('\nStopping services…')
    finally:
        for p in processes:
            if p.poll() is None:
                p.terminate()
        for p in processes:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == '__main__':
    main()
