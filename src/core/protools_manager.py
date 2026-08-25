"""
ProToolsManager - zarządzanie integracją z Pro Tools przez PTSL SDK
Umożliwia spot audio do timeline Pro Tools jak w Soundminer
"""

import os
import re
import subprocess
import tempfile
import json
import uuid
import shutil
from pathlib import Path
from typing import Optional, Dict, Tuple, List
from PySide6.QtCore import QObject, Signal

# Sprawdź dostępność grpcio
try:
    import grpc
    HAS_GRPC = True
except ImportError:
    HAS_GRPC = False
    print("⚠️ grpcio nie jest zainstalowany - integracja Pro Tools będzie ograniczona")


class ProToolsManager(QObject):
    """Manager do komunikacji z Pro Tools przez PTSL SDK (gRPC)"""
    
    # Sygnały
    connection_status_changed = Signal(bool, str)  # connected, message
    spot_completed = Signal(bool, str)  # success, message
    
    # Stałe PTSL
    PTSL_PORT = 31416
    PTSL_HOST = "localhost"
    PTSL_VERSION = 2025
    PTSL_VERSION_MINOR = 10
    
    def __init__(self):
        super().__init__()
        self.connected = False
        self.session_id = None
        self.channel = None
        self.stub = None
        self._proto_generated = False
        
    def is_pro_tools_running(self) -> bool:
        """Sprawdź czy Pro Tools jest uruchomiony"""
        try:
            result = subprocess.run(
                ['pgrep', '-x', 'Pro Tools'],
                capture_output=True,
                text=True
            )
            return result.returncode == 0
        except Exception as e:
            print(f"⚠️ Błąd sprawdzania Pro Tools: {e}")
            return False
            
    def focus_pro_tools(self) -> bool:
        """Przełącz focus na okno Pro Tools"""
        try:
            script = '''
            tell application "Pro Tools"
                activate
            end tell
            '''
            result = subprocess.run(
                ['osascript', '-e', script],
                capture_output=True,
                text=True,
                timeout=5
            )
            return result.returncode == 0
        except Exception as e:
            print(f"⚠️ Błąd przy focus Pro Tools: {e}")
            return False
    
    def _generate_proto_files(self) -> bool:
        """Sprawdź czy pliki protobuf są dostępne"""
        if self._proto_generated:
            return True
            
        try:
            # Sprawdź czy już mamy wygenerowane pliki w src/core/ptsl_generated
            # (pakowane do aplikacji przez PyInstaller)
            import sys
            
            # Najpierw sprawdź w katalogu pakietu
            if getattr(sys, 'frozen', False):
                # Skompilowana aplikacja - szukaj w _MEIPASS
                base_path = Path(sys._MEIPASS)
                generated_path = base_path / "src" / "core" / "ptsl_generated"
            else:
                # Tryb deweloperski
                generated_path = Path(__file__).parent / "ptsl_generated"
            
            pb2_file = generated_path / "PTSL_pb2.py"
            grpc_file = generated_path / "PTSL_pb2_grpc.py"
            
            print(f"🔍 Szukam plików PTSL w: {generated_path}")
            
            if pb2_file.exists() and grpc_file.exists():
                self._proto_generated = True
                print(f"✅ Znaleziono pliki PTSL protobuf")
                return True
            
            # Pliki nie istnieją - spróbuj wygenerować (tylko w trybie dev)
            if not getattr(sys, 'frozen', False):
                return self._try_generate_proto_files(generated_path)
            
            print(f"❌ Brak plików PTSL protobuf - PTSL wyłączony")
            return False
                
        except Exception as e:
            print(f"❌ Błąd inicjalizacji PTSL: {e}")
            return False
    
    def _try_generate_proto_files(self, output_dir: Path) -> bool:
        """Próba wygenerowania plików protobuf (tylko tryb dev)"""
        try:
            # Ścieżka do pliku .proto
            proto_path = Path(__file__).parent.parent.parent / "PTSL_SDK_CPP.2025.10.0.1232349" / "Source" / "PTSL.proto"
            
            if not proto_path.exists():
                print(f"❌ Nie znaleziono pliku .proto: {proto_path}")
                return False
            
            output_dir.mkdir(exist_ok=True)
            
            # Generuj używając grpc_tools
            from grpc_tools import protoc
            
            result = protoc.main([
                'grpc_tools.protoc',
                f'-I{proto_path.parent}',
                f'--python_out={output_dir}',
                f'--grpc_python_out={output_dir}',
                str(proto_path)
            ])
            
            if result == 0:
                self._proto_generated = True
                print(f"✅ Wygenerowano pliki protobuf w {output_dir}")
                return True
            else:
                print(f"❌ Błąd generowania protobuf: kod {result}")
                return False
                
        except ImportError:
            print("⚠️ grpcio-tools nie zainstalowany - nie można wygenerować protobuf")
            return False
        except Exception as e:
            print(f"❌ Błąd generowania protobuf: {e}")
            return False
    
    def _connect_ptsl(self) -> Tuple[bool, str]:
        """Połącz z serwerem PTSL i zarejestruj połączenie"""
        if not HAS_GRPC:
            return False, "grpcio nie jest zainstalowany"
            
        try:
            # Generuj pliki proto jeśli trzeba
            if not self._generate_proto_files():
                return False, "Nie można wygenerować plików protobuf"
            
            # Importuj wygenerowane moduły
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            
            import PTSL_pb2
            import PTSL_pb2_grpc
            
            # Utwórz kanał gRPC
            address = f"{self.PTSL_HOST}:{self.PTSL_PORT}"
            
            # Opcje kanału - duży limit wiadomości
            options = [
                ('grpc.max_receive_message_length', 100 * 1024 * 1024),  # 100MB
            ]
            
            self.channel = grpc.insecure_channel(address, options=options)
            
            # Sprawdź połączenie z timeoutem
            try:
                grpc.channel_ready_future(self.channel).result(timeout=3)
            except grpc.FutureTimeoutError:
                return False, f"Timeout połączenia z Pro Tools ({address})"
            
            # Utwórz stub
            self.stub = PTSL_pb2_grpc.PTSLStub(self.channel)
            
            # Zarejestruj połączenie
            register_body = {
                "company_name": "BibliotekarzV2",
                "application_name": "Bibliotekarz Audio Manager"
            }
            
            request = PTSL_pb2.Request()
            request.header.command = PTSL_pb2.CId_RegisterConnection
            request.header.version = self.PTSL_VERSION
            request.header.version_minor = self.PTSL_VERSION_MINOR
            request.header.task_id = str(uuid.uuid4())
            request.request_body_json = json.dumps(register_body)
            
            response = self.stub.SendGrpcRequest(request, timeout=10)
            
            # Status: Completed = 3, Failed = 4
            if response.header.status == 3:  # TStatus_Completed
                # Pobierz session_id z odpowiedzi
                if response.response_body_json:
                    resp_body = json.loads(response.response_body_json)
                    self.session_id = resp_body.get("session_id", "")
                    
                self.connected = True
                session_preview = self.session_id[:20] if self.session_id else "none"
                print(f"✅ Połączono z Pro Tools, session_id: {session_preview}...")
                return True, "Połączono z Pro Tools"
            else:
                error_msg = response.response_error_json if response.response_error_json else "Unknown error"
                return False, f"Błąd rejestracji: {error_msg}"
            
        except Exception as e:
            return False, f"Błąd połączenia PTSL: {e}"
            
    def close_connection(self):
        """Rozłącz od PTSL"""
        if self.channel:
            self.channel.close()
            self.channel = None
        self.stub = None
        self.connected = False
        self.session_id = None
        
    def _get_timeline_selection(self) -> Optional[str]:
        """Pobierz aktualną pozycję selekcji z Pro Tools"""
        if not self.connected or not self.stub:
            return None
            
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2
            
            request = PTSL_pb2.Request()
            request.header.command = PTSL_pb2.CId_GetTimelineSelection
            request.header.version = self.PTSL_VERSION
            request.header.version_minor = self.PTSL_VERSION_MINOR
            request.header.task_id = str(uuid.uuid4())
            request.header.session_id = self.session_id or ""
            request.request_body_json = json.dumps({
                "location_type": "TLType_Samples"
            })
            
            response = self.stub.SendGrpcRequest(request, timeout=10)
            
            # Status: Completed = 3
            if response.header.status == 3 and response.response_body_json:
                body = json.loads(response.response_body_json)
                in_time = body.get("in_time", "0")
                print(f"📍 Pro Tools selekcja: in_time={in_time} samples")
                return in_time
            else:
                print(f"⚠️ Nie można pobrać selekcji z Pro Tools")
                return "0"  # Domyślnie początek sesji
                
        except Exception as e:
            print(f"❌ Błąd pobierania selekcji: {e}")
            return "0"
    
    def _get_session_audio_files_path(self) -> Optional[str]:
        """Pobierz ścieżkę do folderu Audio Files aktywnej sesji Pro Tools"""
        if not self.connected or not self.stub:
            return None
            
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2
            
            request = PTSL_pb2.Request()
            request.header.command = PTSL_pb2.CId_GetSessionPath
            request.header.version = self.PTSL_VERSION
            request.header.version_minor = self.PTSL_VERSION_MINOR
            request.header.task_id = str(uuid.uuid4())
            request.header.session_id = self.session_id or ""
            request.request_body_json = "{}"
            
            response = self.stub.SendGrpcRequest(request, timeout=10)
            
            if response.header.status == 3 and response.response_body_json:
                body = json.loads(response.response_body_json)
                session_path = body.get("session_path", {}).get("path", "")
                if session_path:
                    # Session path to folder sesji - Audio Files jest podfolder
                    session_dir = Path(session_path).parent
                    audio_files_path = session_dir / "Audio Files"
                    if audio_files_path.exists():
                        print(f"📂 Audio Files folder: {audio_files_path}")
                        return str(audio_files_path)
                    # Jeśli nie ma Audio Files, użyj folderu sesji
                    return str(session_dir)
            return None
        except Exception as e:
            print(f"⚠️ Błąd pobierania ścieżki sesji: {e}")
            return None
    
    def _import_audio_to_clip_list(self, file_path: str, copy_to_session: bool = True) -> Optional[str]:
        """
        Importuj audio do Clip List przez ImportAudioToClipList (Pro Tools 2025.06+)
        
        Args:
            file_path: Ścieżka do pliku audio
            copy_to_session: Czy skopiować plik do folderu Audio Files sesji
            
        Returns:
            clip_id pierwszego zaimportowanego clipu lub None przy błędzie
        """
        print(f"🔍 _import_audio_to_clip_list called with: {file_path}, copy={copy_to_session}")
        print(f"🔍 connected={self.connected}, stub={self.stub is not None}")
        
        if not self.connected or not self.stub:
            print("❌ Nie połączony z Pro Tools!")
            return None
            
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2
            
            # Przygotuj request body
            # AudioOperations: AOperations_AddAudio=1, CopyAudio=2, ConvertAudio=3, Default=4
            # AddAudio = tylko referencja (szybkie, dla preview)
            # CopyAudio = kopiuje plik do sesji (dla importu permanentnego)
            import_body = {
                "file_list": [file_path],
                "audio_operations": "CopyAudio" if copy_to_session else "AddAudio"
            }
            
            # Dla CopyAudio opcjonalnie dodaj destination_path
            if copy_to_session:
                audio_files_path = self._get_session_audio_files_path()
                print(f"🔍 Audio files path: {audio_files_path}")
                if audio_files_path:
                    import_body["destination_path"] = audio_files_path
            
            request = PTSL_pb2.Request()
            request.header.command = PTSL_pb2.CId_ImportAudioToClipList
            request.header.version = self.PTSL_VERSION
            request.header.version_minor = self.PTSL_VERSION_MINOR
            request.header.task_id = str(uuid.uuid4())
            request.header.session_id = self.session_id or ""
            request.request_body_json = json.dumps(import_body)
            
            print(f"📤 ImportAudioToClipList: {json.dumps(import_body, indent=2)}")
            print(f"📤 session_id: {self.session_id}")
            
            response = self.stub.SendGrpcRequest(request, timeout=30)
            
            print(f"📥 Response status: {response.header.status}")
            if response.response_body_json:
                print(f"📥 Response body: {response.response_body_json}")
            if response.response_error_json:
                print(f"📥 Response error: {response.response_error_json}")
            
            if response.header.status == 3 and response.response_body_json:
                body = json.loads(response.response_body_json)
                print(f"📥 Parsed body: {body}")
                file_list = body.get("file_list", [])
                if file_list:
                    # Pobierz clip_id z pierwszego zaimportowanego pliku
                    dest_files = file_list[0].get("destination_file_list", [])
                    print(f"📥 dest_files: {dest_files}")
                    if dest_files:
                        clip_ids = dest_files[0].get("clip_id_list", [])
                        print(f"📥 clip_ids: {clip_ids}")
                        if clip_ids:
                            print(f"✅ Zaimportowano clip: {clip_ids[0]}")
                            return clip_ids[0]
                    else:
                        print("⚠️ Brak destination_file_list w odpowiedzi")
                else:
                    print("⚠️ Brak file_list w odpowiedzi")
            else:
                print(f"❌ Nieudana odpowiedź - status: {response.header.status}")
            
            return None
            
        except Exception as e:
            print(f"❌ Błąd ImportAudioToClipList: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def _spot_clip_by_id(self, clip_id: str, timecode: Optional[str] = None) -> bool:
        """
        Umieść clip na timeline przez SpotClipsByID
        
        Args:
            clip_id: ID clipu z Clip List
            timecode: Pozycja w samples (używa edit selection jeśli brak)
        """
        if not self.connected or not self.stub:
            return False
            
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2
            
            # Pobierz pozycję edit selection jeśli nie podano timecode
            if not timecode:
                timecode = self._get_timeline_selection() or "0"
            
            spot_body = {
                "src_clips": [clip_id],
                "dst_location_data": {
                    "location_type": "SLType_Start",
                    "location": {
                        "location": timecode,
                        "time_type": "TLType_Samples"
                    }
                }
            }
            
            request = PTSL_pb2.Request()
            request.header.command = PTSL_pb2.CId_SpotClipsByID
            request.header.version = self.PTSL_VERSION
            request.header.version_minor = self.PTSL_VERSION_MINOR
            request.header.task_id = str(uuid.uuid4())
            request.header.session_id = self.session_id or ""
            request.request_body_json = json.dumps(spot_body)
            
            print(f"📤 SpotClipsByID: clip={clip_id}, position={timecode}")
            
            response = self.stub.SendGrpcRequest(request, timeout=30)
            
            if response.header.status == 3:
                print(f"✅ Clip umieszczony na timeline")
                return True
            else:
                print(f"❌ SpotClipsByID failed: {response.response_error_json}")
                return False
                
        except Exception as e:
            print(f"❌ Błąd SpotClipsByID: {e}")
            return False
    
    def spot_via_ptsl(self, file_path: str, timecode: Optional[str] = None, copy_to_session: bool = True) -> Tuple[bool, str]:
        """
        Spot plik do Pro Tools przez PTSL SDK
        
        Dwuetapowy proces:
        1. ImportAudioToClipList z CopyAudio (kopiuje do Audio Files - unika AAE error)
        2. SpotClipsByID umieszcza clip na timeline
        
        Args:
            file_path: Ścieżka do pliku audio
            timecode: Opcjonalny timecode do spot (używa edit selection jeśli brak)
            copy_to_session: Czy skopiować plik do Audio Files (domyślnie True)
        
        UWAGA: Zawsze tworzy nowy ślad - PTSL nie wspiera importu na istniejący.
        """
        if not HAS_GRPC:
            return self.spot_to_timeline_simple(file_path)
            
        if not file_path or not os.path.exists(file_path):
            return False, f"Plik nie istnieje: {file_path}"
            
        if not self.is_pro_tools_running():
            return False, "Pro Tools nie jest uruchomiony"
            
        try:
            # Połącz jeśli nie połączony
            if not self.connected:
                success, msg = self._connect_ptsl()
                if not success:
                    print(f"⚠️ PTSL niedostępny: {msg}")
                    return self.spot_to_timeline_simple(file_path)
            
            # === MANUAL COPY (FIX: kopiowanie pliku do Audio Files folderu projeku) ===
            real_file_path = file_path
            
            if copy_to_session:
                print("🔄 Rozpoczynam manualne kopiowanie do Audio Files...")
                audio_files_dir = self._get_session_audio_files_path()
                
                if audio_files_dir:
                    try:
                        dest_dir = Path(audio_files_dir)
                        source_path = Path(file_path)
                        dest_path = dest_dir / source_path.name
                        
                        # Sprawdź czy plik już istnieje - jeśli tak, zmień nazwę
                        if dest_path.exists():
                            # Jeśli to ten sam plik (rozmiar), użyj go
                            if dest_path.stat().st_size == source_path.stat().st_size:
                                print(f"⚠️ Plik o tej nazwie już istnieje: {dest_path.name}")
                            else:
                                # Inny plik - zmień nazwę
                                counter = 1
                                while dest_path.exists():
                                    stem = source_path.stem
                                    suffix = source_path.suffix
                                    dest_path = dest_dir / f"{stem}_{counter}{suffix}"
                                    counter += 1
                        
                        # Kopiuj jeśli to nie ten sam plik (ścieżka)
                        if Path(real_file_path).absolute() != dest_path.absolute():
                            if not dest_path.exists():
                                shutil.copy2(source_path, dest_path)
                                print(f"✅ Skopiowano plik do: {dest_path}")
                            else:
                                print(f"✅ Używam istniejącego pliku: {dest_path}")
                            
                            real_file_path = str(dest_path)
                            # Skoro skopiowaliśmy ręcznie, dla PTSL używamy "AddAudio" (copy=False)
                            copy_to_session = False
                            
                    except Exception as copy_error:
                        print(f"❌ Błąd kopiowania manualnego: {copy_error}")
                        # Fallback: kontynuuj z oryginalną ścieżką i standardowym PTSL copy
                else:
                    print(f"⚠️ Nie znaleziono folderu Audio Files - polegam na PTSL copy")

            # === METODA 1: Dwuetapowa (Import + Spot) - lepsza dla przetworzonych plików ===
            # Próbuj najpierw ImportAudioToClipList + SpotClipsByID
            clip_id = self._import_audio_to_clip_list(real_file_path, copy_to_session=copy_to_session)
            
            if clip_id:
                # Pobierz pozycję timeline
                if not timecode:
                    timecode = self._get_timeline_selection() or "0"
                
                if self._spot_clip_by_id(clip_id, timecode):
                    return True, f"Spot do Pro Tools (Copy): {Path(file_path).name}"
            
            # === METODA 2: Fallback - bezpośredni Import (stara metoda) ===
            print("⚠️ Fallback do bezpośredniego Import...")
            return self._spot_via_direct_import(real_file_path, timecode)
                
        except Exception as e:
            print(f"❌ Błąd PTSL spot: {e}")
            import traceback
            traceback.print_exc()
            return self.spot_to_timeline_simple(file_path)
    
    def _spot_via_direct_import(self, file_path: str, timecode: Optional[str] = None) -> Tuple[bool, str]:
        """
        Stara metoda spot - bezpośredni Import (może powodować AAE error przy przetworzonych plikach)
        """
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2
            
            if not timecode:
                selection_time = self._get_timeline_selection() or "0"
            else:
                selection_time = timecode
            
            import_body = {
                "audio_data": {
                    "file_list": [file_path],
                    "audio_destination": "MD_NewTrack",
                    "audio_location": "ML_Spot",
                    "location_data": {
                        "location_type": "SLType_Start",
                        "location": {
                            "location": selection_time,
                            "time_type": "TLType_Samples"
                        }
                    }
                }
            }
            
            request = PTSL_pb2.Request()
            request.header.command = PTSL_pb2.CId_Import
            request.header.version = self.PTSL_VERSION
            request.header.version_minor = self.PTSL_VERSION_MINOR
            request.header.task_id = str(uuid.uuid4())
            request.header.session_id = self.session_id or ""
            request.request_body_json = json.dumps(import_body)
            
            print(f"📤 Direct Import request")
            
            response = self.stub.SendGrpcRequest(request, timeout=30)
            
            if response.header.status == 3:
                print(f"✅ Import zakończony pomyślnie")
                return True, f"Spot do Pro Tools: {Path(file_path).name}"
            else:
                error_msg = response.response_error_json or "Unknown error"
                print(f"❌ Import failed: {error_msg}")
                return self.spot_to_timeline_simple(file_path)
                
        except Exception as e:
            print(f"❌ Błąd Direct Import: {e}")
            return self.spot_to_timeline_simple(file_path)
    
    def spot_to_timeline_simple(self, file_path: str, focus_pro_tools: bool = True) -> Tuple[bool, str]:
        """
        Prosta metoda spot - używa drag & drop przez AppleScript
        (Fallback gdy PTSL nie działa)
        """
        if not file_path or not os.path.exists(file_path):
            return False, f"Plik nie istnieje: {file_path}"
            
        if not self.is_pro_tools_running():
            return False, "Pro Tools nie jest uruchomiony"
        
        try:
            # Metoda 1: Spróbuj przez Import Audio (Shift+Cmd+I) w Pro Tools
            # Najpierw skopiuj ścieżkę do schowka
            subprocess.run(['pbcopy'], input=file_path.encode(), check=True)
            
            if focus_pro_tools:
                self.focus_pro_tools()
                import time
                time.sleep(0.3)
                
                # AppleScript do otwarcia Import Audio dialog i wklejenia ścieżki
                script = f'''
                tell application "System Events"
                    tell process "Pro Tools"
                        -- Otwórz Import Audio dialog (Shift+Cmd+I)
                        keystroke "i" using {{shift down, command down}}
                        delay 0.5
                        
                        -- Wklej ścieżkę do pola Go To (Shift+Cmd+G)
                        keystroke "g" using {{shift down, command down}}
                        delay 0.3
                        keystroke "v" using command down
                        delay 0.2
                        keystroke return
                        delay 0.5
                        
                        -- Kliknij Open/Done
                        keystroke return
                    end tell
                end tell
                '''
                
                result = subprocess.run(
                    ['osascript', '-e', script],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                
                if result.returncode == 0:
                    return True, f"Import Audio: {Path(file_path).name}"
            
            return True, f"Ścieżka w schowku - użyj Shift+Cmd+I w Pro Tools"
                
        except Exception as e:
            return False, f"Błąd: {e}"
        
    def spot_file(self, file_info: Dict, 
                  current_file: Optional[str] = None,
                  selected_channel: str = "ALL",
                  selection_bounds: Optional[Tuple[float, float]] = None,
                  is_reversed: bool = False,
                  to_existing_track: bool = False) -> Tuple[bool, str]:
        """
        Główna metoda do spot pliku do Pro Tools
        Obsługuje kanały, zaznaczenie i reverse - tak jak drag
        
        Args:
            file_info: Słownik z informacjami o pliku (path, channels, etc.)
            current_file: Aktualnie odtwarzany plik (może być reverse)
            selected_channel: Wybrany kanał (ALL, L, R, C, Ls, Rs, LFE)
            selection_bounds: Opcjonalne granice zaznaczenia (start, end) w sekundach
            is_reversed: Czy plik/zaznaczenie jest odwrócone
            to_existing_track: Ignorowane - PTSL API nie wspiera importu na istniejący ślad
        """
        if not file_info or 'path' not in file_info:
            return False, "Brak informacji o pliku"
            
        # Użyj aktualnego pliku (może być reverse) lub oryginalnego
        file_path = current_file if current_file else file_info['path']
        original_channels = file_info.get('channels', 2)
        
        print(f"🎵 Spot file: {Path(file_path).name}")
        print(f"🔊 Kanał: {selected_channel}, Oryginalne kanały: {original_channels}")
        
        # Przygotuj plik - uwzględnij kanał, zaznaczenie, reverse
        prepared_file = self._prepare_spot_file(
            file_path=file_path,
            selected_channel=selected_channel,
            original_channels=original_channels,
            selection_bounds=selection_bounds,
            is_reversed=is_reversed
        )
        
        if not prepared_file:
            return False, "Błąd przygotowania pliku"
        
        # Import przez PTSL - zawsze tworzy nowy ślad (MD_NewTrack)
        return self.spot_via_ptsl(prepared_file)
        
    def _prepare_spot_file(self, file_path: str,
                           selected_channel: str = "ALL",
                           original_channels: int = 2,
                           selection_bounds: Optional[Tuple[float, float]] = None,
                           is_reversed: bool = False) -> Optional[str]:
        """
        Przygotuj plik do spot - uwzględnia kanał, zaznaczenie, reverse
        Działa tak samo jak prepare_drag_file w bottom_panel
        
        WAŻNE: current_file może już być przetworzony (kanał, reverse) przez player!
        Musimy to wykryć i nie przetwarzać ponownie.
        """
        try:
            import soundfile as sf
            import numpy as np
            
            file_name = Path(file_path).name
            
            # === DETEKCJA CZY PLIK JUŻ JEST PRZETWORZONY ===
            
            # Sprawdź czy to już plik z wybranym kanałem (bibliotekarz_temp_..._L.wav)
            channel_already_extracted = False
            if selected_channel != "ALL":
                if "bibliotekarz_temp_" in file_name and f"_{selected_channel}.wav" in file_name:
                    channel_already_extracted = True
                    print(f"✅ Plik już zawiera kanał {selected_channel} - pomijam ekstrakcję")
            
            # Sprawdź czy to już plik reversed (bibliotekarz_temp_reversed_...)
            reverse_already_applied = False
            if is_reversed:
                if "bibliotekarz_temp_reversed_" in file_name:
                    reverse_already_applied = True
                    print(f"✅ Plik już jest odwrócony - pomijam reverse")
            
            # === DECYZJA CZY POTRZEBNE PRZETWARZANIE ===
            
            # Czy potrzebna ekstrakcja kanału?
            needs_channel_extraction = (selected_channel != "ALL" and not channel_already_extracted)
            
            # Czy potrzebny reverse?
            needs_reverse = (is_reversed and not reverse_already_applied)
            
            # Czy jest zaznaczenie do wycięcia?
            needs_selection_cut = (selection_bounds is not None)
            
            # Jeśli nic nie trzeba przetwarzać - użyj pliku bezpośrednio
            if not needs_channel_extraction and not needs_reverse and not needs_selection_cut:
                print(f"✅ Używam pliku bez przetwarzania: {file_name}")
                return file_path
            
            print(f"🔄 Przetwarzanie: kanał={needs_channel_extraction}, reverse={needs_reverse}, selection={needs_selection_cut}")
            
            # Wczytaj dane audio
            audio_data, sample_rate = sf.read(file_path)
            
            # Przetwórz kanał jeśli potrzebne
            if needs_channel_extraction:
                # Sprawdź format danych
                if len(audio_data.shape) == 1:
                    # Plik mono - nie ma kanałów do wyboru
                    print(f"⚠️ Plik mono - kanał {selected_channel} nie istnieje, używam mono")
                    # Użyj danych mono (nie zwracaj None - kontynuuj z danymi mono)
                else:
                    channels = audio_data.shape[1]
                    processed_audio = None
                    
                    # Przetwórz zgodnie z wybranym kanałem
                    if selected_channel == "L" and channels >= 2:
                        processed_audio = audio_data[:, 0]
                    elif selected_channel == "R" and channels >= 2:
                        processed_audio = audio_data[:, 1]
                    elif selected_channel == "C" and channels >= 3:
                        processed_audio = audio_data[:, 2]
                    elif selected_channel == "Ls" and channels >= 5:
                        processed_audio = audio_data[:, 4]
                    elif selected_channel == "Rs" and channels >= 6:
                        processed_audio = audio_data[:, 5]
                    elif selected_channel == "LFE" and channels >= 4:
                        processed_audio = audio_data[:, 3]
                    
                    if processed_audio is None:
                        print(f"⚠️ Kanał {selected_channel} nie istnieje w pliku z {channels} kanałami")
                        return None
                    
                    audio_data = processed_audio
                    print(f"✅ Wyodrębniono kanał {selected_channel}")
            
            # Wytnij fragment jeśli jest zaznaczenie
            if needs_selection_cut:
                start_time, end_time = selection_bounds
                start_sample = int(start_time * sample_rate)
                end_sample = int(end_time * sample_rate)
                start_sample = max(0, start_sample)
                end_sample = min(len(audio_data), end_sample)
                
                if start_sample < end_sample:
                    audio_data = audio_data[start_sample:end_sample]
                    print(f"✂️ Wycięto fragment: {start_time:.2f}s - {end_time:.2f}s")
                else:
                    return None
            
            # Odwróć jeśli trzeba (i jeszcze nie odwrócone)
            if needs_reverse:
                audio_data = np.flip(audio_data, axis=0)
                print(f"🔄 Odwrócono audio")
            
            # Zapisz do pliku tymczasowego
            temp_dir = tempfile.gettempdir()
            
            # Usuń prefiksy tymczasowe z nazwy bazowej
            base_name = Path(file_path).stem
            # Usuń bibliotekarz_temp_reversed_ lub bibliotekarz_temp_
            if base_name.startswith("bibliotekarz_temp_reversed_"):
                base_name = base_name.replace("bibliotekarz_temp_reversed_", "")
            elif base_name.startswith("bibliotekarz_temp_"):
                base_name = base_name.replace("bibliotekarz_temp_", "")
            # Usuń sufiks kanału jeśli jest (np. _L, _R na końcu)
            for ch in ["_L", "_R", "_C", "_Ls", "_Rs", "_LFE"]:
                if base_name.endswith(ch):
                    base_name = base_name[:-len(ch)]
                    break
            
            parts = ["BibliotekarzV2_Spot", base_name]
            if selected_channel != "ALL":
                parts.append(selected_channel)
            if selection_bounds:
                parts.append(f"{selection_bounds[0]:.1f}-{selection_bounds[1]:.1f}s")
            if is_reversed:
                parts.append("REV")
            
            temp_filename = "_".join(parts) + ".wav"
            temp_path = os.path.join(temp_dir, temp_filename)
            
            sf.write(temp_path, audio_data, sample_rate, subtype='PCM_24')
            
            print(f"✅ Plik tymczasowy: {temp_filename}")
            return temp_path
            
        except Exception as e:
            print(f"❌ Błąd przygotowania pliku: {e}")
            import traceback
            traceback.print_exc()
            return None

    # =====================================================
    # PREVIEW W PRO TOOLS - odtwarzanie przez interface PT
    # =====================================================
    
    def _get_or_create_preview_track(self) -> Optional[str]:
        """
        Pobierz lub stwórz dedykowany track "Bibliotekarz Preview" do podglądu audio
        
        Returns:
            track_name lub None
        """
        if not self.connected or not self.stub:
            return None
            
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2
            
            preview_track_name = "Bibliotekarz Preview"
            
            # Sprawdź czy track już istnieje
            request = PTSL_pb2.Request()
            request.header.command = PTSL_pb2.CId_GetTrackList
            request.header.version = self.PTSL_VERSION
            request.header.version_minor = self.PTSL_VERSION_MINOR
            request.header.task_id = str(uuid.uuid4())
            request.header.session_id = self.session_id or ""
            request.request_body_json = json.dumps({
                "filter_list": ["TLFilter_All"],
                "track_type_filter_list": ["TType_Audio"]
            })
            
            response = self.stub.SendGrpcRequest(request, timeout=10)
            
            if response.header.status == 3 and response.response_body_json:
                body = json.loads(response.response_body_json)
                track_list = body.get("track_list", [])
                for track in track_list:
                    if track.get("name") == preview_track_name:
                        print(f"✅ Znaleziono istniejący track: {preview_track_name}")
                        return preview_track_name
            
            # Track nie istnieje - stwórz nowy
            print(f"🔨 Tworzę nowy track: {preview_track_name}")
            
            create_request = PTSL_pb2.Request()
            create_request.header.command = PTSL_pb2.CId_CreateNewTracks
            create_request.header.version = self.PTSL_VERSION
            create_request.header.version_minor = self.PTSL_VERSION_MINOR
            create_request.header.task_id = str(uuid.uuid4())
            create_request.header.session_id = self.session_id or ""
            create_request.request_body_json = json.dumps({
                "number_of_tracks": 1,
                "track_name": preview_track_name,
                "track_format": "TFormat_Stereo",
                "track_type": "TType_Audio",
                "track_timebase": "TTimebase_Samples"
            })
            
            create_response = self.stub.SendGrpcRequest(create_request, timeout=10)
            
            if create_response.header.status == 3:
                print(f"✅ Stworzono track: {preview_track_name}")
                return preview_track_name
            else:
                print(f"❌ Nie udało się stworzyć tracku: {create_response.response_error_json}")
                return None
                
        except Exception as e:
            print(f"❌ Błąd przy track preview: {e}")
            return None
    
    def _clear_preview_track(self, track_name: str) -> bool:
        """Wyczyść wszystkie clipy z tracku preview"""
        if not self.connected or not self.stub:
            return False
            
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2
            
            # Zaznacz wszystkie clipy na tracku
            select_request = PTSL_pb2.Request()
            select_request.header.command = PTSL_pb2.CId_SelectAllClipsOnTrack
            select_request.header.version = self.PTSL_VERSION
            select_request.header.version_minor = self.PTSL_VERSION_MINOR
            select_request.header.task_id = str(uuid.uuid4())
            select_request.header.session_id = self.session_id or ""
            select_request.request_body_json = json.dumps({
                "track_name": track_name
            })
            
            self.stub.SendGrpcRequest(select_request, timeout=5)
            
            # Usuń zaznaczone (Clear)
            clear_request = PTSL_pb2.Request()
            clear_request.header.command = PTSL_pb2.CId_Clear
            clear_request.header.version = self.PTSL_VERSION
            clear_request.header.version_minor = self.PTSL_VERSION_MINOR
            clear_request.header.task_id = str(uuid.uuid4())
            clear_request.header.session_id = self.session_id or ""
            clear_request.request_body_json = "{}"
            
            self.stub.SendGrpcRequest(clear_request, timeout=5)
            return True
            
        except Exception as e:
            print(f"⚠️ Błąd czyszczenia tracku: {e}")
            return False
    
    def preview_in_protools(self, file_path: str, start_position: str = "0") -> Tuple[bool, str]:
        """
        Odtwórz plik audio przez Pro Tools (używa interface'u PT np. HD OMNI)
        
        Proces:
        1. Zatrzymaj obecne odtwarzanie
        2. Import audio bezpośrednio przez CId_Import (tworzy nowy track za każdym razem)
        3. Ustaw timeline na początek
        4. Start playback
        
        UWAGA: Ta implementacja tworzy nowy track za każdym razem.
        Użytkownik powinien ręcznie usunąć niepotrzebne tracki.
        
        Args:
            file_path: Ścieżka do pliku audio
            start_position: Pozycja startu w samples (domyślnie "0" - początek sesji)
            
        Returns:
            (success, message)
        """
        if not HAS_GRPC:
            return False, "PTSL niedostępny - brak grpcio"
            
        if not file_path or not os.path.exists(file_path):
            return False, f"Plik nie istnieje: {file_path}"
            
        if not self.is_pro_tools_running():
            return False, "Pro Tools nie jest uruchomiony"
            
        try:
            # Połącz jeśli nie połączony
            if not self.connected:
                success, msg = self._connect_ptsl()
                if not success:
                    return False, f"Nie można połączyć z Pro Tools: {msg}"
            
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2
            
            # 1. Zatrzymaj obecne odtwarzanie
            self.stop_preview()
            
            # 2. Import audio bezpośrednio na nowy track (spot na początek)
            import_body = {
                "audio_data": {
                    "file_list": [file_path],
                    "audio_destination": "MD_NewTrack",
                    "audio_location": "ML_Spot",
                    "location_data": {
                        "location_type": "SLType_Start",
                        "location": {
                            "location": start_position,
                            "time_type": "TLType_Samples"
                        }
                    }
                }
            }
            
            import_request = PTSL_pb2.Request()
            import_request.header.command = PTSL_pb2.CId_Import
            import_request.header.version = self.PTSL_VERSION
            import_request.header.version_minor = self.PTSL_VERSION_MINOR
            import_request.header.task_id = str(uuid.uuid4())
            import_request.header.session_id = self.session_id or ""
            import_request.request_body_json = json.dumps(import_body)
            
            print(f"📤 Preview Import: {Path(file_path).name}")
            import_response = self.stub.SendGrpcRequest(import_request, timeout=30)
            
            if import_response.header.status != 3:
                error_msg = import_response.response_error_json or "Unknown error"
                print(f"❌ Import failed: {error_msg}")
                return False, f"Nie udało się zaimportować audio: {error_msg}"
            
            print(f"✅ Import OK")
            
            # 3. Ustaw timeline selection na początek
            timeline_request = PTSL_pb2.Request()
            timeline_request.header.command = PTSL_pb2.CId_SetTimelineSelection
            timeline_request.header.version = self.PTSL_VERSION
            timeline_request.header.version_minor = self.PTSL_VERSION_MINOR
            timeline_request.header.task_id = str(uuid.uuid4())
            timeline_request.header.session_id = self.session_id or ""
            timeline_request.request_body_json = json.dumps({
                "in_time": start_position,
                "out_time": start_position,
                "location_type": "TLType_Samples"
            })
            
            self.stub.SendGrpcRequest(timeline_request, timeout=5)
            
            # 4. Start playback
            play_request = PTSL_pb2.Request()
            play_request.header.command = PTSL_pb2.CId_TogglePlayState
            play_request.header.version = self.PTSL_VERSION
            play_request.header.version_minor = self.PTSL_VERSION_MINOR
            play_request.header.task_id = str(uuid.uuid4())
            play_request.header.session_id = self.session_id or ""
            play_request.request_body_json = "{}"
            
            self.stub.SendGrpcRequest(play_request, timeout=5)
            
            print(f"▶️ Preview w Pro Tools: {Path(file_path).name}")
            return True, f"Playing via Pro Tools: {Path(file_path).name}"
            
        except Exception as e:
            print(f"❌ Błąd preview: {e}")
            import traceback
            traceback.print_exc()
            return False, f"Błąd: {e}"
    
    def stop_preview(self) -> bool:
        """Zatrzymaj odtwarzanie w Pro Tools"""
        if not self.connected or not self.stub:
            return False
            
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2
            
            # Sprawdź stan transportu
            state_request = PTSL_pb2.Request()
            state_request.header.command = PTSL_pb2.CId_GetTransportState
            state_request.header.version = self.PTSL_VERSION
            state_request.header.version_minor = self.PTSL_VERSION_MINOR
            state_request.header.task_id = str(uuid.uuid4())
            state_request.header.session_id = self.session_id or ""
            state_request.request_body_json = "{}"
            
            state_response = self.stub.SendGrpcRequest(state_request, timeout=5)
            
            if state_response.header.status == 3 and state_response.response_body_json:
                body = json.loads(state_response.response_body_json)
                current_state = body.get("current_setting", "")
                
                # Jeśli gra - zatrzymaj
                if current_state in ["TransportState_Playing", "TS_Playing"]:
                    stop_request = PTSL_pb2.Request()
                    stop_request.header.command = PTSL_pb2.CId_TogglePlayState
                    stop_request.header.version = self.PTSL_VERSION
                    stop_request.header.version_minor = self.PTSL_VERSION_MINOR
                    stop_request.header.task_id = str(uuid.uuid4())
                    stop_request.header.session_id = self.session_id or ""
                    stop_request.request_body_json = "{}"
                    
                    self.stub.SendGrpcRequest(stop_request, timeout=5)
                    print("⏹️ Zatrzymano playback")
                    return True
            
            return True
            
        except Exception as e:
            print(f"⚠️ Błąd stop: {e}")
            return False
    
    def stop_protools_preview(self):
        """Zatrzymaj preview w Pro Tools (alias dla stop_preview)"""
        success = self.stop_preview()
        if success:
            return True, "Preview zatrzymany"
        else:
            return False, "Nie udało się zatrzymać preview"

    # =====================================================
    # MONTAGE MODE — dodatkowe komendy PTSL
    # =====================================================

    def _send_ptsl_command(self, command_id, body: dict = None, timeout: int = 10):
        """Helper: wyślij komendę PTSL i zwróć parsed body lub None"""
        if not self.connected or not self.stub:
            return None
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            request = PTSL_pb2.Request()
            request.header.command = command_id
            request.header.version = self.PTSL_VERSION
            request.header.version_minor = self.PTSL_VERSION_MINOR
            request.header.task_id = str(uuid.uuid4())
            request.header.session_id = self.session_id or ""
            request.request_body_json = json.dumps(body) if body else "{}"

            response = self.stub.SendGrpcRequest(request, timeout=timeout)
            
            # Debug dla SpotClipsByID
            if command_id == PTSL_pb2.CId_SpotClipsByID:
                print(f"     📥 SpotClipsByID status: {response.header.status}")
                if response.response_body_json:
                    print(f"     📥 Response body: {response.response_body_json}")
                if response.response_error_json:
                    print(f"     📥 Response error: {response.response_error_json}")
            
            # Status 3 = success
            if response.header.status == 3:
                # SpotClipsByID może nie mieć body nawet przy sukcesie
                if response.response_body_json:
                    return json.loads(response.response_body_json)
                # Dla komend bez body response, zwróć pusty dict jako znak sukcesu
                return {}
            
            if response.response_error_json:
                print(f"⚠️ PTSL error: {response.response_error_json}")
            return None
        except Exception as e:
            print(f"❌ PTSL command error: {e}")
            return None

    def _ensure_connected(self) -> bool:
        """Upewnij się, że jesteśmy połączeni z PT"""
        if self.connected:
            return True
        if not self.is_pro_tools_running():
            return False
        success, msg = self._connect_ptsl()
        return success

    def get_memory_locations(self) -> list:
        """
        Pobierz wszystkie markery/memory locations z sesji Pro Tools.
        PTSL CId_GetMemoryLocations (cmd 69)

        Returns: lista dict z polami: number, name, start_time, end_time,
                 time_properties, comments, color_index
        """
        if not self._ensure_connected():
            return []
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            markers = []
            page = 1
            while True:
                body = self._send_ptsl_command(
                    PTSL_pb2.CId_GetMemoryLocations,
                    {"pagination_request": {"offset": (page - 1) * 100, "limit": 100}},
                    timeout=15
                )
                if not body:
                    break
                mem_locs = body.get("memory_locations", [])
                for ml in mem_locs:
                    markers.append({
                        'number': ml.get('number', 0),
                        'name': ml.get('name', ''),
                        'start_time': ml.get('start_time', ''),
                        'end_time': ml.get('end_time', ''),
                        'time_properties': ml.get('time_properties', ''),
                        'comments': ml.get('comments', ''),
                        'color_index': ml.get('color_index', 0),
                    })
                # Sprawdź paginację
                pag = body.get("pagination_response", {})
                total = pag.get("total_count", len(mem_locs))
                if (page - 1) * 100 + len(mem_locs) >= total:
                    break
                page += 1

            print(f"📍 Pobrano {len(markers)} markerów z Pro Tools")
            return markers
        except Exception as e:
            print(f"❌ Błąd pobierania markerów: {e}")
            return []

    def get_video_file_path(self) -> Optional[str]:
        """
        Pobierz ścieżkę do pliku wideo z sesji Pro Tools.
        PTSL CId_GetFileLocation (cmd 16) z filtrem Video_Files.
        Jeśli PTSL nie zwróci pliku mimo aktywnego tracku video,
        użyj fallbacku na podstawie ścieżki sesji i zreferencjonowanych mediów.

        Returns: ścieżka do pliku wideo lub None
        """
        if not self._ensure_connected():
            return None
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            for file_filters in (["FLTFilter_VideoFiles"], ["Video_Files"]):
                for loc in self._get_file_locations(file_filters, limit=200):
                    path = loc.get("path", "")
                    is_online = loc.get("info", {}).get("is_online", loc.get("is_online", True))
                    if path and is_online and self._is_video_path(path):
                        print(f"🎬 Video file (PTSL): {path}")
                        return path

            if not self._has_online_video_track():
                print("⚠️ Brak aktywnego tracku video w sesji")
                return None

            session_path = self._get_session_path()
            if not session_path:
                print("⚠️ Brak ścieżki sesji Pro Tools")
                return None

            reference_stems = {
                self._normalize_media_stem(loc.get("path", ""))
                for loc in self._get_file_locations(["FLTFilter_AllFiles"], limit=200)
                if loc.get("path") and Path(loc.get("path", "")).suffix.lower() != ".ptx"
            }
            reference_stems.discard("")

            candidates = self._find_session_video_candidates(session_path)
            if candidates:
                best_candidate = max(
                    candidates,
                    key=lambda candidate: (
                        self._score_video_candidate(candidate, session_path, reference_stems),
                        self._safe_mtime(candidate),
                    ),
                )
                if self._score_video_candidate(best_candidate, session_path, reference_stems) > 0:
                    print(f"🎬 Video file (fallback): {best_candidate}")
                    return str(best_candidate)

            print("⚠️ Brak pliku wideo w sesji")
            return None
        except Exception as e:
            print(f"❌ Błąd pobierania ścieżki wideo: {e}")
            return None

    def _get_session_path(self) -> Optional[Path]:
        """Pobierz ścieżkę aktywnej sesji Pro Tools."""
        if not self._ensure_connected():
            return None

        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            body = self._send_ptsl_command(PTSL_pb2.CId_GetSessionPath)
            session_path = (body or {}).get("session_path", {}).get("path", "")
            if session_path:
                return Path(session_path)
            return None
        except Exception as e:
            print(f"⚠️ Błąd pobierania ścieżki sesji: {e}")
            return None

    def _get_file_locations(self, file_filters: List[str], limit: int = 200) -> List[dict]:
        """Pobierz listę file_locations z GetFileLocation."""
        if not self._ensure_connected():
            return []

        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            body = self._send_ptsl_command(
                PTSL_pb2.CId_GetFileLocation,
                {
                    "file_filters": file_filters,
                    "pagination_request": {"limit": limit, "offset": 0},
                },
            )
            if not body:
                return []
            return body.get("file_locations", [])
        except Exception as e:
            print(f"⚠️ Błąd pobierania file_locations: {e}")
            return []

    def _has_online_video_track(self) -> bool:
        """Sprawdź, czy aktywna sesja ma online track video."""
        if not self._ensure_connected():
            return False

        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            body = self._send_ptsl_command(
                PTSL_pb2.CId_GetTrackList,
                {
                    "track_filter_list": [{"filter": "All", "is_inverted": False}],
                    "is_filter_list_additive": True,
                    "pagination_request": {"limit": 200, "offset": 0},
                },
            )
            for track in (body or {}).get("track_list", []):
                if track.get("type") != "TT_Video":
                    continue
                attrs = track.get("track_attributes", {})
                if attrs.get("is_online", True):
                    return True
            return False
        except Exception as e:
            print(f"⚠️ Błąd pobierania listy tracków: {e}")
            return False

    def _find_session_video_candidates(self, session_path: Path) -> List[Path]:
        """Znajdź kandydatów na plik video w katalogu sesji i folderach projektu."""
        session_dir = session_path.parent
        project_dir = session_dir.parent if session_dir.parent != session_dir else session_dir

        search_roots: List[Path] = [session_dir, project_dir, session_dir / "Video Files", project_dir / "Video Files"]
        try:
            for child in project_dir.iterdir():
                if child.is_dir() and "video" in child.name.lower():
                    search_roots.append(child)
        except Exception:
            pass

        video_extensions = {".mov", ".mp4", ".mxf", ".avi", ".m4v", ".mpg", ".mpeg"}
        candidates: List[Path] = []
        seen = set()
        for root in search_roots:
            if not root.exists():
                continue
            try:
                for file_path in root.rglob("*"):
                    if file_path in seen:
                        continue
                    if file_path.name.startswith("._"):
                        continue
                    if file_path.suffix.lower() not in video_extensions:
                        continue
                    seen.add(file_path)
                    candidates.append(file_path)
            except Exception:
                continue
        return candidates

    def _score_video_candidate(self, candidate: Path, session_path: Path, reference_stems: set[str]) -> int:
        """Oceń kandydata na podstawie nazwy sesji i zreferencjonowanych mediów."""
        candidate_stem = self._normalize_media_stem(str(candidate))
        session_stem = self._normalize_media_stem(str(session_path))
        candidate_tokens = self._tokenize_name(candidate_stem)
        session_tokens = self._tokenize_name(session_stem)

        score = 0
        if candidate_stem in reference_stems:
            score += 500
        elif any(ref and ref in candidate_stem for ref in reference_stems):
            score += 250

        shared_tokens = len(candidate_tokens & session_tokens)
        score += shared_tokens * 50

        if any(token in candidate_stem for token in session_tokens if len(token) >= 3):
            score += 80

        if "video" in candidate.parent.name.lower():
            score += 40

        return score

    def _tokenize_name(self, value: str) -> set[str]:
        return {
            token.lower()
            for token in re.split(r"[^A-Za-z0-9]+", value)
            if len(token) >= 2
        }

    def _normalize_media_stem(self, path_value: str) -> str:
        stem = Path(path_value).stem
        stem = re.sub(r"\.(L|R|C|LFE|Ls|Rs|Lt|Rt|SL|SR)$", "", stem, flags=re.IGNORECASE)
        return stem.lower()

    def _is_video_path(self, path_value: str) -> bool:
        return Path(path_value).suffix.lower() in {".mov", ".mp4", ".mxf", ".avi", ".m4v", ".mpg", ".mpeg"}

    def _safe_mtime(self, path_value: Path) -> float:
        try:
            return path_value.stat().st_mtime
        except Exception:
            return 0.0

    def get_session_timecode_rate(self) -> Optional[str]:
        """Pobierz frame rate sesji (PTSL CId_GetSessionTimeCodeRate, cmd 38)"""
        if not self._ensure_connected():
            return None
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            body = self._send_ptsl_command(PTSL_pb2.CId_GetSessionTimeCodeRate)
            if body:
                rate = body.get("current_setting", "")
                print(f"🎬 Session TC rate: {rate}")
                return rate
            return None
        except Exception as e:
            print(f"❌ Błąd pobierania TC rate: {e}")
            return None

    def get_session_sample_rate(self) -> Optional[int]:
        """Pobierz sample rate sesji (PTSL CId_GetSessionSampleRate, cmd 35)"""
        if not self._ensure_connected():
            return None
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            body = self._send_ptsl_command(PTSL_pb2.CId_GetSessionSampleRate)
            if body:
                # Pole nazywa się 'sample_rate' nie 'current_setting'
                rate_enum = body.get("sample_rate", "")
                # Map enum to Hz
                rate_map = {
                    "SR_44100": 44100,
                    "SR_48000": 48000, 
                    "SR_88200": 88200,
                    "SR_96000": 96000,
                    "SR_176400": 176400,
                    "SR_192000": 192000
                }
                rate_hz = rate_map.get(rate_enum)
                print(f"🎵 Session sample rate: {rate_enum} ({rate_hz} Hz)")
                return rate_hz
            return None
        except Exception as e:
            print(f"❌ Błąd pobierania sample rate: {e}")
            return None

    def get_session_start_time(self) -> Optional[str]:
        """Pobierz start time sesji (PTSL CId_GetSessionStartTime, cmd 44)"""
        if not self._ensure_connected():
            return None
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            body = self._send_ptsl_command(PTSL_pb2.CId_GetSessionStartTime)
            if body:
                start = body.get("session_start_time", "")
                print(f"🎬 Session start time: {start}")
                return start
            return None
        except Exception as e:
            print(f"❌ Błąd pobierania start time: {e}")
            return None

    def get_session_length(self) -> Optional[str]:
        """Pobierz długość sesji (PTSL CId_GetSessionLength, cmd 45)"""
        if not self._ensure_connected():
            return None
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            body = self._send_ptsl_command(PTSL_pb2.CId_GetSessionLength)
            if body:
                length = body.get("session_length", "")
                print(f"🎬 Session length: {length}")
                return length
            return None
        except Exception as e:
            print(f"❌ Błąd pobierania długości sesji: {e}")
            return None

    def get_timeline_selection_tc(self) -> Optional[dict]:
        """Pobierz aktualną selekcję timeline jako timecode (nie samples)"""
        if not self._ensure_connected():
            return None
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            body = self._send_ptsl_command(
                PTSL_pb2.CId_GetTimelineSelection,
                {"location_type": "TLType_TimeCode"}
            )
            return body
        except Exception as e:
            print(f"❌ Błąd pobierania TC selekcji: {e}")
            return None

    def get_track_list(self, track_type: str = "TType_Audio") -> list:
        """Pobierz listę ścieżek danego typu"""
        if not self._ensure_connected():
            return []
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            body = self._send_ptsl_command(
                PTSL_pb2.CId_GetTrackList,
                {
                    "filter_list": ["TLFilter_All"],
                    "track_type_filter_list": [track_type]
                }
            )
            if body:
                tracks = body.get("track_list", [])
                return tracks
            return []
        except Exception as e:
            print(f"❌ Błąd pobierania listy ścieżek: {e}")
            return []

    def create_tracks(self, count: int, name: str, track_format: str = "TFormat_Mono",
                      track_type: str = "TType_Audio") -> list:
        """
        Stwórz nowe ścieżki w Pro Tools.
        Returns: lista nazw stworzonych ścieżek
        """
        if not self._ensure_connected():
            return []
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            body = self._send_ptsl_command(
                PTSL_pb2.CId_CreateNewTracks,
                {
                    "number_of_tracks": count,
                    "track_name": name,
                    "track_format": track_format,
                    "track_type": track_type,
                    "track_timebase": "TTimebase_Samples"
                }
            )
            if body:
                names = body.get("created_track_names", [])
                ids = body.get("created_track_ids", [])
                print(f"✅ Stworzono {len(names)} ścieżek: {names}")
                return list(zip(names, ids)) if ids else [(n, "") for n in names]
            return []
        except Exception as e:
            print(f"❌ Błąd tworzenia ścieżek: {e}")
            return []

    def spot_clip_to_track(self, clip_id: str, track_id: str, timecode: str,
                           time_type: str = "TLType_Samples") -> bool:
        """
        Spot clip na konkretną ścieżkę (używa dst_track_id w SpotClipsByID).
        """
        if not self._ensure_connected():
            return False
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            spot_body = {
                "src_clips": [clip_id],
                "dst_track_id": track_id,
                "dst_location_data": {
                    "location_type": "SLType_Start",
                    "location": {
                        "location": timecode,
                        "time_type": time_type
                    }
                }
            }
            
            print(f"     📤 SpotClipsByID request:")
            print(f"        clip_id: {clip_id}")
            print(f"        track_id: {track_id}")
            print(f"        timecode: {timecode} ({time_type})")
            
            body = self._send_ptsl_command(
                PTSL_pb2.CId_SpotClipsByID,
                spot_body,
                timeout=30
            )
            
            print(f"     📥 SpotClipsByID response: {body}")
            
            # _send_ptsl_command zwraca body tylko gdy status == 3 (success)
            # więc jeśli mamy body, to sukces
            if body is not None:
                print(f"     ✅ Spot succeeded")
                return True
            else:
                print(f"     ❌ Spot failed (no body returned)")
                return False
                
        except Exception as e:
            print(f"❌ Błąd spot clip to track: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _import_and_spot_to_track(self, file_path: str, track_id: str,
                                   timecode: str, time_type: str = "TLType_Samples") -> bool:
        """
        Import i spot audio na konkretną ścieżkę używając CId_Import.
        Używane w montage export jako fallback dla ImportAudioToClipList.
        """
        if not self._ensure_connected():
            return False
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            import_body = {
                "audio_data": {
                    "file_list": [file_path],
                    "audio_destination": "MD_SpecificTrack",
                    "audio_destination_track": track_id,
                    "audio_location": "ML_Spot",
                    "location_data": {
                        "location_type": "SLType_Start",
                        "location": {
                            "location": timecode,
                            "time_type": time_type
                        }
                    }
                }
            }
            
            print(f"   📤 Import to track request: track_id={track_id}, timecode={timecode}")
            
            body = self._send_ptsl_command(
                PTSL_pb2.CId_Import,
                import_body,
                timeout=30
            )
            
            if body is not None:
                print(f"   ✅ Import to track succeeded")
                return True
            else:
                print(f"   ❌ Import to track failed")
                return False
                
        except Exception as e:
            print(f"❌ Błąd import to track: {e}")
            import traceback
            traceback.print_exc()
            return False

    def get_session_name(self) -> Optional[str]:
        """Pobierz nazwę sesji"""
        if not self._ensure_connected():
            return None
        try:
            import sys
            if getattr(sys, 'frozen', False):
                generated_path = str(Path(sys._MEIPASS) / "src" / "core" / "ptsl_generated")
            else:
                generated_path = str(Path(__file__).parent / "ptsl_generated")
            if generated_path not in sys.path:
                sys.path.insert(0, generated_path)
            import PTSL_pb2

            body = self._send_ptsl_command(PTSL_pb2.CId_GetSessionName)
            if body:
                return body.get("session_name", "")
            return None
        except Exception as e:
            print(f"❌ Błąd: {e}")
            return None


# Singleton instance
_protools_manager = None

def get_protools_manager() -> ProToolsManager:
    """Zwróć singleton ProToolsManager"""
    global _protools_manager
    if _protools_manager is None:
        _protools_manager = ProToolsManager()
    return _protools_manager

