#!/bin/bash
# Finder와 터미널에서 같은 프로젝트 폴더를 기준으로 시작한다.
set -e
cd "$(dirname "$0")"
export PYTHONUTF8=1

venv_python=".venv/bin/python"
stamp=".venv/youngsik-app-requirements.txt"
if [[ ! -x "$venv_python" ]] || ! "$venv_python" -m pip --version >/dev/null 2>&1; then
    # Finder에서 실행하면 로그인 셸과 다른 PATH를 받을 수 있다.
    export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
    python_bin=""
    for candidate in python3.13 python3.12 python3.11 python3.10 python3; do
        if command -v "$candidate" >/dev/null 2>&1 &&
           "$candidate" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
            python_bin="$candidate"
            break
        fi
    done
    if [[ -z "$python_bin" ]]; then
        echo "Python 3.10 이상이 필요합니다. README_MACOS.md의 설치 안내를 확인해 주세요." >&2
        exit 1
    fi
    rm -f "$stamp"
    "$python_bin" -m venv .venv
fi

# 첫 설치가 끝난 뒤에는 인터넷 없이 패키지를 재사용한다.
if ! cmp -s requirements-app.txt "$stamp"; then
    "$venv_python" -m pip install -r requirements-app.txt
    cp requirements-app.txt "$stamp"
fi

exec "$venv_python" launch.py
