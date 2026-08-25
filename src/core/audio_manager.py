"""
AudioManager - zarządzanie plikami audio i metadanymi
"""

from PySide6.QtCore import QObject, Signal, QThread
from pathlib import Path
import os
import subprocess
from mutagen import File as MutagenFile
from mutagen.id3 import ID3NoHeaderError
import json
import sys
from typing import List, Dict, Optional
import struct
import wave


POWER_LEVEL_LABELS = {
    '1': 'Niska',
    '2': 'Średnia',
    '3': 'Duża',
}

SPACE_LEVEL_LABELS = {
    '0': 'Brak',
    '1': 'Mała',
    '2': 'Średnia',
    '3': 'Duża',
}

NUMERIC_METADATA_FIELDS = {
    'peak_db',
    'rms_db',
    'lufs_integrated',
    'dynamic_range_db',
    'estimated_reverb_sec',
    'spectral_centroid_hz',
    'spectral_bandwidth_hz',
    'spectral_rolloff_hz',
    'transient_density',
    'zero_crossing_rate',
}

LIBPRO_ANALYSIS_FIELDS = (
    'peak_db',
    'rms_db',
    'lufs_integrated',
    'dynamic_range_db',
    'estimated_reverb_sec',
    'spectral_centroid_hz',
    'spectral_bandwidth_hz',
    'spectral_rolloff_hz',
    'transient_density',
    'zero_crossing_rate',
)


def normalize_sound_types(sound_type_value: str, sound_types_value: str) -> str:
    """Połącz główną kategorię z listą typów dźwięku do jednego pola filtrów."""
    values = []

    if sound_type_value:
        values.append(sound_type_value.strip().lower())

    if sound_types_value:
        values.extend([
            value.strip().lower()
            for value in sound_types_value.split(',')
            if value.strip()
        ])

    deduplicated = []
    for value in values:
        if value and value not in deduplicated:
            deduplicated.append(value)

    return ','.join(deduplicated)


def normalize_power_label(level: str, fallback_label: str) -> str:
    """Znormalizuj poziom mocy do spójnej etykiety UI."""
    normalized_level = str(level or '').strip()
    if normalized_level in POWER_LEVEL_LABELS:
        return POWER_LEVEL_LABELS[normalized_level]
    return str(fallback_label or '').strip().capitalize()


def normalize_space_label(level: str, fallback_label: str) -> str:
    """Znormalizuj poziom przestrzeni do spójnej etykiety UI."""
    normalized_level = str(level or '').strip()
    if normalized_level in SPACE_LEVEL_LABELS:
        return SPACE_LEVEL_LABELS[normalized_level]
    return str(fallback_label or '').strip().capitalize()


def classify_duration_bucket(duration_seconds: float) -> str:
    """Klasyfikuj długość pliku do prostych filtrów UI."""
    if duration_seconds <= 0:
        return ''
    if duration_seconds <= 0.1:
        return 'Impuls'
    if duration_seconds <= 1.0:
        return 'Krótki'
    if duration_seconds <= 10.0:
        return 'Średni'
    if duration_seconds <= 60.0:
        return 'Długi'
    return 'Bardzo długi'


def normalize_numeric_metadata(value):
    """Znormalizuj tekstowe wartości metadanych libpro do float, jeśli to możliwe."""
    if value in ('', None):
        return None

    if isinstance(value, (int, float)):
        return float(value)

    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def normalize_file_info(file_info: Dict) -> Dict:
    """Usuń legacy pola i dopełnij pola potrzebne do filtrowania."""
    normalized = {
        key: value
        for key, value in file_info.items()
        if not key.startswith('ai_')
    }

    normalized.setdefault('sound_type', '')
    normalized.setdefault('sound_types', '')
    normalized.setdefault('power_label', '')
    normalized.setdefault('power_level', '')
    normalized.setdefault('space_label', '')
    normalized.setdefault('space_level', '')

    normalized['sound_types'] = normalize_sound_types(
        normalized.get('sound_type', ''),
        normalized.get('sound_types', ''),
    )
    normalized['power_label'] = normalize_power_label(
        normalized.get('power_level', ''),
        normalized.get('power_label', ''),
    )
    normalized['space_label'] = normalize_space_label(
        normalized.get('space_level', ''),
        normalized.get('space_label', ''),
    )

    for field_name in NUMERIC_METADATA_FIELDS:
        normalized[field_name] = normalize_numeric_metadata(normalized.get(field_name))

    normalized['duration_bucket'] = classify_duration_bucket(float(normalized.get('duration') or 0.0))
    return normalized


def needs_libpro_metadata_refresh(file_info: Dict) -> bool:
    """Sprawdź, czy zapisany rekord powinien zostać uzupełniony o nowe pola libpro."""
    path_value = file_info.get('path', '')
    if not path_value:
        return False

    file_path = Path(path_value)
    if file_path.suffix.lower() != '.wav' or not file_path.exists():
        return False

    has_libpro_metadata = any([
        file_info.get('sound_type'),
        file_info.get('sound_types'),
        file_info.get('power_level'),
        file_info.get('space_level'),
        file_info.get('advanced_has_id3_in_wav'),
    ])
    if not has_libpro_metadata:
        return False

    return any(file_info.get(field_name) in ('', None) for field_name in LIBPRO_ANALYSIS_FIELDS)

