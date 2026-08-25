"""
MontageTimeline — wielocieżkowy timeline z waveformem na clipach.

Pro Tools-style Smart Tool:
  Góra clipu (1/3)   = Selector (zaznaczanie regionu)
  Dół clipu (2/3)    = Grabber (przesuwanie)
  Krawędź clipu      = Trim (resize)
  Rogi clipu         = Fade handle (drag to resize fade)

Skróty klawiszowe (Pro Tools-style):
  D            - Toggle fade in
  G            - Toggle fade out
  Shift+D/G    - Cykl fade curve (standard→linear→equal_power→s_curve)
  F            - Crossfade między clipami
  
  X            - Wytnij (cut)
  C            - Kopiuj
  V            - Wklej na playhead
  Ctrl+D       - Duplikuj
  
  Cmd+Z        - Cofnij (Undo)
  Cmd+Shift+Z  - Ponów (Redo)
  
  ,            - Nudge lewo (10ms)
  .            - Nudge prawo (10ms)
  
  Delete/Back  - Usuń clip
  A            - Trim left to playhead
"""

import math
import numpy as np
from copy import deepcopy
from pathlib import Path
from typing import Optional, List, Tuple

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QScrollArea,
                                QSizePolicy, QMenu, QInputDialog, QMessageBox)
from PySide6.QtCore import Qt, Signal, QRect, QRectF, QPointF, QTimer
from PySide6.QtGui import (QPainter, QPen, QColor, QBrush, QFont, QFontMetrics,
                            QLinearGradient, QMouseEvent, QWheelEvent, QPainterPath,
                            QCursor, QAction, QKeySequence)

from src.core.montage_project import MontageProject, MontageTrack, MontageClip, MontageMarker, FadeInfo, TRACK_COLORS


# ─── Undo System ─────────────────────────────────────────────────

class UndoManager:
    """Simple undo/redo for timeline operations"""
    def __init__(self, max_history: int = 50):
        self._undo_stack: List[dict] = []
        self._redo_stack: List[dict] = []
        self._max = max_history

    def save_state(self, project: MontageProject, description: str = ""):
        """Snapshot current project state before a destructive operation"""
        from dataclasses import asdict
        state = {
            'description': description,
            'tracks': []
        }
        for track in project.tracks:
            track_data = {
                'id': track.id, 'name': track.name,
                'muted': track.muted, 'solo': track.solo,
                'height': track.height, 'color_index': track.color_index,
                'clips': []
            }
            for clip in track.clips:
                clip_data = {
                    'id': clip.id, 'file_path': clip.file_path, 'name': clip.name,
                    'timeline_position': clip.timeline_position,
                    'source_in': clip.source_in, 'source_out': clip.source_out,
                    'duration': clip.duration, 'color_index': clip.color_index,
                    'muted': clip.muted, 'volume': clip.volume,
                    'fade_in': {'enabled': clip.fade_in.enabled, 'length': clip.fade_in.length, 'curve': clip.fade_in.curve},
                    'fade_out': {'enabled': clip.fade_out.enabled, 'length': clip.fade_out.length, 'curve': clip.fade_out.curve},
                }
                track_data['clips'].append(clip_data)
            state['tracks'].append(track_data)
        self._undo_stack.append(state)
        if len(self._undo_stack) > self._max:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self, project: MontageProject) -> bool:
        """Restore previous state. Returns True if undo was performed."""
        if not self._undo_stack:
            return False
        # Save current state for redo
        redo_state = self._capture_state(project)
        self._redo_stack.append(redo_state)
        # Pop and restore
        state = self._undo_stack.pop()
        self._restore_state(project, state)
        return True

    def redo(self, project: MontageProject) -> bool:
        if not self._redo_stack:
            return False
        undo_state = self._capture_state(project)
        self._undo_stack.append(undo_state)
        state = self._redo_stack.pop()
        self._restore_state(project, state)
        return True

    def _capture_state(self, project: MontageProject) -> dict:
        state = {'description': '', 'tracks': []}
        for track in project.tracks:
            td = {'id': track.id, 'name': track.name, 'muted': track.muted,
                  'solo': track.solo, 'height': track.height, 'color_index': track.color_index, 'clips': []}
            for clip in track.clips:
                td['clips'].append({
                    'id': clip.id, 'file_path': clip.file_path, 'name': clip.name,
                    'timeline_position': clip.timeline_position,
                    'source_in': clip.source_in, 'source_out': clip.source_out,
                    'duration': clip.duration, 'color_index': clip.color_index,
                    'muted': clip.muted, 'volume': clip.volume,
                    'fade_in': {'enabled': clip.fade_in.enabled, 'length': clip.fade_in.length, 'curve': clip.fade_in.curve},
                    'fade_out': {'enabled': clip.fade_out.enabled, 'length': clip.fade_out.length, 'curve': clip.fade_out.curve},
                })
            state['tracks'].append(td)
        return state

    def _restore_state(self, project: MontageProject, state: dict):
        project.tracks.clear()
        for td in state['tracks']:
            track = MontageTrack(
                id=td['id'], name=td['name'], muted=td['muted'],
                solo=td['solo'], height=td['height'], color_index=td['color_index'],
            )
            for cd in td['clips']:
                clip = MontageClip(
                    id=cd['id'], file_path=cd['file_path'], name=cd['name'],
                    timeline_position=cd['timeline_position'],
                    source_in=cd['source_in'], source_out=cd['source_out'],
                    duration=cd['duration'], color_index=cd['color_index'],
                    muted=cd['muted'], volume=cd['volume'],
                    fade_in=FadeInfo(**cd['fade_in']),
                    fade_out=FadeInfo(**cd['fade_out']),
                )
                track.clips.append(clip)
            project.tracks.append(track)
        project.tracks_changed.emit()

    @property
    def can_undo(self) -> bool:
        return len(self._undo_stack) > 0

    @property
    def can_redo(self) -> bool:
        return len(self._redo_stack) > 0


RULER_HEIGHT = 30
TRACK_HEADER_WIDTH = 120
TRACK_DEFAULT_HEIGHT = 70
ADD_TRACK_BTN_HEIGHT = 24
MARKER_TRIANGLE_SIZE = 10
PLAYHEAD_COLOR = QColor("#ff4444")
SNAP_THRESHOLD_PX = 8
CLIP_EDGE_GRAB_PX = 6
FADE_HANDLE_SIZE = 8       # px size of fade drag handles
SMART_TOOL_SPLIT = 0.4     # top 40% = selector, bottom 60% = grabber
VIDEO_STRIP_HEIGHT = 14


