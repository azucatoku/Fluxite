"""
보행자 3선 패턴 매칭 카운터 + 차량 통과 카운터

보행자 방향 판정 (ID 소멸 시 교차 시퀀스 대조):
  OUT 패턴: (0,1,2) (0,1) (1,2) (0,2)
  IN  패턴: (2,1,0) (2,1) (1,0) (2,0)
  그 외 (단일 교차, 왔다갔다, 비정상) → 미집계

차량: 방향 무관, 어떤 선이든 1회 이상 교차한 고유 ID 수 집계
"""



# 보행자 3선 유효 횡단 패턴 (0-indexed: 0=가까운쪽, 1=중간, 2=먼쪽)
# OUT: 교차로 방향으로 진입
_OUT_PATTERNS = {(0,1,2), (0,1), (1,2), (0,2)}
# IN: 교차로에서 나오는 방향
_IN_PATTERNS  = {(2,1,0), (2,1), (1,0), (2,0)}


class LineCrossingCounter:
    def __init__(self, lines: list):
        """
        lines: [((x1,y1),(x2,y2)), ...]  — 정확히 3개 (보행자 전용)
        lines[0] = 교차로 가까운 쪽, lines[2] = 먼 쪽
        """
        if len(lines) != 3:
            raise ValueError("보행자 횡단선은 정확히 3개이어야 합니다.")
        self.lines     = {i: ln for i, ln in enumerate(lines)}
        self.n         = len(lines)
        self.history:   dict = {}   # tid → [crossed_line_index, ...]
        self.prev_side: dict = {}   # tid → {line_idx: side}
        self.count_in  = 0
        self.count_out = 0
        self._delta_in  = 0
        self._delta_out = 0

    @staticmethod
    def _side(px, py, line) -> int:
        """선의 어느 쪽에 점이 있는지 부호(+1/-1) 반환 (cross product)"""
        (lx1, ly1), (lx2, ly2) = line
        val = (lx2 - lx1) * (py - ly1) - (ly2 - ly1) * (px - lx1)
        return 1 if val >= 0 else -1

    def update(self, tracks: list):
        """
        tracks: [[x1,y1,x2,y2,score,id], ...]
        각 트랙의 중심점이 어느 선을 교차했는지 기록.
        """
        for x1, y1, x2, y2, score, tid in tracks:
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2
            curr = {n: self._side(cx, cy, line) for n, line in self.lines.items()}

            if tid not in self.history:
                self.history[tid] = []

            if tid in self.prev_side:
                prev = self.prev_side[tid]
                for n in range(self.n):
                    if prev[n] != curr[n]:
                        hist = self.history[tid]
                        if not hist or hist[-1] != n:
                            hist.append(n)

            self.prev_side[tid] = curr

    def finalize(self, purged_ids: list):
        """
        ID가 소멸될 때 유효 패턴과 대조하여 방향 판정.
        왔다갔다 등 비정상 시퀀스는 미집계.
        """
        for tid in purged_ids:
            crossings = self.history.pop(tid, [])
            self.prev_side.pop(tid, None)
            seq = tuple(crossings)
            if seq in _OUT_PATTERNS:
                self.count_out  += 1
                self._delta_out += 1
            elif seq in _IN_PATTERNS:
                self.count_in  += 1
                self._delta_in += 1
            # 그 외(단일 교차, 왔다갔다, 비정상 순서) → 미집계

    def pop_deltas(self):
        """recorder에 전달할 구간 증분을 꺼내고 리셋"""
        din, dout = self._delta_in, self._delta_out
        self._delta_in = self._delta_out = 0
        return din, dout

    def summary(self):
        return self.count_in, self.count_out


