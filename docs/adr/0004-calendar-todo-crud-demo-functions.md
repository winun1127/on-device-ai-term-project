---
Status: accepted (Mobile Actions 평가 부분은 ADR-0005가 대체)
---

# 데모 함수를 CalendarApp/TodoApp CRUD로 바꾸고, Mobile Actions는 자체 도구로 평가한다

ADR-0003을 대체한다. 데모 함수는 CalendarApp(일정 생성·조회·수정·삭제), TodoApp(할 일 생성·조회·수정·완료·삭제), ChatApp 함수 3개다. Mobile Actions 7개 함수를 한 앱에 몰아 둔 DemoApp은 실제 앱처럼 보이지 않고, 여러 앱을 거치는 시나리오가 단조롭기 때문이다. 그래서 학습한 함수 대부분(연락처, 지도, 손전등, Wi-Fi, 메일)이 데모에서 빠지고 일정 만들기만 남는다. 새 함수는 우선 다시 학습하지 않고 현재 최종 모델로 데모 테스트셋에서 평가한다. 정확 일치가 전체 85% 미만이거나 새 함수를 쓰는 예시에서 70% 미만이면 다시 학습한다.

프롬프트 계약은 최신 하나만 둔다. 학습용과 데모용으로 계약을 두 개 두면 헷갈리기 때문이다. 대신 Mobile Actions는 BFCL처럼 데이터셋 자체의 도구 목록으로 평가한다. 그 결과 프롬프트가 기존 결과(ChatApp 3개 포함 10개 도구)와 달라진다. 따라서 그 이전의 Mobile Actions 수치는 같은 조건에서 다시 측정하지 않으면 새 수치와 바로 비교할 수 없다.

## Considered Options

- DemoApp을 남겨 두고 일정과 메일만 따로 뺀다: 학습 분포는 지키지만 함수를 늘리려는 목적을 이루지 못한다.
- EmailApp이나 PlacesApp: EmailApp은 ChatApp과 성격이 겹친다. PlacesApp은 학습한 `show_map`을 재사용할 수 있지만 TodoApp을 골랐다.
- 기존 항목을 제목으로 지정: 한 번에 끝나지만 수정 동작과 섞이고 대상이 애매하다. 그래서 조회 결과의 짧은 ID(8자리 16진수)로 지정한다.
