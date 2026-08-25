"""
MontageWindow — pełnoekranowe okno trybu montażu.

Layout:
┌──────────────────────────────────────┬───────────┐
│ TOOLBAR                              │           │
├──────────┬───────────────────────────┤ 🔍 BIBLIO │
│ TC (tiny)│                           │ TEKA      │
│ 🎬 VIDEO │  📍 MARKERY               │ AUDIO     │
│ (bigger) │  (compact)               │ (1/4 w)   │
├──────────┴───────────────────────────┤ full      │
│ 🎼 TIMELINE (1/3 height)             │ height    │
└──────────────────────────────────────┴───────────┘
"""

import os
import json
import subprocess
import tempfile
import shutil
from pathlib import Path
from typing import Optional, List, Dict

from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                                QSplitter, QToolBar, QPushButton, QLabel,
                                QProgressDialog, QMessageBox, QSizePolicy,
                                QApplication)
from PySide6.QtCore import Qt, QUrl, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence, QShortcut, QFont, QIcon
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget

from src.core.montage_project import MontageProject, MontageMarker
from src.core.protools_manager import get_protools_manager
from src.widgets.montage_timeline import MontageTimelineWidget
from src.widgets.montage_markers import MarkerPanel
from src.widgets.montage_library import MontageLibraryPanel
from src.widgets.montage_library_controls import MontageLibraryFilterPanel


