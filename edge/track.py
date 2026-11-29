"""ByteTrack (roboflow/trackers, Apache-2.0). IDs are session-scoped: a new tracker is created
for every session, so no person ID ever survives across sessions or days (PROMPT §1.3)."""
from __future__ import annotations

import supervision as sv
from trackers import ByteTrackTracker


class SessionTracker:
    def __init__(self, fps: float, buffer_s: float = 2.0):
        self.fps, self.buffer_s = fps, buffer_s   # buffer: how long a track survives occlusion (doorway crowding)
        self.new_session()

    def new_session(self):
        self._t = ByteTrackTracker(frame_rate=self.fps, lost_track_buffer=max(1, int(self.fps * self.buffer_s)),
                                   track_activation_threshold=0.4, high_conf_det_threshold=0.5)

    def update(self, det: sv.Detections) -> sv.Detections:
        return self._t.update(det)
