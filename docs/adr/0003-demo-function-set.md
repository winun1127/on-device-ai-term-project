---
Status: superseded by ADR-0004
---

# 데모 함수는 Mobile Actions 스키마와 ChatApp 함수를 합친 집합

데모에서 에이전트가 호출하는 함수는 두 묶음이다. 하나는 Mobile Actions 데이터셋의 7개 함수를 그대로 따르는 스키마로, 이를 노출하는 데모 앱을 직접 만든다. 다른 하나는 `android/appfunctions` 샘플 ChatApp의 함수 3개(메시지 보내기, 연락처 검색, 전화 걸기)다. 공개 데이터셋을 학습에 그대로 쓰면서도 여러 앱을 거치는 시나리오를 보여주기 위해서다. ChatApp 함수에는 공개 데이터가 없으므로 합성 학습 데이터로 보강한다.