# Dodatkowe biblioteki do zaawansowanego odczytu metadanych
try:
    import soundfile as sf
except ImportError:
    sf = None
    
try:
    from pymediainfo import MediaInfo
except ImportError:
    MediaInfo = None

class AudioFileScanner(QThread):
    """Wątek do skanowania plików audio w folderach"""
    
    file_found = Signal(dict)  # Sygnał znalezienia pliku
    finished_scanning = Signal(list)  # Sygnał zakończenia skanowania
    progress_update = Signal(str, int, int)  # folder_path, current, total
    scanning_folder = Signal(str)  # Aktualnie skanowany folder
    
    def __init__(self, folders: List[str]):
        super().__init__()
        self.folders = folders
        self.supported_formats = {
            '.mp3', '.wav', '.flac', '.aac', '.m4a', '.ogg', 
            '.wma', '.aiff', '.au', '.m4p', '.opus', '.3gp'
        }
        self.should_stop = False
        
    def stop_scanning(self):
        """Zatrzymaj skanowanie"""
        self.should_stop = True
        
    def run(self):
        """Skanuj foldery w poszukiwaniu plików audio"""
        print(f"🔍 AudioFileScanner.run() rozpoczęte dla {len(self.folders)} folderów")
        all_files = []
        
        # Najpierw policz wszystkie pliki audio
        total_files = 0
        print("📊 Liczenie plików...")
        for folder in self.folders:
            if self.should_stop:
                break
            folder_path = Path(folder)
            print(f"📁 Sprawdzam folder: {folder_path}")
            if folder_path.exists():
                try:
                    file_count = 0
                    for file_path in folder_path.rglob('*'):
                        if (file_path.is_file() and 
                            file_path.suffix.lower() in self.supported_formats):
                            total_files += 1
                            file_count += 1
                    print(f"  ✅ Znaleziono {file_count} plików audio w {folder_path}")
                except PermissionError:
                    print(f"❌ Brak uprawnień do odczytu folderu: {folder_path}")
                    continue
                except Exception as e:
                    print(f"❌ Błąd podczas skanowania folderu {folder_path}: {e}")
                    continue
            else:
                print(f"❌ Folder nie istnieje: {folder_path}")
        
        print(f"📊 Łącznie znaleziono {total_files} plików audio do przetworzenia")
        
        # Teraz przetwarzaj pliki
        processed_files = 0
        print("🔄 Rozpoczynam przetwarzanie plików...")
        
        for folder in self.folders:
            if self.should_stop:
                break
                
            folder_path = Path(folder)
            if not folder_path.exists():
                continue
                
            print(f"🔄 Przetwarzam folder: {folder_path}")
            self.scanning_folder.emit(str(folder_path))
            
            try:
                for file_path in folder_path.rglob('*'):
                    if self.should_stop:
                        break
                        
                    if (file_path.is_file() and 
                        file_path.suffix.lower() in self.supported_formats):
                        
                        print(f"  🎵 Przetwarzam: {file_path.name}")
                        file_info = self.extract_file_info(file_path)
                        if file_info:
                            all_files.append(file_info)
                            self.file_found.emit(file_info)
                            print(f"    ✅ Pomyślnie przetworzono")
                        else:
                            print(f"    ❌ Błąd przetwarzania")
                            
                        processed_files += 1
                        self.progress_update.emit(str(folder_path), processed_files, total_files)
            except PermissionError:
                print(f"❌ Brak uprawnień do przetwarzania folderu: {folder_path}")
                continue
            except Exception as e:
                print(f"❌ Błąd podczas przetwarzania folderu {folder_path}: {e}")
                continue
                        
        print(f"🎉 Skanowanie zakończone! Przetworzono {processed_files} plików, utworzono {len(all_files)} rekordów")
        if not self.should_stop:
            self.finished_scanning.emit(all_files)
        
    def extract_advanced_wav_metadata(self, file_path: Path) -> Dict[str, str]:
        """Wydobądź zaawansowane metadane z plików WAV (BWF, INFO, iXML)"""
        metadata = {}
        
        try:
            # Spróbuj MediaInfo jeśli dostępne
            if MediaInfo:
                media_info = MediaInfo.parse(str(file_path))
                for track in media_info.tracks:
                    if hasattr(track, 'track_type') and track.track_type == 'Audio':
                        # Sprawdź wszystkie dostępne atrybuty
                        for attr_name in dir(track):
                            if not attr_name.startswith('_') and hasattr(track, attr_name):
                                value = getattr(track, attr_name)
                                if value and str(value).strip():
                                    metadata[f"mediainfo_{attr_name}"] = str(value)
        except Exception as e:
            print(f"    ⚠️  MediaInfo błąd: {e}")
        
        try:
            # Ręczny odczyt chunków WAV
            with open(file_path, 'rb') as f:
                # Sprawdź czy to jest plik WAV
                riff_header = f.read(12)
                if riff_header[:4] == b'RIFF' and riff_header[8:12] == b'WAVE':
                    # Czytaj chunki
                    while True:
                        try:
                            chunk_header = f.read(8)
                            if len(chunk_header) < 8:
                                break
                                
                            chunk_id = chunk_header[:4]
                            chunk_size = struct.unpack('<I', chunk_header[4:8])[0]
                            
                            # BWF bext chunk (Broadcast Wave Format)
                            if chunk_id == b'bext':
                                bext_data = f.read(min(chunk_size, 602))  # bext ma stały rozmiar
                                if len(bext_data) >= 602:
                                    description = bext_data[:256].decode('ascii', errors='ignore').strip('\x00')
                                    originator = bext_data[256:288].decode('ascii', errors='ignore').strip('\x00')
                                    originator_ref = bext_data[288:320].decode('ascii', errors='ignore').strip('\x00')
                                    origination_date = bext_data[320:330].decode('ascii', errors='ignore').strip('\x00')
                                    origination_time = bext_data[330:338].decode('ascii', errors='ignore').strip('\x00')
                                    
                                    if description: metadata['bwf_description'] = description
                                    if originator: metadata['bwf_originator'] = originator
                                    if originator_ref: metadata['bwf_originator_ref'] = originator_ref
                                    if origination_date: metadata['bwf_date'] = origination_date
                                    if origination_time: metadata['bwf_time'] = origination_time
                            
                            # INFO chunk (RIFF INFO)
                            elif chunk_id == b'INFO':
                                info_data = f.read(chunk_size)
                                # INFO chunk zawiera pod-chunki
                                info_pos = 0
                                while info_pos < len(info_data) - 8:
                                    try:
                                        sub_id = info_data[info_pos:info_pos+4]
                                        sub_size = struct.unpack('<I', info_data[info_pos+4:info_pos+8])[0]
                                        sub_data = info_data[info_pos+8:info_pos+8+sub_size]
                                        
                                        if sub_id == b'INAM': # Title
                                            metadata['info_title'] = sub_data.decode('ascii', errors='ignore').strip('\x00')
                                        elif sub_id == b'IART': # Artist
                                            metadata['info_artist'] = sub_data.decode('ascii', errors='ignore').strip('\x00')
                                        elif sub_id == b'ICMT': # Comment
                                            metadata['info_comment'] = sub_data.decode('ascii', errors='ignore').strip('\x00')
                                        elif sub_id == b'ISFT': # Software
                                            metadata['info_software'] = sub_data.decode('ascii', errors='ignore').strip('\x00')
                                        elif sub_id == b'ICRD': # Creation date
                                            metadata['info_date'] = sub_data.decode('ascii', errors='ignore').strip('\x00')
                                        elif sub_id == b'IGNR': # Genre
                                            metadata['info_genre'] = sub_data.decode('ascii', errors='ignore').strip('\x00')
                                        elif sub_id == b'IKEY': # Keywords
                                            metadata['info_keywords'] = sub_data.decode('ascii', errors='ignore').strip('\x00')
                                        elif sub_id == b'ISBJ': # Subject
                                            metadata['info_subject'] = sub_data.decode('ascii', errors='ignore').strip('\x00')
                                        
                                        info_pos += 8 + sub_size
                                        if sub_size % 2: # Padding
                                            info_pos += 1
                                    except:
                                        break
                            
                            # iXML chunk (Pro Tools itp.)
                            elif chunk_id == b'iXML':
                                ixml_data = f.read(chunk_size)
                                ixml_text = ixml_data.decode('utf-8', errors='ignore').strip('\x00')
                                if ixml_text:
                                    metadata['ixml_data'] = ixml_text[:500]  # Pierwszy kawałek
                            
                            # ID3 chunk w WAV
                            elif chunk_id == b'id3 ':
                                metadata['has_id3_in_wav'] = 'True'
                                f.seek(chunk_size, 1)  # Pomiń
                            
                            else:
                                # Pomiń nieznane chunki
                                f.seek(chunk_size, 1)
                                
                            # Padding
                            if chunk_size % 2:
                                f.read(1)
                                
                        except struct.error:
                            break
                        except Exception as e:
                            print(f"    ⚠️  Błąd chunka {chunk_id}: {e}")
                            break
        except Exception as e:
            print(f"    ⚠️  Błąd odczytu WAV: {e}")
        
        return metadata
        
    def extract_file_info(self, file_path: Path) -> Optional[Dict]:
        """Wydobądź informacje o pliku audio z zaawansowanymi metadanymi"""
        try:
            # Podstawowe informacje o pliku
            stat = file_path.stat()
            file_info = {
                'path': str(file_path),
                'name': file_path.stem,
                'format': file_path.suffix[1:].lower(),
                'size': stat.st_size,
                'folder': str(file_path.parent),
                'modified': stat.st_mtime,
                
                # Rozszerzone metadane audio
                'title': file_path.stem,
                'artist': 'Nieznany',
                'album': 'Nieznany',
                'album_artist': '',
                'year': '',
                'date': '',
                'genre': '',
                'track': '',
                'track_total': '',
                'disc': '',
                'disc_total': '',
                'composer': '',
                'performer': '',
                'conductor': '',
                'label': '',
                'catalog': '',
                'copyright': '',
                'comment': '',
                'description': '',
                'lyrics': '',
                'bpm': '',
                'key': '',
                'mood': '',
                'style': '',
                'encoder': '',
                'encoding_settings': '',
                'sound_type': '',
                'sound_types': '',
                'power_label': '',
                'power_level': '',
                'space_label': '',
                'space_level': '',
                'peak_db': None,
                'rms_db': None,
                'lufs_integrated': None,
                'dynamic_range_db': None,
                'estimated_reverb_sec': None,
                'spectral_centroid_hz': None,
                'spectral_bandwidth_hz': None,
                'spectral_rolloff_hz': None,
                'transient_density': None,
                'zero_crossing_rate': None,
                'source_file': '',
                'export_date': '',
                'name_pl': '',
                'name_en': '',
                'duration_bucket': '',
                
                # Informacje techniczne
                'duration': 0,
                'bitrate': 0,
                'sample_rate': 0,
                'channels': 0,
                'bit_depth': 0,
                'codec': '',
                'bitrate_mode': '',  # CBR, VBR, ABR
                'compression': '',
            }
            
            # Próbuj wydobyć metadane
            try:
                audio_file = MutagenFile(file_path)
                if audio_file is not None:
                    # Informacje techniczne
                    if hasattr(audio_file, 'info'):
                        info = audio_file.info
                        file_info['duration'] = getattr(info, 'length', 0)
                        file_info['bitrate'] = getattr(info, 'bitrate', 0)
                        file_info['sample_rate'] = getattr(info, 'sample_rate', 0)
                        file_info['channels'] = getattr(info, 'channels', 0)
                        file_info['codec'] = getattr(info, 'codec', '')
                        
                        # Tryb bitrate
                        if hasattr(info, 'bitrate_mode'):
                            mode = getattr(info, 'bitrate_mode')
                            if hasattr(mode, 'name'):
                                file_info['bitrate_mode'] = mode.name
                    
                    # Metadane z tagów
                    tags = audio_file.tags
                    if tags:
                        # Podstawowe tagi
                        file_info['title'] = self.get_tag_value(tags, [
                            'TIT2', 'TITLE', '\xa9nam', 'Title'
                        ]) or file_path.stem
                        
                        file_info['artist'] = self.get_tag_value(tags, [
                            'TPE1', 'ARTIST', '\xa9ART', 'Artist'
                        ]) or 'Nieznany'
                        
                        file_info['album'] = self.get_tag_value(tags, [
                            'TALB', 'ALBUM', '\xa9alb', 'Album'
                        ]) or 'Nieznany'
                        
                        file_info['album_artist'] = self.get_tag_value(tags, [
                            'TPE2', 'ALBUMARTIST', '\xa9aAR', 'AlbumArtist'
                        ]) or ''
                        
                        # Data i rok
                        year_value = self.get_tag_value(tags, [
                            'TDRC', 'YEAR', '\xa9day', 'Date', 'TYER'
                        ])
                        if year_value:
                            file_info['year'] = str(year_value)[:4] if len(str(year_value)) >= 4 else str(year_value)
                            file_info['date'] = str(year_value)
                        
                        file_info['genre'] = self.get_tag_value(tags, [
                            'TCON', 'GENRE', '\xa9gen', 'Genre'
                        ]) or ''
                        
                        # Numer utworu
                        track_value = self.get_tag_value(tags, [
                            'TRCK', 'TRACKNUMBER', 'trkn', 'Track'
                        ])
                        if track_value:
                            track_str = str(track_value)
                            if '/' in track_str:
                                parts = track_str.split('/')
                                file_info['track'] = parts[0].strip()
                                file_info['track_total'] = parts[1].strip() if len(parts) > 1 else ''
                            else:
                                file_info['track'] = track_str
                        
                        # Numer płyty
                        disc_value = self.get_tag_value(tags, [
                            'TPOS', 'DISCNUMBER', 'disk', 'Disc'
                        ])
                        if disc_value:
                            disc_str = str(disc_value)
                            if '/' in disc_str:
                                parts = disc_str.split('/')
                                file_info['disc'] = parts[0].strip()
                                file_info['disc_total'] = parts[1].strip() if len(parts) > 1 else ''
                            else:
                                file_info['disc'] = disc_str
                        
                        # Dodatkowe metadane
                        file_info['composer'] = self.get_tag_value(tags, [
                            'TCOM', 'COMPOSER', '\xa9wrt', 'Composer'
                        ]) or ''
                        
                        file_info['performer'] = self.get_tag_value(tags, [
                            'TPE3', 'PERFORMER', 'Performer'
                        ]) or ''
                        
                        file_info['conductor'] = self.get_tag_value(tags, [
                            'TPE3', 'CONDUCTOR', 'Conductor'
                        ]) or ''
                        
                        file_info['label'] = self.get_tag_value(tags, [
                            'TPUB', 'PUBLISHER', 'Label'
                        ]) or ''
                        
                        file_info['comment'] = self.get_tag_value(tags, [
                            'COMM', 'COMMENT', '\xa9cmt', 'Comment'
                        ]) or ''
                        
                        file_info['description'] = self.get_tag_value(tags, [
                            'DESC', 'DESCRIPTION', 'TIT3', 'desc', '\xa9desc', 'Description',
                            'COMM::Description', 'COMM::eng', 'TIT3', 'SUBTITLE', 'subtitle',
                            'INFO', 'info', 'COMMENTS', 'comments', '\xa9cmt',
                            'TXXX:libpro_description_pl', 'TXXX:libpro_description_en',
                            'COMM:libpro:pol', 'COMM:libpro_en:eng'
                        ]) or ''

                        if not file_info['comment']:
                            file_info['comment'] = self.get_tag_value(tags, [
                                'COMM:libpro:pol', 'COMM:libpro_en:eng'
                            ]) or ''

                        file_info['sound_type'] = self.get_tag_value(tags, [
                            'TXXX:libpro_auto_category'
                        ]) or ''

                        file_info['sound_types'] = self.get_tag_value(tags, [
                            'TXXX:libpro_sound_types'
                        ]) or ''

                        file_info['power_label'] = self.get_tag_value(tags, [
                            'TXXX:libpro_intensity_label'
                        ]) or ''

                        file_info['power_level'] = self.get_tag_value(tags, [
                            'TXXX:libpro_intensity_level'
                        ]) or ''

                        file_info['space_label'] = self.get_tag_value(tags, [
                            'TXXX:libpro_space_label'
                        ]) or ''

                        file_info['space_level'] = self.get_tag_value(tags, [
                            'TXXX:libpro_space_level'
                        ]) or ''

                        file_info['peak_db'] = self.get_tag_value(tags, [
                            'TXXX:libpro_peak_db'
                        ])

                        file_info['rms_db'] = self.get_tag_value(tags, [
                            'TXXX:libpro_rms_db'
                        ])

                        file_info['lufs_integrated'] = self.get_tag_value(tags, [
                            'TXXX:libpro_lufs_integrated'
                        ])

                        file_info['dynamic_range_db'] = self.get_tag_value(tags, [
                            'TXXX:libpro_dynamic_range_db'
                        ])

                        file_info['estimated_reverb_sec'] = self.get_tag_value(tags, [
                            'TXXX:libpro_estimated_reverb_sec'
                        ])

                        file_info['spectral_centroid_hz'] = self.get_tag_value(tags, [
                            'TXXX:libpro_spectral_centroid_hz'
                        ])

                        file_info['spectral_bandwidth_hz'] = self.get_tag_value(tags, [
                            'TXXX:libpro_spectral_bandwidth_hz'
                        ])

                        file_info['spectral_rolloff_hz'] = self.get_tag_value(tags, [
                            'TXXX:libpro_spectral_rolloff_hz'
                        ])

                        file_info['transient_density'] = self.get_tag_value(tags, [
                            'TXXX:libpro_transient_density'
                        ])

                        file_info['zero_crossing_rate'] = self.get_tag_value(tags, [
                            'TXXX:libpro_zero_crossing_rate'
                        ])

                        file_info['source_file'] = self.get_tag_value(tags, [
                            'TXXX:libpro_source_file'
                        ]) or ''

                        file_info['export_date'] = self.get_tag_value(tags, [
                            'TXXX:libpro_export_date'
                        ]) or ''

                        file_info['name_pl'] = self.get_tag_value(tags, [
                            'TXXX:libpro_name_pl'
                        ]) or ''

                        file_info['name_en'] = self.get_tag_value(tags, [
                            'TXXX:libpro_name_en'
                        ]) or ''

                        libpro_bit_depth = self.get_tag_value(tags, [
                            'TXXX:libpro_bit_depth'
                        ])
                        if libpro_bit_depth and not file_info.get('bit_depth'):
                            try:
                                file_info['bit_depth'] = int(float(libpro_bit_depth))
                            except ValueError:
                                pass
                        
                        file_info['bpm'] = self.get_tag_value(tags, [
                            'TBPM', 'BPM', 'tmpo', 'BeatsPerMinute'
                        ]) or ''
                        
                        file_info['key'] = self.get_tag_value(tags, [
                            'TKEY', 'INITIALKEY', 'Key'
                        ]) or ''
                        
                        file_info['encoder'] = self.get_tag_value(tags, [
                            'TSSE', 'ENCODER', '\xa9too', 'Encoder'
                        ]) or ''
                        
            except Exception as e:
                print(f"Błąd podczas odczytu metadanych {file_path}: {e}")
            
            # � ZAAWANSOWANY ODCZYT METADANYCH WAV
            if file_path.suffix.lower() == '.wav':
                print(f"  📡 Próbuję zaawansowany odczyt metadanych WAV...")
                advanced_metadata = self.extract_advanced_wav_metadata(file_path)
                if advanced_metadata:
                    print(f"  ✅ Znaleziono {len(advanced_metadata)} zaawansowanych metadanych!")
                    for key, value in advanced_metadata.items():
                        print(f"    🏷️  {key}: {repr(value)}")
                    
                    # Przypisz niektóre z zaawansowanych metadanych do standardowych pól
                    if 'bwf_description' in advanced_metadata and not file_info.get('description'):
                        file_info['description'] = advanced_metadata['bwf_description']
                    if 'info_comment' in advanced_metadata and not file_info.get('comment'):
                        file_info['comment'] = advanced_metadata['info_comment']
                    if 'info_title' in advanced_metadata and not file_info.get('title'):
                        file_info['title'] = advanced_metadata['info_title']
                    if 'info_artist' in advanced_metadata and file_info.get('artist') == 'Nieznany':
                        file_info['artist'] = advanced_metadata['info_artist']
                    if 'info_subject' in advanced_metadata and not file_info.get('description'):
                        file_info['description'] = advanced_metadata['info_subject']
                    if 'info_keywords' in advanced_metadata and not file_info.get('description'):
                        file_info['description'] = advanced_metadata['info_keywords']
                    
                    # Dodaj wszystkie zaawansowane metadane jako dodatkowe pola
                    for key, value in advanced_metadata.items():
                        file_info[f'advanced_{key}'] = value
                else:
                    print(f"  ❌ Nie znaleziono zaawansowanych metadanych WAV")
            
            # �🔍 SZCZEGÓŁOWE DEBUGOWANIE METADANYCH PODCZAS IMPORTU
            print(f"\n{'='*100}")
            print(f"🎵 IMPORT PLIKU: {file_path.name}")
            print(f"📂 Ścieżka: {file_path}")
            print(f"{'='*100}")
            
            # Pokaż wszystkie wydobyte metadane
            print(f"📊 WYDOBYTE METADANE:")
            for key, value in sorted(file_info.items()):
                if value:  # Pokaż tylko niepuste wartości
                    print(f"  ✅ {key}: {repr(value)}")
                else:
                    print(f"  ❌ {key}: PUSTE")
            
            # Sprawdź surowe tagi mutagen jeśli są dostępne
            try:
                audio_file = MutagenFile(file_path)
                if audio_file and audio_file.tags:
                    print(f"\n🏷️ SUROWE TAGI MUTAGEN:")
                    print(f"  Typ pliku: {type(audio_file)}")
                    if hasattr(audio_file.tags, 'items'):
                        for tag_key, tag_value in sorted(audio_file.tags.items()):
                            print(f"    {tag_key}: {repr(tag_value)}")
                    
                    # Sprawdź specjalnie tagi description
                    print(f"\n🎯 SPRAWDZENIE TAGÓW DESCRIPTION:")
                    description_tags = [
                        'DESC', 'DESCRIPTION', 'TIT3', 'desc', '\xa9desc', 'Description',
                        'COMM', 'COMMENT', '\xa9cmt', 'Comment', 'comment',
                        'COMM::Description', 'COMM::eng', 'SUBTITLE', 'subtitle',
                        'INFO', 'info', 'COMMENTS', 'comments', 'TXXX:DESCRIPTION'
                    ]
                    
                    found_any = False
                    for desc_tag in description_tags:
                        if desc_tag in audio_file.tags:
                            value = audio_file.tags[desc_tag]
                            print(f"    ✅ {desc_tag}: {repr(value)}")
                            found_any = True
                    
                    if not found_any:
                        print(f"    ❌ Nie znaleziono żadnych tagów description")
                        
                else:
                    print(f"\n❌ Brak tagów w pliku lub błąd odczytu")
                    
            except Exception as e:
                print(f"\n❌ Błąd podczas sprawdzania surowych tagów: {e}")
            
            print(f"{'='*100}\n")

            return normalize_file_info(file_info)
            
        except Exception as e:
            print(f"Błąd podczas przetwarzania pliku {file_path}: {e}")
            return None
            
    def get_tag_value(self, tags, possible_keys):
        """Pobierz wartość tagu, próbując różne klucze"""
        for key in possible_keys:
            if key in tags:
                value = tags[key]
                if hasattr(value, 'text') and value.text:
                    text_value = value.text
                    if isinstance(text_value, list) and len(text_value) > 0:
                        return str(text_value[0])
                    return str(text_value)
                if hasattr(value, 'value') and value.value:
                    raw_value = value.value
                    if isinstance(raw_value, list) and len(raw_value) > 0:
                        return str(raw_value[0])
                    return str(raw_value)
                if isinstance(value, list) and len(value) > 0:
                    return str(value[0])
                return str(value)
        return None