class MontageTimelineWidget(QWidget):
    playhead_moved = Signal(float)
    clip_selected = Signal(str, str)
    track_selected = Signal(str)
    marker_clicked = Signal(object)
    clip_dropped = Signal(str, float)
    request_add_track = Signal()

    def __init__(self, project: MontageProject, parent=None):
        super().__init__(parent)
        self.project = project
        self.setMinimumHeight(200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAcceptDrops(True)

        self.pixels_per_second = 50.0
        self.scroll_x = 0.0
        self.min_pps = 0.5  # Bardziej oddalony widok
        self.max_pps = 2000.0  # Większy zoom

        self._dragging_playhead = False
        self._dragging_clip: Optional[Tuple[str, str]] = None
        self._drag_offset: float = 0.0
        self._resizing_clip: Optional[Tuple[str, str, str]] = None
        self._dragging_fade: Optional[Tuple[str, str, str]] = None  # (track_id, clip_id, "fade_in"|"fade_out")
        self._selecting_range = False
        self._selection_start_time: float = 0.0
        self._selection_end_time: float = 0.0
        self._selection_track_id: Optional[str] = None
        self._mouse_pos = QPointF()
        self._selected_track_id: Optional[str] = None
        self._selected_clip_id: Optional[str] = None
        
        # Multi-select via box drag (jak na pulpicie)
        self._box_selecting = False
        self._box_start_pos = QPointF()
        self._selected_clips: set = set()  # Set of (track_id, clip_id) tuples

        # Clip waveform cache: clip_id -> numpy array
        self._clip_waveforms: dict = {}
        
        # Clipboard for copy/paste
        self._clipboard_clip: Optional[MontageClip] = None
        
        # Nudge amount in seconds
        self._nudge_amount: float = 0.01  # 10ms by default
        
        # Undo system
        self._undo_mgr = UndoManager()

        self.project.tracks_changed.connect(self.update)
        self.project.playhead_changed.connect(self._on_playhead_changed)
        self.project.markers_loaded.connect(self.update)
        
        # Print keyboard shortcuts on init
        print("⌨️  Montage Timeline Shortcuts:")
        print("   D = Fade In | G = Fade Out | F = Crossfade")
        print("   X = Cut | C = Copy | V = Paste | Ctrl+D = Duplicate")
        print("   Cmd+Z = Undo | Cmd+Shift+Z = Redo")
        print("   , = Nudge ← | . = Nudge →")
        print("   Smart Tool: top=selector, bottom=grabber, corners=fade handle")

    def _time_to_x(self, seconds: float) -> float:
        return TRACK_HEADER_WIDTH + (seconds - self.scroll_x) * self.pixels_per_second

    def _x_to_time(self, x: float) -> float:
        return self.scroll_x + (x - TRACK_HEADER_WIDTH) / self.pixels_per_second

    def _track_y_offset(self, track_index: int) -> int:
        y = RULER_HEIGHT
        for i, track in enumerate(self.project.tracks):
            if i == track_index:
                return y
            y += track.height
        return y

    def _total_tracks_height(self) -> int:
        return sum(t.height for t in self.project.tracks)

    def _track_at_y(self, y: int) -> Optional[Tuple[int, MontageTrack]]:
        current_y = RULER_HEIGHT
        for i, track in enumerate(self.project.tracks):
            if current_y <= y < current_y + track.height:
                return i, track
            current_y += track.height
        return None

    def _clip_rect(self, track_index: int, clip: MontageClip) -> QRectF:
        x = self._time_to_x(clip.timeline_position)
        w = clip.duration * self.pixels_per_second
        y = self._track_y_offset(track_index) + 2
        h = self.project.tracks[track_index].height - 4
        return QRectF(x, y, w, h)

    def _get_clip_waveform(self, clip: MontageClip):
        """Load and cache waveform data for a clip — signed data like main window"""
        if clip.id in self._clip_waveforms:
            return self._clip_waveforms[clip.id]
        try:
            import soundfile as sf
            
            file_info = sf.info(clip.file_path)
            
            # Read entire file or trimmed section
            start_sample = int(clip.source_in * file_info.samplerate)
            if clip.source_out > 0 and clip.source_out < file_info.duration:
                stop_sample = int(clip.source_out * file_info.samplerate)
            else:
                stop_sample = None
            
            data, sr = sf.read(clip.file_path, dtype='float32',
                              start=start_sample,
                              stop=stop_sample)
            
            if len(data) == 0:
                return None
            
            # Convert to mono if stereo
            if len(data.shape) > 1:
                mono = np.mean(data, axis=1)
            else:
                mono = data
            
            # Keep signed data — downsample with stride like main window (4000 points)
            target = min(4000, len(mono))
            downsample_factor = max(1, len(mono) // target)
            wf = mono[::downsample_factor]
            
            # Normalize keeping sign
            max_val = np.max(np.abs(wf))
            if max_val > 0:
                wf = wf / max_val * 0.95
            
            self._clip_waveforms[clip.id] = wf
            return wf
        except Exception as e:
            print(f"❌ Waveform error for {clip.name}: {e}")
            return None

    # ─── Paint ──────────────────────────────────────────────────

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        painter.fillRect(0, 0, w, h, QColor("#1e1e1e"))

        self._draw_ruler(painter, w)
        self._draw_video_range(painter, w)
        self._draw_grid(painter, w, h)  # Siatka na całym timeline
        self._draw_markers(painter, w, h)
        self._draw_tracks(painter, w, h)
        self._draw_selection_range(painter, h)
        self._draw_box_selection(painter)  # Box select prostokąt
        self._draw_add_track_button(painter, w)
        self._draw_playhead(painter, h)
        painter.end()

    def _draw_selection_range(self, painter, height):
        """Draw selection highlight (selector tool range)"""
        t1 = min(self._selection_start_time, self._selection_end_time)
        t2 = max(self._selection_start_time, self._selection_end_time)
        if abs(t2 - t1) < 0.001:
            return
        x1 = self._time_to_x(t1)
        x2 = self._time_to_x(t2)
        if x2 < TRACK_HEADER_WIDTH or x1 > self.width():
            return
        x1 = max(x1, TRACK_HEADER_WIDTH)
        rect = QRectF(x1, RULER_HEIGHT, x2 - x1, height - RULER_HEIGHT)
        painter.fillRect(rect, QColor(100, 150, 255, 40))
        painter.setPen(QPen(QColor(100, 150, 255, 150), 1))
        painter.drawRect(rect)

    def _draw_box_selection(self, painter):
        """Draw box selection rectangle (multi-select jak na pulpicie)"""
        if not self._box_selecting:
            return
        x1 = min(self._box_start_pos.x(), self._mouse_pos.x())
        y1 = min(self._box_start_pos.y(), self._mouse_pos.y())
        x2 = max(self._box_start_pos.x(), self._mouse_pos.x())
        y2 = max(self._box_start_pos.y(), self._mouse_pos.y())
        rect = QRectF(x1, y1, x2 - x1, y2 - y1)
        # Semi-transparent blue box
        painter.fillRect(rect, QColor(100, 150, 255, 30))
        painter.setPen(QPen(QColor(100, 180, 255, 200), 2, Qt.PenStyle.DashLine))
        painter.drawRect(rect)

    def _draw_grid(self, painter, width, height):
        """Draw vertical grid lines across timeline tracks"""
        visible_start = self.scroll_x
        visible_end = self.scroll_x + (width - TRACK_HEADER_WIDTH) / self.pixels_per_second
        interval = self._calculate_grid_interval()
        start_mark = int(visible_start / interval) * interval
        t = start_mark
        
        painter.setPen(QPen(QColor("#2a2a2a"), 1))  # Ciemne linie siatki
        while t <= visible_end + interval:
            x = self._time_to_x(t)
            if x >= TRACK_HEADER_WIDTH:
                painter.drawLine(int(x), RULER_HEIGHT, int(x), height)
            t += interval

    def _draw_ruler(self, painter, width):
        painter.fillRect(0, 0, width, RULER_HEIGHT, QColor("#2a2a2a"))
        painter.fillRect(0, 0, TRACK_HEADER_WIDTH, RULER_HEIGHT, QColor("#333333"))

        visible_start = self.scroll_x
        visible_end = self.scroll_x + (width - TRACK_HEADER_WIDTH) / self.pixels_per_second
        interval = self._calculate_grid_interval()
        start_mark = int(visible_start / interval) * interval
        t = start_mark
        painter.setFont(QFont("Menlo", 8))
        while t <= visible_end + interval:
            x = self._time_to_x(t)
            if x >= TRACK_HEADER_WIDTH:
                painter.setPen(QPen(QColor("#555"), 1))
                painter.drawLine(int(x), RULER_HEIGHT - 10, int(x), RULER_HEIGHT)
                # Time label: M:SS format
                mins = int(t // 60)
                secs = int(t % 60)
                label = f"{mins}:{secs:02d}"
                painter.setPen(QColor("#aaa"))
                painter.drawText(int(x) + 3, 2, 60, RULER_HEIGHT - 4,
                                 Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
                painter.setPen(QPen(QColor("#3a3a3a"), 1))
                for s in range(1, 4):
                    sx = self._time_to_x(t + s * interval / 4)
                    if TRACK_HEADER_WIDTH <= sx <= width:
                        painter.drawLine(int(sx), RULER_HEIGHT - 5, int(sx), RULER_HEIGHT)
            t += interval
        painter.setPen(QPen(QColor("#555"), 1))
        painter.drawLine(0, RULER_HEIGHT - 1, width, RULER_HEIGHT - 1)

    def _calculate_grid_interval(self) -> float:
        target_px = 120
        raw = target_px / self.pixels_per_second
        for v in [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600]:
            if v >= raw:
                return v
        return 600

    def _draw_markers(self, painter, width, height):
        """Draw markers with BIG visible labels"""
        for marker in self.project.markers:
            x = self._time_to_x(marker.start_seconds)
            if x < TRACK_HEADER_WIDTH or x > width:
                continue
            color = QColor(TRACK_COLORS[marker.color_index % len(TRACK_COLORS)])
            color.setAlpha(220)

            # Triangle
            painter.setBrush(QBrush(color))
            painter.setPen(Qt.PenStyle.NoPen)
            path = QPainterPath()
            path.moveTo(x - MARKER_TRIANGLE_SIZE / 2, 0)
            path.lineTo(x + MARKER_TRIANGLE_SIZE / 2, 0)
            path.lineTo(x, MARKER_TRIANGLE_SIZE)
            path.closeSubpath()
            painter.drawPath(path)

            # Dashed line
            pen = QPen(color, 1, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawLine(int(x), MARKER_TRIANGLE_SIZE, int(x), height)

            # BIG marker name label
            painter.setPen(color)
            painter.setFont(QFont("Helvetica Neue", 13, QFont.Weight.Bold))
            name = marker.name[:25]
            painter.drawText(int(x) + 4, 0, 200, MARKER_TRIANGLE_SIZE + 18,
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, name)

    def _draw_video_range(self, painter, width):
        """Draw a visible bar showing where the session video lives on the timeline."""
        if not self.project.video_path or self.project.video_duration <= 0:
            return

        x1 = self._time_to_x(self.project.video_start)
        x2 = self._time_to_x(self.project.video_end)
        if x2 < TRACK_HEADER_WIDTH or x1 > width:
            return

        x1 = max(x1, TRACK_HEADER_WIDTH)
        rect = QRectF(x1, 6, max(6.0, x2 - x1), VIDEO_STRIP_HEIGHT)

        painter.save()
        gradient = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.top())
        gradient.setColorAt(0.0, QColor("#7a4d12"))
        gradient.setColorAt(1.0, QColor("#d08b2d"))
        painter.setBrush(QBrush(gradient))
        painter.setPen(QPen(QColor("#f7c46b"), 1))
        painter.drawRoundedRect(rect, 4, 4)

        painter.setPen(QColor("#f2d59a"))
        painter.setFont(QFont("Helvetica Neue", 8, QFont.Weight.Bold))
        painter.drawText(8, 0, TRACK_HEADER_WIDTH - 16, RULER_HEIGHT,
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "VIDEO")

        if rect.width() > 90:
            label = f"{Path(self.project.video_path).stem} • {self.project.seconds_to_timecode(self.project.video_start)}"
            label_rect = rect.adjusted(6, 0, -6, 0)
            painter.setPen(QColor("#1a1408"))
            painter.drawText(label_rect.adjusted(1, 1, 1, 1),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                             QFontMetrics(painter.font()).elidedText(label, Qt.TextElideMode.ElideRight, int(label_rect.width())))
            painter.setPen(QColor("#fff3d0"))
            painter.drawText(label_rect,
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                             QFontMetrics(painter.font()).elidedText(label, Qt.TextElideMode.ElideRight, int(label_rect.width())))
        painter.restore()

    def _draw_tracks(self, painter, width, height):
        y = RULER_HEIGHT
        for i, track in enumerate(self.project.tracks):
            th = track.height
            track_color = QColor(TRACK_COLORS[track.color_index % len(TRACK_COLORS)])

            # Header
            header_bg = QColor("#3a3a3a") if track.id == self._selected_track_id else QColor("#2d2d2d")
            painter.fillRect(0, y, TRACK_HEADER_WIDTH, th, header_bg)
            painter.setPen(track_color)
            painter.setFont(QFont("Helvetica Neue", 10, QFont.Weight.Bold))
            painter.drawText(8, y + 4, TRACK_HEADER_WIDTH - 16, 20,
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, track.name)

            # M/S buttons
            mute_color = QColor("#e24a4a") if track.muted else QColor("#666")
            solo_color = QColor("#e2c94a") if track.solo else QColor("#666")
            painter.setFont(QFont("Helvetica Neue", 8, QFont.Weight.Bold))
            painter.setPen(mute_color)
            painter.drawText(8, y + th - 20, 15, 15, Qt.AlignmentFlag.AlignCenter, "M")
            painter.setPen(solo_color)
            painter.drawText(25, y + th - 20, 15, 15, Qt.AlignmentFlag.AlignCenter, "S")

            # Track number
            painter.setPen(QColor("#555"))
            painter.setFont(QFont("Menlo", 8))
            painter.drawText(8, y, TRACK_HEADER_WIDTH - 16, th,
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, f"{i+1}")

            # Track background
            track_bg = QColor("#252525") if i % 2 == 0 else QColor("#222222")
            painter.fillRect(TRACK_HEADER_WIDTH, y, width - TRACK_HEADER_WIDTH, th, track_bg)

            # Clips with waveforms
            for clip in track.clips:
                self._draw_clip(painter, i, track, clip, y, th)

            # Separator
            painter.setPen(QPen(QColor("#3a3a3a"), 1))
            painter.drawLine(0, y + th - 1, width, y + th - 1)
            y += th

        # Empty area
        if y < height:
            painter.fillRect(0, y + ADD_TRACK_BTN_HEIGHT, width, height - y - ADD_TRACK_BTN_HEIGHT, QColor("#1a1a1a"))
            painter.fillRect(0, y + ADD_TRACK_BTN_HEIGHT, TRACK_HEADER_WIDTH, height - y - ADD_TRACK_BTN_HEIGHT, QColor("#252525"))

        # Header separator
        painter.setPen(QPen(QColor("#444"), 1))
        painter.drawLine(TRACK_HEADER_WIDTH - 1, 0, TRACK_HEADER_WIDTH - 1, height)

    def _draw_add_track_button(self, painter, width):
        """Draw + button below last track"""
        y = RULER_HEIGHT + self._total_tracks_height()
        btn_rect = QRectF(0, y, TRACK_HEADER_WIDTH, ADD_TRACK_BTN_HEIGHT)
        painter.fillRect(btn_rect, QColor("#2a2a2a"))
        painter.setPen(QColor("#888"))
        painter.setFont(QFont("Helvetica Neue", 11))
        painter.drawText(btn_rect, Qt.AlignmentFlag.AlignCenter, "＋ Dodaj ścieżkę")
        painter.setPen(QPen(QColor("#3a3a3a"), 1))
        painter.drawLine(0, y + ADD_TRACK_BTN_HEIGHT - 1, TRACK_HEADER_WIDTH, y + ADD_TRACK_BTN_HEIGHT - 1)

    def _draw_clip(self, painter, track_idx, track, clip, track_y, track_h):
        rect = self._clip_rect(track_idx, clip)
        if rect.right() < TRACK_HEADER_WIDTH or rect.left() > self.width():
            return

        color = QColor(TRACK_COLORS[clip.color_index % len(TRACK_COLORS)])
        is_selected = (clip.id == self._selected_clip_id) or ((track.id, clip.id) in self._selected_clips)

        # Clip painter to prevent waveform bleeding outside clip rect AND track header
        painter.save()
        # Ensure clipping starts at track header boundary and doesn't exceed clip bounds
        visible_left = max(rect.left(), TRACK_HEADER_WIDTH)
        visible_right = rect.right()
        visible_width = max(0, visible_right - visible_left)
        clip_rect_safe = QRectF(visible_left, rect.top(), visible_width, rect.height())
        painter.setClipRect(clip_rect_safe)

        # Dark background
        painter.fillRect(rect, QColor("#111111"))

        # Waveform — vertical lines per pixel like main window
        wf = self._get_clip_waveform(clip)
        if wf is not None and len(wf) > 0:
            clip_w = rect.width()
            clip_h = rect.height()
            center_y = rect.y() + clip_h / 2
            num_samples = len(wf)
            samples_per_pixel = num_samples / max(1, clip_w)

            for x in range(int(clip_w)):
                px = rect.x() + x
                start_idx = int(x * samples_per_pixel)
                end_idx = int((x + 1) * samples_per_pixel)
                end_idx = min(end_idx, num_samples)
                if start_idx >= num_samples:
                    break
                segment = wf[start_idx:end_idx]
                if len(segment) > 0:
                    min_val = float(np.min(segment))
                    max_val = float(np.max(segment))

                    top_y = center_y - max_val * (clip_h * 0.42)
                    bot_y = center_y - min_val * (clip_h * 0.42)

                    # Color based on amplitude
                    intensity = min(1.0, max(abs(max_val), abs(min_val)) * 1.5)
                    if is_selected:
                        r = int(50 + intensity * 200)
                        g = int(220)
                        b = int(50 + intensity * 50)
                        wf_pen = QColor(r, g, b)  # Green tones
                    else:
                        r = int(80)
                        g = int(150 + intensity * 105)
                        b = int(200 + intensity * 55)
                        wf_pen = QColor(r, g, b)  # Blue-cyan tones

                    painter.setPen(QPen(wf_pen, 1))
                    painter.drawLine(int(px), int(top_y), int(px), int(bot_y))

        # Border
        border_color = QColor("#ffffff") if is_selected else color.lighter(130)
        border_width = 2 if is_selected else 1
        painter.setPen(QPen(border_color, border_width))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)

        # Name — top-left with shadow so it doesn't obscure waveform
        painter.setFont(QFont("Helvetica Neue", 9, QFont.Weight.Bold))
        name_rect = rect.adjusted(4, 2, -4, 0)
        name_rect.setHeight(16)
        if name_rect.width() > 20:
            fm = QFontMetrics(painter.font())
            elided = fm.elidedText(clip.name, Qt.TextElideMode.ElideRight, int(name_rect.width()))
            # Text shadow
            painter.setPen(QColor(0, 0, 0, 180))
            painter.drawText(name_rect.adjusted(1, 1, 1, 1), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, elided)
            # Text
            painter.setPen(QColor("#ffffff"))
            painter.drawText(name_rect, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, elided)

        # Duration — top-right
        if rect.width() > 80:
            painter.setFont(QFont("Menlo", 7))
            dur_rect = rect.adjusted(4, 2, -4, 0)
            dur_rect.setHeight(14)
            painter.setPen(QColor(0, 0, 0, 180))
            painter.drawText(dur_rect.adjusted(1, 1, 1, 1), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight, f"{clip.duration:.1f}s")
            painter.setPen(QColor("#aaaaaa"))
            painter.drawText(dur_rect, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight, f"{clip.duration:.1f}s")

        painter.restore()  # Remove clip rect

        if clip.muted or track.muted:
            painter.fillRect(rect, QColor(0, 0, 0, 100))
            painter.setPen(QColor("#888"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "MUTED")
        
        # ─── Draw Fade Curves ───
        self._draw_fade_overlay(painter, rect, clip)

    def _draw_fade_overlay(self, painter, rect: QRectF, clip: MontageClip):
        """Draw fade in/out curves as overlay on clip"""
        painter.save()
        painter.setClipRect(rect)
        
        # Fade In — draws from silence on left to full volume on right
        if clip.fade_in.enabled and clip.fade_in.length > 0:
            fade_width_px = clip.fade_in.length * self.pixels_per_second
            if fade_width_px > 2:  # Only draw if visible
                path = QPainterPath()
                # Start at top-right of fade region (full volume)
                fade_end_x = rect.left() + fade_width_px
                path.moveTo(fade_end_x, rect.top())
                
                # Generate curve: going from right (t=1, full) to left (t=0, silence)
                steps = min(int(fade_width_px), 100)
                for i in range(steps + 1):
                    t = i / steps  # 0 to 1 (left to right)
                    curve_val = self._fade_curve_value(t, clip.fade_in.curve)
                    x = rect.left() + t * fade_width_px
                    # curve_val=0 at left (silence) → top; curve_val=1 at right (full) → also top
                    y = rect.top() + (1.0 - curve_val) * rect.height()
                    path.lineTo(x, y)
                
                # Close: bottom-left → bottom to right → back to start
                path.lineTo(rect.left(), rect.bottom())
                path.lineTo(fade_end_x, rect.bottom())
                path.closeSubpath()
                
                # Dark overlay = area being faded in
                painter.setBrush(QBrush(QColor(0, 0, 0, 80)))
                painter.setPen(QPen(QColor(100, 255, 100, 200), 1.5))
                painter.drawPath(path)
        
        # Fade Out — draws from full volume on left to silence on right
        if clip.fade_out.enabled and clip.fade_out.length > 0:
            fade_width_px = clip.fade_out.length * self.pixels_per_second
            if fade_width_px > 2:
                fade_start_x = rect.right() - fade_width_px
                
                path = QPainterPath()
                # Start from top-left of fade region (full volume)
                path.moveTo(fade_start_x, rect.top())
                
                steps = min(int(fade_width_px), 100)
                for i in range(steps + 1):
                    t = i / steps  # 0 to 1 (left to right within fade region)
                    # At t=0 volume=1 (full), at t=1 volume=0 (silence)
                    curve_val = self._fade_curve_value(1.0 - t, clip.fade_out.curve)
                    px = fade_start_x + t * fade_width_px
                    py = rect.top() + (1.0 - curve_val) * rect.height()
                    path.lineTo(px, py)
                
                # Close: bottom-right → bottom-left → back to start
                path.lineTo(rect.right(), rect.bottom())
                path.lineTo(fade_start_x, rect.bottom())
                path.closeSubpath()
                
                # Dark overlay = area being faded out
                painter.setBrush(QBrush(QColor(0, 0, 0, 80)))
                painter.setPen(QPen(QColor(255, 130, 80, 200), 1.5))
                painter.drawPath(path)
        
        # ─── Fade Handles (drag targets) ───
        if clip.fade_in.enabled and clip.fade_in.length > 0:
            hx = rect.left() + clip.fade_in.length * self.pixels_per_second
            handle_rect = QRectF(hx - FADE_HANDLE_SIZE/2, rect.top(), FADE_HANDLE_SIZE, FADE_HANDLE_SIZE)
            painter.setBrush(QBrush(QColor(100, 255, 100, 200)))
            painter.setPen(QPen(QColor(255, 255, 255, 150), 1))
            painter.drawEllipse(handle_rect)
        
        if clip.fade_out.enabled and clip.fade_out.length > 0:
            hx = rect.right() - clip.fade_out.length * self.pixels_per_second
            handle_rect = QRectF(hx - FADE_HANDLE_SIZE/2, rect.top(), FADE_HANDLE_SIZE, FADE_HANDLE_SIZE)
            painter.setBrush(QBrush(QColor(255, 130, 80, 200)))
            painter.setPen(QPen(QColor(255, 255, 255, 150), 1))
            painter.drawEllipse(handle_rect)
        
        painter.restore()

    def _fade_curve_value(self, t: float, curve_type: str) -> float:
        """Calculate fade curve value at position t (0 to 1)
        Returns gain/amplitude value (0 to 1)
        
        Curves based on Pro Tools fade shapes
        """
        import math
        
        if curve_type == "linear":
            return t
        elif curve_type == "equal_power":
            # Equal power: sqrt-based curve (constant energy)
            return math.sqrt(t)
        elif curve_type == "s_curve":
            # S-curve: smooth acceleration/deceleration
            return 0.5 * (1 - math.cos(t * math.pi))
        else:  # "standard" default
            # Standard: slight S-curve (most common in Pro Tools)
            return t * t * (3 - 2 * t)  # Smoothstep

    def _draw_playhead(self, painter, height):
        x = self._time_to_x(self.project.playhead_position)
        if x < TRACK_HEADER_WIDTH:
            return
        painter.setPen(QPen(PLAYHEAD_COLOR, 2))
        painter.drawLine(int(x), 0, int(x), height)
        painter.setBrush(QBrush(PLAYHEAD_COLOR))
        painter.setPen(Qt.PenStyle.NoPen)
        path = QPainterPath()
        path.moveTo(x - 6, 0)
        path.lineTo(x + 6, 0)
        path.lineTo(x, 10)
        path.closeSubpath()
        painter.drawPath(path)

    def _move_playhead(self, time_pos: float):
        new_pos = max(0.0, time_pos)
        self.project.set_playhead(new_pos)
        self.playhead_moved.emit(self.project.playhead_position)

    # ─── Mouse ──────────────────────────────────────────────────

    def mousePressEvent(self, event: QMouseEvent):
        pos = event.position()
        x, y = pos.x(), pos.y()
        time_pos = self._x_to_time(x)

        if event.button() == Qt.MouseButton.LeftButton:
            # Click add track button
            add_btn_y = RULER_HEIGHT + self._total_tracks_height()
            if x < TRACK_HEADER_WIDTH and add_btn_y <= y < add_btn_y + ADD_TRACK_BTN_HEIGHT:
                self.request_add_track.emit()
                return

            if y < RULER_HEIGHT and x >= TRACK_HEADER_WIDTH:
                self._dragging_playhead = True
                self._move_playhead(time_pos)
                self.update()
                return

            if x < TRACK_HEADER_WIDTH:
                result = self._track_at_y(int(y))
                if result:
                    idx, track = result
                    self._selected_track_id = track.id
                    self.track_selected.emit(track.id)
                    rel_y = y - self._track_y_offset(idx)
                    if rel_y > track.height - 22:
                        if 8 <= x <= 23:
                            track.muted = not track.muted
                        elif 25 <= x <= 40:
                            track.solo = not track.solo
                    self.update()
                return

            hit = self._hit_test_clip_smart(x, y)
            if hit:
                track_idx, track, clip, zone = hit
                
                # Multi-select: Shift+click adds/removes from selection
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    clip_key = (track.id, clip.id)
                    if clip_key in self._selected_clips:
                        self._selected_clips.remove(clip_key)
                    else:
                        self._selected_clips.add(clip_key)
                    self.update()
                    return
                
                # Normal single select
                self._selected_clips.clear()
                self._selected_track_id = track.id
                self._selected_clip_id = clip.id
                self.clip_selected.emit(track.id, clip.id)
                self.track_selected.emit(track.id)
                self._move_playhead(time_pos)
                
                if zone == "edge_left" or zone == "edge_right":
                    # Trim edges — save undo first
                    self._undo_mgr.save_state(self.project, "Trim clip")
                    self._resizing_clip = (track.id, clip.id, "left" if zone == "edge_left" else "right")
                elif zone == "fade_in_handle":
                    # Drag fade in handle
                    self._undo_mgr.save_state(self.project, "Resize fade in")
                    self._dragging_fade = (track.id, clip.id, "fade_in")
                elif zone == "fade_out_handle":
                    # Drag fade out handle
                    self._undo_mgr.save_state(self.project, "Resize fade out")
                    self._dragging_fade = (track.id, clip.id, "fade_out")
                elif zone == "selector":
                    # Top half: selector tool — start range selection
                    self._selecting_range = True
                    self._selection_start_time = time_pos
                    self._selection_end_time = time_pos
                    self._selection_track_id = track.id
                elif zone == "grabber":
                    # Bottom half: grabber — move clip
                    self._undo_mgr.save_state(self.project, "Move clip")
                    self._dragging_clip = (track.id, clip.id)
                    self._drag_offset = time_pos - clip.timeline_position
                self.update()
                return

            if x >= TRACK_HEADER_WIDTH:
                result = self._track_at_y(int(y))
                if result:
                    self._selected_track_id = result[1].id
                    self.track_selected.emit(result[1].id)
                self._selected_clip_id = None
                self._move_playhead(time_pos)
                
                # Start box selection w pustej przestrzeni
                if not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self._selected_clips.clear()  # Clear multi-select unless Shift held
                self._box_selecting = True
                self._box_start_pos = QPointF(x, y)
                self.update()
                return

        elif event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event, x, y)

    def mouseMoveEvent(self, event: QMouseEvent):
        pos = event.position()
        x, y = pos.x(), pos.y()
        self._mouse_pos = QPointF(x, y)  # Track dla box selection
        time_pos = self._x_to_time(x)

        if self._box_selecting:
            # Update multi-select podczas drag
            self._update_box_selection()
            self.update()
            return

        if self._dragging_playhead:
            self._move_playhead(time_pos)
            self.update()
            return

        if self._dragging_clip:
            track_id, clip_id = self._dragging_clip
            new_pos = max(0, time_pos - self._drag_offset)
            new_pos = self._snap_to_markers(new_pos)
            
            # *** Check if we should move clip to a different track ***
            track_result = self._track_at_y(int(y))
            if track_result and track_result[1].id != track_id:
                # Move to different track
                old_track = self.project.get_track(track_id)
                new_track = track_result[1]
                if old_track and new_track:
                    # Find and remove clip from old track
                    clip_to_move = None
                    for clip in old_track.clips:
                        if clip.id == clip_id:
                            clip_to_move = clip
                            break
                    if clip_to_move:
                        old_track.remove_clip(clip_id)
                        clip_to_move.timeline_position = new_pos
                        new_track.add_clip(clip_to_move)
                        # Update dragging state to new track
                        self._dragging_clip = (new_track.id, clip_id)
                        self._selected_track_id = new_track.id
                        self.project.tracks_changed.emit()
                        print(f"🔄 Moved clip to track: {new_track.name}")
            else:
                # Same track - just move position
                self.project.move_clip(track_id, clip_id, new_pos)
            self._move_playhead(time_pos)
            
            self.update()
            return

        if self._dragging_fade:
            track_id, clip_id, fade_type = self._dragging_fade
            track = self.project.get_track(track_id)
            if track:
                for clip in track.clips:
                    if clip.id == clip_id:
                        if fade_type == "fade_in":
                            # Fade in length = distance from clip start
                            new_len = max(0.01, time_pos - clip.timeline_position)
                            new_len = min(new_len, clip.duration * 0.9)
                            clip.fade_in.length = new_len
                            clip.fade_in.enabled = True
                        else:
                            # Fade out length = distance from clip end
                            new_len = max(0.01, clip.timeline_end - time_pos)
                            new_len = min(new_len, clip.duration * 0.9)
                            clip.fade_out.length = new_len
                            clip.fade_out.enabled = True
                        break
                self.project.tracks_changed.emit()
            self._move_playhead(time_pos)
            self.update()
            return

        if self._selecting_range:
            self._selection_end_time = time_pos
            self._move_playhead(time_pos)
            self.update()
            return

        if self._resizing_clip:
            track_id, clip_id, edge = self._resizing_clip
            track = self.project.get_track(track_id)
            if track:
                for clip in track.clips:
                    if clip.id == clip_id:
                        if edge == "left":
                            # Trim from left: move start point, adjust source_in
                            new_start = max(0, time_pos)
                            delta = new_start - clip.timeline_position
                            new_source_in = clip.source_in + delta
                            new_duration = clip.duration - delta
                            if new_duration > 0.05 and new_source_in >= 0:
                                clip.timeline_position = new_start
                                clip.source_in = new_source_in
                                clip.duration = new_duration
                                clip.source_out = clip.source_in + clip.duration
                        else:
                            # Trim from right: shorten clip, adjust source_out
                            new_duration = max(0.05, time_pos - clip.timeline_position)
                            # Get max allowed duration from source file
                            try:
                                import soundfile as sf
                                info = sf.info(clip.file_path)
                                max_dur = info.duration - clip.source_in
                                new_duration = min(new_duration, max_dur)
                            except Exception:
                                pass
                            clip.duration = new_duration
                            clip.source_out = clip.source_in + clip.duration
                        # Invalidate waveform cache on resize
                        self._clip_waveforms.pop(clip.id, None)
                        break
                self.project.tracks_changed.emit()
            self._move_playhead(time_pos)
            self.update()
            return

        # Smart cursor based on zone
        if x >= TRACK_HEADER_WIDTH and y >= RULER_HEIGHT:
            hit = self._hit_test_clip_smart(x, y)
            if hit:
                zone = hit[3]
                if zone in ("edge_left", "edge_right"):
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                elif zone in ("fade_in_handle", "fade_out_handle"):
                    self.setCursor(Qt.CursorShape.SizeHorCursor)
                elif zone == "selector":
                    self.setCursor(Qt.CursorShape.IBeamCursor)
                elif zone == "grabber":
                    self.setCursor(Qt.CursorShape.OpenHandCursor)
                else:
                    self.setCursor(Qt.CursorShape.ArrowCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event):
        self._dragging_playhead = False
        if self._dragging_clip:
            self._dragging_clip = None
            self.project.project_modified.emit()
        if self._resizing_clip:
            self._resizing_clip = None
            self.project.project_modified.emit()
        if self._dragging_fade:
            self._dragging_fade = None
            self.project.project_modified.emit()
        if self._selecting_range:
            self._selecting_range = False
            t1 = min(self._selection_start_time, self._selection_end_time)
            t2 = max(self._selection_start_time, self._selection_end_time)
            if abs(t2 - t1) > 0.01:  # Meaningful selection
                self._move_playhead(self._selection_end_time)
            self.update()
        if self._box_selecting:
            self._box_selecting = False
            # Finalizuj multi-select
            self._update_box_selection()
            print(f"📦 Zaznaczono {len(self._selected_clips)} clipów")
            self.update()

    def mouseDoubleClickEvent(self, event):
        pos = event.position()
        x, y = pos.x(), pos.y()
        if y < RULER_HEIGHT and x >= TRACK_HEADER_WIDTH:
            for marker in self.project.markers:
                mx = self._time_to_x(marker.start_seconds)
                if abs(mx - x) < 10:
                    self.marker_clicked.emit(marker)
                    self.project.set_playhead(marker.start_seconds)
                    self.playhead_moved.emit(marker.start_seconds)
                    self.update()
                    return

    def wheelEvent(self, event: QWheelEvent):
        """
        Touchpad-friendly scrolling:
          - Vertical scroll (no mods)     = Zoom (delikatny)
          - Horizontal scroll (no mods)   = Pan timeline lewo/prawo
          - Shift + scroll                = Dokładne przewijanie timeline
          - Cmd + scroll                  = Scroll między ścieżkami (vertical)
        """
        modifiers = event.modifiers()
        shift = modifiers & Qt.KeyboardModifier.ShiftModifier
        cmd = modifiers & Qt.KeyboardModifier.ControlModifier  # Cmd on macOS
        
        # Get both pixel delta (touchpad) and angle delta (mouse wheel)
        pixel_delta = event.pixelDelta()
        angle_delta = event.angleDelta()
        
        # Detect touchpad vs mouse: pixelDelta is non-null for touchpad
        is_touchpad = not pixel_delta.isNull()
        
        if is_touchpad:
            # **Touchpad mode** - precyzyjne, płynne gesty
            dx = pixel_delta.x()
            dy = pixel_delta.y()
            
            if cmd:
                # Cmd + touchpad: scroll między ścieżkami (vertical, TODO jeśli będzie więcej tracków)
                # Na razie ignorujemy, bo nie ma vertical scroll w timeline
                pass
            elif shift:
                # Shift + touchpad: dokładne przewijanie poziome
                scroll_amount = -dx * 0.5  # pixels → seconds (half speed for precision)
                self.scroll_x = max(0, self.scroll_x + scroll_amount / self.pixels_per_second)
                self.update()
            else:
                # Default touchpad gesture:
                # Horizontal swipe = pan timeline
                if abs(dx) > abs(dy) * 1.5:  # Mostly horizontal gesture
                    scroll_amount = -dx * 0.8
                    self.scroll_x = max(0, self.scroll_x + scroll_amount / self.pixels_per_second)
                    self.update()
                # Vertical swipe = zoom (very gentle)
                elif abs(dy) > 0:
                    mouse_x = event.position().x()
                    time_at_mouse = self._x_to_time(mouse_x)
                    # Touchpad zoom: ~1% per 10px scroll (bardzo delikatny)
                    zoom_factor = 1.0 + (dy * 0.001)  # ±0.1% per pixel
                    zoom_factor = max(0.9, min(1.1, zoom_factor))  # Clamp to ±10% per event
                    self.pixels_per_second = max(self.min_pps, min(self.max_pps, 
                                                                     self.pixels_per_second * zoom_factor))
                    # Keep mouse position stable
                    self.scroll_x = max(0, time_at_mouse - (mouse_x - TRACK_HEADER_WIDTH) / self.pixels_per_second)
                    self.update()
        else:
            # **Mouse wheel mode** - discrete clicks, bardziej agresywny zoom
            delta_y = angle_delta.y()
            delta_x = angle_delta.x()
            
            if shift:
                # Shift + wheel: poziome przewijanie
                visible_seconds = (self.width() - TRACK_HEADER_WIDTH) / self.pixels_per_second
                scroll_amount = -delta_y / 120 * (visible_seconds * 0.08)
                self.scroll_x = max(0, self.scroll_x + scroll_amount)
                self.update()
            else:
                # Default wheel: zoom (ale wolniej niż wcześniej)
                if delta_y != 0:
                    mouse_x = event.position().x()
                    time_at_mouse = self._x_to_time(mouse_x)
                    # Zmniejszona czułość: 1.08 zamiast 1.15 (8% zamiast 15%)
                    factor = 1.08 if delta_y > 0 else 1 / 1.08
                    self.pixels_per_second = max(self.min_pps, min(self.max_pps, 
                                                                     self.pixels_per_second * factor))
                    self.scroll_x = max(0, time_at_mouse - (mouse_x - TRACK_HEADER_WIDTH) / self.pixels_per_second)
                    self.update()

    def keyPressEvent(self, event):
        """Handle timeline keyboard shortcuts (Pro Tools-style)"""
        key = event.key()
        modifiers = event.modifiers()
        
        # Use Cmd on macOS (ControlModifier maps to Cmd)
        cmd = modifiers & Qt.KeyboardModifier.ControlModifier
        shift = modifiers & Qt.KeyboardModifier.ShiftModifier

        # ─── Undo / Redo (Cmd+Z / Cmd+Shift+Z) ───
        if key == Qt.Key.Key_Z and cmd and shift:
            if self._undo_mgr.redo(self.project):
                # Cache waveforms są OK - tylko struktura clipów się zmienia
                print("↪️  Redo")
                self.update()
            return
        elif key == Qt.Key.Key_Z and cmd:
            if self._undo_mgr.undo(self.project):
                # Cache waveforms są OK - nie trzeba czyścić
                self._selected_clip_id = None
                print("↩️  Undo")
                self.update()
            return

        # ─── Trim functions ───
        if key == Qt.Key.Key_A:
            self._undo_mgr.save_state(self.project, "Trim left")
            self._trim_selected_clip("left")
        elif key == Qt.Key.Key_S and not cmd:
            self._undo_mgr.save_state(self.project, "Trim right")
            self._trim_selected_clip("right")
        
        # ─── Pro Tools-style editing ───
        elif key == Qt.Key.Key_D and cmd:
            self._undo_mgr.save_state(self.project, "Duplicate clip")
            self._duplicate_selected_clip()
        elif key == Qt.Key.Key_D and shift:
            self._undo_mgr.save_state(self.project, "Cycle fade in curve")
            self._cycle_fade_curve("in")
        elif key == Qt.Key.Key_D and not cmd and not shift:
            self._undo_mgr.save_state(self.project, "Toggle fade in")
            self._toggle_fade_in()
        
        elif key == Qt.Key.Key_G and shift:
            self._undo_mgr.save_state(self.project, "Cycle fade out curve")
            self._cycle_fade_curve("out")
        elif key == Qt.Key.Key_G:
            self._undo_mgr.save_state(self.project, "Toggle fade out")
            self._toggle_fade_out()
        
        elif key == Qt.Key.Key_F:
            self._undo_mgr.save_state(self.project, "Create crossfade")
            self._create_crossfade()
        
        # ─── Cut/Copy/Paste ───
        elif key == Qt.Key.Key_X and not cmd:
            self._undo_mgr.save_state(self.project, "Cut clip")
            self._cut_selected_clip()
        elif key == Qt.Key.Key_C and not cmd:
            self._copy_selected_clip()  # Copy doesn't need undo
        elif key == Qt.Key.Key_V and not cmd:
            self._undo_mgr.save_state(self.project, "Paste clip")
            self._paste_clip()
        
        # ─── Nudge ───
        elif key == Qt.Key.Key_Comma:
            self._undo_mgr.save_state(self.project, "Nudge left")
            self._nudge_selected_clip(-self._nudge_amount)
        elif key == Qt.Key.Key_Period:
            self._undo_mgr.save_state(self.project, "Nudge right")
            self._nudge_selected_clip(self._nudge_amount)
        
        # ─── Delete ───
        elif key == Qt.Key.Key_Delete or key == Qt.Key.Key_Backspace:
            self._undo_mgr.save_state(self.project, "Delete clip")
            self._delete_selected_clip()
        
        else:
            super().keyPressEvent(event)

    def _trim_selected_clip(self, side: str):
        """Trim selected clip. A=left, S=right."""
        if not self._selected_clip_id or not self._selected_track_id:
            return
        track = self.project.get_track(self._selected_track_id)
        if not track:
            return
        for clip in track.clips:
            if clip.id == self._selected_clip_id:
                ph = self.project.playhead_position
                if side == "left" and ph > clip.timeline_position and ph < clip.timeline_end:
                    delta = ph - clip.timeline_position
                    clip.source_in += delta
                    clip.timeline_position = ph
                    clip.duration -= delta
                    clip.source_out = clip.source_in + clip.duration
                elif side == "right" and ph > clip.timeline_position and ph < clip.timeline_end:
                    clip.duration = ph - clip.timeline_position
                    clip.source_out = clip.source_in + clip.duration
                elif side == "both":
                    # Trim to visible markers (nearest on each side of playhead)
                    pass  # Complex - skip for now
                # Invalidate waveform cache
                self._clip_waveforms.pop(clip.id, None)
                break
        self.project.tracks_changed.emit()
        self.update()

    def _duplicate_selected_clip(self):
        if not self._selected_clip_id or not self._selected_track_id:
            return
        track = self.project.get_track(self._selected_track_id)
        if not track:
            return
        for clip in track.clips:
            if clip.id == self._selected_clip_id:
                new_clip = self.project.add_clip_to_track(
                    track_id=track.id,
                    file_path=clip.file_path,
                    name=clip.name,
                    timeline_pos=clip.timeline_end,
                    source_in=clip.source_in,
                    source_out=clip.source_out,
                    duration=clip.duration,
                )
                if new_clip:
                    self._selected_clip_id = new_clip.id
                break
        self.update()

    def _delete_selected_clip(self):
        """Delete selected clip(s) - supports multi-select"""
        if self._selected_clips:
            # Multi-select: delete all selected clips
            for track_id, clip_id in list(self._selected_clips):
                self.project.remove_clip(track_id, clip_id)
            print(f"🗑️ Deleted {len(self._selected_clips)} clips")
            self._selected_clips.clear()
            self._selected_clip_id = None
        elif self._selected_clip_id and self._selected_track_id:
            # Single select
            self.project.remove_clip(self._selected_track_id, self._selected_clip_id)
            self._selected_clip_id = None
        self.update()
    
    # ─── Pro Tools-style Fade Functions ───────────────────────────

    def _toggle_fade_in(self):
        """D: Toggle fade in on selected clip"""
        if not self._selected_clip_id or not self._selected_track_id:
            return
        track = self.project.get_track(self._selected_track_id)
        if not track:
            return
        for clip in track.clips:
            if clip.id == self._selected_clip_id:
                clip.fade_in.enabled = not clip.fade_in.enabled
                if clip.fade_in.enabled and clip.fade_in.length == 0:
                    # Default fade length: 0.5s or 10% of clip duration, whichever is smaller
                    clip.fade_in.length = min(0.5, clip.duration * 0.1)
                self.project.tracks_changed.emit()
                self.update()
                print(f"✨ Fade In: {'ON' if clip.fade_in.enabled else 'OFF'} ({clip.fade_in.length:.2f}s)")
                break

    def _toggle_fade_out(self):
        """G: Toggle fade out on selected clip"""
        if not self._selected_clip_id or not self._selected_track_id:
            return
        track = self.project.get_track(self._selected_track_id)
        if not track:
            return
        for clip in track.clips:
            if clip.id == self._selected_clip_id:
                clip.fade_out.enabled = not clip.fade_out.enabled
                if clip.fade_out.enabled and clip.fade_out.length == 0:
                    clip.fade_out.length = min(0.5, clip.duration * 0.1)
                self.project.tracks_changed.emit()
                self.update()
                print(f"✨ Fade Out: {'ON' if clip.fade_out.enabled else 'OFF'} ({clip.fade_out.length:.2f}s)")
                break

    def _cycle_fade_curve(self, fade_type: str):
        """Shift+D or Shift+G: Cycle through fade curve types"""
        if not self._selected_clip_id or not self._selected_track_id:
            return
        track = self.project.get_track(self._selected_track_id)
        if not track:
            return
        
        curves = ["standard", "linear", "equal_power", "s_curve"]
        
        for clip in track.clips:
            if clip.id == self._selected_clip_id:
                fade = clip.fade_in if fade_type == "in" else clip.fade_out
                
                # Enable fade if not enabled
                if not fade.enabled:
                    fade.enabled = True
                    if fade.length == 0:
                        fade.length = min(0.5, clip.duration * 0.1)
                
                # Cycle to next curve
                current_idx = curves.index(fade.curve) if fade.curve in curves else 0
                next_idx = (current_idx + 1) % len(curves)
                fade.curve = curves[next_idx]
                
                self.project.tracks_changed.emit()
                self.update()
                fade_name = "Fade In" if fade_type == "in" else "Fade Out"
                print(f"🔄 {fade_name} curve: {fade.curve}")
                break

    def _create_crossfade(self):
        """F: Create crossfade between selected clip and next overlapping clip"""
        if not self._selected_clip_id or not self._selected_track_id:
            print("⚠️ No clip selected for crossfade")
            return
        
        track = self.project.get_track(self._selected_track_id)
        if not track:
            return
        
        # Find selected clip
        selected_clip = None
        for clip in track.clips:
            if clip.id == self._selected_clip_id:
                selected_clip = clip
                break
        
        if not selected_clip:
            return
        
        # Find next clip that could crossfade (within reasonable range)
        next_clip = None
        for clip in sorted(track.clips, key=lambda c: c.timeline_position):
            if clip.timeline_position > selected_clip.timeline_position:
                # Check if clips are close enough for crossfade (gap < 0.1s or overlapping)
                gap = clip.timeline_position - selected_clip.timeline_end
                if gap < 0.1 or gap < 0:  # overlapping or very close
                    next_clip = clip
                    break
        
        if not next_clip:
            print("⚠️ No suitable clip for crossfade found")
            return
        
        # Calculate crossfade length
        overlap = selected_clip.timeline_end - next_clip.timeline_position
        if overlap <= 0:
            # Clips don't overlap - create small crossfade by extending
            crossfade_len = min(0.3, selected_clip.duration * 0.1, next_clip.duration * 0.1)
        else:
            crossfade_len = min(overlap, min(selected_clip.duration, next_clip.duration) * 0.3)
        
        # Apply fades
        selected_clip.fade_out.enabled = True
        selected_clip.fade_out.length = crossfade_len
        selected_clip.fade_out.curve = "equal_power"  # Best for crossfades
        
        next_clip.fade_in.enabled = True
        next_clip.fade_in.length = crossfade_len
        next_clip.fade_in.curve = "equal_power"
        
        self.project.tracks_changed.emit()
        self.update()
        print(f"✨ Crossfade created: {crossfade_len:.2f}s")

    # ─── Cut/Copy/Paste Functions ─────────────────────────────────

    def _cut_selected_clip(self):
        """X: Cut selected clip (copy + delete)"""
        if not self._selected_clip_id or not self._selected_track_id:
            return
        self._copy_selected_clip()
        self._delete_selected_clip()
        print("✂️ Clip cut to clipboard")

    def _copy_selected_clip(self):
        """C: Copy selected clip to clipboard"""
        if not self._selected_clip_id or not self._selected_track_id:
            return
        track = self.project.get_track(self._selected_track_id)
        if not track:
            return
        for clip in track.clips:
            if clip.id == self._selected_clip_id:
                # Deep copy clip data
                from copy import deepcopy
                self._clipboard_clip = deepcopy(clip)
                print(f"📋 Copied: {clip.name}")
                break

    def _paste_clip(self):
        """V: Paste clip at playhead position"""
        if not self._clipboard_clip:
            print("⚠️ Clipboard empty")
            return
        
        if not self._selected_track_id:
            print("⚠️ No track selected")
            return
        
        from copy import deepcopy
        import uuid
        
        new_clip = deepcopy(self._clipboard_clip)
        new_clip.id = str(uuid.uuid4())[:8]  # New unique ID
        new_clip.timeline_position = self.project.playhead_position
        
        # Add to selected track
        track = self.project.get_track(self._selected_track_id)
        if track:
            track.add_clip(new_clip)
            self._selected_clip_id = new_clip.id
            self.project.tracks_changed.emit()
            self.update()
            print(f"📌 Pasted: {new_clip.name} at {new_clip.timeline_position:.2f}s")

    # ─── Nudge Functions ──────────────────────────────────────────

    def _nudge_selected_clip(self, delta: float):
        """, or . : Nudge selected clip left/right"""
        if not self._selected_clip_id or not self._selected_track_id:
            return
        track = self.project.get_track(self._selected_track_id)
        if not track:
            return
        for clip in track.clips:
            if clip.id == self._selected_clip_id:
                new_pos = max(0, clip.timeline_position + delta)
                clip.timeline_position = new_pos
                self.project.tracks_changed.emit()
                self.update()
                direction = "→" if delta > 0 else "←"
                print(f"↔️ Nudge {direction}: {clip.name} to {new_pos:.3f}s")
                break

    # ─── Hit testing (Pro Tools Smart Tool) ──────────────────────────

    def _hit_test_clip_smart(self, x: float, y: float) -> Optional[Tuple[int, MontageTrack, MontageClip, str]]:
        """
        Smart Tool hit test — returns zone:
          'edge_left'       - left edge (trim)
          'edge_right'      - right edge (trim)
          'fade_in_handle'  - fade in drag handle
          'fade_out_handle' - fade out drag handle
          'selector'        - top portion (I-beam selection)
          'grabber'         - bottom portion (move clip)
        """
        for i, track in enumerate(self.project.tracks):
            for clip in track.clips:
                rect = self._clip_rect(i, clip)
                if not rect.contains(QPointF(x, y)):
                    continue
                
                rel_y = (y - rect.top()) / rect.height()  # 0=top, 1=bottom
                
                # 1) Check fade handles first (top corners)
                if clip.fade_in.enabled and clip.fade_in.length > 0:
                    handle_x = rect.left() + clip.fade_in.length * self.pixels_per_second
                    if abs(x - handle_x) < FADE_HANDLE_SIZE and rel_y < 0.3:
                        return (i, track, clip, "fade_in_handle")
                
                if clip.fade_out.enabled and clip.fade_out.length > 0:
                    handle_x = rect.right() - clip.fade_out.length * self.pixels_per_second
                    if abs(x - handle_x) < FADE_HANDLE_SIZE and rel_y < 0.3:
                        return (i, track, clip, "fade_out_handle")
                
                # 2) Edge detection (trim tool)
                if abs(x - rect.left()) < CLIP_EDGE_GRAB_PX:
                    return (i, track, clip, "edge_left")
                if abs(x - rect.right()) < CLIP_EDGE_GRAB_PX:
                    return (i, track, clip, "edge_right")
                
                # 3) Smart Tool zones: top = selector, bottom = grabber
                if rel_y < SMART_TOOL_SPLIT:
                    return (i, track, clip, "selector")
                else:
                    return (i, track, clip, "grabber")
        return None

    def _snap_to_markers(self, time_pos: float) -> float:
        threshold = SNAP_THRESHOLD_PX / self.pixels_per_second
        for marker in self.project.markers:
            if abs(time_pos - marker.start_seconds) < threshold:
                return marker.start_seconds
        return time_pos

    # ─── Context menu ──────────────────────────────────────────────

    def _show_context_menu(self, event, x, y):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background-color: #353535; color: #e0e0e0; border: 1px solid #555; }
            QMenu::item { padding: 6px 20px; }
            QMenu::item:selected { background-color: #4a4a4a; }
        """)
        hit = self._hit_test_clip_smart(x, y)
        if hit:
            _, track, clip, _ = hit
            rename_action = menu.addAction("📝 Zmień nazwę clipu")
            rename_action.triggered.connect(lambda: self._rename_clip(track.id, clip.id))
            mute_action = menu.addAction("🔇 Mute" if not clip.muted else "🔊 Unmute")
            mute_action.triggered.connect(lambda: self._toggle_clip_mute(track.id, clip.id))
            dup_action = menu.addAction("📋 Duplikuj (Cmd+D)")
            dup_action.triggered.connect(self._duplicate_selected_clip)
            menu.addSeparator()
            del_action = menu.addAction("🗑️ Usuń clip")
            del_action.triggered.connect(lambda: self.project.remove_clip(track.id, clip.id))
        else:
            result = self._track_at_y(int(y))
            if result:
                idx, track = result
                rename_track = menu.addAction("📝 Zmień nazwę ścieżki")
                rename_track.triggered.connect(lambda: self._rename_track(track.id))
                menu.addSeparator()
                remove_track = menu.addAction("🗑️ Usuń ścieżkę")
                remove_track.triggered.connect(lambda: self._confirm_remove_track(track.id))
        menu.exec(event.globalPosition().toPoint())

    def _rename_clip(self, track_id, clip_id):
        track = self.project.get_track(track_id)
        if not track:
            return
        for clip in track.clips:
            if clip.id == clip_id:
                name, ok = QInputDialog.getText(self, "Zmień nazwę", "Nazwa clipu:", text=clip.name)
                if ok and name:
                    clip.name = name
                    self.update()
                break

    def _toggle_clip_mute(self, track_id, clip_id):
        track = self.project.get_track(track_id)
        if not track:
            return
        for clip in track.clips:
            if clip.id == clip_id:
                clip.muted = not clip.muted
                self.update()
                break

    def _rename_track(self, track_id):
        track = self.project.get_track(track_id)
        if track:
            name, ok = QInputDialog.getText(self, "Zmień nazwę", "Nazwa ścieżki:", text=track.name)
            if ok and name:
                track.name = name
                self.update()

    def _confirm_remove_track(self, track_id):
        track = self.project.get_track(track_id)
        if not track:
            return
        if track.clips:
            reply = QMessageBox.question(self, "Usuń ścieżkę",
                f"Ścieżka '{track.name}' zawiera {len(track.clips)} clipów.\nUsunąć?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                return
        self.project.remove_track(track_id)

    # ─── Public API ─────────────────────────────────────────────────

    def scroll_to_time(self, seconds: float):
        visible_width = (self.width() - TRACK_HEADER_WIDTH) / self.pixels_per_second
        self.scroll_x = max(0, seconds - visible_width * 0.3)
        self.update()

    def zoom_to_fit(self):
        content_start, content_end = self.project.get_timeline_content_bounds()
        total = content_end - content_start
        if total <= 0:
            total = 60
        available_px = self.width() - TRACK_HEADER_WIDTH - 20
        self.pixels_per_second = max(self.min_pps, min(self.max_pps, available_px / total))
        self.scroll_x = max(0.0, content_start - total * 0.05)
        self.update()

    def get_selected_track_id(self) -> Optional[str]:
        return self._selected_track_id

    def _on_playhead_changed(self, position):
        self.update()

    def has_focus_on_timeline(self) -> bool:
        return self.hasFocus()

    # ─── Smart import (check overlap) ───────────────────────────

    def find_non_overlapping_track(self, timeline_pos: float, duration: float) -> str:
        """Find or create a track where the clip won't overlap"""
        for track in self.project.tracks:
            overlaps = False
            for clip in track.clips:
                if not (timeline_pos + duration <= clip.timeline_position or
                        timeline_pos >= clip.timeline_end):
                    overlaps = True
                    break
            if not overlaps:
                return track.id
        # All tracks overlap — create new one
        new_track = self.project.add_track()
        return new_track.id

    # ─── Box Selection (multi-select) ────────────────────────────────

    def _update_box_selection(self):
        """Update multi-select based on box selection rectangle"""
        if not self._box_selecting:
            return
        
        x1 = min(self._box_start_pos.x(), self._mouse_pos.x())
        y1 = min(self._box_start_pos.y(), self._mouse_pos.y())
        x2 = max(self._box_start_pos.x(), self._mouse_pos.x())
        y2 = max(self._box_start_pos.y(), self._mouse_pos.y())
        box_rect = QRectF(x1, y1, x2 - x1, y2 - y1)
        
        # Find all clips that intersect with box
        self._selected_clips.clear()
        for i, track in enumerate(self.project.tracks):
            for clip in track.clips:
                clip_rect = self._clip_rect(i, clip)
                if box_rect.intersects(clip_rect):
                    self._selected_clips.add((track.id, clip.id))

    # ─── Drag & Drop ────────────────────────────────────────────────

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        event.acceptProposedAction()

    def dropEvent(self, event):
        pos = event.position()
        x, y = pos.x(), pos.y()
        time_pos = max(0, self._x_to_time(x))
        time_pos = self._snap_to_markers(time_pos)

        result = self._track_at_y(int(y))
        if result:
            track_id = result[1].id
        elif self.project.tracks:
            track_id = self.project.tracks[-1].id
        else:
            track_id = self.project.add_track().id

        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                file_path = url.toLocalFile()
                if file_path and Path(file_path).exists():
                    name = Path(file_path).stem
                    try:
                        import soundfile as sf
                        info = sf.info(file_path)
                        dur = info.duration
                    except Exception:
                        dur = 2.0
                    # Smart: check overlap
                    actual_track = self.find_non_overlapping_track(time_pos, dur)
                    self.project.add_clip_to_track(
                        track_id=actual_track, file_path=file_path,
                        name=name, timeline_pos=time_pos)
                    time_pos += dur

        self.clip_dropped.emit(track_id, time_pos)
        event.acceptProposedAction()
        self.update()
