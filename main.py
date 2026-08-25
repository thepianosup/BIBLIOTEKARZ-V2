#!/usr/bin/env python3
"""
BIBLIOTEKARZ V2 - Audio Library Manager
Aplikacja do zarządzania bibliotekami audio z obsługą playlist, 
metadanych i integracji z Pro Tools.
"""

import sys
import os
from pathlib import Path
from PySide6.QtWidgets import QApplication
from src.main_window import MainWindow

def main():
    """Główna funkcja aplikacji"""
    app = QApplication(sys.argv)
    app.setApplicationName("BIBLIOTEKARZ V2")
    app.setApplicationVersion("1.0")
    app.setOrganizationName("AudioLibraryManager")
    
    # Ustaw ikonę aplikacji (jeśli będzie dostępna)
    # app.setWindowIcon(QIcon("resources/icons/app_icon.png"))
    
    # Utwórz główne okno
    main_window = MainWindow()
    main_window.show()
    
    # Uruchom aplikację
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
