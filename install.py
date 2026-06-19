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

class DependencyInstaller:
    _install_thread = None
    _status_msg = "Idle"
    _progress = 0.0
    _is_installing = False
    _error_log = ""

    @classmethod
    def is_installed(cls):
        """Check if dependencies are importable."""
        # Save existing path to ensure we look in our libs folder
        if LIB_DIR not in sys.path:
            sys.path.append(LIB_DIR)
        
        try:
            import cv2
            import mediapipe as mp
            return True
        except ImportError:
            return False

    @classmethod
    def get_status(cls):
        return cls._status_msg, cls._progress, cls._is_installing, cls._error_log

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
        cls._error_log = ""
        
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
            import bpy
            python_exe = bpy.app.binary_path_python
            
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
                # If target fails, try fallback without target just in case, or raise
                cls._error_log += f"OpenCV Install Error:\nSTDOUT: {res_cv2.stdout}\nSTDERR: {res_cv2.stderr}\n"
            
            cls._status_msg = "Installing MediaPipe..."
            cls._progress = 0.6
            
            # Install mediapipe to libs folder
            mp_cmd = [
                python_exe,
                "-m",
                "pip",
                "install",
                "--target", LIB_DIR,
                "mediapipe"
            ]
            
            res_mp = subprocess.run(mp_cmd, capture_output=True, text=True)
            if res_mp.returncode != 0:
                cls._error_log += f"MediaPipe Install Error:\nSTDOUT: {res_mp.stdout}\nSTDERR: {res_mp.stderr}\n"
                
            # Verify if it worked
            if cls.is_installed():
                cls._status_msg = "Dependencies installed successfully!"
                cls._progress = 1.0
            else:
                cls._status_msg = "Installation failed. Check error log."
                cls._progress = 0.0
                if not cls._error_log:
                    cls._error_log = "Unknown error: dependencies could not be imported after installation."
                    
        except Exception as e:
            cls._status_msg = "Installation error occurred."
            cls._progress = 0.0
            cls._error_log = str(e)
        finally:
            cls._is_installing = False
