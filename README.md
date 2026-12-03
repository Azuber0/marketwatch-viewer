# marketwatch-viewer
View only mode for Market Watch

# MarketWatch 웹 열람기

## 처음 배포

1. GitHub에 저장소를 만들고 이 폴더의 **내용 전체**를 저장소 최상위에 올린다. `app.py`, `requirements.txt`, `mw_ui/`, `viewer_data.example.json.gz`가 같은 위치에 있어야 한다.
2. [Streamlit Community Cloud](https://share.streamlit.io/)에서 **Create app**을 누르고 GitHub 저장소를 선택한다. 브랜치는 올린 브랜치, **Main file path**는 `app.py`로 지정한다. 폴더째 올렸다면 `web_deploy/app.py`로 지정한다.
3. **Advanced settings**에서 Python **3.12**를 선택하고 **Deploy**를 누른다. 화면 위에서 탭과 기준일을 선택한다. 예시 파일만 있으면 **예시 데이터**가 표시된다.

## Daily 데이터로 바꾸기

1. 회사 PC에서 **Daily 실행**을 열고 편집 화면 상단의 **웹 열람용 내보내기**를 누른다.
2. 내려받은 **viewer_data.json.gz** 한 파일을 GitHub의 `app.py` 옆에 올리거나 기존 파일을 교체한다. 파일명을 유지한다. 이후에는 Daily 수집이 끝나고 웹 화면을 갱신하고 싶을 때 이 두 단계만 반복한다.
3. 웹 앱에 표시된 **마지막 데이터 기준일**로 반영 여부를 확인한다. 이전에 선택한 날짜의 화면은 해당 날짜에 사용할 수 있던 수치로 표시된다.

내보내기는 선택일까지의 Daily 저장본과 직전 코스피 거래일 최대 4일의 복원 화면을 담는다. 파일이 25 MiB에 도달하기 전에 오래된 기준일부터 제외한다. 화면의 마지막 기준일과 개별 시장의 거래일은 각각 표시된다. GitHub 저장소와 Streamlit 공유 설정은 데이터를 볼 대상에 맞춰 선택한다.

[Streamlit 공식 배포 안내](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
