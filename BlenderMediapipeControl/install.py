import sys

def check_dependencies():
    """Verify if the necessary packages (cv2, mediapipe, numpy, and pygrabber on Windows) are importable."""
    missing = []
    
    try:
        import cv2
    except ImportError:
        missing.append("opencv-python")
        
    try:
        import mediapipe as mp
        # Verify the solutions submodule is present
        if not hasattr(mp, "solutions"):
            missing.append("mediapipe (missing solutions submodule)")
    except Exception:
        missing.append("mediapipe")
        
    try:
        import numpy
    except ImportError:
        missing.append("numpy")
        
    if sys.platform == 'win32':
        try:
            import pygrabber
        except ImportError:
            missing.append("pygrabber")
            
    return missing