class TripwireCounter:
    """
    단일 선 트립와이어 보행자 카운터 — 밀집 군중·저fps에서 3선 순차(LineCrossingCounter)가
    완성되지 않는 카메라용. 트랙이 선의 **어느 쪽에서 어느 쪽으로 넘었는지**(side flip)로
    방향을 판정한다. ID 소멸 시 first_side ≠ last_side 면 1회 집계 → 짧은 트랙도 한 선만
    넘으면 잡힌다(추적이 끊겨도 견고).

    방향 규약: 선의 음(-)쪽 → 양(+)쪽 = 유입(IN), 양 → 음 = 유출(OUT).
    (양/음은 _side cross-product 부호 = 선을 그린 방향 기준. 유입/유출이 반대로 나오면
     선을 반대 방향으로 다시 그린다.)

    LineCrossingCounter 와 동일 인터페이스(update/finalize/pop_deltas/summary) → detector·exporter 무변.
    """

    def __init__(self, line: tuple):
        """line: ((x1,y1),(x2,y2)) — 단일 선."""
        self.line = line
        self.first_side: dict = {}   # tid → 첫 관측 side(+1/-1)
        self.last_side: dict = {}    # tid → 최근 side
        self.count_in = 0
        self.count_out = 0
        self._delta_in = 0
        self._delta_out = 0

    @staticmethod
    def _side(px, py, line) -> int:
        (lx1, ly1), (lx2, ly2) = line
        val = (lx2 - lx1) * (py - ly1) - (ly2 - ly1) * (px - lx1)
        return 1 if val >= 0 else -1

    def update(self, tracks: list):
        for x1, y1, x2, y2, score, tid in tracks:
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2
            s = self._side(cx, cy, self.line)
            if tid not in self.first_side:
                self.first_side[tid] = s
            self.last_side[tid] = s

    def finalize(self, purged_ids: list):
        for tid in purged_ids:
            f = self.first_side.pop(tid, None)
            l = self.last_side.pop(tid, None)
            if f is None or l is None or f == l:
                continue  # 선을 안 넘었거나(같은 쪽) 트랙 부재 → 미집계
            if f < 0 and l > 0:
                self.count_in += 1
                self._delta_in += 1
            else:
                self.count_out += 1
                self._delta_out += 1

    def pop_deltas(self):
        din, dout = self._delta_in, self._delta_out
        self._delta_in = self._delta_out = 0
        return din, dout

    def summary(self):
        return self.count_in, self.count_out


class DirectionalCounter:
    """
    방향 분리 카운터 — 2개의 선이 각각 한 방향만 전담한다(밀집 군중에서 방향별로 더 잘 잡히는
    위치에 선을 두어 유입/유출 균형을 맞추려는 설계).

      · in_line  (보통 far/위쪽): 트랙이 이 선을 넘으면서 **near 쪽(아래, y 증가)** 으로 이동 → 유입(IN)
      · out_line (보통 near/아래쪽): 트랙이 이 선을 넘으면서 **far 쪽(위, y 감소)** 으로 이동 → 유출(OUT)

    방향은 선을 그린 방향(cross-product 부호)이 아니라 **트랙의 세로 이동(Δy)** 으로 판정하므로
    선 방향을 거꾸로 그려도 결과가 뒤집히지 않는다(near=화면 아래, far=화면 위 가정 — 일반적 교차로 캠).
    한 트랙은 Δy 부호가 하나뿐이라 IN/OUT 중 최대 한쪽만 집계(이중집계 없음).

    LineCrossingCounter 와 동일 인터페이스(update/finalize/pop_deltas/summary).
    """

    def __init__(self, in_line: tuple, out_line: tuple):
        self.in_line = in_line
        self.out_line = out_line
        self.st: dict = {}   # tid → {if,il,of,ol,y0,y1}
        self.count_in = 0
        self.count_out = 0
        self._delta_in = 0
        self._delta_out = 0

    @staticmethod
    def _side(px, py, line) -> int:
        (lx1, ly1), (lx2, ly2) = line
        val = (lx2 - lx1) * (py - ly1) - (ly2 - ly1) * (px - lx1)
        return 1 if val >= 0 else -1

    def update(self, tracks: list):
        for x1, y1, x2, y2, score, tid in tracks:
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2
            si = self._side(cx, cy, self.in_line)
            so = self._side(cx, cy, self.out_line)
            s = self.st.get(tid)
            if s is None:
                self.st[tid] = {"if": si, "il": si, "of": so, "ol": so, "y0": cy, "y1": cy}
            else:
                s["il"] = si
                s["ol"] = so
                s["y1"] = cy

    def finalize(self, purged_ids: list):
        for tid in purged_ids:
            s = self.st.pop(tid, None)
            if not s:
                continue
            dy = s["y1"] - s["y0"]            # +면 near(아래)로, -면 far(위)로 이동
            if s["if"] != s["il"] and dy > 0:   # in_line 통과 + near 방향 → 유입
                self.count_in += 1
                self._delta_in += 1
            if s["of"] != s["ol"] and dy < 0:   # out_line 통과 + far 방향 → 유출
                self.count_out += 1
                self._delta_out += 1

    def pop_deltas(self):
        din, dout = self._delta_in, self._delta_out
        self._delta_in = self._delta_out = 0
        return din, dout

    def summary(self):
        return self.count_in, self.count_out


