"""
MontageProject — model danych dla trybu montażu.

Przechowuje ścieżki audio, clipy, markery i ustawienia sesji.
"""

import json
import os
from pathlib import Path
from typing import Optional, List, Dict, Tuple
from dataclasses import dataclass, field, asdict
from PySide6.QtCore import QObject, Signal


@dataclass
class FadeInfo:
    """Fade (Pro Tools-style)"""
    enabled: bool = False
    length: float = 0.5              # Długość fade w sekundach
    curve: str = "standard"          # "linear", "standard", "equal_power", "s_curve"


@dataclass
class MontageClip:
    """Pojedynczy clip audio na timeline montażu"""
    id: str = ""                     # Unikalny identyfikator
    file_path: str = ""              # Ścieżka do pliku źródłowego
    name: str = ""                   # Wyświetlana nazwa
    timeline_position: float = 0.0   # Pozycja na timeline (sekundy)
    source_in: float = 0.0           # Początek w pliku źródłowym (sekundy)
    source_out: float = 0.0          # Koniec w pliku źródłowym (sekundy)
    duration: float = 0.0            # Długość clipu na timeline (sekundy)
    color_index: int = 0             # Indeks koloru (0-15)
    muted: bool = False              # Wyciszony
    volume: float = 1.0              # Głośność (0.0-1.0)
    fade_in: FadeInfo = field(default_factory=FadeInfo)   # Fade in
    fade_out: FadeInfo = field(default_factory=FadeInfo)  # Fade out

    def __post_init__(self):
        if not self.id:
            import uuid
            self.id = str(uuid.uuid4())[:8]
        if self.duration <= 0 and self.source_out > self.source_in:
            self.duration = self.source_out - self.source_in

    @property
    def timeline_end(self) -> float:
        return self.timeline_position + self.duration


@dataclass
class MontageTrack:
    """Ścieżka audio na timeline montażu"""
    id: str = ""
    name: str = "Track"
    clips: List[MontageClip] = field(default_factory=list)
    muted: bool = False
    solo: bool = False
    height: int = 60        # Wysokość ścieżki w px
    color_index: int = 0

    def __post_init__(self):
        if not self.id:
            import uuid
            self.id = str(uuid.uuid4())[:8]

    def add_clip(self, clip: MontageClip):
        self.clips.append(clip)
        self.clips.sort(key=lambda c: c.timeline_position)

    def remove_clip(self, clip_id: str):
        self.clips = [c for c in self.clips if c.id != clip_id]

    def get_clip_at(self, time_pos: float) -> Optional[MontageClip]:
        for clip in self.clips:
            if clip.timeline_position <= time_pos <= clip.timeline_end:
                return clip
        return None


@dataclass
class MontageMarker:
    """Marker z Pro Tools"""
    number: int = 0
    name: str = ""
    start_time: str = ""       # Surowy string z PT (samples lub TC)
    end_time: str = ""
    start_seconds: float = 0.0  # Skonwertowany na sekundy
    end_seconds: float = 0.0
    time_properties: str = ""   # TProperties_Marker lub TProperties_Selection
    comments: str = ""
    color_index: int = 0


# ─── Kolory ścieżek/clipów ───────────────────────────────────

TRACK_COLORS = [
    "#4a90e2",  # niebieski
    "#e24a4a",  # czerwony
    "#4ae24a",  # zielony
    "#e2c94a",  # żółty
    "#9b59b6",  # fioletowy
    "#e27a4a",  # pomarańczowy
    "#4ae2c9",  # turkusowy
    "#e24a90",  # różowy
    "#7a4ae2",  # indigo
    "#4ae27a",  # limonkowy
    "#e2904a",  # miedziany
    "#4a7ae2",  # kobaltowy
    "#c94ae2",  # magenta
    "#4ae2e2",  # cyjanowy
    "#e2e24a",  # złoty
    "#8e8e8e",  # szary
]


