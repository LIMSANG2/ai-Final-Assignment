# 영식 | Windows 실행 안내

## 인증키 없이 시연하기

1. ZIP 파일을 우클릭해 **모두 압축 풀기**를 선택하고, `run_windows.cmd`가 있는 폴더를 엽니다.
2. PowerShell에서 `python --version`으로 Python을 확인합니다. 프로젝트 권장 버전은 Python 3.10~3.13입니다. 필요한 경우 [Python 다운로드](https://www.python.org/downloads/windows/)에서 설치할 때 **Add python.exe to PATH**를 선택하세요.
3. `run_windows.cmd`를 더블클릭합니다. 첫 실행에는 인터넷으로 화면용 패키지를 설치합니다. 이후에는 프로젝트의 가상환경과 동봉한 데이터를 재사용합니다.
4. 브라우저에서 **분석 자료 → 지역·업종·기간 → 분석 실행**을 선택합니다. 브라우저가 자동으로 열리지 않으면 명령 창에 표시된 **영식 화면** 주소를 엽니다. 시연 중에는 명령 창을 열어 두고 종료할 때 **Ctrl+C**를 누르세요.

### PowerShell에서 실행하기

파일 탐색기에서 `run_windows.cmd`가 보이는 폴더를 연 뒤 주소 표시줄에 `powershell`을 입력하고 Enter를 누릅니다. 아래 한 줄을 실행합니다.

```powershell
.\run_windows.cmd
```

`python` 명령이 없고 `py -3 --version`만 동작하는 PC에서는 같은 폴더에서 `py -3 -m venv .venv`를 한 번 실행한 뒤 `.\run_windows.cmd`를 실행하세요.

### 교차 확인

왼쪽에서 **최근 6개월**을 선택하고 조건을 바꾼 후마다 **분석 실행**을 누릅니다.

| 자료 | 자치구 · 행정동 · 업종 | 예상 결과 |
|---|---|---|
| 서울 전체 | 마포구 · 서교동 · 일식 | 신규 10곳, 방문 목록 10행 |
| 강남구 검산 샘플 | 강남구 · 역삼1동 · 한식 | 신규 34곳, 기존 1,187개, 신규 개업 비율 2.9% |

첫 설치 후 다음 명령은 별도 포트에서 실제 FastAPI를 실행해 숫자와 예외 처리를 검산하고 종료합니다.

```powershell
.\.venv\Scripts\python.exe check_demo.py
```

### 저장 원본으로 결합·검증표 재생성

아래 단계는 정리·결합 패키지까지 설치합니다. 시연용 기본 자료와 다른 폴더에 결과를 씁니다.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe verify.py --gu 강남구 --restaurants data/sample/raw_restaurants.csv --out rerun_gangnam
.\.venv\Scripts\python.exe verify.py --out rerun_seoul
```

## 인증키가 있는 경우 | 새 자료 수집

**프로젝트 복사본**을 열고 그 안에서 먼저 `run_windows.cmd`를 실행해 가상환경을 준비한 뒤 Ctrl+C로 종료합니다. 수집 시 `data/raw_*.csv`가 갱신됩니다.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

`DATA_GO_KR_KEY`에는 공공데이터포털 Decoding 키, `SEOUL_KEY`에는 서울 열린데이터광장 키를 입력합니다. 저장 후 실행합니다.

```powershell
.\.venv\Scripts\python.exe collect.py --only restaurants
.\.venv\Scripts\python.exe collect.py --only stores
.\.venv\Scripts\python.exe verify.py --out rerun_latest
```

`.env`는 로컬에서만 사용합니다. 신규 수집 결과는 별도로 검산한 뒤 시연 기준일과 함께 교체합니다. [공통 README 및 팀원 검산 화면](README.md)
