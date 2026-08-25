"""
Panel dolny - odtwarzacz audio z         # Tooltip z instrukcjami
        self.setToolTip("🎵 Waveform:\n"
                       "• Kliknij = przejdź do pozycji\n"
                       "• Scroll = zoom in/out\n"
                       "• DRAG (prawy dolny róg) = przeciągnij wybrany kanał")form
"""

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                              QLabel, QSizePolicy, QRadioButton, QCheckBox, QButtonGroup)
from PySide6.QtCore import Qt, Signal, QTimer, QThread, QMimeData, QUrl, QRect
from PySide6.QtGui import QPainter, QPen, QColor, QLinearGradient, QFontMetrics, QDrag
import numpy as np
import os
from pathlib import Path
import time
from ..core.real_audio_player import RealAudioPlayer

class WaveformWidget(QWidget):
    """Widget do wyświetlania waveform"""
    
    def __init__(self):
        super().__init__()
        self.waveform_data = None
        self.current_position = 0.0  # Pozycja w sekundach
        self.duration = 0.0
        self.zoom_level = 1.0  # Poziom powiększenia
        self.zoom_center = 0.5  # Środek powiększenia (0.0-1.0)
        self.selected_channel = "ALL"  # Wybrany kanał audio
        
        # Zaznaczenie fragmentu waveform
        self.selection_start = None  # Początek zaznaczenia (w sekundach)
        self.selection_end = None    # Koniec zaznaczenia (w sekundach)
        self.is_selecting = False    # Czy aktualnie zaznaczamy
        self.selection_reversed = False  # Czy fragment jest odwrócony
        self.file_reversed = False   # Czy cały plik jest odwrócony
        self.last_click_position = None  # Ostatnia pozycja kliknięcia (w sekundach)
        
        # Informacje o pliku do wyświetlenia na waveform - tylko nazwa
        self.file_title = "Brak pliku"
        
        # Przycisk DRAG w prawym dolnym rogu
        self.drag_button_rect = QRect()
        self.drag_button_hover = False
        self.drag_active = False
        self.last_drag_file = ""  # Ostatni plik drag&drop do czyszczenia
        
        self.setMinimumHeight(120)  # Zwiększone z 80 do 120
        self.setMaximumHeight(180)  # Zwiększone z 120 do 180
        self.setMouseTracking(True)  # Potrzebne dla hover efektów
        self.setFocusPolicy(Qt.ClickFocus)  # Pozwól na focus dla obsługi klawiszy
        
        # Tooltip z instrukcjami
        self.setToolTip("🎵 Waveform:\n"
                       "• Kliknij = przejdź do pozycji\n"
                       "• Przeciągnij = zaznacz fragment\n"
                       "• Scroll = zoom in/out\n"
                       "• Podwójne kliknięcie = reset zoom\n"
                       "• DRAG (prawy dolny róg) = przeciągnij do DAW\n"
                       "• Kolory = poziom głośności")
        
    def process_channel_data(self, audio_data):
        """Przetwórz dane audio zgodnie z wybranym kanałem"""
        if len(audio_data.shape) == 1:
            # Mono - tylko ALL jest dostępny
            if self.selected_channel == "ALL":
                return audio_data
            else:
                # Kanał nie istnieje w mono
                return None
        
        channels = audio_data.shape[1] if len(audio_data.shape) > 1 else 1
        
        if self.selected_channel == "ALL":
            # Wszystkie kanały - średnia
            return np.mean(audio_data, axis=1) if channels > 1 else audio_data
        elif self.selected_channel == "L" and channels >= 2:
            # Lewy kanał
            return audio_data[:, 0]
        elif self.selected_channel == "R" and channels >= 2:
            # Prawy kanał  
            return audio_data[:, 1]
        elif self.selected_channel == "C" and channels >= 3:
            # Centralny kanał (3. kanał w układzie surround)
            return audio_data[:, 2]
        elif self.selected_channel == "Ls" and channels >= 5:
            # Lewy surround (5. kanał)
            return audio_data[:, 4]
        elif self.selected_channel == "Rs" and channels >= 6:
            # Prawy surround (6. kanał)
            return audio_data[:, 5]
        elif self.selected_channel == "LFE" and channels >= 4:
            # LFE (4. kanał w układach 5.1+)
            return audio_data[:, 3]
        else:
            # Kanał nie istnieje w tym pliku
            return None

    def set_waveform_data(self, audio_data, sample_rate):
        """Ustaw dane waveform"""
        if audio_data is not None:
            # Zachowaj oryginalne dane dla kanałów
            self.original_audio_data = audio_data
            self.sample_rate = sample_rate
            
            # Przetwórz dane zgodnie z wybranym kanałem
            processed_data = self.process_channel_data(audio_data)
            
            if processed_data is not None:
                # Zwiększ rozdzielczość dla lepszej jakości wizualnej
                # Ale nie przesadzaj żeby nie było za wolno
                downsample_factor = max(1, len(processed_data) // 4000)  # Zwiększone z 2000 do 4000
                downsampled_data = processed_data[::downsample_factor]
                
                # === NORMALIZACJA WAVEFORM ===
                # Normalizuj do pełnego zakresu -1 do 1 dla lepszej widoczności
                max_amplitude = np.max(np.abs(downsampled_data))
                if max_amplitude > 0:
                    # Normalizuj tak aby szczyt był na 95% wysokości
                    self.waveform_data = downsampled_data / max_amplitude * 0.95
                    print(f"📊 Waveform znormalizowany (oryginalne max: {max_amplitude:.4f})")
                else:
                    self.waveform_data = downsampled_data
                
                # Zapisz oryginalne dane waveform dla reverse
                self.original_waveform_data = self.waveform_data.copy()
                
                self.duration = len(audio_data) / sample_rate
            else:
                # Kanał nie istnieje - brak danych waveform
                self.waveform_data = None
                self.original_waveform_data = None
                self.duration = len(audio_data) / sample_rate
        else:
            self.waveform_data = None
            self.original_audio_data = None
            self.original_waveform_data = None
            self.duration = 0.0
            
        self.update()
        
    def set_position(self, position_seconds):
        """Ustaw pozycję odtwarzania"""
        self.current_position = position_seconds
        self.update()
        
    def clear_selection(self):
        """Wyczyść zaznaczenie"""
        self.selection_start = None
        self.selection_end = None
        self.is_selecting = False
        self.selection_reversed = False
        
        # Wyczyść pomocnicze zmienne przeciągania
        if hasattr(self, 'drag_start_pos'):
            delattr(self, 'drag_start_pos')
        if hasattr(self, 'drag_start_time'):
            delattr(self, 'drag_start_time')
        if hasattr(self, 'drag_start_point'):
            delattr(self, 'drag_start_point')
            
        print("🎵 Wyczyszczono zaznaczenie")
        self.update()
        
        # NIE resetujemy file_reversed - to jest niezależne od zaznaczenia
        
    def has_selection(self):
        """Sprawdź czy jest aktywne zaznaczenie"""
        return self.selection_start is not None and self.selection_end is not None
        
    def get_selection_bounds(self):
        """Zwróć bounds zaznaczenia (start, end) w sekundach"""
        if not self.has_selection():
            return None, None
        return min(self.selection_start, self.selection_end), max(self.selection_start, self.selection_end)
        
    def get_selection_duration(self):
        """Zwróć długość zaznaczenia w sekundach"""
        start, end = self.get_selection_bounds()
        if start is None or end is None:
            return 0
        return end - start
        
    def time_to_pixel(self, time_seconds):
        """Konwertuj czas na pozycję piksela na waveform"""
        if self.duration <= 0:
            return 0
            
        time_ratio = time_seconds / self.duration
        
        # Uwzględnij zoom
        if self.zoom_level > 1.0:
            zoom_start = max(0, self.zoom_center - (0.5 / self.zoom_level))
            zoom_end = min(1, self.zoom_center + (0.5 / self.zoom_level))
            time_ratio = (time_ratio - zoom_start) / (zoom_end - zoom_start)
            
        return int(time_ratio * self.width())
        
    def pixel_to_time(self, pixel_x):
        """Konwertuj pozycję piksela na czas w sekundach"""
        if self.width() <= 0:
            return 0
            
        position_ratio = pixel_x / self.width()
        
        # Uwzględnij zoom
        if self.zoom_level > 1.0:
            zoom_start = max(0, self.zoom_center - (0.5 / self.zoom_level))
            zoom_end = min(1, self.zoom_center + (0.5 / self.zoom_level))
            position_ratio = zoom_start + position_ratio * (zoom_end - zoom_start)
            
        return position_ratio * self.duration
        
    def paintEvent(self, event):
        """Narysuj szczegółowy waveform"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)  # Wygładzanie
        
        # Tło ciemne z subtelnym gradientem
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, QColor(25, 25, 25))
        gradient.setColorAt(1, QColor(35, 35, 35))
        painter.fillRect(self.rect(), gradient)
        
        if self.waveform_data is None or len(self.waveform_data) == 0:
            # Sprawdź czy to brak kanału czy brak danych
            if hasattr(self, 'original_audio_data') and self.original_audio_data is not None:
                # Mamy dane audio, ale wybrany kanał nie istnieje
                painter.setPen(QPen(QColor(80, 80, 80), 1))
                painter.drawText(self.rect(), Qt.AlignCenter, f"Kanał {self.selected_channel} nie istnieje")
            else:
                # Brak danych audio
                painter.setPen(QPen(QColor(100, 100, 100), 1))
                painter.drawText(self.rect(), Qt.AlignCenter, "Brak danych audio")
            return
            
        width = self.width()
        height = self.height()
        center_y = height // 2
        
        # Narysuj siatkę czasu (co 10 sekund lub częściej przy zoom)
        if self.duration > 0:
            painter.setPen(QPen(QColor(50, 50, 50), 1))
            
            # Dostosuj gęstość siatki do poziomu zoom
            if self.zoom_level > 10:
                time_step = 1.0  # Co sekundę przy dużym zoom
            elif self.zoom_level > 5:
                time_step = 2.0  # Co 2 sekundy
            elif self.zoom_level > 2:
                time_step = 5.0  # Co 5 sekund
            else:
                time_step = 10.0  # Co 10 sekund
            
            # Oblicz widoczny zakres czasu przy zoom
            if self.zoom_level > 1.0:
                zoom_start_time = max(0, (self.zoom_center - 0.5/self.zoom_level) * self.duration)
                zoom_end_time = min(self.duration, (self.zoom_center + 0.5/self.zoom_level) * self.duration)
            else:
                zoom_start_time = 0
                zoom_end_time = self.duration
            
            # Rysuj linie czasu tylko w widocznym zakresie
            start_time = int(zoom_start_time / time_step) * time_step
            for time_pos in np.arange(start_time, zoom_end_time + time_step, time_step):
                if zoom_start_time <= time_pos <= zoom_end_time:
                    # Przelicz pozycję x uwzględniając zoom
                    if self.zoom_level > 1.0:
                        time_ratio = (time_pos - zoom_start_time) / (zoom_end_time - zoom_start_time)
                    else:
                        time_ratio = time_pos / self.duration
                    
                    x = int(time_ratio * width)
                    if 0 <= x <= width:
                        painter.drawLine(x, 0, x, height)
                        
                        # Etykiety czasu
                        minutes = int(time_pos // 60)
                        seconds = int(time_pos % 60)
                        if self.zoom_level > 5:
                            time_text = f"{minutes}:{seconds:02d}.{int((time_pos % 1) * 10)}"  # Z dziesiątkami sekund
                        else:
                            time_text = f"{minutes}:{seconds:02d}"
                        
                        painter.setPen(QPen(QColor(120, 120, 120), 1))
                        painter.drawText(x + 3, 15, time_text)
                        painter.setPen(QPen(QColor(50, 50, 50), 1))
        
        # Narysuj linię środkową
        painter.setPen(QPen(QColor(60, 60, 60), 1))
        painter.drawLine(0, center_y, width, center_y)
        
        # Przygotuj dane do rysowania z uwzględnieniem zoom
        if self.zoom_level > 1.0:
            # Oblicz zakres danych do wyświetlenia
            zoom_start = max(0, self.zoom_center - (0.5 / self.zoom_level))
            zoom_end = min(1, self.zoom_center + (0.5 / self.zoom_level))
            
            start_sample = int(zoom_start * len(self.waveform_data))
            end_sample = int(zoom_end * len(self.waveform_data))
            
            if end_sample > start_sample:
                zoom_data = self.waveform_data[start_sample:end_sample]
                samples_per_pixel = len(zoom_data) / width
            else:
                zoom_data = self.waveform_data
                samples_per_pixel = len(zoom_data) / width
        else:
            zoom_data = self.waveform_data
            samples_per_pixel = len(zoom_data) / width
        
        # Waveform z gradientem kolorów i większą szczegółowością
        for x in range(width):
            start_sample = int(x * samples_per_pixel)
            end_sample = int((x + 1) * samples_per_pixel)
            
            if end_sample >= len(zoom_data):
                end_sample = len(zoom_data) - 1
                
            if start_sample >= len(zoom_data):
                break
                
            # Znajdź min i max w tym segmencie
            segment = zoom_data[start_sample:end_sample]
            if len(segment) > 0:
                min_val = np.min(segment)
                max_val = np.max(segment)
                rms_val = np.sqrt(np.mean(segment**2))  # RMS dla objętości
                
                # Skaluj do wysokości widgetu
                min_y = center_y - int(min_val * center_y * 0.85)
                max_y = center_y - int(max_val * center_y * 0.85)
                rms_y_pos = center_y - int(rms_val * center_y * 0.85)
                rms_y_neg = center_y + int(rms_val * center_y * 0.85)
                
                # Kolor zależny od amplitudy - im głośniej, tym bardziej pomarańczowy
                intensity = min(1.0, abs(max_val) * 3)  # Przemnożenie dla większej wrażliwości
                
                # Modyfikuj kolory jeśli plik jest odwrócony
                if hasattr(self, 'file_reversed') and self.file_reversed:
                    # Schemat kolorów dla reverse - czerwono-pomarańczowe odcienie
                    if intensity < 0.3:
                        color = QColor(255, int(100 + intensity * 100), int(100 + intensity * 50))  # Czerwonawy
                    elif intensity < 0.7:
                        color = QColor(255, int(150 + intensity * 50), int(50 + intensity * 100))   # Pomarańczowy
                    else:
                        color = QColor(255, int(100 + (intensity-0.7) * 50), int(100 - (intensity-0.7) * 100))  # Intensywnie czerwony
                else:
                    # Normalne kolory
                    if intensity < 0.3:
                        # Ciche fragmenty - niebieski
                        color = QColor(int(100 + intensity * 200), int(150 + intensity * 50), 255)
                    elif intensity < 0.7:
                        # Średnie fragmenty - zielono-niebieski
                        color = QColor(int(50 + intensity * 150), int(200 + intensity * 55), int(255 - intensity * 100))
                    else:
                        # Głośne fragmenty - pomarańczowo-czerwony
                        color = QColor(255, int(200 - (intensity-0.7) * 100), int(100 - (intensity-0.7) * 100))
                
                # Narysuj szczegółową linię waveform
                painter.setPen(QPen(color, 1))
                painter.drawLine(x, min_y, x, max_y)
                
                # Dodaj subtelne RMS overlay dla lepszej czytelności
                if rms_val > 0.1:  # Tylko dla wyraźnych dźwięków
                    rms_color = QColor(color.red(), color.green(), color.blue(), 60)  # Półprzeźroczyste
                    painter.setPen(QPen(rms_color, 2))
                    painter.drawLine(x, rms_y_pos, x, rms_y_neg)
                
        # Narysuj pozycję odtwarzania z efektem świecenia
        if self.duration > 0:
            # Oblicz pozycję x uwzględniając zoom
            if self.zoom_level > 1.0:
                zoom_start_time = (self.zoom_center - 0.5/self.zoom_level) * self.duration
                zoom_end_time = (self.zoom_center + 0.5/self.zoom_level) * self.duration
                
                if zoom_start_time <= self.current_position <= zoom_end_time:
                    position_ratio = (self.current_position - zoom_start_time) / (zoom_end_time - zoom_start_time)
                    position_x = int(position_ratio * width)
                else:
                    position_x = -1  # Poza ekranem
            else:
                position_x = int((self.current_position / self.duration) * width)
            
            if 0 <= position_x <= width:
                # Efekt świecenia - kilka linii o różnej przezroczystości
                for i in range(5):
                    alpha = 255 - i * 40
                    width_line = max(1, 3 - i)
                    painter.setPen(QPen(QColor(255, 255, 100, alpha), width_line))
                    painter.drawLine(position_x - i, 0, position_x - i, height)
                    if i > 0:
                        painter.drawLine(position_x + i, 0, position_x + i, height)
                
                # Główna linia pozycji
                painter.setPen(QPen(QColor(255, 255, 0), 2))
                painter.drawLine(position_x, 0, position_x, height)
                
        # Wyświetl informacje o zoom w prawym górnym rogu
        if self.zoom_level > 1.0:
            painter.setPen(QPen(QColor(200, 200, 200), 1))
            zoom_text = f"Zoom: {self.zoom_level:.1f}x"
            painter.drawText(width - 80, 15, zoom_text)
            
        # Wyświetl informacje o pliku w lewym dolnym rogu
        if self.file_title and self.file_title != "Brak pliku":
            # Tło dla lepszej czytelności
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, 120))  # Półprzezroczyste czarne tło
            
            # Oblicz wymiary tekstu - tylko nazwa pliku
            font = painter.font()
            font.setPointSize(11)
            font.setBold(True)
            painter.setFont(font)
            metrics = QFontMetrics(font)
            
            title_width = metrics.horizontalAdvance(self.file_title)
            line_height = metrics.height()
            
            # Narysuj tło - tylko dla jednej linii
            bg_rect_width = title_width + 16
            bg_rect_height = line_height + 12
            painter.drawRoundedRect(8, height - bg_rect_height - 8, bg_rect_width, bg_rect_height, 6, 6)
            
            # Narysuj tylko nazwę pliku
            painter.setPen(QPen(QColor(255, 255, 255), 1))
            painter.drawText(16, height - bg_rect_height - 8 + line_height + 6, self.file_title)
        
        # Wyświetl wskaźnik REVERSE w prawym górnym rogu
        if hasattr(self, 'file_reversed') and self.file_reversed:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 100, 100, 200))  # Czerwone tło z przezroczystością
            
            # Rozmiary wskaźnika
            reverse_width = 80
            reverse_height = 25
            reverse_x = width - reverse_width - 10
            reverse_y = 10
            
            # Narysuj tło wskaźnika
            painter.drawRoundedRect(reverse_x, reverse_y, reverse_width, reverse_height, 8, 8)
            
            # Tekst REVERSE
            painter.setPen(QPen(QColor(255, 255, 255), 1))
            font = painter.font()
            font.setBold(True)
            font.setPointSize(10)
            painter.setFont(font)
            painter.drawText(reverse_x, reverse_y, reverse_width, reverse_height, Qt.AlignCenter, "🔄 REVERSE")
            
        # Rysuj zaznaczenie fragmentu
        self.draw_selection(painter, width, height)
            
        # Rysuj przycisk DRAG w prawym dolnym rogu
        self.draw_drag_button(painter, width, height)
        
    def draw_selection(self, painter, width, height):
        """Rysuj zaznaczenie fragmentu waveform"""
        if not self.has_selection():
            return
            
        start_time, end_time = self.get_selection_bounds()
        start_pixel = self.time_to_pixel(start_time)
        end_pixel = self.time_to_pixel(end_time)
        
        # Upewnij się, że pixels są w zakresie
        start_pixel = max(0, min(width, start_pixel))
        end_pixel = max(0, min(width, end_pixel))
        
        if start_pixel == end_pixel:
            return
            
        # Kolor zaznaczenia
        if self.selection_reversed:
            selection_color = QColor(255, 100, 100, 80)  # Czerwonawy dla reverse
            border_color = QColor(255, 100, 100, 180)
        else:
            selection_color = QColor(100, 150, 255, 80)   # Niebieski dla normalnego
            border_color = QColor(100, 150, 255, 180)
        
        # Rysuj tło zaznaczenia
        painter.setPen(Qt.NoPen)
        painter.setBrush(selection_color)
        selection_rect = QRect(start_pixel, 0, end_pixel - start_pixel, height)
        painter.drawRect(selection_rect)
        
        # Rysuj ramki zaznaczenia
        painter.setPen(QPen(border_color, 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawLine(start_pixel, 0, start_pixel, height)  # Lewa linia
        painter.drawLine(end_pixel, 0, end_pixel, height)      # Prawa linia
        
        # Rysuj informacje o zaznaczeniu w górnej części
        duration = self.get_selection_duration()
        if duration > 0:
            duration_text = f"{duration:.2f}s"
            if self.selection_reversed:
                duration_text += " (REVERSE)"
                
            # Pozycja tekstu - na środku zaznaczenia
            text_x = (start_pixel + end_pixel) // 2
            
            # Tło dla tekstu
            font = painter.font()
            font.setPointSize(9)
            painter.setFont(font)
            metrics = QFontMetrics(font)
            text_width = metrics.horizontalAdvance(duration_text)
            text_height = metrics.height()
            
            bg_rect = QRect(text_x - text_width//2 - 4, 4, text_width + 8, text_height + 4)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, 150))
            painter.drawRoundedRect(bg_rect, 3, 3)
            
            # Tekst
            painter.setPen(QPen(QColor(255, 255, 255), 1))
            painter.drawText(bg_rect, Qt.AlignCenter, duration_text)
        
    def draw_drag_button(self, painter, width, height):
        """Rysuj przycisk DRAG w prawym dolnym rogu"""
        button_size = 45
        margin = 8
        
        # Pozycja przycisku
        button_x = width - button_size - margin
        button_y = height - button_size - margin
        
        # Zapisz rect dla wykrywania kliknięć
        self.drag_button_rect = QRect(button_x, button_y, button_size, button_size)
        
        # Kolor zależny od stanu
        if self.drag_active:
            bg_color = QColor(0, 120, 255, 200)  # Niebieski gdy aktywny
            border_color = QColor(0, 150, 255)
        elif self.drag_button_hover:
            bg_color = QColor(80, 80, 80, 180)   # Jaśniejszy przy hover
            border_color = QColor(120, 120, 120)
        else:
            bg_color = QColor(50, 50, 50, 150)   # Ciemny przezroczysty
            border_color = QColor(80, 80, 80)
        
        # Rysuj tło przycisku
        painter.setPen(Qt.NoPen)
        painter.setBrush(bg_color)
        painter.drawRoundedRect(self.drag_button_rect, 8, 8)
        
        # Rysuj ramkę
        painter.setPen(QPen(border_color, 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(self.drag_button_rect, 8, 8)
        
        # Rysuj ikonę DRAG (strzałki i tekst)
        painter.setPen(QPen(QColor(255, 255, 255), 2))
        center_x = button_x + button_size // 2
        center_y = button_y + button_size // 2
        
        # Strzałki w 4 kierunkach (małe)
        arrow_size = 6
        # Górna strzałka
        painter.drawLine(center_x, center_y - 8, center_x - arrow_size//2, center_y - 4)
        painter.drawLine(center_x, center_y - 8, center_x + arrow_size//2, center_y - 4)
        # Dolna strzałka  
        painter.drawLine(center_x, center_y + 8, center_x - arrow_size//2, center_y + 4)
        painter.drawLine(center_x, center_y + 8, center_x + arrow_size//2, center_y + 4)
        # Lewa strzałka
        painter.drawLine(center_x - 8, center_y, center_x - 4, center_y - arrow_size//2)
        painter.drawLine(center_x - 8, center_y, center_x - 4, center_y + arrow_size//2)
        # Prawa strzałka
        painter.drawLine(center_x + 8, center_y, center_x + 4, center_y - arrow_size//2)
        painter.drawLine(center_x + 8, center_y, center_x + 4, center_y + arrow_size//2)
        
        # Tekst DRAG (mały)
        font = painter.font()
        font.setPointSize(7)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QPen(QColor(255, 255, 255), 1))
        painter.drawText(self.drag_button_rect, Qt.AlignCenter | Qt.AlignBottom, "DRAG")
            
    def mousePressEvent(self, event):
        """Obsługa kliknięcia na waveform - seek, zaznaczanie lub drag"""
        # Ustaw focus dla obsługi klawiszy
        self.setFocus()
        
        # Sprawdź czy kliknięto przycisk DRAG
        if self.drag_button_rect.contains(event.pos()):
            if event.button() == Qt.LeftButton:
                self.start_drag()
            return
            
        if event.button() == Qt.LeftButton and self.duration > 0:
            click_time = self.pixel_to_time(event.x())
            
            # Zapisz pozycję ostatniego kliknięcia
            self.last_click_position = click_time
            
            # Sprawdź czy kliknięto w istniejące zaznaczenie
            if self.has_selection():
                start_time, end_time = self.get_selection_bounds()
                if start_time <= click_time <= end_time:
                    # Kliknięto w zaznaczenie - seek do tej pozycji
                    minutes = int(click_time // 60)
                    seconds = int(click_time % 60)
                    print(f"🎵 Waveform seek w zaznaczeniu do {minutes:02d}:{seconds:02d}")
                    self.parent().seek_to_position(click_time)
                    return
                else:
                    # Kliknięto poza zaznaczeniem - usuń zaznaczenie
                    print("🎵 Kliknięcie poza zaznaczeniem - usuwam zaznaczenie")
                    self.clear_selection()
                    self.parent().update_reverse_button_state()
            
            # Pojedyncze kliknięcie - tylko seek, NIE przygotowuj zaznaczania
            minutes = int(click_time // 60)
            seconds = int(click_time % 60)
            print(f"🎵 Waveform seek do {minutes:02d}:{seconds:02d} (zapisano jako ostatnie kliknięcie)")
            self.parent().seek_to_position(click_time)
            
            # NIE przygotowuj zaznaczania - to było źródłem problemu
            # Zaznaczanie będzie rozpoczynane tylko w mouseMoveEvent po wykryciu przeciągnięcia
            
    def mouseMoveEvent(self, event):
        """Obsługa ruchu myszy - hover efekty i zaznaczanie"""
        # Sprawdź hover nad przyciskiem DRAG
        was_hover = self.drag_button_hover
        self.drag_button_hover = self.drag_button_rect.contains(event.pos())
        
        # Obsługa zaznaczania fragmentu - tylko po przeciągnięciu
        if (event.buttons() & Qt.LeftButton and self.duration > 0):
            
            # Jeśli nie mamy punktu startowego, utwórz go teraz
            if not hasattr(self, 'drag_start_pos'):
                self.drag_start_pos = self.mapFromGlobal(self.mapToGlobal(self.rect().topLeft()))
                self.drag_start_time = self.pixel_to_time(event.x())
                self.drag_start_point = event.pos()
            
            # Sprawdź czy mysz się przesunęła wystarczająco daleko żeby zacząć zaznaczanie
            if hasattr(self, 'drag_start_point'):
                distance = (event.pos() - self.drag_start_point).manhattanLength()
                if distance > 5:  # Minimalna odległość do rozpoczęcia zaznaczania
                    # Rozpocznij zaznaczanie jeśli jeszcze nie zaczęte
                    if not self.is_selecting:
                        self.selection_start = self.drag_start_time
                        self.is_selecting = True
                        self.selection_reversed = False
                        print(f"🎵 Rozpoczynam zaznaczanie od {self.drag_start_time:.2f}s")
                    
                    # Aktualizuj koniec zaznaczenia
                    current_time = self.pixel_to_time(event.x())
                    self.selection_end = current_time
                    
                    start_time, end_time = self.get_selection_bounds()
                    duration = end_time - start_time
                    print(f"🎵 Zaznaczenie: {start_time:.2f}s - {end_time:.2f}s (czas: {duration:.2f}s)")
                    
                    self.update()
        
        # Odśwież tylko jeśli stan hover się zmienił
        if was_hover != self.drag_button_hover:
            self.update()
            
    def mouseReleaseEvent(self, event):
        """Obsługa zwolnienia myszy - zakończ zaznaczanie"""
        if event.button() == Qt.LeftButton:
            if self.is_selecting:
                # Zakończ zaznaczanie
                self.is_selecting = False
                start_time, end_time = self.get_selection_bounds()
                duration = end_time - start_time
                print(f"🎵 Zakończono zaznaczanie: {start_time:.2f}s - {end_time:.2f}s (czas: {duration:.2f}s)")
                
                # Zaktualizuj stan przycisku reverse
                self.parent().update_reverse_button_state()
            
            # Wyczyść pomocnicze zmienne przeciągania
            if hasattr(self, 'drag_start_pos'):
                delattr(self, 'drag_start_pos')
            if hasattr(self, 'drag_start_time'):
                delattr(self, 'drag_start_time')
            if hasattr(self, 'drag_start_point'):
                delattr(self, 'drag_start_point')
            
            # Sprawdź czy zaznaczenie ma sensowną długość
            duration = self.get_selection_duration()
            if duration < 0.01:  # Mniej niż 10ms - usuń zaznaczenie
                self.clear_selection()
                print("🎵 Zaznaczenie zbyt krótkie - usunięto")
            else:
                start_time, end_time = self.get_selection_bounds()
                print(f"🎵 Zaznaczono fragment: {start_time:.2f}s - {end_time:.2f}s ({duration:.2f}s)")
                
                # Aktualizuj stan przycisku reverse
                if hasattr(self.parent(), 'update_reverse_button_state'):
                    self.parent().update_reverse_button_state()
            
            self.update()
            
    def keyPressEvent(self, event):
        """Obsługa skrótów klawiszowych"""
        if event.key() == Qt.Key_Escape:
            # ESC - wyczyść zaznaczenie
            if self.has_selection():
                self.clear_selection()
                print("🎵 Zaznaczenie wyczyszczone (ESC)")
            event.accept()
        else:
            super().keyPressEvent(event)
    
    def start_drag(self):
        """Rozpocznij operację drag&drop"""
        # Sprawdź czy mamy plik do przeciągnięcia
        parent_widget = self.parent()
        if not hasattr(parent_widget, 'player') or not parent_widget.player.original_file:
            print("⚠️ Brak pliku do przeciągnięcia")
            return
        
        # Użyj aktualnego pliku (może być reverse) zamiast oryginalnego
        file_path = parent_widget.player.current_file or parent_widget.player.original_file
        selected_channel = self.selected_channel
        
        print(f"🎵 Rozpoczynanie drag&drop pliku: {Path(file_path).name}")
        print(f"🔊 Wybrany kanał: {selected_channel}")
        
        # Sprawdź czy jest zaznaczenie - jeśli tak, eksportuj tylko fragment
        if self.has_selection():
            start_time, end_time = self.get_selection_bounds()
            print(f"📐 Eksportowanie zaznaczonego fragmentu: {start_time:.2f}s - {end_time:.2f}s")
            drag_file_path = self.prepare_selection_drag_file(file_path, selected_channel, start_time, end_time)
        else:
            print(f"📄 Eksportowanie całego pliku")
            drag_file_path = self.prepare_drag_file(file_path, selected_channel)
            
        if not drag_file_path:
            print("❌ Nie udało się przygotować pliku do drag&drop")
            return
        
        # Wyczyść poprzedni plik tymczasowy drag&drop
        self.cleanup_last_drag_file()
        
        # Stwórz drag object - tak samo jak w center_panel
        drag = QDrag(self)
        mime_data = QMimeData()
        
        # Użyj tego samego formatu co center_panel
        file_url = QUrl.fromLocalFile(drag_file_path)
        mime_data.setUrls([file_url])
        
        # Ustaw typ MIME
        drag.setMimeData(mime_data)
        
        # Ustaw stan aktywny
        self.drag_active = True
        self.update()
        
        # Wykonaj drag
        result = drag.exec_(Qt.CopyAction)
        
        # Reset stanu
        self.drag_active = False
        self.update()
        
        # Zapisz ścieżkę dla późniejszego czyszczenia
        if selected_channel != "ALL" and drag_file_path != file_path:
            self.last_drag_file = drag_file_path
        
        if result == Qt.CopyAction:
            print(f"✅ Drag&drop zakończony pomyślnie")
        else:
            print(f"❌ Drag&drop anulowany")
    
    def cleanup_last_drag_file(self):
        """Wyczyść poprzedni plik tymczasowy drag&drop"""
        if self.last_drag_file and os.path.exists(self.last_drag_file):
            try:
                os.remove(self.last_drag_file)
                print(f"🗑️ Usunięto poprzedni plik drag&drop: {Path(self.last_drag_file).name}")
                self.last_drag_file = ""
            except Exception as e:
                print(f"⚠️ Nie udało się usunąć pliku drag&drop: {e}")
    
    def prepare_drag_file(self, file_path, channel):
        """Przygotuj plik do drag&drop - przetwórz kanał jeśli potrzeba"""
        if channel == "ALL":
            # Dla ALL używamy aktualnego pliku (może być reverse)
            return file_path
        
        # Sprawdź czy aktualny plik to już przetworzony kanał
        # (np. bibliotekarz_temp_...._R.wav)
        file_name = Path(file_path).name
        if "bibliotekarz_temp_" in file_name and f"_{channel}.wav" in file_name:
            # Ten plik już zawiera wybrany kanał - użyj go bezpośrednio
            print(f"✅ Używam już przetworzonego pliku kanału {channel}")
            return file_path
        
        try:
            # Import soundfile dla przetwarzania
            import soundfile as sf
            import tempfile
            import os
            
            print(f"🔄 Przetwarzanie kanału {channel} dla drag&drop...")
            
            # Wczytaj dane audio
            audio_data, sample_rate = sf.read(file_path)
            
            # Sprawdź format danych
            if len(audio_data.shape) == 1:
                if channel == "ALL":
                    return file_path
                else:
                    print(f"⚠️ Plik mono nie ma kanału {channel}")
                    return None
            
            channels = audio_data.shape[1]
            processed_audio = None
            
            # Przetwórz dane zgodnie z wybranym kanałem
            if channel == "L" and channels >= 2:
                processed_audio = audio_data[:, 0]
            elif channel == "R" and channels >= 2:
                processed_audio = audio_data[:, 1]
            elif channel == "C" and channels >= 3:
                processed_audio = audio_data[:, 2]
            elif channel == "Ls" and channels >= 5:
                processed_audio = audio_data[:, 4]
            elif channel == "Rs" and channels >= 6:
                processed_audio = audio_data[:, 5]
            elif channel == "LFE" and channels >= 4:
                processed_audio = audio_data[:, 3]
            
            if processed_audio is None:
                print(f"⚠️ Kanał {channel} nie istnieje w pliku z {channels} kanałami")
                return None
            
            # Stwórz tymczasowy plik w formacie WAV (najlepiej wspierany)
            temp_dir = tempfile.gettempdir()
            base_name = Path(file_path).stem
            temp_filename = f"BibliotekarzV2_DragDrop_{base_name}_{channel}.wav"
            temp_path = os.path.join(temp_dir, temp_filename)
            
            # Zapisz jako WAV 16-bit (standardowy format)
            sf.write(temp_path, processed_audio, sample_rate, subtype='PCM_16')
            
            print(f"✅ Stworzono plik tymczasowy: {temp_filename}")
            return temp_path
            
        except Exception as e:
            print(f"❌ Błąd podczas przetwarzania kanału {channel}: {e}")
            return None
            
    def prepare_selection_drag_file(self, file_path, channel, start_time, end_time):
        """Przygotuj fragment zaznaczenia do drag&drop"""
        try:
            import soundfile as sf
            import tempfile
            import os
            import numpy as np
            
            print(f"🔄 Przetwarzanie fragmentu {start_time:.2f}s-{end_time:.2f}s kanału {channel}...")
            
            # Sprawdź czy aktualny plik to już przetworzony kanał
            # (np. bibliotekarz_temp_...._L.wav)
            file_name = Path(file_path).name
            if channel != "ALL" and "bibliotekarz_temp_" in file_name and f"_{channel}.wav" in file_name:
                # Ten plik już zawiera wybrany kanał - wytnij fragment bezpośrednio z mono pliku
                print(f"✅ Wycinam fragment z już przetworzonego pliku kanału {channel}")
                
                # Wczytaj dane mono
                audio_data, sample_rate = sf.read(file_path)
                
                # Oblicz indeksy próbek dla zaznaczenia
                start_sample = int(start_time * sample_rate)
                end_sample = int(end_time * sample_rate)
                
                # Upewnij się, że indeksy są w zakresie
                start_sample = max(0, start_sample)
                end_sample = min(len(audio_data), end_sample)
                
                if start_sample >= end_sample:
                    print("❌ Nieprawidłowy zakres zaznaczenia")
                    return None
                
                # Wytnij fragment
                fragment_data = audio_data[start_sample:end_sample]
                
                # Zastosuj reverse jeśli zaznaczone
                if self.selection_reversed:
                    fragment_data = np.flip(fragment_data, axis=0)
                    print("🔄 Zastosowano odwrócenie (reverse)")
                
                # Stwórz tymczasowy plik
                temp_dir = tempfile.gettempdir()
                base_name = Path(file_path).stem
                duration_str = f"{start_time:.1f}-{end_time:.1f}s"
                reverse_str = "_REV" if self.selection_reversed else ""
                temp_filename = f"BibliotekarzV2_Selection_{base_name}_{duration_str}{reverse_str}.wav"
                temp_path = os.path.join(temp_dir, temp_filename)
                
                # Zapisz jako WAV 16-bit
                sf.write(temp_path, fragment_data, sample_rate, subtype='PCM_16')
                
                print(f"✅ Stworzono fragment z mono: {temp_filename}")
                return temp_path
            
            # Wczytaj dane audio
            audio_data, sample_rate = sf.read(file_path)
            
            # Oblicz indeksy próbek dla zaznaczenia
            start_sample = int(start_time * sample_rate)
            end_sample = int(end_time * sample_rate)
            
            # Upewnij się, że indeksy są w zakresie
            start_sample = max(0, start_sample)
            end_sample = min(len(audio_data), end_sample)
            
            if start_sample >= end_sample:
                print("❌ Nieprawidłowy zakres zaznaczenia")
                return None
            
            # Wytnij fragment
            fragment_data = audio_data[start_sample:end_sample]
            
            # Przetwórz kanał jeśli potrzeba
            if len(fragment_data.shape) > 1:  # Stereo/multi-channel
                channels = fragment_data.shape[1]
                
                if channel == "ALL":
                    # Zachowaj wszystkie kanały
                    processed_fragment = fragment_data
                elif channel == "L" and channels >= 2:
                    processed_fragment = fragment_data[:, 0]
                elif channel == "R" and channels >= 2:
                    processed_fragment = fragment_data[:, 1]
                elif channel == "C" and channels >= 3:
                    processed_fragment = fragment_data[:, 2]
                elif channel == "Ls" and channels >= 5:
                    processed_fragment = fragment_data[:, 4]
                elif channel == "Rs" and channels >= 6:
                    processed_fragment = fragment_data[:, 5]
                elif channel == "LFE" and channels >= 4:
                    processed_fragment = fragment_data[:, 3]
                else:
                    print(f"⚠️ Kanał {channel} nie istnieje w pliku z {channels} kanałami")
                    return None
            else:  # Mono
                if channel == "ALL":
                    processed_fragment = fragment_data
                else:
                    print(f"⚠️ Plik mono nie ma kanału {channel}")
                    return None
            
            # Zastosuj reverse jeśli zaznaczone
            if self.selection_reversed:
                processed_fragment = np.flip(processed_fragment, axis=0)
                print("🔄 Zastosowano odwrócenie (reverse)")
            
            # Stwórz tymczasowy plik
            temp_dir = tempfile.gettempdir()
            base_name = Path(file_path).stem
            duration_str = f"{start_time:.1f}-{end_time:.1f}s"
            reverse_str = "_REV" if self.selection_reversed else ""
            temp_filename = f"BibliotekarzV2_Selection_{base_name}_{duration_str}_{channel}{reverse_str}.wav"
            temp_path = os.path.join(temp_dir, temp_filename)
            
            # Zapisz jako WAV 16-bit
            sf.write(temp_path, processed_fragment, sample_rate, subtype='PCM_16')
            
            print(f"✅ Stworzono fragment: {temp_filename}")
            return temp_path
            
        except Exception as e:
            print(f"❌ Błąd podczas przetwarzania fragmentu: {e}")
            return None
            
    def mouseDoubleClickEvent(self, event):
        """Podwójne kliknięcie - reset zoom"""
        self.zoom_level = 1.0
        self.zoom_center = 0.5
        self.update()
        event.accept()
        
    def set_selected_channel(self, channel):
        """Ustaw wybrany kanał audio"""
        self.selected_channel = channel
        self.update()  # Odśwież waveform
        
    def set_file_info(self, title):
        """Ustaw tylko nazwę pliku do wyświetlenia na waveform"""
        self.file_title = title
        self.update()
        
    def update_time_info(self, current_time, total_time=""):
        """Metoda zachowana dla kompatybilności, ale nie używana"""
        pass  # Nie robimy nic, bo nie wyświetlamy czasu
            
    def wheelEvent(self, event):
        """Obsługa scroll wheel - zoom waveform"""
        if self.duration > 0:
            # Zoom in/out
            delta = event.angleDelta().y()
            zoom_factor = 1.1 if delta > 0 else 1.0/1.1
            
            old_zoom = self.zoom_level
            self.zoom_level = max(1.0, min(20.0, self.zoom_level * zoom_factor))
            
            if self.zoom_level != old_zoom:
                # Ustaw środek zoom na pozycji myszy
                mouse_ratio = event.x() / self.width()
                
                if self.zoom_level > 1.0:
                    # Przelicz nowy środek zoom
                    if old_zoom > 1.0:
                        # Już jesteśmy w zoom, dostosuj środek
                        zoom_start = max(0, self.zoom_center - (0.5 / old_zoom))
                        current_pos = zoom_start + mouse_ratio * (1.0 / old_zoom)
                    else:
                        # Pierwszy zoom, ustaw środek na pozycji myszy
                        current_pos = mouse_ratio
                    
                    # Nowy środek zoom
                    self.zoom_center = max(0.5/self.zoom_level, 
                                         min(1.0 - 0.5/self.zoom_level, current_pos))
                else:
                    self.zoom_center = 0.5
                
                self.update()
            
            event.accept()

class AudioPlayer(QThread):
    """Wątek odtwarzacza audio (symulacja)"""
    
    position_changed = Signal(float)  # Pozycja w sekundach
    duration_changed = Signal(float)  # Długość w sekundach
    finished = Signal()
    
    def __init__(self):
        super().__init__()
        self.file_path = ""
        self.is_playing = False
        self.is_paused = False
        self.current_position = 0.0
        self.duration = 0.0
        self.volume = 0.7
        
    def load_file(self, file_path):
        """Załaduj plik audio"""
        self.file_path = file_path
        self.current_position = 0.0
        self.last_click_position = None  # Reset pozycji kliknięcia przy nowym pliku
        self.file_reversed = False  # Reset stanu reverse przy nowym pliku
        
        # Pobierz prawdziwą długość pliku audio
        try:
            import soundfile as sf
            file_info = sf.info(file_path)
            self.duration = file_info.duration
            print(f"✓ Długość pliku {Path(file_path).name}: {self.duration:.1f}s")
        except Exception as e:
            # Fallback - spróbuj przez mutagen
            try:
                from mutagen import File
                audio_file = File(file_path)
                if audio_file and hasattr(audio_file, 'info') and hasattr(audio_file.info, 'length'):
                    self.duration = audio_file.info.length
                    print(f"✓ Długość pliku przez mutagen {Path(file_path).name}: {self.duration:.1f}s")
                else:
                    # Ostateczny fallback
                    self.duration = 180.0  # 3 minuty
                    print(f"⚠ Używam domyślnej długości dla {Path(file_path).name}: {self.duration:.1f}s")
            except Exception as mutagen_error:
                self.duration = 180.0  # 3 minuty
                print(f"⚠ Nie można określić długości {Path(file_path).name}, używam domyślnej: {self.duration:.1f}s")
                
        self.duration_changed.emit(self.duration)
        
    def play(self):
        """Rozpocznij odtwarzanie"""
        if not self.isRunning():
            self.is_playing = True
            self.is_paused = False
            self.start()
        else:
            self.is_paused = False
            
    def pause(self):
        """Wstrzymaj odtwarzanie"""
        self.is_paused = True
        
    def stop(self):
        """Zatrzymaj odtwarzanie"""
        self.is_playing = False
        self.current_position = 0.0
        self.wait()
        
    def seek(self, position):
        """Przejdź do pozycji"""
        self.current_position = max(0, min(position, self.duration))
        
    def set_volume(self, volume):
        """Ustaw głośność (0.0 - 1.0)"""
        self.volume = max(0.0, min(1.0, volume))
        
    def run(self):
        """Główna pętla odtwarzacza"""
        while self.is_playing and self.current_position < self.duration:
            if not self.is_paused:
                self.position_changed.emit(self.current_position)
                time.sleep(0.1)  # 100ms update
                self.current_position += 0.1
            else:
                time.sleep(0.1)
                
        if self.current_position >= self.duration:
            self.finished.emit()
            
        self.is_playing = False

class BottomPanel(QWidget):
    """Panel dolny z odtwarzaczem i waveform"""
    
    def __init__(self):
        super().__init__()
        self.current_file = None
        self.player = RealAudioPlayer()  # Użyj prawdziwego odtwarzacza
        
        # Ustawienia kanałów i autoplay
        self.selected_channel = "ALL"  # ALL, L, R, C, Ls, Rs, LFE
        self.autoplay_enabled = False
        
        self.init_ui()
        self.connect_signals()
        
    def init_ui(self):
        """Inicjalizacja interfejsu panelu dolnego"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 10, 15, 10)
        layout.setSpacing(12)
        
        # Styl główny panelu - ciemny
        self.setStyleSheet("""
            QWidget {
                background-color: #353535;
                border: none;
                color: #e0e0e0;
            }
            QLabel {
                font-size: 12px;
                color: #e0e0e0;
                border: none;
                background: transparent;
            }
        """)
        
        # === GÓRNE KONTROLKI - AUTOPLAY + KANAŁY ===
        top_controls_layout = QHBoxLayout()
        top_controls_layout.setContentsMargins(0, 0, 0, 0)
        top_controls_layout.setSpacing(20)
        
        # Autoplay checkbox
        self.autoplay_checkbox = QCheckBox("Autoplay")
        self.autoplay_checkbox.setChecked(self.autoplay_enabled)
        self.autoplay_checkbox.setStyleSheet("""
            QCheckBox {
                color: #e0e0e0;
                font-size: 12px;
                font-weight: 500;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
                border: 2px solid #555;
                border-radius: 3px;
                background-color: #2b2b2b;
            }
            QCheckBox::indicator:checked {
                background-color: #4a90e2;
                border-color: #4a90e2;
            }
            QCheckBox::indicator:checked:after {
                content: "✓";
                color: white;
                font-size: 12px;
                font-weight: bold;
            }
        """)
        self.autoplay_checkbox.toggled.connect(self.on_autoplay_toggled)
        top_controls_layout.addWidget(self.autoplay_checkbox)
        
        # Spacer
        top_controls_layout.addStretch()
        
        # Kontrolki kanałów
        channels_container = QHBoxLayout()
        channels_container.setSpacing(8)
        
        channels_label = QLabel("Channels:")
        channels_label.setStyleSheet("color: #bbb; font-size: 12px; font-weight: 500; background: transparent;")
        channels_container.addWidget(channels_label)
        
        # Grupa przycisków radio dla kanałów
        self.channel_group = QButtonGroup()
        self.channel_buttons = {}
        
        channels = ["ALL", "L", "R", "C", "Ls", "Rs", "LFE"]
        for i, channel in enumerate(channels):
            radio_btn = QRadioButton(channel)
            radio_btn.setStyleSheet("""
                QRadioButton {
                    color: #e0e0e0;
                    font-size: 11px;
                    font-weight: 500;
                    padding: 2px 8px;
                }
                QRadioButton::indicator {
                    width: 12px;
                    height: 12px;
                    border: 2px solid #555;
                    border-radius: 6px;
                    background-color: #2b2b2b;
                }
                QRadioButton::indicator:checked {
                    background-color: #4a90e2;
                    border-color: #4a90e2;
                }
            """)
            
            if channel == self.selected_channel:
                radio_btn.setChecked(True)
                
            radio_btn.toggled.connect(lambda checked, ch=channel: self.on_channel_changed(ch, checked))
            self.channel_group.addButton(radio_btn, i)
            self.channel_buttons[channel] = radio_btn
            channels_container.addWidget(radio_btn)
        
        top_controls_layout.addLayout(channels_container)
        
        # Spacer między kanałami a reverse
        top_controls_layout.addSpacing(20)
        
        # Przycisk Reverse dla zaznaczenia
        self.reverse_button = QPushButton("🔄 REVERSE")
        self.reverse_button.setToolTip("Odwróć cały plik audio (toggle)")
        self.reverse_button.setEnabled(True)  # Zawsze włączony
        self.reverse_button.setStyleSheet("""
            QPushButton {
                background-color: #4a4a4a;
                border: 2px solid #666;
                border-radius: 6px;
                color: #e0e0e0;
                font-size: 11px;
                font-weight: bold;
                padding: 4px 12px;
                min-width: 80px;
            }
            QPushButton:hover {
                background-color: #5a5a5a;
                border-color: #777;
            }
            QPushButton:pressed {
                background-color: #6a6a6a;
            }
            QPushButton:checked {
                background-color: #e74c3c;
                border-color: #c0392b;
                color: white;
            }
        """)
        self.reverse_button.setCheckable(True)
        self.reverse_button.toggled.connect(self.on_reverse_toggled)
        top_controls_layout.addWidget(self.reverse_button)
        
        layout.addLayout(top_controls_layout)
        
        # === WAVEFORM ===
        self.waveform_widget = WaveformWidget()
        self.waveform_widget.setStyleSheet("""
            WaveformWidget {
                background-color: #2a2a2a;
                border: 1px solid #555;
                border-radius: 6px;
            }
        """)
        layout.addWidget(self.waveform_widget)
        
        # Utworzy etykiety dla informacji o pliku (będą wyświetlane na waveform)
        self.title_label = QLabel("Brak pliku")
        self.title_label.setStyleSheet("font-weight: 600; font-size: 13px; color: #e0e0e0; background: transparent;")
        
        self.artist_label = QLabel("")
        self.artist_label.setStyleSheet("font-size: 11px; color: #bbb; background: transparent;")
        
        self.current_time_label = QLabel("00:00")
        self.current_time_label.setStyleSheet("font-size: 10px; color: #ccc; background: transparent;")
        
        self.total_time_label = QLabel("00:00")
        self.total_time_label.setStyleSheet("font-size: 10px; color: #ccc; background: transparent;")
        
        # Ustaw wysokość panelu - zmniejszona po usunięciu kontrolek
        self.setMinimumHeight(120)
        self.setMaximumHeight(160)
        
    def connect_signals(self):
        """Połącz sygnały"""
        self.player.position_changed.connect(self.update_position)
        self.player.duration_changed.connect(self.update_duration)
        self.player.finished.connect(self.on_playback_finished)
        
    def load_file(self, file_path):
        """Załaduj plik audio"""
        if not file_path or not Path(file_path).exists():
            return
            
        self.current_file = file_path
        self.player.stop()
        
        # Reset stanu reverse przy nowym pliku
        self.waveform_widget.file_reversed = False
        self.waveform_widget.clear_selection()  # Wyczyść również zaznaczenie
        self.update_reverse_button_state()  # Zaktualizuj przycisk reverse
        
        # Załaduj plik w odtwarzaczu
        self.player.load_file(file_path)
        
        # Aktualizuj tylko nazwę pliku w waveform widget
        file_name = Path(file_path).stem
        self.waveform_widget.set_file_info(file_name)
        
        # Załaduj waveform (symulacja)
        self.load_waveform(file_path)
        
    def load_and_play_file(self, file_path):
        """Załaduj i odtwórz plik"""
        self.load_file(file_path)
        self.play()
        
    def load_waveform(self, file_path):
        """Załaduj prawdziwy waveform z pliku audio"""
        # Wyczyść zaznaczenie przy zmianie pliku
        self.clear_selection()
        
        try:
            # Importy dla audio
            try:
                import soundfile as sf
                import librosa
                has_audio_libs = True
            except ImportError:
                has_audio_libs = False
                print("Brak bibliotek audio (soundfile/librosa)")
            
            if has_audio_libs and file_path and Path(file_path).exists():
                try:
                    # Próbuj załadować plik audio - najpierw soundfile
                    try:
                        # Ogranicz ładowanie do pierwszych 5 minut dla wydajności
                        max_duration = 300  # 5 minut
                        file_info = sf.info(file_path)
                        
                        if file_info.duration > max_duration:
                            # Załaduj tylko fragment dla długich plików
                            frames_to_read = int(max_duration * file_info.samplerate)
                            audio_data, sample_rate = sf.read(file_path, frames=frames_to_read)
                            print(f"✓ Załadowano waveform (pierwsze {max_duration}s) przez soundfile: {Path(file_path).name}")
                        else:
                            # Załaduj cały plik dla krótkich plików
                            audio_data, sample_rate = sf.read(file_path)
                            print(f"✓ Załadowano waveform (cały plik) przez soundfile: {Path(file_path).name}")
                            
                    except Exception as sf_error:
                        # Jeśli soundfile nie działa, spróbuj librosa
                        try:
                            # Librosa z ograniczeniem długości
                            audio_data, sample_rate = librosa.load(file_path, sr=None, duration=300)
                            print(f"✓ Załadowano waveform przez librosa: {Path(file_path).name}")
                        except Exception as lr_error:
                            print(f"Błąd ładowania przez librosa: {lr_error}")
                            raise sf_error  # Zwróć pierwszy błąd
                    
                    # Ustaw waveform w widget
                    self.waveform_widget.set_waveform_data(audio_data, sample_rate)
                    return
                    
                except Exception as e:
                    print(f"Błąd ładowania audio z {file_path}: {e}")
            
            # Fallback - generuj przykładowy waveform jeśli nie można załadować prawdziwego
            print(f"Generuję przykładowy waveform dla: {Path(file_path).name if file_path else 'unknown'}")
            sample_rate = 44100
            
            # Różna długość dla różnych plików - na podstawie nazwy pliku
            if file_path:
                # Użyj hash nazwy pliku dla konsystentnej ale różnej długości
                file_hash = hash(Path(file_path).name) % 1000
                duration = 30 + (file_hash % 120)  # 30-150 sekund
                
                # Różne częstotliwości bazowe dla różnych plików
                base_freq = 220 + (file_hash % 440)  # 220-660 Hz
            else:
                duration = 180
                base_freq = 440
                
            t = np.linspace(0, duration, duration * sample_rate)
            
            # Generuj bardziej zróżnicowany waveform na podstawie nazwy pliku
            np.random.seed(file_hash if file_path else 42)  # Deterministyczny random
            
            # Mix różnych składników
            waveform = (
                np.sin(2 * np.pi * base_freq * t) * 0.4 +  # Podstawowa częstotliwość
                np.sin(2 * np.pi * base_freq * 1.5 * t) * 0.2 +  # Harmoniczna
                np.sin(2 * np.pi * base_freq * 0.5 * t) * 0.3 +  # Subharmoniczna
                np.random.normal(0, 0.05, len(t))  # Szum
            ) * 0.6
            
            # Dodaj modulację amplitudy dla bardziej realistycznego wyglądu
            envelope = np.sin(2 * np.pi * 0.1 * t) * 0.3 + 0.7  # Wolna modulacja
            waveform *= envelope
            
            self.waveform_widget.set_waveform_data(waveform, sample_rate)
            
        except Exception as e:
            print(f"Błąd podczas ładowania waveform: {e}")
            self.waveform_widget.set_waveform_data(None, 0)
            
    def toggle_playback(self):
        """Przełącz odtwarzanie/pauzę"""
        if self.current_file is None:
            return
            
        if self.player.is_playing and not self.player.is_paused:
            self.pause()
        else:
            self.play()
            
    def play(self):
        """Rozpocznij odtwarzanie"""
        if self.current_file:
            # Sprawdź czy jest ostatnia pozycja kliknięcia
            if self.waveform_widget.last_click_position is not None:
                # Rozpocznij odtwarzanie od ostatniej pozycji kliknięcia
                position = self.waveform_widget.last_click_position
                minutes = int(position // 60)
                seconds = int(position % 60)
                print(f"🎵 Rozpoczynam odtwarzanie od pozycji kliknięcia: {minutes:02d}:{seconds:02d}")
                
                # Zapamiętaj że chcemy grać
                was_playing_before = self.player.is_playing
                
                # Seek - jeśli player grał, seek sam uruchomi odtwarzanie
                self.player.seek(position)
                
                # Jeśli seek nie uruchomił odtwarzania (bo player nie grał), uruchom ręcznie
                if not self.player.is_playing:
                    self.player.play(from_seek=True)
                
                # Wyczyść pozycję kliknięcia po użyciu
                self.waveform_widget.last_click_position = None
            elif self.player.is_paused:
                # Wznów od miejsca pauzy
                self.player.play()
            else:
                # Normalne odtwarzanie od początku
                self.player.play()
            
    def pause(self):
        """Wstrzymaj odtwarzanie"""
        self.player.pause()
        
    def stop_playback(self):
        """Zatrzymaj odtwarzanie"""
        self.player.stop()
        self.waveform_widget.update_time_info("00:00")
        self.waveform_widget.set_position(0)
        
    def previous_track(self):
        """Poprzedni utwór"""
        # Sygnał do głównego okna
        pass
        
    def next_track(self):
        """Następny utwór"""
        # Sygnał do głównego okna
        pass
        
    def update_position(self, position):
        """Aktualizuj pozycję odtwarzania"""
        self.waveform_widget.set_position(position)
        
        # Jeśli jest zaznaczenie, sprawdź czy nie przekroczył końca
        if self.waveform_widget.has_selection():
            start_time, end_time = self.waveform_widget.get_selection_bounds()
            if position >= end_time:
                # Przejdź z powrotem na początek zaznaczenia
                print(f"🔄 Pętla zaznaczenia: powrót do {start_time:.2f}s")
                self.player.seek(start_time)
        
    def update_duration(self, duration):
        """Aktualizuj długość utworu"""
        # Nie wyświetlamy czasu, więc tylko przekazujemy do waveform dla pozycjonowania
        pass
        
    def on_playback_finished(self):
        """Obsługa zakończenia odtwarzania"""
        self.waveform_widget.set_position(0)
        self.waveform_widget.set_position(0)
        
    def seek_to_position(self, position):
        """Przejdź do pozycji (z waveform)"""
        self.player.seek(position)
            
    def set_volume(self, volume_ratio):
        """Ustaw głośność z ratio (0.0-1.0)"""
        self.player.set_volume(volume_ratio)
            
    def format_time(self, seconds):
        """Formatuj czas w sekundach na MM:SS"""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"
        
    def set_volume(self, volume_ratio):
        """Ustaw głośność odtwarzacza (0.0 - 1.0)"""
        self.player.set_volume(volume_ratio)
        
    def on_autoplay_toggled(self, checked):
        """Obsługa przełączenia autoplay"""
        self.autoplay_enabled = checked
        print(f"🔄 Autoplay: {'Włączony' if checked else 'Wyłączony'}")
        
    def on_channel_changed(self, channel, checked):
        """Obsługa zmiany kanału"""
        if checked:
            self.selected_channel = channel
            print(f"🔊 Wybrany kanał: {channel}")
            
            # Przekaż informację o kanale do waveform widget
            self.waveform_widget.set_selected_channel(channel)
            
            # Zaktualizuj waveform jeśli mamy dane
            if hasattr(self.waveform_widget, 'original_audio_data') and self.waveform_widget.original_audio_data is not None:
                self.waveform_widget.set_waveform_data(
                    self.waveform_widget.original_audio_data, 
                    self.waveform_widget.sample_rate
                )
            
            # Przekaż informację o kanale do odtwarzacza
            self.player.set_channel(channel)
            
    def on_reverse_toggled(self, checked):
        """Obsługa przełączania reverse dla całego pliku"""
        if hasattr(self.waveform_widget, 'file_reversed'):
            self.waveform_widget.file_reversed = checked
            print(f"🔄 Reverse całego pliku: {'ON' if checked else 'OFF'}")
            self.waveform_widget.update()
            
            # Zastosuj reverse do odtwarzanej muzyki
            if self.player.current_file and hasattr(self.player, 'set_reverse'):
                current_position = self.waveform_widget.current_position
                was_playing = self.player.is_playing
                
                # Zatrzymaj i przeładuj z reverse
                self.player.set_reverse(checked)
                
                # Wznów odtwarzanie z tej samej pozycji jeśli było
                if was_playing:
                    self.player.seek(current_position)
                    self.player.play()
            else:
                # Fallback - przeładuj plik
                self.apply_reverse_to_current_file(checked)
            
    def apply_reverse_to_current_file(self, reverse_enabled):
        """Zastosuj reverse do aktualnie załadowanego pliku"""
        if not hasattr(self.player, 'original_file') or not self.player.original_file:
            print("❌ Brak oryginalnego pliku do reverse")
            return
            
        try:
            import soundfile as sf
            import numpy as np
            import tempfile
            import os
            
            # ZAWSZE używaj oryginalnego pliku jako źródła
            original_file = self.player.original_file
            current_position = self.waveform_widget.current_position
            was_playing = self.player.is_playing
            
            # Zatrzymaj odtwarzanie przed zmianami
            if was_playing:
                self.player.pause()
            
            # Sprawdź czy oryginalny plik istnieje
            if not os.path.exists(original_file):
                print(f"❌ Oryginalny plik nie istnieje: {original_file}")
                return
            
            if reverse_enabled:
                # Odwróć audio i waveform
                print("🔄 Odwracanie audio i waveform...")
                
                # Usuń poprzedni tymczasowy plik jeśli istnieje
                if hasattr(self.player, 'temp_reverse_file') and self.player.temp_reverse_file and os.path.exists(self.player.temp_reverse_file):
                    try:
                        os.unlink(self.player.temp_reverse_file)
                        print(f"🗑️ Usunięto poprzedni plik tymczasowy")
                    except Exception as e:
                        print(f"⚠️ Nie udało się usunąć pliku tymczasowego: {e}")
                
                # Załaduj dane z oryginalnego pliku
                audio_data, sample_rate = sf.read(original_file)
                
                # Odwróć sygnał audio (od tyłu)
                reversed_audio = np.flip(audio_data, axis=0)
                
                # Odwróć też dane waveform dla wizualizacji
                if hasattr(self.waveform_widget, 'original_waveform_data') and self.waveform_widget.original_waveform_data is not None:
                    self.waveform_widget.waveform_data = np.flip(self.waveform_widget.original_waveform_data, axis=0)
                else:
                    # Zapisz oryginalne dane jeśli ich nie ma
                    if self.waveform_widget.waveform_data is not None:
                        self.waveform_widget.original_waveform_data = self.waveform_widget.waveform_data.copy()
                        self.waveform_widget.waveform_data = np.flip(self.waveform_widget.waveform_data, axis=0)
                
                # Zapisz do nowego tymczasowego pliku
                temp_fd, temp_path = tempfile.mkstemp(suffix='.wav', prefix='reversed_')
                os.close(temp_fd)
                
                sf.write(temp_path, reversed_audio, sample_rate)
                print(f"💾 Utworzono nowy plik reverse: {temp_path}")
                
                # Załaduj odwrócony plik - ale zachowaj oryginalny path
                old_original = self.player.original_file  # Zachowaj oryginał
                self.player.load_file(temp_path)
                self.player.original_file = old_original  # Przywróć oryginalny path
                self.player.temp_reverse_file = temp_path
                
                # Przekonwertuj pozycję - koniec staje się początkiem
                if self.waveform_widget.duration > 0:
                    new_position = self.waveform_widget.duration - current_position
                    self.player.seek(new_position)
                    
                print("✅ Audio i waveform zostały odwrócone")
            else:
                # Przywróć oryginalny plik i waveform
                print("🔄 Przywracanie oryginalnego audio i waveform...")
                
                # Usuń tymczasowy plik jeśli istnieje
                if hasattr(self.player, 'temp_reverse_file') and self.player.temp_reverse_file and os.path.exists(self.player.temp_reverse_file):
                    try:
                        os.unlink(self.player.temp_reverse_file)
                        print(f"🗑️ Usunięto plik tymczasowy")
                    except Exception as e:
                        print(f"⚠️ Nie udało się usunąć pliku tymczasowego: {e}")
                    self.player.temp_reverse_file = None
                
                # Przywróć oryginalne dane waveform
                if hasattr(self.waveform_widget, 'original_waveform_data') and self.waveform_widget.original_waveform_data is not None:
                    self.waveform_widget.waveform_data = self.waveform_widget.original_waveform_data.copy()
                
                # Załaduj oryginalny plik
                old_original = self.player.original_file  # Zachowaj oryginał
                self.player.load_file(original_file)
                self.player.original_file = old_original  # Przywróć oryginalny path
                
                # Przekonwertuj pozycję z powrotem
                if self.waveform_widget.duration > 0:
                    new_position = self.waveform_widget.duration - current_position
                    self.player.seek(new_position)
                else:
                    self.player.seek(current_position)
                    
                print("✅ Przywrócono oryginalny audio i waveform")
            
            # Odśwież waveform
            self.waveform_widget.update()
            
            # Wznów odtwarzanie jeśli było
            if was_playing:
                self.player.play()
                
        except Exception as e:
            print(f"❌ Błąd podczas reverse audio: {e}")
            import traceback
            traceback.print_exc()
            
    def update_reverse_button_state(self):
        """Aktualizuj stan przycisku reverse na podstawie stanu pliku"""
        if hasattr(self, 'reverse_button') and hasattr(self.waveform_widget, 'file_reversed'):
            # Ustawia stan przycisku bez wywołania sygnału toggled
            self.reverse_button.blockSignals(True)
            self.reverse_button.setChecked(self.waveform_widget.file_reversed)
            self.reverse_button.blockSignals(False)
            
            # Zaktualizuj tekst przycisku
            if self.waveform_widget.file_reversed:
                self.reverse_button.setText("🔄 REVERSE (ON)")
            else:
                self.reverse_button.setText("🔄 REVERSE")
            
    def clear_selection(self):
        """Wyczyść zaznaczenie waveform"""
        self.waveform_widget.clear_selection()
        
    def clear_waveform(self):
        """Wyczyść waveform"""
        self.waveform_widget.set_waveform_data(None, 44100)
        self.waveform_widget.set_file_info("Brak pliku")
        print("🎵 Wyczyszczono waveform")
            
    def is_autoplay_enabled(self):
        """Sprawdź czy autoplay jest włączony"""
        return self.autoplay_enabled
        
    def get_selected_channel(self):
        """Zwróć aktualnie wybrany kanał"""
        return self.selected_channel