class VehicleFlowCounter:
    """
    차량 전용 OD(Origin-Destination) 카운터.

    Sprint 3.5 부터: 차량 ID 별로 처음 교차한 선(first)과 마지막으로 교차한 선(last)을
    기록한다. ID 가 사라질 때 (first, last) 가 다르면 flow[(first, last)] += 1,
    같거나 last 가 없으면 단일 통과로만 카운트. U-turn(같은 선 재교차) 은 무시.

    사거리 시나리오: 선 4개를 a/b/c/d 로 라벨링하면
      flow[("a","b")] = a에서 b로 빠진 차량 수
      flow[("a","c")] = a에서 c로 빠진 차량 수 ...
    교차로 OD 매트리스가 자연스럽게 나옴.

    backward-compat: 단일 통과(`count`, `pop_delta`) 도 유지하여
    기존 `crosswalk_vehicle_pass_total` 메트릭을 끊지 않음.
    """

    def __init__(self, labeled_lines: list):
        """
        labeled_lines: [(label, ((x1,y1),(x2,y2))), ...]
        """
        if len(labeled_lines) < 1:
            raise ValueError("labeled_lines 는 최소 1개 이상이어야 합니다.")
        self.lines: dict = {label: ln for label, ln in labeled_lines}

        self.prev_side: dict[int, dict[str, int]] = {}     # tid → {label: side}
        self.first_line: dict[int, str] = {}                # tid → 첫 교차 라벨
        self.last_line:  dict[int, str] = {}                # tid → 다른 라벨 중 마지막

        # 단일 통과 (방향 무관, backward compat)
        self.count = 0
        self._delta = 0

        # OD 매트리스 — (from, to) → 누적, (from, to) → 마지막 pop 후 증분
        self.flow_count: dict[tuple[str, str], int] = {}
        self._flow_delta: dict[tuple[str, str], int] = {}

    @staticmethod
    def _side(px, py, line) -> int:
        (lx1, ly1), (lx2, ly2) = line
        val = (lx2 - lx1) * (py - ly1) - (ly2 - ly1) * (px - lx1)
        return 1 if val >= 0 else -1

    def update(self, tracks: list) -> None:
        for x1, y1, x2, y2, score, tid in tracks:
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2
            curr = {label: self._side(cx, cy, ln) for label, ln in self.lines.items()}

            if tid in self.prev_side:
                prev = self.prev_side[tid]
                # 한 프레임에 2+선이 동시에 flip 하면 교차 '순서' 를 알 수 없어 OD 방향은
                # config 순서(근사)로 기록된다 — 저FPS/근접 선의 알려진 한계. 단, 차량을
                # 총계에서 누락시키지 않도록 first_line 은 반드시 설정한다 (count 보존).
                for label in self.lines:
                    if prev[label] != curr[label]:
                        # tid 가 label 선을 교차
                        if tid not in self.first_line:
                            self.first_line[tid] = label
                        elif label != self.first_line[tid]:
                            # 다른 라벨 선 교차 → last 갱신 (U-turn 은 무시됨)
                            self.last_line[tid] = label

            self.prev_side[tid] = curr

    def finalize(self, purged_ids: list) -> None:
        for tid in purged_ids:
            self.prev_side.pop(tid, None)
            f = self.first_line.pop(tid, None)
            l = self.last_line.pop(tid, None)

            if f is None:
                # 아예 어떤 선도 교차 안 함 — 미집계
                continue

            self.count += 1
            self._delta += 1

            if l is not None and l != f:
                key = (f, l)
                self.flow_count[key] = self.flow_count.get(key, 0) + 1
                self._flow_delta[key] = self._flow_delta.get(key, 0) + 1

    def pop_delta(self) -> int:
        """단일 통과 증분 (backward compat)."""
        d = self._delta
        self._delta = 0
        return d

    def pop_flow_deltas(self) -> dict[tuple[str, str], int]:
        """OD 별 증분 — recorder 에 전달 후 리셋."""
        d = self._flow_delta
        self._flow_delta = {}
        return d

    def summary(self) -> int:
        return self.count

    def flows(self) -> dict[tuple[str, str], int]:
        return dict(self.flow_count)


# backward-compat alias — Camera 가 기존 이름으로 import 하더라도 동작
VehiclePassCounter = VehicleFlowCounter
