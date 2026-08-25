#!/usr/bin/env python3
"""
Skrypt do tworzenia ikony dla aplikacji BibliotekarzV2
"""

from PIL import Image, ImageDraw, ImageFont
import os

def create_app_icon():
    """Stwórz ikonę aplikacji z motywem audio/biblioteki"""
    
    # Rozmiary ikon dla macOS
    sizes = [16, 32, 128, 256, 512, 1024]
    
    # Stwórz folder dla ikon
    icon_dir = "icons"
    os.makedirs(icon_dir, exist_ok=True)
    
    for size in sizes:
        # Stwórz obraz
        img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        
        # Kolory - gradient od ciemnego niebieskiego do pomarańczowego
        bg_color = (45, 45, 65, 255)  # Ciemny niebieski
        accent_color = (255, 165, 0, 255)  # Pomarańczowy
        wave_color = (100, 149, 237, 255)  # Cornflower blue
        
        # Narysuj tło - okrągłe z gradientem
        margin = size // 16
        draw.ellipse([margin, margin, size-margin, size-margin], fill=bg_color)
        
        # Narysuj fale dźwiękowe (waveform)
        wave_margin = size // 8
        wave_width = size - 2 * wave_margin
        wave_height = size // 3
        wave_y = (size - wave_height) // 2
        
        # Narysuj kilka fal o różnych wysokościach
        num_bars = max(8, size // 32)
        bar_width = wave_width // num_bars
        
        for i in range(num_bars):
            x = wave_margin + i * bar_width
            # Wysokość fal - symulacja waveform
            heights = [0.3, 0.7, 1.0, 0.8, 0.6, 0.9, 0.4, 0.8, 0.5, 0.7, 0.3, 0.6]
            height_factor = heights[i % len(heights)]
            bar_height = int(wave_height * height_factor)
            bar_y = wave_y + (wave_height - bar_height) // 2
            
            # Gradient kolorów dla fal
            if height_factor > 0.7:
                color = accent_color
            else:
                color = wave_color
            
            draw.rectangle([x, bar_y, x + bar_width - 1, bar_y + bar_height], fill=color)
        
        # Dodaj symbol książki/biblioteki (małe linie na dole)
        if size >= 64:
            book_y = size - size // 4
            book_height = size // 12
            book_margin = size // 3
            
            for i in range(3):
                y = book_y + i * (book_height + 2)
                draw.rectangle([book_margin, y, size - book_margin, y + book_height], 
                             fill=(200, 200, 200, 255))
        
        # Zapisz w różnych formatach
        img.save(f"{icon_dir}/icon_{size}x{size}.png")
        print(f"✅ Stworzono ikonę {size}x{size}")
    
    # Stwórz plik .icns dla macOS
    create_icns_file(icon_dir)
    
    print(f"🎨 Ikony zapisane w folderze: {icon_dir}/")

def create_icns_file(icon_dir):
    """Stwórz plik .icns z ikon PNG"""
    try:
        import subprocess
        
        # Stwórz folder iconset
        iconset_dir = f"{icon_dir}/BibliotekarzV2.iconset"
        os.makedirs(iconset_dir, exist_ok=True)
        
        # Mapowanie rozmiarów na nazwy plików .iconset
        iconset_files = {
            16: "icon_16x16.png",
            32: ["icon_16x16@2x.png", "icon_32x32.png"],
            128: ["icon_64x64@2x.png", "icon_128x128.png"],
            256: ["icon_128x128@2x.png", "icon_256x256.png"],
            512: ["icon_256x256@2x.png", "icon_512x512.png"],
            1024: "icon_512x512@2x.png"
        }
        
        # Skopiuj pliki do właściwych nazw
        for size, names in iconset_files.items():
            source = f"{icon_dir}/icon_{size}x{size}.png"
            if isinstance(names, list):
                for name in names:
                    target = f"{iconset_dir}/{name}"
                    subprocess.run(['cp', source, target], check=True)
            else:
                target = f"{iconset_dir}/{names}"
                subprocess.run(['cp', source, target], check=True)
        
        # Stwórz plik .icns
        icns_path = f"{icon_dir}/BibliotekarzV2.icns"
        result = subprocess.run(['iconutil', '-c', 'icns', iconset_dir, '-o', icns_path], 
                               capture_output=True, text=True)
        
        if result.returncode == 0:
            print(f"✅ Stworzono plik .icns: {icns_path}")
            # Usuń folder iconset
            subprocess.run(['rm', '-rf', iconset_dir])
        else:
            print(f"⚠️ Błąd przy tworzeniu .icns: {result.stderr}")
            
    except Exception as e:
        print(f"⚠️ Nie udało się stworzyć .icns: {e}")
        print("Można użyć plików PNG zamiast .icns")

if __name__ == "__main__":
    try:
        create_app_icon()
    except ImportError:
        print("❌ Brak modułu PIL/Pillow")
        print("Zainstaluj: pip install Pillow")
