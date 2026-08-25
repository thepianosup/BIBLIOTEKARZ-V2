"""
Prawdziwy odtwarzacz audio używający pygame
"""

import pygame
import threading
import time
import numpy as np
import os
import tempfile
from pathlib import Path
from PySide6.QtCore import QObject, Signal, QTimer

class RealAudioPlayer(QObject):
    """Prawdziwy odtwarzacz audio z pygame"""
    
    position_changed = Signal(float)  # Pozycja w sekundach
    duration_changed = Signal(float)  # Długość w sekundach
    finished = Signal()
    
    def __init__(self):
        super().__init__()
        pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=1024)
        pygame.mixer.init()
        
        self.current_file = ""
        self.is_playing = False
        self.is_paused = False
        self.volume = 0.7
        self.duration = 0.0
        self.start_time = 0.0
        self.pause_time = 0.0
        self.seek_offset = 0.0  # Offset dla symulacji seek
        self.selected_channel = "ALL"  # Wybrany kanał audio
        self.original_file = ""  # Ścieżka do oryginalnego pliku
        self.temp_file = ""  # Ścieżka do tymczasowego pliku z filtrem kanałów
        self.temp_reverse_file = None  # Ścieżka do tymczasowego pliku z odwróconym audio
        
        # Timer do aktualizacji pozycji
        self.position_timer = QTimer()
        self.position_timer.timeout.connect(self.update_position)
        self.position_timer.setInterval(100)  # 100ms
        
    def load_file(self, file_path):
        """Załaduj plik audio"""
        try:
            if not Path(file_path).exists():
                print(f"Plik nie istnieje: {file_path}")
                return False
                
            # Zatrzymaj obecne odtwarzanie
            self.stop()
            
            self.original_file = file_path
            self.temp_reverse_file = None  # Reset reverse file przy nowym pliku
            self.seek_offset = 0.0  # Reset seek offset przy nowym pliku
            
            # Przygotuj plik z filtrem kanałów
            processed_file = self.prepare_channel_audio(file_path)
            self.current_file = processed_file
            
            # Załaduj plik
            pygame.mixer.music.load(processed_file)
            
            # Pobierz długość pliku (próbuj różne metody)
            try:
                import mutagen
                audio_file = mutagen.File(self.original_file)  # Użyj oryginalnego pliku dla metadanych
                if audio_file and hasattr(audio_file, 'info'):
                    self.duration = audio_file.info.length
                else:
                    self.duration = 0.0
            except:
                self.duration = 0.0
                
            self.duration_changed.emit(self.duration)
            return True
            
        except Exception as e:
            print(f"Błąd podczas ładowania pliku {file_path}: {e}")
            return False
    
    def play(self, from_seek=False):
        """Rozpocznij odtwarzanie"""
        try:
            if not self.current_file:
                return
                
            if self.is_paused:
                # Wznów odtwarzanie
                pygame.mixer.music.unpause()
                self.is_paused = False
                self.start_time = time.time() - self.pause_time
            elif from_seek:
                # Seek już ustawił plik i pozycję - tylko odtwarzaj
                pygame.mixer.music.play()
                # start_time i seek_offset już ustawione przez seek()
                self.start_time = time.time() - self.seek_offset
            else:
                # Rozpocznij nowe odtwarzanie od początku
                pygame.mixer.music.play()
                self.start_time = time.time()
                self.seek_offset = 0.0
                
            self.is_playing = True
            self.is_paused = False
            pygame.mixer.music.set_volume(self.volume)
            
            # Uruchom timer pozycji
            self.position_timer.start()
            
        except Exception as e:
            print(f"Błąd podczas odtwarzania: {e}")
    
    def pause(self):
        """Wstrzymaj odtwarzanie"""
        try:
            if self.is_playing and not self.is_paused:
                pygame.mixer.music.pause()
                self.is_paused = True
                self.pause_time = time.time() - self.start_time
                self.position_timer.stop()
        except Exception as e:
            print(f"Błąd podczas pauzowania: {e}")
    
    def stop(self):
        """Zatrzymaj odtwarzanie"""
        try:
            pygame.mixer.music.stop()
            self.is_playing = False
            self.is_paused = False
            self.start_time = 0.0
            self.pause_time = 0.0
            self.position_timer.stop()
            self.position_changed.emit(0.0)
            
            # Nie usuwaj temp pliku tutaj - może być jeszcze potrzebny
            
        except Exception as e:
            print(f"Błąd podczas zatrzymywania: {e}")
    
    def cleanup_temp_files(self):
        """Wyczyść tymczasowe pliki"""
        if self.temp_file and os.path.exists(self.temp_file):
            try:
                os.remove(self.temp_file)
                print(f"🗑️ Usunięto tymczasowy plik: {self.temp_file}")
                self.temp_file = ""
            except Exception as e:
                print(f"Błąd podczas usuwania pliku tymczasowego: {e}")
    
    def seek(self, position_seconds):
        """Przejdź do pozycji w pliku audio"""
        print(f"Seeking do {position_seconds:.1f}s...")
        
        if not self.current_file or position_seconds < 0:
            print("Brak pliku do seek")
            return
            
        was_playing = self.is_playing and not self.is_paused
        pygame.mixer.music.stop()
        
        try:
            # Próbuj natywny seek pygame (działa dla MP3/OGG)
            file_ext = Path(self.current_file).suffix.lower()
            
            if file_ext in ('.mp3', '.ogg'):
                # pygame obsługuje start= dla MP3 i OGG
                pygame.mixer.music.load(self.current_file)
                self.seek_offset = position_seconds
                self.start_time = time.time() - position_seconds
                
                if was_playing:
                    pygame.mixer.music.play(start=position_seconds)
                    self.is_playing = True
                    self.is_paused = False
                    pygame.mixer.music.set_volume(self.volume)
                    self.position_timer.start()
                    self._seek_just_done = True
                else:
                    self.is_playing = False
                    self.is_paused = False
                    self.pause_time = position_seconds
                    self.position_changed.emit(position_seconds)
                    
                print(f"✓ Seek do {position_seconds:.1f}s (natywny pygame)")
            else:
                # Dla WAV/FLAC/AIFF: utwórz plik tymczasowy od pozycji seek
                self._seek_via_trimmed_file(position_seconds, was_playing)
                
        except Exception as e:
            print(f"Błąd podczas seek: {e}")
            # Fallback - przynajmniej ustaw pozycję wizualnie
            self.seek_offset = position_seconds
            self.start_time = time.time() - position_seconds
            self.position_changed.emit(position_seconds)
    
    def _seek_via_trimmed_file(self, position_seconds, was_playing):
        """Seek dla formatów bez natywnego seek - tworzy przycięty plik tymczasowy"""
        try:
            import soundfile as sf
            
            # Użyj oryginalnego (lub przetworzony kanał) pliku
            source_file = self.current_file
            
            audio_data, sample_rate = sf.read(source_file)
            start_sample = int(position_seconds * sample_rate)
            start_sample = max(0, min(start_sample, len(audio_data) - 1))
            
            trimmed_data = audio_data[start_sample:]
            
            # Zapisz przycięty plik
            temp_dir = tempfile.gettempdir()
            base_name = Path(source_file).stem
            seek_path = os.path.join(temp_dir, f"bibliotekarz_seek_{base_name}.wav")
            
            # Usuń stary plik seek jeśli istnieje
            if hasattr(self, '_seek_temp_file') and self._seek_temp_file and os.path.exists(self._seek_temp_file):
                try:
                    os.remove(self._seek_temp_file)
                except:
                    pass
            
            sf.write(seek_path, trimmed_data, sample_rate)
            self._seek_temp_file = seek_path
            
            # Załaduj przycięty plik
            pygame.mixer.music.load(seek_path)
            
            self.seek_offset = position_seconds
            self.start_time = time.time() - position_seconds
            
            if was_playing:
                pygame.mixer.music.play()
                self.is_playing = True
                self.is_paused = False
                pygame.mixer.music.set_volume(self.volume)
                self.position_timer.start()
                self._seek_just_done = True
            else:
                self.is_playing = False
                self.is_paused = False
                self.pause_time = position_seconds
                self.position_changed.emit(position_seconds)
                self._seek_just_done = True
            
            print(f"✓ Seek do {position_seconds:.1f}s (trimmed WAV)")
            
        except Exception as e:
            print(f"❌ Błąd seek via trimmed file: {e}")
            # Fallback
            self.seek_offset = position_seconds
            self.start_time = time.time() - position_seconds
            self.position_changed.emit(position_seconds)
    
    def set_volume(self, volume):
        """Ustaw głośność (0.0 - 1.0)"""
        self.volume = max(0.0, min(1.0, volume))
        try:
            pygame.mixer.music.set_volume(self.volume)
        except Exception as e:
            print(f"Błąd podczas ustawiania głośności: {e}")
    
    def update_position(self):
        """Aktualizuj pozycję odtwarzania"""
        try:
            if self.is_playing and not self.is_paused:
                # Sprawdź czy utwór się skończył
                if not pygame.mixer.music.get_busy():
                    self.finished.emit()
                    self.stop()
                    return
                
                # Oblicz aktualną pozycję
                current_time = time.time()
                position = current_time - self.start_time
                
                if self.duration > 0 and position >= self.duration:
                    self.finished.emit()
                    self.stop()
                else:
                    self.position_changed.emit(position)
                    
        except Exception as e:
            print(f"Błąd podczas aktualizacji pozycji: {e}")
    
    def prepare_channel_audio(self, file_path):
        """Przygotuj plik audio z filtrem kanałów"""
        try:
            # Jeśli wybrano ALL lub nie można przetworzyć, użyj oryginalnego pliku
            if self.selected_channel == "ALL":
                return file_path
            
            # Spróbuj załadować i przetworzyć audio
            import soundfile as sf
            
            # Wczytaj dane audio
            audio_data, sample_rate = sf.read(file_path)
            
            # Jeśli mono, sprawdź czy wybrany kanał to ALL
            if len(audio_data.shape) == 1:
                if self.selected_channel == "ALL":
                    return file_path
                else:
                    # Kanał nie istnieje w mono - zwróć oryginalny plik (będzie cisza)
                    print(f"⚠️ Kanał {self.selected_channel} nie istnieje w pliku mono")
                    return file_path
            
            channels = audio_data.shape[1] if len(audio_data.shape) > 1 else 1
            
            # Przetwórz dane zgodnie z wybranym kanałem
            processed_audio = None
            if self.selected_channel == "L" and channels >= 2:
                processed_audio = audio_data[:, 0]  # Lewy kanał
            elif self.selected_channel == "R" and channels >= 2:
                processed_audio = audio_data[:, 1]  # Prawy kanał
            elif self.selected_channel == "C" and channels >= 3:
                processed_audio = audio_data[:, 2]  # Centralny
            elif self.selected_channel == "Ls" and channels >= 5:
                processed_audio = audio_data[:, 4]  # Lewy surround
            elif self.selected_channel == "Rs" and channels >= 6:
                processed_audio = audio_data[:, 5]  # Prawy surround
            elif self.selected_channel == "LFE" and channels >= 4:
                processed_audio = audio_data[:, 3]  # LFE
            
            if processed_audio is None:
                # Kanał nie istnieje w tym pliku
                print(f"⚠️ Kanał {self.selected_channel} nie istnieje w pliku z {channels} kanałami")
                return file_path  # Zwróć oryginalny plik (będzie odtwarzana średnia)
            
            # Stwórz tymczasowy plik
            temp_dir = tempfile.gettempdir()
            base_name = Path(file_path).stem
            temp_path = os.path.join(temp_dir, f"bibliotekarz_temp_{base_name}_{self.selected_channel}.wav")
            
            # Zapisz przetworzone audio jako mono
            sf.write(temp_path, processed_audio, sample_rate)
            
            # Usuń poprzedni tymczasowy plik jeśli istnieje
            if self.temp_file and os.path.exists(self.temp_file):
                try:
                    os.remove(self.temp_file)
                except:
                    pass
            
            self.temp_file = temp_path
            print(f"🎵 Przetworzono kanał {self.selected_channel} do pliku tymczasowego")
            return temp_path
            
        except Exception as e:
            print(f"Błąd podczas przetwarzania kanału {self.selected_channel}: {e}")
            # Fallback - użyj oryginalnego pliku
            return file_path

    def get_position(self):
        """Zwróć aktualną pozycję"""
        if self.is_playing and not self.is_paused:
            return time.time() - self.start_time
        elif self.is_paused:
            return self.pause_time
        return 0.0
        
    def set_channel(self, channel):
        """Ustaw wybrany kanał audio"""
        old_channel = self.selected_channel
        self.selected_channel = channel
        print(f"🔊 RealAudioPlayer: Ustawiono kanał {channel}")
        
        # Jeśli mamy załadowany plik i kanał się zmienił, przeładuj z nowym filtrem
        if self.original_file and old_channel != channel:
            current_position = self.get_position()
            was_playing = self.is_playing and not self.is_paused
            
            # Przeładuj plik z nowym filtrem kanału
            if self.load_file(self.original_file):
                # Przywróć pozycję i stan odtwarzania
                if current_position > 0:
                    self.seek(current_position)
                if was_playing:
                    self.play()
                print(f"✓ Przeładowano audio z kanałem {channel}")
        # Uwaga: pygame.mixer nie wspiera bezpośrednio wyboru kanałów
        # Funkcjonalność zaimplementowana przez preprocessing pliku
