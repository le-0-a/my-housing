# 서울 청년주택 공고 모아보기

서울주거포털이 공개하는 SH·LH 임대주택 목록을 매일 수집해 JSON으로 보관하고, 정적 웹페이지에서 조회하는 개인용 대시보드입니다.

## 실행

Python 3.10 이상과 pip이 필요합니다.

```sh
pip install -r requirements.txt
python scripts/collect_notices.py
python -m http.server 8000
```

브라우저에서 `http://localhost:8000`을 엽니다. 브라우저의 `file://` 직접 열기는 JSON fetch 제한 때문에 지원하지 않습니다.

## 자동 업데이트

GitHub 저장소에 올리면 Actions가 매일 한국 시간 오전 6시에 실행되고, 변경된 `data/notices.json`을 커밋합니다. Actions에서 저장소의 **Settings → Actions → General → Workflow permissions**를 `Read and write permissions`로 설정해야 자동 커밋할 수 있습니다. Actions 탭에서 **Update housing notices → Run workflow**로 수동 실행할 수도 있습니다.

화면의 새로고침 버튼은 저장된 JSON을 다시 불러옵니다. 새로운 공고 수집은 workflow를 수동 실행하거나 다음 예약 시각까지 기다려야 합니다.

## 데이터 범위와 일정

- 서울주거포털의 SH·LH 공공임대 목록을 출처로 사용합니다. 공고 상세 원문 링크를 보존합니다.
- 청년이 신청할 수 있는 유형 또는 제목이 확인되는 서울 공고만 저장합니다. 기관 목록의 최근 공개 페이지 범위만 수집하므로 대상 유형 전체를 보장하지 않습니다.
- 게시일과 LH 목록의 마감일을 기록합니다. 신청 시작일과 당첨자 발표일은 목록에서 확인되지 않아 `확인 필요`로 표시합니다. SH 목록에는 발표일이 노출되지만 접수 일정과 혼동하지 않도록 별도 일정으로 가져오지 않습니다.
- 모집 상태는 가능한 한 원문 목록 표시를 보존합니다. 접수 시작일이 확인되지 않은 경우 대시보드 상태는 `원문 확인 필요`로 표시합니다.
- 수집에 성공한 공고는 기존 레코드를 갱신하며, 이미 저장한 마감 공고도 삭제하지 않습니다. 전체 기관 수집이 실패하면 기존 JSON 파일을 변경하지 않습니다.
