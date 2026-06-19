"""
IoU 기반 SimpleTracker — 외부 라이브러리 없이 동작
"""


class SimpleTracker:
    def __init__(self, max_lost: int = 20, iou_thresh: float = 0.3):
        self.tracks: dict = {}
        self.next_id: int = 1
        self.max_lost   = max_lost
        self.iou_thresh = iou_thresh

    @staticmethod
    def _iou(a, b) -> float:
        x1 = max(a[0], b[0]); y1 = max(a[1], b[1])
        x2 = min(a[2], b[2]); y2 = min(a[3], b[3])
        inter = max(0, x2 - x1) * max(0, y2 - y1)
        union = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter
        return inter / union if union > 0 else 0.0

    def update(self, detections: list):
        """
        detections: [[x1,y1,x2,y2,score], ...]
        Returns (tracks, purged_ids)
          tracks: [[x1,y1,x2,y2,score,id], ...]
          purged_ids: 이번 프레임에 제거된 track ID 목록
        """
        if not detections:
            for t in self.tracks.values():
                t["lost"] += 1
            return [], self._purge()

        track_ids = list(self.tracks.keys())
        matched, used = {}, set()

        if track_ids:
            for di, det in enumerate(detections):
                best_iou, best_ti = 0.0, -1
                for ti, tid in enumerate(track_ids):
                    if ti in used:
                        continue
                    iou = self._iou(det[:4], self.tracks[tid]["bbox"])
                    if iou > best_iou:
                        best_iou, best_ti = iou, ti
                if best_iou >= self.iou_thresh:
                    tid = track_ids[best_ti]
                    matched[di] = tid
                    used.add(best_ti)
                    self.tracks[tid].update({"bbox": det[:4], "lost": 0})
            for ti, tid in enumerate(track_ids):
                if ti not in used:
                    self.tracks[tid]["lost"] += 1

        for di, det in enumerate(detections):
            if di not in matched:
                matched[di] = self.next_id
                self.tracks[self.next_id] = {"bbox": det[:4], "lost": 0}
                self.next_id += 1

        purged = self._purge()
        tracks = [detections[di] + [matched[di]] for di in range(len(detections)) if di in matched]
        return tracks, purged

    def _purge(self) -> list:
        purged = [t for t, v in self.tracks.items() if v["lost"] > self.max_lost]
        for tid in purged:
            del self.tracks[tid]
        return purged
