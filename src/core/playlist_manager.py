"""
PlaylistManager - zarządzanie playlistami
"""

from PySide6.QtCore import QObject, Signal
from pathlib import Path
import json
from typing import List, Dict, Optional

class PlaylistManager(QObject):
    """Manager do zarządzania playlistami"""
    
    playlist_added = Signal(str)  # Sygnał dodania playlisty
    playlist_removed = Signal(str)  # Sygnał usunięcia playlisty
    playlist_updated = Signal(str)  # Sygnał aktualizacji playlisty
    
    def __init__(self):
        super().__init__()
        self.playlists = {}  # {'playlist_name': {'files': [...], 'metadata': {...}}}
        # Używaj Application Support zamiast bieżącego katalogu
        self.playlists_file = self._get_playlists_path()
        self.load_playlists()
    
    def _get_playlists_path(self) -> Path:
        """Zwróć ścieżkę do pliku playlist w Application Support"""
        import platform
        if platform.system() == 'Darwin':  # macOS
            app_support = Path.home() / 'Library' / 'Application Support' / 'BibliotekarzV2'
        elif platform.system() == 'Windows':
            app_support = Path.home() / 'AppData' / 'Roaming' / 'BibliotekarzV2'
        else:  # Linux
            app_support = Path.home() / '.config' / 'BibliotekarzV2'
        
        # Utwórz katalog jeśli nie istnieje
        app_support.mkdir(parents=True, exist_ok=True)
        return app_support / 'playlists.json'
        
    def create_playlist(self, name: str, description: str = "") -> bool:
        """Utwórz nową playlistę"""
        if name in self.playlists:
            return False
            
        self.playlists[name] = {
            'files': [],
            'metadata': {
                'description': description,
                'created': self.get_current_timestamp(),
                'modified': self.get_current_timestamp(),
                'total_duration': 0,
                'file_count': 0
            }
        }
        
        self.save_playlists()
        self.playlist_added.emit(name)
        return True
        
    def delete_playlist(self, name: str) -> bool:
        """Usuń playlistę"""
        if name not in self.playlists:
            return False
            
        del self.playlists[name]
        self.save_playlists()
        self.playlist_removed.emit(name)
        return True
        
    def rename_playlist(self, old_name: str, new_name: str) -> bool:
        """Zmień nazwę playlisty"""
        if old_name not in self.playlists or new_name in self.playlists:
            return False
            
        playlist_data = self.playlists.pop(old_name)
        playlist_data['metadata']['modified'] = self.get_current_timestamp()
        self.playlists[new_name] = playlist_data
        
        self.save_playlists()
        self.playlist_removed.emit(old_name)
        self.playlist_added.emit(new_name)
        return True
        
    def add_files_to_playlist(self, playlist_name: str, file_paths: List[str]) -> bool:
        """Dodaj pliki do playlisty"""
        if playlist_name not in self.playlists:
            return False
            
        playlist = self.playlists[playlist_name]
        existing_files = set(playlist['files'])
        
        new_files = []
        for file_path in file_paths:
            if file_path not in existing_files:
                new_files.append(file_path)
                playlist['files'].append(file_path)
                
        if new_files:
            self.update_playlist_metadata(playlist_name)
            self.save_playlists()
            self.playlist_updated.emit(playlist_name)
            
        return len(new_files) > 0
        
    def remove_file_from_playlist(self, playlist_name: str, file_path: str) -> bool:
        """Usuń plik z playlisty"""
        if playlist_name not in self.playlists:
            return False
            
        playlist = self.playlists[playlist_name]
        if file_path in playlist['files']:
            playlist['files'].remove(file_path)
            self.update_playlist_metadata(playlist_name)
            self.save_playlists()
            self.playlist_updated.emit(playlist_name)
            return True
            
        return False
        
    def move_file_in_playlist(self, playlist_name: str, from_index: int, to_index: int) -> bool:
        """Przenieś plik w playliście"""
        if playlist_name not in self.playlists:
            return False
            
        playlist = self.playlists[playlist_name]
        files = playlist['files']
        
        if 0 <= from_index < len(files) and 0 <= to_index < len(files):
            file_path = files.pop(from_index)
            files.insert(to_index, file_path)
            
            self.update_playlist_metadata(playlist_name)
            self.save_playlists()
            self.playlist_updated.emit(playlist_name)
            return True
            
        return False
        
    def get_playlist_files(self, playlist_name: str) -> List[str]:
        """Zwróć pliki z playlisty"""
        if playlist_name in self.playlists:
            return self.playlists[playlist_name]['files'].copy()
        return []
        
    def get_all_playlists(self) -> List[str]:
        """Zwróć nazwy wszystkich playlist"""
        return list(self.playlists.keys())
        
    def get_playlist_info(self, playlist_name: str) -> Optional[Dict]:
        """Zwróć informacje o playliście"""
        if playlist_name in self.playlists:
            return {
                'name': playlist_name,
                'files': self.playlists[playlist_name]['files'].copy(),
                'metadata': self.playlists[playlist_name]['metadata'].copy()
            }
        return None
        
    def update_playlist_metadata(self, playlist_name: str):
        """Aktualizuj metadane playlisty"""
        if playlist_name not in self.playlists:
            return
            
        playlist = self.playlists[playlist_name]
        metadata = playlist['metadata']
        
        # Aktualizuj podstawowe statystyki
        metadata['file_count'] = len(playlist['files'])
        metadata['modified'] = self.get_current_timestamp()
        
        # Tutaj można dodać obliczanie całkowitego czasu trwania
        # jeśli mamy dostęp do audio managera
        # metadata['total_duration'] = self.calculate_total_duration(playlist['files'])
        
    def calculate_total_duration(self, file_paths: List[str], audio_manager=None) -> float:
        """Oblicz całkowity czas trwania playlist"""
        if not audio_manager:
            return 0.0
            
        total_duration = 0.0
        all_files = audio_manager.get_all_files()
        file_durations = {f['path']: f.get('duration', 0) for f in all_files}
        
        for file_path in file_paths:
            total_duration += file_durations.get(file_path, 0)
            
        return total_duration
        
    def export_playlist(self, playlist_name: str, export_path: str, format_type: str = "m3u") -> bool:
        """Eksportuj playlistę do pliku"""
        if playlist_name not in self.playlists:
            return False
            
        try:
            playlist = self.playlists[playlist_name]
            export_file = Path(export_path)
            
            if format_type.lower() == "m3u":
                self.export_m3u_playlist(playlist, export_file)
            elif format_type.lower() == "json":
                self.export_json_playlist(playlist_name, playlist, export_file)
            else:
                return False
                
            return True
            
        except Exception as e:
            print(f"Błąd podczas eksportu playlisty: {e}")
            return False
            
    def export_m3u_playlist(self, playlist: Dict, export_file: Path):
        """Eksportuj playlistę do formatu M3U"""
        with open(export_file, 'w', encoding='utf-8') as f:
            f.write("#EXTM3U\n")
            f.write(f"#PLAYLIST:{export_file.stem}\n")
            
            for file_path in playlist['files']:
                f.write(f"{file_path}\n")
                
    def export_json_playlist(self, playlist_name: str, playlist: Dict, export_file: Path):
        """Eksportuj playlistę do formatu JSON"""
        export_data = {
            'name': playlist_name,
            'files': playlist['files'],
            'metadata': playlist['metadata']
        }
        
        with open(export_file, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2)
            
    def import_playlist(self, import_path: str, playlist_name: str = None) -> Optional[str]:
        """Importuj playlistę z pliku"""
        import_file = Path(import_path)
        if not import_file.exists():
            return None
            
        try:
            if import_file.suffix.lower() == ".m3u":
                return self.import_m3u_playlist(import_file, playlist_name)
            elif import_file.suffix.lower() == ".json":
                return self.import_json_playlist(import_file, playlist_name)
            else:
                return None
                
        except Exception as e:
            print(f"Błąd podczas importu playlisty: {e}")
            return None
            
    def import_m3u_playlist(self, import_file: Path, playlist_name: str = None) -> str:
        """Importuj playlistę z formatu M3U"""
        if not playlist_name:
            playlist_name = import_file.stem
            
        # Upewnij się że nazwa jest unikalna
        original_name = playlist_name
        counter = 1
        while playlist_name in self.playlists:
            playlist_name = f"{original_name} ({counter})"
            counter += 1
            
        file_paths = []
        with open(import_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    # Sprawdź czy ścieżka istnieje
                    if Path(line).exists():
                        file_paths.append(line)
                        
        # Utwórz playlistę
        self.create_playlist(playlist_name)
        self.add_files_to_playlist(playlist_name, file_paths)
        
        return playlist_name
        
    def import_json_playlist(self, import_file: Path, playlist_name: str = None) -> str:
        """Importuj playlistę z formatu JSON"""
        with open(import_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        imported_name = playlist_name or data.get('name', import_file.stem)
        
        # Upewnij się że nazwa jest unikalna
        original_name = imported_name
        counter = 1
        while imported_name in self.playlists:
            imported_name = f"{original_name} ({counter})"
            counter += 1
            
        # Sprawdź które pliki istnieją
        valid_files = []
        for file_path in data.get('files', []):
            if Path(file_path).exists():
                valid_files.append(file_path)
                
        # Utwórz playlistę
        description = data.get('metadata', {}).get('description', '')
        self.create_playlist(imported_name, description)
        self.add_files_to_playlist(imported_name, valid_files)
        
        return imported_name
        
    def save_playlists(self):
        """Zapisz playlisty do pliku"""
        try:
            with open(self.playlists_file, 'w', encoding='utf-8') as f:
                json.dump(self.playlists, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Błąd podczas zapisywania playlist: {e}")
            
    def load_playlists(self):
        """Wczytaj playlisty z pliku (obsługa różnych formatów)"""
        try:
            if self.playlists_file.exists() and self.playlists_file.stat().st_size > 0:
                with open(self.playlists_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    # Obsługa formatu: 1) {'playlists': {...}} 2) bezpośredniego dictu
                    if isinstance(data, dict) and 'playlists' in data and isinstance(data['playlists'], dict):
                        playlists_data = data['playlists']
                    elif isinstance(data, dict):
                        playlists_data = data
                    else:
                        print("Nieznany format pliku playlist. Resetuję playlisty.")
                        playlists_data = {}
                    self.playlists = {}
                    # Konwersja i naprawa starych formatów
                    for name, content in playlists_data.items():
                        if isinstance(content, list):  # stary format: lista ścieżek
                            self.playlists[name] = {
                                'files': [{'path': p} for p in content],
                                'metadata': {
                                    'created': self.get_current_timestamp(),
                                    'modified': self.get_current_timestamp(),
                                    'file_count': len(content)
                                }
                            }
                        elif isinstance(content, dict):  # nowy format
                            files = content.get('files', [])
                            # naprawa nieprawidłowych elementów
                            files_fixed = []
                            for f in files:
                                if isinstance(f, dict) and 'path' in f:
                                    files_fixed.append(f)
                                elif isinstance(f, str):
                                    files_fixed.append({'path': f})
                            self.playlists[name] = {
                                'files': files_fixed,
                                'metadata': content.get('metadata', {})
                            }
                        else:
                            # pusty format
                            self.playlists[name] = {'files': [], 'metadata': {}}
                # Aktualizacja metadanych
                for pname in self.playlists:
                    self.update_playlist_metadata(pname)
            else:
                self.playlists = {}
        except json.JSONDecodeError as e:
            print(f"Błąd dekodowania JSON w pliku playlist: {e}. Tworzę nowy plik.")
            self.playlists = {}
            self.save_playlists()
        except Exception as e:
            print(f"Nieoczekiwany błąd podczas wczytywania playlist: {e}")
            self.playlists = {}

    def get_current_timestamp(self) -> str:
        """Zwróć aktualny timestamp"""
        from datetime import datetime
        return datetime.now().isoformat()
        
    def cleanup_invalid_files(self, audio_manager):
        """Usuń nieistniejące pliki z playlist"""
        if not audio_manager:
            return
            
        valid_paths = set(f['path'] for f in audio_manager.get_all_files())
        changes_made = False
        
        for playlist_name in self.playlists:
            playlist = self.playlists[playlist_name]
            original_count = len(playlist['files'])
            
            # Filtruj tylko istniejące pliki
            playlist['files'] = [f for f in playlist['files'] if f in valid_paths]
            
            if len(playlist['files']) != original_count:
                changes_made = True
                self.update_playlist_metadata(playlist_name)
                self.playlist_updated.emit(playlist_name)
                
        if changes_made:
            self.save_playlists()
