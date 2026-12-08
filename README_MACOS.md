# 영식 | macOS 실행 안내

## 인증키 없이 시연하기

1. ZIP을 Finder에서 더블클릭해 압축을 풀고 `run_macos.command`가 있는 폴더를 엽니다.
2. Python이 준비되어 있는지 터미널에서 `python3 --version`으로 확인합니다. 프로젝트 권장 버전은 Python 3.10~3.13입니다. 필요한 경우 [Python 다운로드](https://www.python.org/downloads/macos/)에서 macOS용 Python 3.12 또는 3.13을 설치하세요.
3. `run_macos.command`를 더블클릭합니다. 터미널 창이 열리고 첫 실행에는 인터넷으로 화면용 패키지를 설치합니다. 이후에는 프로젝트의 가상환경과 동봉한 데이터를 재사용합니다.
4. 브라우저에서 **분석 자료 → 지역·업종·기간 → 분석 실행**을 선택합니다. 브라우저가 자동으로 열리지 않으면 터미널에 표시된 **영식 화면** 주소를 엽니다. 시연 중에는 터미널을 열어 두고 종료할 때 **Control+C**를 누르세요.

### 더블클릭으로 열리지 않을 때

터미널에 `cd`와 공백을 입력한 뒤, Finder에서 **압축을 푼 프로젝트 폴더**를 터미널 창으로 끌어다 놓고 Return을 누릅니다. 그 위치에서 아래 한 줄로 같은 실행 파일을 시작할 수 있습니다. 이 방식은 압축 해제 후 실행 권한이 사라진 경우에도 작동합니다.

```bash
/bin/bash ./run_macos.command
```

더블클릭 권한을 복구하려면 같은 위치에서 `chmod u+x ./run_macos.command`를 한 번 실행하세요. 설치 오류가 나면 터미널 마지막 메시지와 `python3 --version` 결과를 확인하면 됩니다.

### 교차 확인

왼쪽에서 **최근 6개월**을 선택하고 조건을 바꾼 후마다 **분석 실행**을 누릅니다.

| 자료 | 자치구 · 행정동 · 업종 | 예상 결과 |
|---|---|---|
| 서울 전체 | 마포구 · 서교동 · 일식 | 신규 10곳, 방문 목록 10행 |
| 강남구 검산 샘플 | 강남구 · 역삼1동 · 한식 | 신규 34곳, 기존 1,187개, 신규 개업 비율 2.9% |

첫 설치 후 다음 명령은 별도 포트에서 실제 FastAPI를 실행해 숫자와 예외 처리를 검산하고 종료합니다.

```bash
./.venv/bin/python check_demo.py
```

### 저장 원본으로 결합·검증표 재생성

아래 단계는 정리·결합 패키지까지 설치합니다. 시연용 기본 자료와 다른 폴더에 결과를 씁니다.

```bash
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python verify.py --gu 강남구 --restaurants data/sample/raw_restaurants.csv --out rerun_gangnam
./.venv/bin/python verify.py --out rerun_seoul
```

## 인증키가 있는 경우 | 새 자료 수집

**프로젝트 복사본**을 열고 그 폴더에서 먼저 `/bin/bash ./run_macos.command`를 실행해 가상환경을 준비한 뒤 Control+C로 종료합니다. 수집 시 `data/raw_*.csv`가 갱신됩니다.

```bash
./.venv/bin/python -m pip install -r requirements.txt
cp -n .env.example .env
nano .env
```

`DATA_GO_KR_KEY`에는 공공데이터포털 Decoding 키, `SEOUL_KEY`에는 서울 열린데이터광장 키를 입력합니다. nano에서 Control+O, Return으로 저장하고 Control+X로 닫은 뒤 실행합니다.

```bash
./.venv/bin/python collect.py --only restaurants
./.venv/bin/python collect.py --only stores
./.venv/bin/python verify.py --out rerun_latest
```

`.env`는 로컬에서만 사용합니다. 신규 수집 결과는 별도로 검산한 뒤 시연 기준일과 함께 교체합니다. [공통 README 및 팀원 검산 화면](README.md)