class AudioManager(QObject):
    """Manager do zarządzania plikami audio"""
    
    files_added = Signal(list)  # Sygnał dodania nowych plików
    scanning_progress = Signal(str)  # Sygnał postępu skanowania
    file_processed = Signal(dict)  # Sygnał przetworzenia pojedynczego pliku
    scanning_folder_changed = Signal(str)  # Zmiana skanowanego folderu
    progress_update = Signal(int, int)  # current, total
    scanning_finished = Signal()  # Zakończenie skanowania
    
    def __init__(self):
        super().__init__()
        self.audio_files = []  # Lista wszystkich plików audio
        self.scanner = None
        self.cleanup_legacy_ai_files()
        # load_library() będzie wywołane po podłączeniu sygnałów w main_window
        
    def get_library_db_path(self) -> Path:
        """Zwraca ścieżkę do pliku bazy danych biblioteki"""
        # Użyj folderu danych aplikacji, jeśli to możliwe
        app_data_path = Path(os.getenv('APPDATA') or os.path.expanduser('~/.local/share'))
        if sys.platform == 'darwin':
            app_data_path = Path.home() / 'Library' / 'Application Support'
        
        library_dir = app_data_path / 'BibliotekarzV2'
        library_dir.mkdir(parents=True, exist_ok=True)
        return library_dir / 'audio_library.json'

    def cleanup_legacy_ai_files(self):
        """Usuń pozostałości po poprzednim module AI."""
        base_path = self.get_library_db_path().with_name('audio_ai_index.sqlite')
        for suffix in ('', '-shm', '-wal'):
            legacy_path = Path(f"{base_path}{suffix}")
            if legacy_path.exists():
                try:
                    legacy_path.unlink()
                except OSError as err:
                    print(f"⚠️ Nie udało się usunąć starego pliku AI: {legacy_path} ({err})")

    def strip_ai_metadata(self, file_info: Dict) -> Dict:
        """Usuń legacy pola AI z danych pliku."""
        return normalize_file_info(file_info)

    def save_library(self):
        """Zapisz bibliotekę audio do pliku JSON"""
        db_path = self.get_library_db_path()
        try:
            with open(db_path, 'w', encoding='utf-8') as f:
                json.dump(self.audio_files, f, indent=4)
            print(f"📚 Biblioteka zapisana w {db_path}")
        except Exception as e:
            print(f"Błąd podczas zapisywania biblioteki: {e}")
            
    def load_library(self):
        """Wczytaj bibliotekę audio z pliku JSON"""
        db_path = self.get_library_db_path()
        if db_path.exists():
            try:
                with open(db_path, 'r', encoding='utf-8') as f:
                    loaded_files = json.load(f)
                refreshed_files = []
                refresh_scanner = AudioFileScanner([])
                did_refresh_any_file = False

                for file_info in loaded_files:
                    normalized_file_info = self.strip_ai_metadata(file_info)

                    if needs_libpro_metadata_refresh(normalized_file_info):
                        refreshed_file_info = refresh_scanner.extract_file_info(Path(normalized_file_info['path']))
                        if refreshed_file_info:
                            normalized_file_info = self.strip_ai_metadata(refreshed_file_info)
                            did_refresh_any_file = True

                    refreshed_files.append(normalized_file_info)

                self.audio_files = refreshed_files
                print(f"📚 Biblioteka wczytana z {db_path}. Znaleziono {len(self.audio_files)} plików.")

                if did_refresh_any_file:
                    print("🔄 Uzupełniono starsze rekordy biblioteki o nowe pola metadanych libpro.")

                self.save_library()

                # Wyślij sygnał o pliku tylko jeśli lista nie jest pusta
                if self.audio_files:
                    self.files_added.emit(self.audio_files)
            except Exception as e:
                print(f"Błąd podczas wczytywania biblioteki: {e}")
                self.audio_files = []
        else:
            print("Nie znaleziono pliku biblioteki. Start z pustą biblioteką.")
            self.audio_files = []
        
    def clear_library(self):
        """Czyści obecną bibliotekę plików audio."""
        print("🗑️ Czyszczenie biblioteki audio...")
        self.audio_files = []
        
        # Zapisz pustą bibliotekę do pliku
        self.save_library()
        
        # Wyślij sygnał o pustej bibliotece
        self.files_added.emit(self.audio_files)
        print("📡 Wysłano sygnał z pustą biblioteką")
        
        # Alternatywnie można usunąć plik całkowicie
        # db_path = self.get_library_db_path()
        # if db_path.exists():
        #     try:
        #         os.remove(db_path)
        #         print(f"🗑️ Usunięto plik bazy danych: {db_path}")
        #     except OSError as e:
        #         print(f"❌ Błąd podczas usuwania pliku bazy danych: {e}")

    def add_folders(self, folders: List[str]):
        """Dodaj foldery do biblioteki, zachowując istniejące pliki."""
        print(f"🚀 AudioManager.add_folders() wywołane z {len(folders)} folderami:")
        for folder in folders:
            print(f"  📁 {folder}")
        
        # NIE czyśćmy starą bibliotekę - dodajemy do istniejącej!
        # self.clear_library() - USUNIĘTE
        
        if not folders:
            print("🗑️ Otrzymano pustą listę folderów - nic do dodania")
            return
            
        self.scanning_progress.emit("Rozpoczynam skanowanie nowych folderów...")
        
        # Uruchom skanowanie w osobnym wątku
        print("🔄 Tworzę AudioFileScanner...")
        self.scanner = AudioFileScanner(folders)
        self.scanner.file_found.connect(self.on_file_found)
        self.scanner.finished_scanning.connect(self.on_scanning_finished)
        self.scanner.progress_update.connect(self.on_progress_update)
        self.scanner.scanning_folder.connect(self.on_scanning_folder_changed)
        print("🔄 Uruchamiam wątek skanowania...")
        self.scanner.start()
        print("✅ Wątek skanowania uruchomiony")
        
    def stop_scanning(self):
        """Zatrzymaj skanowanie"""
        if self.scanner and self.scanner.isRunning():
            self.scanner.stop_scanning()
            self.scanner.wait(3000)  # Czekaj max 3 sekundy
            
    def on_file_found(self, file_info: Dict):
        """Obsługa znalezienia nowego pliku"""
        file_info = self.strip_ai_metadata(file_info)
        # Sprawdź czy plik już istnieje w bibliotece
        existing_paths = [f['path'] for f in self.audio_files]
        if file_info['path'] not in existing_paths:
            self.audio_files.append(file_info)

            self.file_processed.emit(file_info)
            
    def on_progress_update(self, folder_path: str, current: int, total: int):
        """Obsługa aktualizacji postępu"""
        self.progress_update.emit(current, total)
        
    def on_scanning_folder_changed(self, folder_path: str):
        """Obsługa zmiany skanowanego folderu"""
        self.scanning_folder_changed.emit(folder_path)
        
    def on_scanning_finished(self, all_files: List[Dict]):
        """Obsługa zakończenia skanowania"""
        unique_files = len(set(f['path'] for f in self.audio_files))
        self.scanning_progress.emit(f"Skanowanie zakończone! Znaleziono {unique_files} unikalnych plików audio")
        self.files_added.emit(self.audio_files)
        self.save_library()
        self.scanning_finished.emit()
        
    def get_all_files(self) -> List[Dict]:
        """Zwróć wszystkie pliki audio"""
        return self.audio_files
        
    def send_to_pro_tools(self, file_info: Dict) -> bool:
        """Wyślij ścieżkę pliku do schowka (symulacja dla Pro Tools)"""
        if not file_info or 'path' not in file_info:
            return False
            
        file_path = file_info['path']
        
        try:
            # Użyj pbcopy na macOS
            process = subprocess.Popen(['pbcopy'], stdin=subprocess.PIPE, text=True)
            process.communicate(input=file_path)
            print(f"📋 Skopiowano do schowka: {file_path}")
            return True
        except Exception as e:
            print(f"Błąd podczas kopiowania do schowka: {e}")
            return False
        
    def search_files(self, query: str) -> List[Dict]:
        """Wyszukaj pliki według zapytania - przeszukuje wszystkie metadane"""
        if not query:
            return self.audio_files.copy()
            
        query_lower = query.lower()
        results = []
        
        for file_info in self.audio_files:
            # Przeszukuj wszystkie pola metadanych
            searchable_fields = [
                'name', 'title', 'artist', 'album', 'album_artist',
                'genre', 'composer', 'performer', 'conductor',
                'year', 'date', 'label', 'comment', 'description', 'key', 'mood',
                'style', 'track', 'disc', 'bpm', 'encoder'
            ]
            
            searchable_text = ' '.join([
                str(file_info.get(field, '')) for field in searchable_fields
            ]).lower()
            
            # Sprawdź także format pliku i folder
            searchable_text += f" {file_info.get('format', '')} {Path(file_info.get('folder', '')).name}"
            
            if query_lower in searchable_text:
                results.append(file_info)
                
        return results
        
    def get_files_in_folder(self, folder_path: str) -> List[Dict]:
        """Zwróć pliki z konkretnego folderu"""
        return [f for f in self.audio_files if f.get('folder', '').startswith(folder_path)]
        
    def refresh_library(self):
        """Odśwież bibliotekę - sprawdź zmiany w plikach"""
        # Pobierz unikalne foldery z biblioteki
        folders = list(set(f.get('folder', '') for f in self.audio_files))
        folders = [f for f in folders if f and Path(f).exists()]
        
        if folders:
            # Wyczyść bibliotekę i przeskanuj ponownie
            self.audio_files.clear()
            self.add_folders(folders)
            
    def get_statistics(self) -> Dict:
        """Zwróć statystyki biblioteki"""
        if not self.audio_files:
            return {
                'total_files': 0,
                'total_duration': 0,
                'total_size': 0,
                'formats': {},
                'artists': 0,
                'albums': 0
            }
            
        total_duration = sum(f.get('duration', 0) for f in self.audio_files)
        total_size = sum(f.get('size', 0) for f in self.audio_files)
        
        formats = {}
        for file_info in self.audio_files:
            fmt = file_info.get('format', 'unknown')
            formats[fmt] = formats.get(fmt, 0) + 1
            
        unique_artists = len(set(f.get('artist', 'Nieznany') for f in self.audio_files))
        unique_albums = len(set(f.get('album', 'Nieznany') for f in self.audio_files))
        
        return {
            'total_files': len(self.audio_files),
            'total_duration': total_duration,
            'total_size': total_size,
            'formats': formats,
            'artists': unique_artists,
            'albums': unique_albums
        }