class FloatingVideoWindow(QWidget):
    """Ruchome okno wideo dla trybu montażu."""

    visibility_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Tool)
        self._allow_close = False
        self.setWindowTitle('Wideo sesji')
        self.resize(760, 460)
        self.setStyleSheet(
            """
            QWidget { background-color: #1a1a1a; color: #e0e0e0; }
            QLabel { background: transparent; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.tc_label = QLabel('00:00:00:00')
        self.tc_label.setFont(QFont('Menlo', 10))
        self.tc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tc_label.setFixedHeight(22)
        self.tc_label.setStyleSheet('color: #4a90e2; background: #111; padding: 2px 6px; border-radius: 4px;')
        layout.addWidget(self.tc_label)

        self.video_widget = QVideoWidget()
        self.video_widget.setMinimumSize(480, 270)
        self.video_widget.setStyleSheet('background-color: #000; border-radius: 6px;')
        layout.addWidget(self.video_widget, 1)

        self.placeholder_label = QLabel('🎬 Brak wideo')
        self.placeholder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder_label.setStyleSheet('color: #666; background-color: #111; padding: 14px; border-radius: 6px;')
        layout.addWidget(self.placeholder_label, 1)

        self.video_widget.hide()

    def set_timecode(self, timecode: str):
        self.tc_label.setText(timecode)

    def show_video_surface(self):
        self.placeholder_label.hide()
        self.video_widget.show()

    def show_placeholder(self, text='🎬 Brak wideo'):
        self.placeholder_label.setText(text)
        self.video_widget.hide()
        self.placeholder_label.show()

    def closeEvent(self, event):
        if self._allow_close:
            event.accept()
            return

        event.ignore()
        self.hide()

    def showEvent(self, event):
        super().showEvent(event)
        self.visibility_changed.emit(True)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.visibility_changed.emit(False)


class MontageWindow(QMainWindow):
    def __init__(self, library_files: Optional[list] = None,
                 folders_data: Optional[List[str]] = None,
                 playlists_data: Optional[Dict[str, list]] = None,
                 parent=None):
        super().__init__(parent)
        self.project = MontageProject()
        self.pt = get_protools_manager()
        self._library_files = library_files or []
        self._folders_data = folders_data or []
        self._playlists_data = playlists_data or {}

        self.setWindowTitle("BIBLIOTEKARZ V2 — Tryb Montażu")
        self.setMinimumSize(1400, 900)

        self._media_player: Optional[QMediaPlayer] = None
        self._audio_output: Optional[QAudioOutput] = None
        self._video_window = FloatingVideoWindow(self)
        self._video_widget = self._video_window.video_widget
        self._video_label = self._video_window.placeholder_label
        self._video_window_auto_opened = False

        # Audio preview via pygame (reuse existing player)
        self._previewing_audio = False

        self._apply_style()
        self._init_ui()
        self._setup_toolbar()
        self._setup_shortcuts()
        self._connect_signals()

        # Auto-sync with PT on open
        QTimer.singleShot(300, self._load_from_pro_tools)

    def _apply_style(self):
        self.setStyleSheet("""
            QMainWindow { background-color: #1e1e1e; color: #e0e0e0; }
            QToolBar { background-color: #2a2a2a; border-bottom: 1px solid #444; spacing: 6px; padding: 4px; }
            QToolBar QLabel { color: #aaa; font-size: 11px; background: transparent; padding: 0 4px; }
            QSplitter::handle { background-color: #444; }
            QSplitter::handle:horizontal { width: 3px; }
            QSplitter::handle:vertical { height: 3px; }
            QStatusBar { background-color: #2a2a2a; border-top: 1px solid #444; color: #888; font-size: 11px; }
        """)

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ═══ MAIN horizontal splitter: left content (3/4) | library (1/4) ═══
        self.main_hsplitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(self.main_hsplitter)

        # ── LEFT SIDE: video+markers on top, timeline on bottom ──
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)

        self.left_vsplitter = QSplitter(Qt.Orientation.Vertical)
        left_layout.addWidget(self.left_vsplitter)

        # ── TOP-LEFT: markers + library filters side by side ──
        top_left_widget = QWidget()
        top_left_layout = QHBoxLayout(top_left_widget)
        top_left_layout.setContentsMargins(4, 4, 4, 0)
        top_left_layout.setSpacing(0)

        self.top_left_hsplitter = QSplitter(Qt.Orientation.Horizontal)
        top_left_layout.addWidget(self.top_left_hsplitter)

        markers_container = QWidget()
        markers_layout = QVBoxLayout(markers_container)
        markers_layout.setContentsMargins(0, 0, 0, 0)
        markers_layout.setSpacing(4)

        self._tc_label = QLabel("00:00:00:00")
        self._tc_label.setFont(QFont("Menlo", 9))
        self._tc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._tc_label.setFixedHeight(18)
        self._tc_label.setStyleSheet("color: #4a90e2; background: #111; padding: 1px 4px; font-size: 9px;")
        markers_layout.addWidget(self._tc_label)

        self.marker_panel = MarkerPanel(self.project)
        markers_layout.addWidget(self.marker_panel, 1)
        self.top_left_hsplitter.addWidget(markers_container)

        self.library_filter_panel = MontageLibraryFilterPanel()
        self.top_left_hsplitter.addWidget(self.library_filter_panel)

        self.top_left_hsplitter.setSizes([460, 340])

        self.left_vsplitter.addWidget(top_left_widget)

        # ── BOTTOM-LEFT: Timeline (1/3 height) ──
        self.timeline = MontageTimelineWidget(self.project)
        self.left_vsplitter.addWidget(self.timeline)

        # Proportions: top section / timeline
        self.left_vsplitter.setSizes([480, 420])

        self.main_hsplitter.addWidget(left_widget)

        # ═══ RIGHT SIDE: Library (1/4 width, full height) ═══
        self.library_panel = MontageLibraryPanel(self.project)
        self.library_panel.bind_filter_panel(self.library_filter_panel)
        self.main_hsplitter.addWidget(self.library_panel)

        # Proportions: left=3/4, library=1/4
        self.main_hsplitter.setSizes([1050, 350])

        self.statusBar().showMessage("Tryb Montażu — gotowy")

        # Media player
        self._media_player = QMediaPlayer()
        self._audio_output = QAudioOutput()
        self._audio_output.setVolume(0)  # Muted video audio
        self._media_player.setAudioOutput(self._audio_output)
        self._media_player.setVideoOutput(self._video_widget)

    def _setup_toolbar(self):
        toolbar = QToolBar("Montaż")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        btn_style = """QPushButton { background-color: #3a3a3a; border: 1px solid #555; border-radius: 4px;
                       color: #e0e0e0; padding: 6px 14px; font-size: 12px; }
                       QPushButton:hover { background-color: #4a4a4a; }
                       QPushButton:pressed { background-color: #555; }"""

        sync_btn = QPushButton("🔄 Sync z PT")
        sync_btn.setStyleSheet(btn_style)
        sync_btn.setToolTip("Ręczna synchronizacja z Pro Tools")
        sync_btn.clicked.connect(self._load_from_pro_tools)
        toolbar.addWidget(sync_btn)

        toolbar.addSeparator()

        zoom_fit_btn = QPushButton("🔍 Pokaż wszystko")
        zoom_fit_btn.setStyleSheet(btn_style)
        zoom_fit_btn.clicked.connect(self.timeline.zoom_to_fit)
        toolbar.addWidget(zoom_fit_btn)

        toolbar.addSeparator()

        self._session_label = QLabel("Sesja: —")
        toolbar.addWidget(self._session_label)

        self._video_toggle_button = QPushButton("🎬 Wideo")
        self._video_toggle_button.setCheckable(True)
        self._video_toggle_button.setStyleSheet(
            btn_style + " QPushButton:checked { background-color: #4a90e2; border-color: #4a90e2; color: white; }"
        )
        self._video_toggle_button.setToolTip('Pokaż lub ukryj ruchome okno wideo')
        self._video_toggle_button.clicked.connect(self._toggle_video_window)
        toolbar.addWidget(self._video_toggle_button)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        spacer.setStyleSheet("background: transparent;")
        toolbar.addWidget(spacer)

        export_btn = QPushButton("📤 Wyślij do Pro Tools")
        export_btn.setStyleSheet("""QPushButton { background-color: #4a90e2; border: none; border-radius: 4px;
                                    color: white; padding: 8px 20px; font-size: 13px; font-weight: bold; }
                                    QPushButton:hover { background-color: #5a9ff2; }""")
        export_btn.clicked.connect(self._export_to_pro_tools)
        toolbar.addWidget(export_btn)

        close_btn = QPushButton("✕ Zamknij")
        close_btn.setStyleSheet(btn_style)
        close_btn.clicked.connect(self.close)
        toolbar.addWidget(close_btn)

    def _setup_shortcuts(self):
        # Space = context-aware play
        space = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        space.activated.connect(self._context_aware_space)

        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        esc.activated.connect(self.close)

        # Ctrl+T = new track
        new_track = QShortcut(QKeySequence("Ctrl+T"), self)
        new_track.activated.connect(self._add_track)

        # Ctrl+Left/Right = navigate markers
        ctrl_left = QShortcut(QKeySequence("Ctrl+Left"), self)
        ctrl_left.activated.connect(self.marker_panel.go_to_previous_marker)

        ctrl_right = QShortcut(QKeySequence("Ctrl+Right"), self)
        ctrl_right.activated.connect(self.marker_panel.go_to_next_marker)

        # Cmd+Left = add current library file to timeline
        cmd_left = QShortcut(QKeySequence("Meta+Left"), self)
        cmd_left.activated.connect(self._add_library_file_to_timeline)

        # Cmd+Alt+S = wstaw zaznaczenie lub cały sample na wybraną ścieżkę
        spot_selection = QShortcut(QKeySequence("Meta+Alt+S"), self)
        spot_selection.activated.connect(self._add_library_file_to_timeline)

        # R/T = zoom timeline (global shortcuts)
        zoom_in = QShortcut(QKeySequence(Qt.Key.Key_T), self)
        zoom_in.activated.connect(self._zoom_timeline_in)

        zoom_out = QShortcut(QKeySequence(Qt.Key.Key_R), self)
        zoom_out.activated.connect(self._zoom_timeline_out)

    def _connect_signals(self):
        self.marker_panel.marker_selected.connect(self._on_marker_selected)
        self.timeline.playhead_moved.connect(self._on_playhead_moved)
        self.project.playhead_changed.connect(self._update_tc_display)
        self.timeline.marker_clicked.connect(self._on_marker_selected)
        self.timeline.request_add_track.connect(self._add_track)
        self._video_window.visibility_changed.connect(self._on_video_window_visibility_changed)

        # Library -> smart add to timeline
        self.library_panel.add_to_timeline.connect(self._on_add_to_timeline)
        self.library_panel.preview_seek_requested.connect(self._seek_library_preview)

        # Load library data
        if self._library_files:
            self.library_panel.set_library_files(self._library_files)
        if self._folders_data:
            self.library_panel.set_folders_data(self._folders_data)
        if self._playlists_data:
            self.library_panel.set_playlists_data(self._playlists_data)
        
        # Force rebuild if both folders and playlists provided
        if self._folders_data or self._playlists_data:
            self.library_panel._rebuild_browser_tree()
        
        print(f"📚 Montage Library: {len(self._library_files)} files, "
              f"{len(self._folders_data)} folders, "
              f"{len(self._playlists_data)} playlists")

    # ─── Context-aware Space ────────────────────────────────────────

    def _context_aware_space(self):
        """Space: if library focused -> preview audio, otherwise -> play/pause timeline"""
        if self.library_panel.has_focus_on_files():
            self._preview_library_audio()
        else:
            self._toggle_timeline_playback()

    def _preview_library_audio(self):
        """Preview current library file via pygame."""
        file_path = self.library_panel.get_current_file_path()
        if not file_path:
            return

        if self._previewing_audio and file_path == getattr(self, '_preview_file_path', None):
            self._stop_library_preview_audio()
            return

        self._start_library_preview_audio(file_path)

    def _start_library_preview_audio(self, file_path: str, start_offset: Optional[float] = None):
        """Start preview from current cursor or selected range."""
        if hasattr(self, '_is_playing') and self._is_playing:
            self._toggle_timeline_playback()

        try:
            import numpy as np
            import pygame
            import soundfile as sf
        except Exception as e:
            print(f"⚠️ Preview import error: {e}")
            return

        try:
            if not self._ensure_pygame_mixer():
                return

            self._stop_library_preview_audio()

            info = sf.info(file_path)
            selection = self.library_panel.waveform.get_selection()
            preview_start = self.library_panel.get_preview_start_time() if start_offset is None else start_offset
            preview_start = max(0.0, min(preview_start, info.duration))
            preview_end = info.duration

            if selection:
                sel_start, sel_end = selection
                if sel_start <= preview_start <= sel_end:
                    preview_end = sel_end
                elif start_offset is None:
                    preview_start = sel_start
                    preview_end = sel_end

            if preview_end <= preview_start:
                preview_end = min(info.duration, preview_start + 0.01)

            start_frame = max(0, int(preview_start * info.samplerate))
            end_frame = min(info.frames, int(preview_end * info.samplerate))
            data, sr = sf.read(file_path, start=start_frame, stop=end_frame, dtype='float32', always_2d=True)
            if len(data) == 0:
                return

            mixer_freq, _mixer_size, mixer_channels = pygame.mixer.get_init()
            if sr != mixer_freq:
                ratio = mixer_freq / sr
                new_len = max(1, int(len(data) * ratio))
                indices = (np.arange(new_len) / ratio).astype(int)
                indices = np.clip(indices, 0, len(data) - 1)
                data = data[indices]

            if data.shape[1] == 1 and mixer_channels == 2:
                data = np.column_stack([data[:, 0], data[:, 0]])
            elif data.shape[1] == 2 and mixer_channels == 1:
                data = data.mean(axis=1, keepdims=True)
            elif data.shape[1] > mixer_channels:
                data = data[:, :mixer_channels]

            audio_int16 = np.clip(data, -1.0, 1.0)
            audio_int16 = (audio_int16 * 32767).astype(np.int16)
            sound = pygame.mixer.Sound(buffer=audio_int16.tobytes())
            channel = pygame.mixer.find_channel(True)
            if channel is None:
                return

            channel.play(sound)
            self._preview_channel = channel
            self._preview_sound = sound
            self._preview_file_path = file_path
            self._preview_start_offset = preview_start
            self._preview_duration = max(0.0, preview_end - preview_start)
            self._previewing_audio = True

            if not hasattr(self, '_preview_timer'):
                self._preview_timer = QTimer(self)
                self._preview_timer.setInterval(30)
                self._preview_timer.timeout.connect(self._update_preview_position)
            if not hasattr(self, '_preview_elapsed_timer'):
                from PySide6.QtCore import QElapsedTimer
                self._preview_elapsed_timer = QElapsedTimer()

            self._preview_elapsed_timer.start()
            self._preview_timer.start()
            self.library_panel.waveform.set_playback_position(preview_start)
        except Exception as e:
            print(f"⚠️ Preview error: {e}")
            self._stop_library_preview_audio()

    def _stop_library_preview_audio(self):
        """Stop sample preview and reset the preview timer state."""
        self._previewing_audio = False

        if hasattr(self, '_preview_timer') and self._preview_timer.isActive():
            self._preview_timer.stop()

        channel = getattr(self, '_preview_channel', None)
        if channel is not None:
            try:
                channel.stop()
            except Exception:
                pass

        self._preview_channel = None
        self._preview_sound = None
        self._preview_file_path = None
        self._preview_duration = 0.0

    def _update_preview_position(self):
        """Update playback position indicator on library waveform."""
        try:
            channel = getattr(self, '_preview_channel', None)
            if not self._previewing_audio or channel is None:
                return

            elapsed = self._preview_elapsed_timer.elapsed() / 1000.0 if hasattr(self, '_preview_elapsed_timer') else 0.0
            position = self._preview_start_offset + elapsed
            preview_end = self._preview_start_offset + self._preview_duration

            if channel.get_busy() and position <= preview_end + 0.03:
                self.library_panel.waveform.set_playback_position(min(position, preview_end))
                return

            self.library_panel.waveform.set_playback_position(preview_end)
            self._stop_library_preview_audio()
        except Exception:
            self._stop_library_preview_audio()

    def _seek_library_preview(self, position: float):
        """Move preview playhead to a clicked location on the library waveform."""
        self.library_panel.waveform.set_playback_position(position)
        if not self._previewing_audio:
            return

        file_path = self.library_panel.get_current_file_path()
        if not file_path:
            return

        self._start_library_preview_audio(file_path, start_offset=position)

    # ─── Add from library ───────────────────────────────────────────

    def _add_library_file_to_timeline(self):
        """Wstaw zaznaczenie lub cały sample na timeline."""
        self.library_panel.add_current_to_timeline()

    def _on_add_to_timeline(self, file_path: str, name: str,
                             source_in: float, source_out: float):
        """Smart add: don't overlap, auto-create tracks if needed"""
        pos = self.project.playhead_position
        duration = source_out - source_in if source_out > source_in else 0
        if duration <= 0:
            try:
                import soundfile as sf
                info = sf.info(file_path)
                duration = info.duration
                source_out = duration
            except Exception:
                duration = 1.0
                source_out = 1.0

        selected_track_id = self.timeline.get_selected_track_id()
        if selected_track_id and self.project.get_track(selected_track_id):
            track_id = selected_track_id
        else:
            track_id = self.timeline.find_non_overlapping_track(pos, duration)

        clip = self.project.add_clip_to_track(
            track_id=track_id, file_path=file_path, name=name,
            timeline_pos=pos, source_in=source_in, source_out=source_out)

        if clip:
            self.statusBar().showMessage(f"📌 '{name}' @ {self.project.seconds_to_timecode(pos)} [{clip.duration:.1f}s]")
            self.project.set_playhead(pos + clip.duration)
        else:
            self.statusBar().showMessage("❌ Nie udało się dodać clipu")

    # ─── Timeline zoom shortcuts ────────────────────────────────────

    def _zoom_timeline_in(self):
        """T: Zoom in — center on playhead"""
        playhead = self.project.playhead_position
        self.timeline.pixels_per_second = min(self.timeline.max_pps,
                                               self.timeline.pixels_per_second * 2.0)
        visible_w = (self.timeline.width() - 80) / self.timeline.pixels_per_second
        self.timeline.scroll_x = max(0, playhead - visible_w * 0.5)
        self.timeline.update()

    def _zoom_timeline_out(self):
        """R: Zoom out — center on playhead"""
        playhead = self.project.playhead_position
        self.timeline.pixels_per_second = max(self.timeline.min_pps,
                                               self.timeline.pixels_per_second / 2.0)
        visible_w = (self.timeline.width() - 80) / self.timeline.pixels_per_second
        self.timeline.scroll_x = max(0, playhead - visible_w * 0.5)
        self.timeline.update()

    # ─── Pro Tools sync ─────────────────────────────────────────────

    def _load_from_pro_tools(self):
        self.statusBar().showMessage("🔄 Synchronizacja z Pro Tools...")
        QApplication.processEvents()

        session_name = self.pt.get_session_name()
        if session_name:
            self.project.session_name = session_name
            self._session_label.setText(f"Sesja: {session_name}")
        else:
            self._session_label.setText("Sesja: (offline)")
            self.statusBar().showMessage("⚠️ Pro Tools niedostępny — tryb offline")
            if not self.project.tracks:
                self.project.add_track("Audio 1")
            return

        sr = self.pt.get_session_sample_rate()
        if sr:
            try:
                self.project.sample_rate = int(str(sr).replace("SR_", ""))
            except (ValueError, AttributeError):
                pass

        tc_rate = self.pt.get_session_timecode_rate()
        if tc_rate:
            rate_map = {"STCR_Fps23976": 23.976, "STCR_Fps24": 24.0, "STCR_Fps25": 25.0,
                        "STCR_Fps2997": 29.97, "STCR_Fps30": 30.0}
            self.project.timecode_rate = rate_map.get(tc_rate, 24.0)

        length = self.pt.get_session_length()
        if length:
            sec = self.project._time_string_to_seconds(length)
            if sec > 0:
                self.project.session_length = sec

        session_start = self.pt.get_session_start_time()
        if session_start:
            self.project.session_start = self.project._time_string_to_seconds(session_start)

        markers = self.pt.get_memory_locations()
        if markers:
            self.project.load_markers_from_pt(markers)

        video_path = self.pt.get_video_file_path()
        if video_path and Path(video_path).exists():
            self.project.video_path = video_path
            self._load_video(video_path)
        else:
            self.project.video_path = ''
            self.project.video_start = 0.0
            self.project.video_duration = 0.0
            if self._media_player:
                self._media_player.setSource(QUrl())
            self._video_window.show_placeholder('🎬 Brak wideo w sesji')

        if not self.project.tracks:
            self.project.add_track("Audio 1")

        content_start, _content_end = self.project.get_timeline_content_bounds()
        self.project.set_playhead(content_start)
        self.timeline.zoom_to_fit()
        self.statusBar().showMessage(
            f"✅ Synced: {len(self.project.markers)} markerów, "
            f"SR={self.project.sample_rate}, TC={self.project.timecode_rate}fps")

    def _load_video(self, path: str):
        try:
            start_seconds, duration_seconds = self._probe_video_metadata(path)
            self.project.video_start = start_seconds
            self.project.video_duration = duration_seconds
            self._video_window.show_video_surface()
            if self._media_player:
                self._media_player.setSource(QUrl.fromLocalFile(path))
                self._media_player.pause()
            if not self._video_window_auto_opened:
                self._video_toggle_button.setChecked(True)
                self._toggle_video_window(True)
                self._video_window_auto_opened = True
            self.statusBar().showMessage(
                f"🎬 Wideo: {Path(path).name} @ {self.project.seconds_to_timecode(start_seconds)}"
            )
            self.timeline.update()
        except Exception as e:
            print(f"❌ Video error: {e}")
            self._video_window.show_placeholder(f"❌ {e}")

    def _probe_video_metadata(self, path: str) -> tuple[float, float]:
        """Odczytaj TC startu i długość pliku video przez ffprobe."""
        start_seconds = 0.0
        duration_seconds = 0.0

        try:
            result = subprocess.run(
                [
                    'ffprobe',
                    '-v', 'error',
                    '-show_entries', 'format=duration:stream_tags=timecode',
                    '-of', 'json',
                    path,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            payload = json.loads(result.stdout or '{}')

            duration_seconds = float(payload.get('format', {}).get('duration', 0.0) or 0.0)

            for stream in payload.get('streams', []):
                timecode = (stream.get('tags') or {}).get('timecode')
                if timecode:
                    start_seconds = self.project._time_string_to_seconds(timecode)
                    break
        except FileNotFoundError:
            print('⚠️ ffprobe nie jest dostępny - start video = 0')
        except Exception as e:
            print(f'⚠️ Nie można odczytać metadata video: {e}')

        return start_seconds, duration_seconds

    def _timeline_to_video_seconds(self, timeline_seconds: float) -> float:
        return timeline_seconds - self.project.video_start

    def _is_video_active_at(self, timeline_seconds: float) -> bool:
        if self.project.video_duration <= 0:
            return False
        return self.project.video_start <= timeline_seconds <= self.project.video_end

    def _set_video_position_from_timeline(self, timeline_seconds: float):
        if not self._media_player or not self._media_player.source().isValid():
            return

        video_seconds = self._timeline_to_video_seconds(timeline_seconds)
        if self.project.video_duration > 0:
            video_seconds = max(0.0, min(video_seconds, self.project.video_duration))
        else:
            video_seconds = max(0.0, video_seconds)

        self._media_player.setPosition(int(video_seconds * 1000))

    def _toggle_video_window(self, checked):
        if checked:
            self._video_window.set_timecode(self.project.seconds_to_timecode(self.project.playhead_position))
            if self.project.video_path and Path(self.project.video_path).exists():
                self._video_window.show_video_surface()
            else:
                self._video_window.show_placeholder('🎬 Brak wideo w sesji')
            self._video_window.show()
            self._video_window.raise_()
            self._video_window.activateWindow()
        else:
            self._video_window.hide()

    def _on_video_window_visibility_changed(self, visible: bool):
        self._video_toggle_button.blockSignals(True)
        self._video_toggle_button.setChecked(visible)
        self._video_toggle_button.blockSignals(False)

    # ─── Event handlers ─────────────────────────────────────────────

    def _on_marker_selected(self, marker: MontageMarker):
        self.project.set_playhead(marker.start_seconds)
        self.timeline.scroll_to_time(marker.start_seconds)
        self._seek_video(marker.start_seconds)

    def _on_playhead_moved(self, seconds: float):
        self._seek_video(seconds)
        self._update_tc_display(seconds)

    def _update_tc_display(self, seconds: float):
        tc = self.project.seconds_to_timecode(seconds)
        self._tc_label.setText(tc)
        self._video_window.set_timecode(tc)

    def _seek_video(self, seconds: float):
        if self._media_player and self._media_player.source().isValid():
            self._set_video_position_from_timeline(seconds)
            if self._media_player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self._media_player.pause()

    def _toggle_timeline_playback(self):
        """Play/pause timeline — works with or without video, plays audio from clips"""
        if not hasattr(self, '_playback_timer'):
            self._playback_timer = QTimer(self)
            self._playback_timer.setInterval(33)  # ~30fps
            self._playback_timer.timeout.connect(self._advance_playhead)
            self._is_playing = False
            from PySide6.QtCore import QElapsedTimer
            self._elapsed_timer = QElapsedTimer()
            self._playing_clips = {}  # clip.id -> pygame.Channel

        if self._is_playing:
            self._playback_timer.stop()
            self._is_playing = False
            self._stop_all_clip_audio()
            if self._media_player and self._media_player.source().isValid():
                self._media_player.pause()
            self.statusBar().showMessage("⏸ Pauza")
        else:
            self._is_playing = True
            self._elapsed_timer.start()
            self._playback_timer.start()
            self._start_clips_at_playhead()
            if self._media_player and self._media_player.source().isValid():
                self._set_video_position_from_timeline(self.project.playhead_position)
                if self._is_video_active_at(self.project.playhead_position):
                    self._media_player.play()
                else:
                    self._media_player.pause()
            self.statusBar().showMessage("▶ Odtwarzanie")

    def _advance_playhead(self):
        """Advance playhead by actual elapsed time, manage clip audio"""
        elapsed_ms = self._elapsed_timer.restart()
        delta = elapsed_ms / 1000.0
        new_pos = self.project.playhead_position + delta
        self.project.set_playhead(new_pos)
        self.timeline.update()
        self._update_tc_display(new_pos)
        # Manage clip audio — start/stop clips as playhead moves
        self._update_clip_audio(new_pos)
        # Sync video position periodically
        if self._media_player and self._media_player.source().isValid():
            if self._is_video_active_at(new_pos):
                expected_pos = max(0.0, self._timeline_to_video_seconds(new_pos))
                video_pos = self._media_player.position() / 1000.0
                if self._media_player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                    self._set_video_position_from_timeline(new_pos)
                    self._media_player.play()
                elif abs(video_pos - expected_pos) > 0.5:
                    self._set_video_position_from_timeline(new_pos)
            elif self._media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                self._set_video_position_from_timeline(new_pos)
                self._media_player.pause()

    def _toggle_video_playback(self):
        """Legacy — redirect to timeline playback"""
        self._toggle_timeline_playback()

    # ─── Clip audio engine ──────────────────────────────────────────

    def _ensure_pygame_mixer(self):
        """Initialize pygame mixer if needed"""
        try:
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=48000, size=-16, channels=2, buffer=1024)
                pygame.mixer.set_num_channels(16)  # up to 16 simultaneous clips
            return True
        except Exception as e:
            print(f"⚠️ pygame mixer init error: {e}")
            return False

    def _get_clips_at_time(self, time_pos: float):
        """Return all clips that overlap the given time position"""
        result = []
        for track in self.project.tracks:
            for clip in track.clips:
                if clip.timeline_position <= time_pos < clip.timeline_end:
                    result.append(clip)
        return result

    def _start_clips_at_playhead(self):
        """Start playing all clips that overlap the current playhead"""
        if not self._ensure_pygame_mixer():
            return
        import pygame
        self._stop_all_clip_audio()
        clips = self._get_clips_at_time(self.project.playhead_position)
        for clip in clips:
            self._start_clip_audio(clip, self.project.playhead_position)

    def _start_clip_audio(self, clip, current_time: float):
        """Start playing a single clip from the correct offset"""
        try:
            import pygame
            import soundfile as sf
            import numpy as np

            if not Path(clip.file_path).exists():
                return

            # Calculate where in the source file to start
            offset_in_clip = current_time - clip.timeline_position
            source_pos = clip.source_in + offset_in_clip
            remaining = clip.source_out - source_pos

            if remaining <= 0.01:
                return

            # Read audio from offset
            info = sf.info(clip.file_path)
            start_frame = max(0, int(source_pos * info.samplerate))
            end_frame = min(int(clip.source_out * info.samplerate), info.frames)
            if end_frame <= start_frame:
                return

            data, sr = sf.read(clip.file_path, start=start_frame, stop=end_frame,
                               dtype='float32', always_2d=True)

            # Convert to pygame format: int16, match mixer frequency
            mixer_freq, mixer_size, mixer_channels = pygame.mixer.get_init()

            # Resample if needed (simple nearest-neighbor for speed)
            if sr != mixer_freq:
                ratio = mixer_freq / sr
                new_len = int(len(data) * ratio)
                indices = (np.arange(new_len) / ratio).astype(int)
                indices = np.clip(indices, 0, len(data) - 1)
                data = data[indices]

            # Match channel count
            if data.shape[1] == 1 and mixer_channels == 2:
                data = np.column_stack([data[:, 0], data[:, 0]])
            elif data.shape[1] == 2 and mixer_channels == 1:
                data = data.mean(axis=1, keepdims=True)
            elif data.shape[1] > 2:
                data = data[:, :mixer_channels]

            # Convert to int16
            audio_int16 = (data * 32767).astype(np.int16)

            sound = pygame.mixer.Sound(buffer=audio_int16.tobytes())
            channel = sound.play()
            if channel:
                self._playing_clips[clip.id] = {
                    'channel': channel,
                    'sound': sound,  # keep reference to prevent GC
                    'clip': clip
                }
        except Exception as e:
            print(f"⚠️ Clip audio start error ({clip.name}): {e}")

    def _update_clip_audio(self, current_time: float):
        """Start new clips entering playhead, stop clips that ended"""
        if not hasattr(self, '_playing_clips'):
            self._playing_clips = {}

        # Find clips that should be playing now
        active_clips = self._get_clips_at_time(current_time)
        active_ids = {c.id for c in active_clips}

        # Stop clips that are no longer under the playhead
        finished = [cid for cid in self._playing_clips if cid not in active_ids]
        for cid in finished:
            info = self._playing_clips.pop(cid)
            try:
                info['channel'].stop()
            except Exception:
                pass

        # Start clips that just entered the playhead
        for clip in active_clips:
            if clip.id not in self._playing_clips:
                self._start_clip_audio(clip, current_time)

    def _stop_all_clip_audio(self):
        """Stop all currently playing clip audio"""
        if not hasattr(self, '_playing_clips'):
            self._playing_clips = {}
            return
        for cid, info in self._playing_clips.items():
            try:
                info['channel'].stop()
            except Exception:
                pass
        self._playing_clips.clear()

    def _add_track(self):
        track = self.project.add_track()
        self.statusBar().showMessage(f"➕ {track.name}")

    # ─── Export ─────────────────────────────────────────────────

    def _export_to_pro_tools(self):
        total_clips = sum(len(t.clips) for t in self.project.tracks)
        if total_clips == 0:
            QMessageBox.information(self, "Export", "Brak clipów.")
            return

        tracks_with_clips = [t for t in self.project.tracks if t.clips]
        reply = QMessageBox.question(self, "Wyślij do Pro Tools",
            f"Eksportuj {total_clips} clipów na {len(tracks_with_clips)} ścieżkach?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            return

        progress = QProgressDialog("Eksport...", "Anuluj", 0, total_clips, self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.show()

        try:
            connected = self.pt._ensure_connected()
        except Exception as e:
            connected = False
            print(f"❌ PT connection error: {e}")
        if not connected:
            QMessageBox.warning(self, "Błąd", "Nie można połączyć z Pro Tools!")
            progress.close()
            return

        clip_idx = 0
        errors = []
        try:
            audio_files_path = self.pt._get_session_audio_files_path()
        except Exception:
            audio_files_path = None

        # Pobierz session sample rate aby konwertować pliki jeśli potrzeba
        session_sr = None
        try:
            session_sr = self.pt.get_session_sample_rate()
            if session_sr:
                print(f"📊 Session sample rate: {session_sr} Hz")
        except Exception as e:
            print(f"⚠️ Nie można pobrać session sample rate: {e}")

        for track in tracks_with_clips:
            if progress.wasCanceled():
                break
            progress.setLabelText(f"Tworzę ścieżkę: {track.name}...")
            QApplication.processEvents()

            # Sprawdź format pierwszego clipu (mono/stereo)
            num_channels = 1  # domyślnie mono
            try:
                import soundfile as sf
                if track.clips:
                    first_clip = track.clips[0]
                    if Path(first_clip.file_path).exists():
                        info = sf.info(first_clip.file_path)
                        num_channels = info.channels
                        print(f"📻 Track '{track.name}' format: {num_channels} kanałów")
            except Exception as e:
                print(f"⚠️ Nie można sprawdzić formatu: {e}")

            # Utwórz ścieżki w PT - dla stereo 2 x mono (L+R)
            if num_channels == 2:
                # Stereo -> 2 ścieżki mono
                created = self.pt.create_tracks(2, f"Montage_{track.name}", "TFormat_Mono")
                if not created or len(created) < 2:
                    errors.append(f"Track '{track.name}' stereo creation failed")
                    clip_idx += len(track.clips)
                    continue
                pt_track_L = created[0]  # (name, id)
                pt_track_R = created[1]
                print(f"  ✅ Utworzono 2 ścieżki mono: {pt_track_L[0]}, {pt_track_R[0]}")
            else:
                # Mono -> 1 ścieżka mono
                created = self.pt.create_tracks(1, f"Montage_{track.name}", "TFormat_Mono")
                if not created:
                    errors.append(f"Track '{track.name}' creation failed")
                    clip_idx += len(track.clips)
                    continue
                pt_track_L = created[0]
                pt_track_R = None

            pt_track_name, pt_track_id = pt_track_L
            
            # Importuj clipy na tę ścieżkę
            for clip in track.clips:
                if progress.wasCanceled():
                    break
                clip_idx += 1
                progress.setValue(clip_idx)
                progress.setLabelText(f"[{clip_idx}/{total_clips}] {clip.name}")
                QApplication.processEvents()
                try:
                    prepared = self._prepare_clip_file(clip, audio_files_path, session_sr)
                    if not prepared:
                        errors.append(f"Prepare: {clip.name}")
                        continue
                    timecode = self.project.seconds_to_samples(clip.timeline_position)
                    
                    # Sprawdź czy plik jest stereo - jeśli tak, rozdziel na L i R
                    import soundfile as sf
                    info = sf.info(prepared)
                    is_stereo = info.channels == 2
                    
                    print(f"\n{'='*80}")
                    print(f"CLIP: {clip.name}")
                    print(f"  File: {prepared}")
                    print(f"  Channels: {info.channels}")
                    print(f"  Timeline pos: {clip.timeline_position:.3f}s")
                    print(f"  Timecode (samples): {timecode}")
                    
                    if is_stereo and pt_track_R:
                        # Plik stereo - rozdziel na L i R
                        print(f"  🎧 Stereo - splitting to L+R")
                        data, sr = sf.read(prepared, dtype='float32')
                        
                        # Zapisz L i R jako osobne mono pliki
                        temp_dir = Path(prepared).parent
                        l_path = temp_dir / f"{Path(prepared).stem}_L.wav"
                        r_path = temp_dir / f"{Path(prepared).stem}_R.wav"
                        
                        sf.write(str(l_path), data[:, 0], sr, subtype='PCM_24')
                        sf.write(str(r_path), data[:, 1], sr, subtype='PCM_24')
                        
                        # Import L na pierwszą ścieżkę
                        print(f"  → Importing L to {pt_track_L[0]} (ID: {pt_track_L[1]})")
                        clip_id_l = self.pt._import_audio_to_clip_list(str(l_path), copy_to_session=True)
                        if clip_id_l:
                            spotted = self.pt.spot_clip_to_track(
                                clip_id_l, pt_track_L[1], timecode, "TLType_Samples")
                            print(f"  → L spot result: {spotted}")
                        
                        # Import R na drugą ścieżkę
                        print(f"  → Importing R to {pt_track_R[0]} (ID: {pt_track_R[1]})")
                        clip_id_r = self.pt._import_audio_to_clip_list(str(r_path), copy_to_session=True)
                        if clip_id_r:
                            spotted = self.pt.spot_clip_to_track(
                                clip_id_r, pt_track_R[1], timecode, "TLType_Samples")
                            print(f"  → R spot result: {spotted}")
                        
                        if clip_id_l and clip_id_r:
                            print(f"  ✅ SUCCESS stereo L+R")
                            continue
                        else:
                            print(f"  ⚠️ Stereo import failed, trying fallback")
                            success, msg = self.pt.spot_via_ptsl(
                                prepared, timecode=timecode, copy_to_session=True)
                            if not success:
                                errors.append(f"Import: {clip.name}")
                    else:
                        # Plik mono - normalny import
                        print(f"  Target track: {pt_track_name} (ID: {pt_track_id})")
                        
                        # Próba 1: ImportAudioToClipList + Spot do konkretnej ścieżki
                        print(f"  → Trying ImportAudioToClipList...")
                        clip_id = self.pt._import_audio_to_clip_list(prepared, copy_to_session=True)
                        print(f"  → Got clip_id: {clip_id}")
                        
                        if clip_id:
                            # Spot na naszą ścieżkę
                            print(f"  → Spotting to track {pt_track_id} at {timecode}...")
                            spotted = self.pt.spot_clip_to_track(
                                clip_id, pt_track_id, timecode, "TLType_Samples")
                            print(f"  → Spot result: {spotted}")
                            if spotted:
                                print(f"  ✅ SUCCESS via PTSL")
                                continue  # Sukces!
                        
                        # Fallback: spot_via_ptsl (utworzy nową ścieżkę)
                        print(f"  ⚠️ Fallback - will create new track")
                        success, msg = self.pt.spot_via_ptsl(
                            prepared, timecode=timecode, copy_to_session=True)
                        print(f"  → Fallback result: {success}, {msg}")
                        
                        if not success:
                            errors.append(f"Import: {clip.name}")
                except Exception as e:
                    print(f"  ❌ Exception: {e}")
                    import traceback
                    traceback.print_exc()
                    errors.append(f"{clip.name}: {e}")

        progress.close()
        if errors:
            QMessageBox.warning(self, "Export", f"Błędy:\n" + "\n".join(errors[:10]))
        else:
            QMessageBox.information(self, "Export", f"✅ {total_clips} clipów wyeksportowanych!")

    def _prepare_clip_file(self, clip, audio_files_path, session_sr=None):
        try:
            import soundfile as sf
            import numpy as np
            import librosa
            source_path = Path(clip.file_path)
            if not source_path.exists():
                return None
            info = sf.info(clip.file_path)
            file_sr = int(info.samplerate)
            
            # Check if sample rate conversion is needed
            needs_resample = session_sr and file_sr != session_sr
            needs_trim = clip.source_in > 0.05 or abs(clip.source_out - info.duration) > 0.05
            
            if needs_trim or needs_resample:
                # Load audio
                data, sr = sf.read(clip.file_path, dtype='float32')
                
                # Trim if needed
                if needs_trim:
                    start_s = max(0, int(clip.source_in * sr))
                    end_s = min(len(data), int(clip.source_out * sr))
                    data = data[start_s:end_s]
                
                # Resample if needed
                if needs_resample:
                    print(f"🔄 Resampling {source_path.name}: {file_sr}Hz → {session_sr}Hz")
                    if data.ndim == 1:
                        data = librosa.resample(data, orig_sr=sr, target_sr=session_sr)
                    else:
                        # Multi-channel - resample each channel
                        resampled = []
                        for ch in range(data.shape[1]):
                            resampled.append(librosa.resample(data[:, ch], orig_sr=sr, target_sr=session_sr))
                        data = np.column_stack(resampled)
                    sr = session_sr
                
                temp_name = f"Montage_{source_path.stem}_{clip.id}.wav"
                dest = Path(audio_files_path) / temp_name if audio_files_path else Path(tempfile.gettempdir()) / temp_name
                sf.write(str(dest), data, sr, subtype='PCM_24')
                return str(dest)
            else:
                # No conversion needed - just copy
                if audio_files_path:
                    dest = Path(audio_files_path) / source_path.name
                    if not dest.exists():
                        shutil.copy2(source_path, dest)
                    return str(dest)
                return clip.file_path
        except Exception as e:
            print(f"❌ Clip prepare error: {e}")
            return None

    def closeEvent(self, event):
        total_clips = sum(len(t.clips) for t in self.project.tracks)
        if total_clips > 0:
            reply = QMessageBox.question(self, "Zamknij",
                f"Masz {total_clips} clipów. Zamknąć?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        if self._media_player:
            self._media_player.stop()
        self._stop_library_preview_audio()
        if self._video_window:
            self._video_window._allow_close = True
            self._video_window.close()
        self._stop_all_clip_audio()
        try:
            import pygame
            pygame.mixer.music.stop()
        except Exception:
            pass
        event.accept()
