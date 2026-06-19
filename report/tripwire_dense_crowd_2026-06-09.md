# 밀집 군중 보행자 카운팅 — 원인 규명 + 트립와이어 모드 (2026-06-09)

> 도쿄(신주쿠) 교차로에서 **사람 유입/유출이 0**으로 안 잡히던 문제를, 단계적 실험으로 원인을 규명하고
> **단일 선 트립와이어** 카운팅 모드를 추가해 해결. (차량·히로시마는 정상이었음)

## 1. 문제
- 도쿄: 보행자 70~96명 검출되는데 **사람 IN/OUT = 0** (몇 시간 누적도 ~0). 차량 통과는 정상, 히로시마 사람도 정상.

## 2. 실험으로 규명한 것 (핵심)
| 단계 | 방법 | 결과 |
|---|---|---|
| 단일 카메라 | imgsz 1920/1280, 캡처 1080/720 | 도쿄 횡단 거의 0. imgsz 1280이 단일에선 fps 2배지만 도쿄 카운트는 여전히 미미 |
| 두 카메라 동시 | 실서비스처럼 person+vehicle ×2, StreamGrabber | fps가 ~1로 보였으나(직접 HLS 디코드 탓 비관적), 도쿄 IN/OUT=0 |
| **fps 분해 계측**(`fps_diagnostic.py`) | 컴포넌트별 ms + GPU util + 순차 vs 배치 | **GPU util 7~16%(한가) — GPU 병목 아님. 추론 ~100ms. 순수 파이썬 O(N²) 추적기가 도쿄 군중에서 폭발(단일 22ms→이중 139ms). 배치해도 fps 안 오름(GPU 비포화).** |
| **실 런너 측정**(로컬 MJPEG) | 엣지+런너 90초 | **실서비스 fps ≈ 3~3.8(정상, GPU 여유). 그런데도 도쿄 사람 IN/OUT=0**(차량 통과 30건은 정상, 히로시마 사람 4/1 정상) |

### 결론
- **fps는 문제가 아니다** — 실서비스 ~3fps, GPU 한가. imgsz/해상도/부하 튜닝 불필요.
- **문제는 "3선 순차(near→mid→far) 카운팅이 밀집 군중에서 원리적으로 실패"** — IoU 추적기가 군중에서 ID를
  계속 바꿔 순차 시퀀스가 완성 안 됨. 차량(수 적고 동선 단순)·히로시마(한산)는 트랙이 살아남아 정상.

## 3. 해결 — 단일 선 트립와이어 모드 (commit 958b87b)
- **`TripwireCounter`**(counter.py): 단일 선. 트랙의 `first_side`/`last_side`(cross-product 부호)로 방향 판정 —
  **음→양 = 유입, 양→음 = 유출**. ID 소멸 시 first≠last 면 집계. **짧은 트랙도 1선만 넘으면 잡혀 군중에 견고.**
  LineCrossingCounter 와 동일 인터페이스 → detector/exporter 무변.
- **`count_mode`**(config.ClassConfig, 기본 "triple"): 카메라별 선택. validator 모드별(triple=3선, tripwire=1선).
  detector 가 분기. cameras 라우터 `person_count_mode` 직렬화/업데이트.
- **프론트 선그리기 토글**(LineEditorTab): "3선 순차 / 단일 트립와이어" + 모드별 검증·방향 안내.

### 적용 설정
- **도쿄(intersection_01) = tripwire**, 선 = 기존 near선 좌표(라벨 "io", `[[645,604],[1780,1050]]`).
- **히로시마(intersection_02) = triple**(near/mid/far 유지). 기존 카메라 기본값 triple → 하위호환.

## 4. 활성화
- 코드·cameras.json 변경 → **런너·API 재시작 시 적용**(선·모드는 startup 로드). 적재 정지 상태에서 재시작.
- 재시작 후 도쿄 `crosswalk_people_in/out`이 잡히기 시작하는지 확인. (트립와이어 정확도는 3선보다 낮지만
  0 → 의미 있는 방향 카운트.)

## 5. 부수 발견 (재사용 가치 — `fps_diagnostic.py` 보존)
- **GPU는 거의 노는데(7~16%) CPU 쪽이 병목**: ① 순수 파이썬 O(N²) SimpleTracker 가 도쿄 군중(200+ 검출)에서
  폭발 ② 프레임 디코드. **배치추론은 GPU 비포화라 효과 없음.** → 추후 fps/정확도 더 필요하면 추적기 최적화
  (검출 수 캡 / 더 나은 추적기)가 지렛대(GPU 여유 큼). 직접 HLS 디코드는 로컬 MJPEG보다 2~3배 느려 실험치는 비관적.
- (정리) `tokyo_tracking_probe.py`(중간 시각 실험)는 실 런너 측정으로 대체되어 제거. `fps_diagnostic.py`만 보존.

## 6. 후속 — 방향 분리(directional) 모드 (실험)
단일 트립와이어가 near 위치라 유입 검출이 유출보다 약할 수 있다는 관찰 → **선마다 방향 전담**:
- **`DirectionalCounter`**(counter.py): 2선. `in`선(보통 far/위)은 **유입만**, `out`선(보통 near/아래)은 **유출만**.
  방향은 선 방향(cross-product)이 아니라 **트랙 세로 이동(Δy: near=아래=+ / far=위=−)**으로 판정 →
  선을 거꾸로 그려도 안 뒤집힘. 한 트랙은 Δy 부호 하나라 IN/OUT 최대 한쪽만(이중집계 없음).
- `count_mode="directional"`(config, 2선 라벨 in/out 검증), detector 분기, cameras 라우터·프론트 토글("방향 분리").
  선그리기에서 3선 토글 시 far→in·near→out 자동 매핑.
- **도쿄 적용**: in=far좌표 `[[882,366],[1898,666]]`, out=near좌표 `[[645,604],[1780,1050]]`. 런너 재시작 시 활성.
- 검증: DirectionalCounter 단위(유입/유출/관통 1회/미통과) + config 검증 + tsc/build. 회귀테스트 20케이스 통과.
- 유입/유출이 의미상 반대로 나오면 선 라벨(in↔out)을 바꾸거나 위치를 조정.
