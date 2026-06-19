import sys
import os
import subprocess
import threading

# Get the directory of the addon
ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
LIB_DIR = os.path.join(ADDON_DIR, "libs")

# Ensure the libs directory is in the sys.path
if LIB_DIR not in sys.path:
    sys.path.append(LIB_DIR)

def get_python_executable():
    """Find the Python interpreter inside Blender across different versions."""
    try:
        import bpy
        if hasattr(bpy.app, "binary_path_python") and bpy.app.binary_path_python:
            return bpy.app.binary_path_python
    except Exception:
        pass

    # Fallback 1: sys.executable if it is already Python
    exe = sys.executable
    if "python" in os.path.basename(exe).lower():
        return exe

    # Fallback 2: Construct from sys.prefix
    suffixes = [
        os.path.join("bin", "python.exe"),
        "python.exe",
        os.path.join("bin", "python3"),
        os.path.join("bin", "python"),
    ]
    for suffix in suffixes:
        path = os.path.join(sys.prefix, suffix)
        if os.path.exists(path):
            return path
            
    # Fallback 3: Return sys.executable
    return sys.executable

class DependencyInstaller:
    _install_thread = None
    _status_msg = "Idle"
    _progress = 0.0
    _is_installing = False
    _install_error_log = ""
    _import_error_log = ""

    @classmethod
    def is_installed(cls):
        """Check if dependencies are importable."""
        # Save existing path to ensure we look in our libs folder
        if LIB_DIR not in sys.path:
            sys.path.append(LIB_DIR)
        
        try:
            import importlib
            importlib.invalidate_caches()
            import cv2
            import mediapipe as mp
            # Verify the solutions submodule is present (absent in some 0.10.35 wheels)
            if not hasattr(mp, "solutions"):
                raise AttributeError("MediaPipe 'solutions' submodule is missing (needs downgrading/reinstalling).")
            if sys.platform == 'win32':
                import comtypes
                import pygrabber
            cls._import_error_log = ""
            return True
        except Exception as e:
            import traceback
            cls._import_error_log = traceback.format_exc()
            print(f"Blender Mediapipe Control - Dependency Import Check failed:\n{cls._import_error_log}")
            return False

    @classmethod
    def get_status(cls):
        error_log = ""
        if cls._install_error_log:
            error_log += f"Installation Log:\n{cls._install_error_log}\n"
        if cls._import_error_log:
            error_log += f"Import Log:\n{cls._import_error_log}\n"
        return cls._status_msg, cls._progress, cls._is_installing, error_log

    @classmethod
    def install(cls, force=False):
        """Start the background installation thread if not already running."""
        if cls._is_installing:
            return False
        
        if cls.is_installed() and not force:
            cls._status_msg = "Dependencies already installed."
            return True

        cls._is_installing = True
        cls._progress = 0.0
        cls._status_msg = "Starting installation..."
        cls._install_error_log = ""
        cls._import_error_log = ""
        
        cls._install_thread = threading.Thread(target=cls._run_install)
        cls._install_thread.daemon = True
        cls._install_thread.start()
        return True

    @classmethod
    def _run_install(cls):
        try:
            # Make sure libs folder exists
            os.makedirs(LIB_DIR, exist_ok=True)
            
            # Use Blender's Python binary
            python_exe = get_python_executable()
            
            cls._status_msg = "Bootstrapping pip..."
            cls._progress = 0.05
            
            # Bootstrap pip inside Blender using ensurepip
            res_bootstrap = subprocess.run(
                [python_exe, "-m", "ensurepip", "--default-pip"],
                capture_output=True,
                text=True
            )
            if res_bootstrap.returncode != 0:
                cls._install_error_log += f"Pip Bootstrap Warning/Error:\nSTDOUT: {res_bootstrap.stdout}\nSTDERR: {res_bootstrap.stderr}\n"
                print(f"Blender Mediapipe Control - Pip Bootstrap Error:\nSTDOUT: {res_bootstrap.stdout}\nSTDERR: {res_bootstrap.stderr}")
            
            cls._status_msg = "Upgrading pip..."
            cls._progress = 0.1
            
            # Upgrade pip in the local context
            subprocess.run(
                [python_exe, "-m", "pip", "install", "--upgrade", "pip"],
                capture_output=True,
                text=True
            )
            
            cls._status_msg = "Installing OpenCV (headless)..."
            cls._progress = 0.3
            
            # Install opencv-python-headless to keep size small and avoid GUI dependencies
            # We install opencv-python-headless first
            cv2_cmd = [
                python_exe,
                "-m",
                "pip",
                "install",
                "--target", LIB_DIR,
                "opencv-python-headless"
            ]
            
            res_cv2 = subprocess.run(cv2_cmd, capture_output=True, text=True)
            if res_cv2.returncode != 0:
                cls._install_error_log += f"OpenCV Install Error:\nSTDOUT: {res_cv2.stdout}\nSTDERR: {res_cv2.stderr}\n"
                print(f"Blender Mediapipe Control - OpenCV Install Error:\nSTDOUT: {res_cv2.stdout}\nSTDERR: {res_cv2.stderr}")
            
            cls._status_msg = "Installing MediaPipe..."
            cls._progress = 0.6
            
            # Install mediapipe to libs folder (force version 0.10.9 which has legacy solutions support)
            mp_cmd = [
                python_exe,
                "-m",
                "pip",
                "install",
                "--target", LIB_DIR,
                "mediapipe==0.10.9"
            ]
            
            res_mp = subprocess.run(mp_cmd, capture_output=True, text=True)
            if res_mp.returncode != 0:
                cls._install_error_log += f"MediaPipe Install Error:\nSTDOUT: {res_mp.stdout}\nSTDERR: {res_mp.stderr}\n"
                print(f"Blender Mediapipe Control - MediaPipe Install Error:\nSTDOUT: {res_mp.stdout}\nSTDERR: {res_mp.stderr}")
                
            # Install pygrabber on Windows for camera friendly names and scanning
            if sys.platform == 'win32':
                cls._status_msg = "Installing Windows Camera API..."
                cls._progress = 0.8
                pg_cmd = [
                    python_exe,
                    "-m",
                    "pip",
                    "install",
                    "--target", LIB_DIR,
                    "pygrabber"
                ]
                res_pg = subprocess.run(pg_cmd, capture_output=True, text=True)
                if res_pg.returncode != 0:
                    cls._install_error_log += f"PyGrabber Install Error:\nSTDOUT: {res_pg.stdout}\nSTDERR: {res_pg.stderr}\n"
                    print(f"Blender Mediapipe Control - PyGrabber Install Error:\nSTDOUT: {res_pg.stdout}\nSTDERR: {res_pg.stderr}")
                
            # Verify if it worked
            if cls.is_installed():
                cls._status_msg = "Dependencies installed successfully!"
                cls._progress = 1.0
            else:
                cls._status_msg = "Installation failed. Check error log."
                cls._progress = 0.0
                if not cls._install_error_log and not cls._import_error_log:
                    cls._install_error_log = "Unknown error: dependencies could not be imported after installation."
                    
        except Exception as e:
            import traceback
            cls._status_msg = "Installation error occurred."
            cls._progress = 0.0
            cls._install_error_log = str(e)
            print(f"Blender Mediapipe Control - Installation exception:\n{traceback.format_exc()}")
        finally:
            cls._is_installing = False
