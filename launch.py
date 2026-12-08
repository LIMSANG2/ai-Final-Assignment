"""로컬 API와 화면을 함께 시작한다. 두 서버는 루프백에서만 동작한다."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser

ROOT=Path(__file__).resolve().parent


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        return sock.getsockname()[1]


def wait_for(url,process):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("서버가 시작 중 종료됐습니다. 위의 오류 메시지를 확인해 주세요.")
        try:
            with urlopen(url,timeout=0.5) as res:
                if res.status==200:
                    return
        except (OSError,URLError):
            time.sleep(0.2)
    raise RuntimeError("로컬 서버의 시작 응답을 받지 못했습니다.")


def main():
    os.chdir(ROOT)
    children=[]
    try:
        api_port=free_port()
        api_url=f"http://127.0.0.1:{api_port}"
        api=subprocess.Popen([sys.executable,"-m","uvicorn","api:app","--host","127.0.0.1","--port",str(api_port)])
        children.append(api)
        wait_for(api_url+"/health",api)
        ui_port=free_port()
        ui_url=f"http://127.0.0.1:{ui_port}"
        env=dict(os.environ,YOUNGSIK_API_URL=api_url)
        ui=subprocess.Popen([sys.executable,"-m","streamlit","run","app.py","--server.address","127.0.0.1",
                             "--server.port",str(ui_port),"--server.headless","true","--browser.gatherUsageStats","false"],env=env)
        children.append(ui)
        wait_for(ui_url+"/_stcore/health",ui)
        print(f"영식 화면 {ui_url}   |   API 명세 {api_url}/docs",flush=True)
        print("종료하려면 이 창에서 Ctrl+C를 누르세요.",flush=True)
        webbrowser.open(ui_url)
        while ui.poll() is None and api.poll() is None:
            time.sleep(0.5)
        if ui.returncode or api.returncode:
            raise RuntimeError("앱 서버가 종료되었습니다. 위의 오류 메시지를 확인해 주세요.")
    except KeyboardInterrupt:
        pass
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


if __name__=="__main__":
    main()