class MontageProject(QObject):
    """
    Główny model danych projektu montażowego.
    Przechowuje ścieżki, clipy, markery i ustawienia timeline.
    """

    # Sygnały
    tracks_changed = Signal()       # Zmiana w ścieżkach/clipach
    playhead_changed = Signal(float)  # Zmiana pozycji playhead (sekundy)
    markers_loaded = Signal()       # Markery załadowane
    project_modified = Signal()     # Cokolwiek się zmieniło

    def __init__(self):
        super().__init__()
        self.tracks: List[MontageTrack] = []
        self.markers: List[MontageMarker] = []

        # Timeline settings
        self.playhead_position: float = 0.0   # sekundy
        self.session_length: float = 300.0     # sekundy (domyślnie 5 min)
        self.session_start: float = 0.0        # sekundy
        self.sample_rate: int = 48000
        self.timecode_rate: float = 24.0       # fps
        self.session_name: str = ""

        # Video
        self.video_path: Optional[str] = None
        self.video_start: float = 0.0
        self.video_duration: float = 0.0

        # Track counter
        self._track_counter = 0

    # ─── Ścieżki ───────────────────────────────────────────

    def add_track(self, name: str = "") -> MontageTrack:
        """Dodaj nową ścieżkę"""
        self._track_counter += 1
        if not name:
            name = f"Audio {self._track_counter}"
        color_idx = (self._track_counter - 1) % len(TRACK_COLORS)
        track = MontageTrack(name=name, color_index=color_idx)
        self.tracks.append(track)
        self.tracks_changed.emit()
        self.project_modified.emit()
        return track

    def remove_track(self, track_id: str):
        """Usuń ścieżkę po ID"""
        self.tracks = [t for t in self.tracks if t.id != track_id]
        self.tracks_changed.emit()
        self.project_modified.emit()

    def get_track(self, track_id: str) -> Optional[MontageTrack]:
        for t in self.tracks:
            if t.id == track_id:
                return t
        return None

    @property
    def active_track(self) -> Optional[MontageTrack]:
        """Pierwsza ścieżka (lub None)"""
        return self.tracks[0] if self.tracks else None

    # ─── Clipy ──────────────────────────────────────────────

    def add_clip_to_track(self, track_id: str, file_path: str, name: str,
                          timeline_pos: float, source_in: float = 0.0,
                          source_out: float = 0.0, duration: float = 0.0) -> Optional[MontageClip]:
        """Dodaj clip do ścieżki"""
        track = self.get_track(track_id)
        if not track:
            return None

        if duration <= 0 and source_out > source_in:
            duration = source_out - source_in
        elif duration <= 0:
            # Oblicz z pliku
            try:
                import soundfile as sf
                info = sf.info(file_path)
                duration = info.duration
                source_out = duration
            except Exception:
                duration = 1.0
                source_out = 1.0

        clip = MontageClip(
            file_path=file_path,
            name=name,
            timeline_position=timeline_pos,
            source_in=source_in,
            source_out=source_out,
            duration=duration,
            color_index=track.color_index,
        )
        track.add_clip(clip)
        self.tracks_changed.emit()
        self.project_modified.emit()
        return clip

    def remove_clip(self, track_id: str, clip_id: str):
        track = self.get_track(track_id)
        if track:
            track.remove_clip(clip_id)
            self.tracks_changed.emit()
            self.project_modified.emit()

    def move_clip(self, track_id: str, clip_id: str, new_position: float):
        track = self.get_track(track_id)
        if track:
            for clip in track.clips:
                if clip.id == clip_id:
                    clip.timeline_position = max(0.0, new_position)
                    break
            track.clips.sort(key=lambda c: c.timeline_position)
            self.tracks_changed.emit()
            self.project_modified.emit()

    # ─── Playhead ───────────────────────────────────────────

    def set_playhead(self, position: float):
        # Use max of session_length and total clip duration so playhead can reach all clips
        max_pos = max(self.session_length, self.get_total_duration())
        self.playhead_position = max(0.0, min(position, max_pos))
        self.playhead_changed.emit(self.playhead_position)

    @property
    def video_end(self) -> float:
        if self.video_duration <= 0:
            return self.video_start
        return self.video_start + self.video_duration

    # ─── Markery ────────────────────────────────────────────

    def load_markers_from_pt(self, pt_markers: list):
        """Załaduj markery z danych Pro Tools"""
        self.markers.clear()
        for m in pt_markers:
            marker = MontageMarker(
                number=m.get('number', 0),
                name=m.get('name', ''),
                start_time=m.get('start_time', ''),
                end_time=m.get('end_time', ''),
                time_properties=m.get('time_properties', ''),
                comments=m.get('comments', ''),
                color_index=m.get('color_index', 0),
            )
            # Próba konwersji start_time na sekundy
            marker.start_seconds = self._time_string_to_seconds(marker.start_time)
            marker.end_seconds = self._time_string_to_seconds(marker.end_time)
            self.markers.append(marker)

        self.markers.sort(key=lambda m: m.start_seconds)
        print(f"📍 Załadowano {len(self.markers)} markerów do projektu montażowego")
        self.markers_loaded.emit()

    def _time_string_to_seconds(self, time_str: str) -> float:
        """Konwertuj string czasowy na sekundy (heurystyka)"""
        if not time_str:
            return 0.0
        try:
            # Spróbuj jako samples (czysty numer)
            val = float(time_str)
            if val > 100000:  # Prawdopodobnie samples
                return val / self.sample_rate
            return val
        except ValueError:
            pass
        try:
            # Format TC: HH:MM:SS:FF lub HH:MM:SS.mmm
            parts = time_str.replace(';', ':').split(':')
            if len(parts) == 4:
                h, m, s, f = [float(p) for p in parts]
                return h * 3600 + m * 60 + s + f / self.timecode_rate
            elif len(parts) == 3:
                h, m, s = [float(p) for p in parts]
                return h * 3600 + m * 60 + s
        except (ValueError, ZeroDivisionError):
            pass
        return 0.0

    def seconds_to_timecode(self, seconds: float) -> str:
        """Konwertuj sekundy na timecode string HH:MM:SS:FF"""
        if seconds < 0:
            seconds = 0
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        f = int((seconds % 1) * self.timecode_rate)
        return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"

    def seconds_to_samples(self, seconds: float) -> str:
        """Konwertuj sekundy na samples string"""
        return str(int(seconds * self.sample_rate))

    # ─── Serializacja ───────────────────────────────────────

    def to_dict(self) -> dict:
        """Eksport do dict (do zapisu JSON)"""
        return {
            'session_name': self.session_name,
            'session_length': self.session_length,
            'session_start': self.session_start,
            'sample_rate': self.sample_rate,
            'timecode_rate': self.timecode_rate,
            'video_path': self.video_path,
            'video_start': self.video_start,
            'video_duration': self.video_duration,
            'tracks': [
                {
                    'id': t.id,
                    'name': t.name,
                    'color_index': t.color_index,
                    'clips': [asdict(c) for c in t.clips],
                }
                for t in self.tracks
            ],
        }

    def get_total_duration(self) -> float:
        """Oblicz sumaryczny czas trwania (ostatni clip end)"""
        max_end = 0.0
        for track in self.tracks:
            for clip in track.clips:
                max_end = max(max_end, clip.timeline_end)
        for marker in self.markers:
            max_end = max(max_end, marker.start_seconds, marker.end_seconds)
        max_end = max(max_end, self.video_end)
        return max(max_end, 60.0)  # Min 60s

    def get_timeline_content_bounds(self) -> Tuple[float, float]:
        """Zwróć realny zakres zawartości timeline do sensownego zoomowania."""
        starts: List[float] = []
        ends: List[float] = []

        for track in self.tracks:
            for clip in track.clips:
                starts.append(clip.timeline_position)
                ends.append(clip.timeline_end)

        for marker in self.markers:
            starts.append(marker.start_seconds)
            ends.append(max(marker.start_seconds, marker.end_seconds))

        if self.video_path and self.video_duration > 0:
            starts.append(self.video_start)
            ends.append(self.video_end)

        if not starts or not ends:
            return 0.0, 60.0

        content_start = min(starts)
        content_end = max(ends)
        if content_end <= content_start:
            content_end = content_start + 60.0
        return content_start, content_end
