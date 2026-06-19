import sys
import os
import time
import math
import threading
from queue import Queue

# Get the directory of the addon
ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
LIB_DIR = os.path.join(ADDON_DIR, "libs")

# Ensure the libs directory is in the sys.path
if LIB_DIR not in sys.path:
    sys.path.append(LIB_DIR)

# Global tracking state container
class TrackingData:
    def __init__(self):
        self.lock = threading.Lock()
        # Active status
        self.face_detected = False
        self.hand_l_detected = False
        self.hand_r_detected = False
        
        # Computed features
        self.features = {
            # Face Features
            "face_mouth_open": 0.0,
            "face_mouth_width": 0.0,
            "face_eyebrow_l_raise": 0.0,
            "face_eyebrow_r_raise": 0.0,
            "face_eye_l_blink": 0.0,
            "face_eye_r_blink": 0.0,
            "face_jaw_y": 0.0,
            "face_jaw_x": 0.0,
            "face_yaw": 0.0,
            "face_pitch": 0.0,
            "face_roll": 0.0,
            "face_eye_l_look_x": 0.0,
            "face_eye_l_look_y": 0.0,
            "face_eye_r_look_x": 0.0,
            "face_eye_r_look_y": 0.0,
            "face_mouth_smile": 0.0,
            "face_brow_inner_raise": 0.0,
            "face_nose_sneer": 0.0,
            
            # Left Hand Features
            "hand_l_present": 0.0,
            "hand_l_x": 0.0,
            "hand_l_y": 0.0,
            "hand_l_z": 0.0,
            "hand_l_thumb_curl": 0.0,
            "hand_l_index_curl": 0.0,
            "hand_l_middle_curl": 0.0,
            "hand_l_ring_curl": 0.0,
            "hand_l_pinky_curl": 0.0,
            "hand_l_yaw": 0.0,
            "hand_l_pitch": 0.0,
            "hand_l_roll": 0.0,
            "hand_l_gesture_fist": 0.0,
            "hand_l_gesture_five": 0.0,
            "hand_l_gesture_peace": 0.0,
            "hand_l_gesture_thumbs_up": 0.0,
            "hand_l_gesture_ok": 0.0,
            
            # Right Hand Features
            "hand_r_present": 0.0,
            "hand_r_x": 0.0,
            "hand_r_y": 0.0,
            "hand_r_z": 0.0,
            "hand_r_thumb_curl": 0.0,
            "hand_r_index_curl": 0.0,
            "hand_r_middle_curl": 0.0,
            "hand_r_ring_curl": 0.0,
            "hand_r_pinky_curl": 0.0,
            "hand_r_yaw": 0.0,
            "hand_r_pitch": 0.0,
            "hand_r_roll": 0.0,
            "hand_r_gesture_fist": 0.0,
            "hand_r_gesture_five": 0.0,
            "hand_r_gesture_peace": 0.0,
            "hand_r_gesture_thumbs_up": 0.0,
            "hand_r_gesture_ok": 0.0,
        }
        
        # Coordinates for 3D Viewport Drawing (normalized or relative space)
        self.face_landmarks_3d = [] # list of (x, y, z)
        self.hand_l_landmarks_3d = []
        self.hand_r_landmarks_3d = []
        self.preview_frame = None # Small numpy BGR frame for video preview
        self.fps = 0.0

# Singleton instance of tracking data
tracking_state = TrackingData()

# Reference to the active tracker thread
active_thread = None

class MediaPipeTrackerThread(threading.Thread):
    def __init__(self, camera_index=0, target_fps=30, track_face=True, track_hands=True):
        super().__init__()
        self.camera_index = camera_index
        self.target_fps = target_fps
        self.track_face = track_face
        self.track_hands = track_hands
        self.daemon = True
        self.running = False
        
    def stop(self):
        self.running = False
        
    def run(self):
        try:
            self._run_safe()
        except Exception as e:
            import traceback
            print(f"Blender Mediapipe Control - Tracker Thread crashed:\n{traceback.format_exc()}")
            self.running = False

    def _run_safe(self):
        self.running = True
        
        # Delay import of CV2 and MediaPipe until thread starts
        # to prevent blocking Blender startup if importing takes time
        try:
            import cv2
            import mediapipe as mp
            import numpy as np
        except ImportError as e:
            import traceback
            print(f"Blender Mediapipe Control - Tracker Thread failed to start: dependencies not found\n{traceback.format_exc()}")
            self.running = False
            return

        # Initialize MediaPipe models
        mp_hands = mp.solutions.hands.Hands(
            static_image_mode=False,
            max_num_hands=2,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )
        
        mp_face_mesh = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=False,
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )

        # Open webcam using CAP_DSHOW on Windows for faster startup
        cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            # Fallback to default backend
            cap = cv2.VideoCapture(self.camera_index)
            
        if not cap.isOpened():
            print(f"Blender Mediapipe Control - Tracker Error: Failed to open camera {self.camera_index}")
            self.running = False
            return

        # Configure camera resolution for performance
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        prev_time = time.time()
        fps_accum = 0
        fps_timer = time.time()

        def dist_3d(p1, p2):
            return math.sqrt((p1[0]-p2[0])**2 + (p1[1]-p2[1])**2 + (p1[2]-p2[2])**2)

        def get_landmarks_list(landmarks):
            return [(lm.x, lm.y, lm.z) for lm in landmarks.landmark]

        def calculate_finger_curl(tip_idx, mcp_idx, landmarks, hand_scale, min_r=0.35, max_r=1.25):
            p_tip = landmarks[tip_idx]
            p_mcp = landmarks[mcp_idx]
            d = dist_3d(p_tip, p_mcp)
            ratio = d / hand_scale
            curl = 1.0 - (ratio - min_r) / (max_r - min_r)
            return max(0.0, min(1.0, curl))

        while self.running:
            start_loop_time = time.time()
            
            success, frame = cap.read()
            if not success:
                time.sleep(0.01)
                continue

            # Flip frame horizontally for natural mirroring
            frame = cv2.flip(frame, 1)
            h, w, c = frame.shape
            
            # Convert to RGB for MediaPipe
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # Process frame conditionally based on toggles
            hand_results = mp_hands.process(frame_rgb) if self.track_hands else None
            face_results = mp_face_mesh.process(frame_rgb) if self.track_face else None
            
            # Local copies of features to minimize lock hold time
            features_update = {}
            face_lms_3d = []
            hand_l_lms_3d = []
            hand_r_lms_3d = []
            
            face_detected = False
            hand_l_detected = False
            hand_r_detected = False

            # --- PROCESS FACE MESH ---
            if face_results and face_results.multi_face_landmarks:
                face_detected = True
                landmarks = get_landmarks_list(face_results.multi_face_landmarks[0])
                
                # We normalize positions based on face size
                # Face scale = distance between left temple (127) and right temple (356)
                face_scale = dist_3d(landmarks[127], landmarks[356])
                if face_scale == 0:
                    face_scale = 1.0
                
                # 1. Mouth Openness (vertical distance between inner lips: 13 & 14)
                mouth_open_dist = dist_3d(landmarks[13], landmarks[14])
                # Map mouth openness (closed ~0.02 to wide open ~0.25) to 0.0 - 1.0
                features_update["face_mouth_open"] = max(0.0, min(1.0, (mouth_open_dist / face_scale - 0.02) / 0.23))
                
                # 2. Mouth Width (horizontal distance between corners: 61 & 291)
                mouth_width_dist = dist_3d(landmarks[61], landmarks[291])
                # Map width relative to standard width (~0.45 face_scale)
                features_update["face_mouth_width"] = max(0.0, min(1.0, (mouth_width_dist / face_scale - 0.35) / 0.2))
                
                # 3. Eyebrows Raise
                # Left Eyebrow: dist between left eye center (159) and left eyebrow center (107)
                eyebrow_l_dist = dist_3d(landmarks[159], landmarks[107])
                features_update["face_eyebrow_l_raise"] = max(0.0, min(1.0, (eyebrow_l_dist / face_scale - 0.12) / 0.1))
                
                # Right Eyebrow: dist between right eye center (386) and right eyebrow center (336)
                eyebrow_r_dist = dist_3d(landmarks[386], landmarks[336])
                features_update["face_eyebrow_r_raise"] = max(0.0, min(1.0, (eyebrow_r_dist / face_scale - 0.12) / 0.1))
                
                # 4. Eye Blinks
                # Left Eye Blink: dist between 159 (upper) and 145 (lower)
                eye_l_dist = dist_3d(landmarks[159], landmarks[145])
                # Blink is 1.0 when fully closed, 0.0 when fully open
                # Open is ~0.045 face_scale, closed is ~0.005 face_scale
                features_update["face_eye_l_blink"] = max(0.0, min(1.0, 1.0 - (eye_l_dist / face_scale - 0.005) / 0.04))
                
                # Right Eye Blink: dist between 386 (upper) and 374 (lower)
                eye_r_dist = dist_3d(landmarks[386], landmarks[374])
                features_update["face_eye_r_blink"] = max(0.0, min(1.0, 1.0 - (eye_r_dist / face_scale - 0.005) / 0.04))
                
                # 5. Jaw Movements (jaw center 152 relative to nose tip 4)
                # Yaw/Pitch/Roll calculations for Head Pose
                # Standard landmarks for face coordinate system:
                p_nose = np.array(landmarks[4])
                p_chin = np.array(landmarks[152])
                p_eye_l = np.array(landmarks[33])
                p_eye_r = np.array(landmarks[263])
                p_mouth_l = np.array(landmarks[61])
                p_mouth_r = np.array(landmarks[291])
                
                # Setup coordinate axes of face
                eye_center = (p_eye_l + p_eye_r) / 2.0
                v_up = eye_center - p_chin
                v_right = p_eye_r - p_eye_l
                
                # Normalize axes
                v_up = v_up / np.linalg.norm(v_up)
                v_right = v_right / np.linalg.norm(v_right)
                v_forward = np.cross(v_right, v_up)
                v_forward = v_forward / np.linalg.norm(v_forward)
                
                # Extract angles (yaw, pitch, roll) in radians
                # Yaw: rotation about UP axis (look left/right)
                yaw = math.atan2(v_forward[0], v_forward[2])
                # Pitch: rotation about RIGHT axis (look up/down)
                pitch = math.atan2(-v_forward[1], math.sqrt(v_forward[0]**2 + v_forward[2]**2))
                # Roll: rotation about FORWARD axis (tilt head left/right)
                roll = math.atan2(v_right[1], v_right[0])
                
                features_update["face_yaw"] = yaw
                features_update["face_pitch"] = pitch
                features_update["face_roll"] = roll
                
                # Left eye gaze: outer corner 33, inner 133, iris 468, eyelids 159/145
                p_eye_l_33 = np.array(landmarks[33])
                p_eye_l_133 = np.array(landmarks[133])
                p_iris_l = np.array(landmarks[468])
                p_eye_l_center = (p_eye_l_33 + p_eye_l_133) / 2.0
                v_iris_l_offset = p_iris_l - p_eye_l_center
                look_l_x = np.dot(v_iris_l_offset, v_right) / (face_scale * 0.04)
                look_l_y = np.dot(v_iris_l_offset, v_up) / (face_scale * 0.03)
                features_update["face_eye_l_look_x"] = max(-1.0, min(1.0, look_l_x))
                features_update["face_eye_l_look_y"] = max(-1.0, min(1.0, look_l_y))
                
                # Right eye gaze: inner corner 362, outer 263, iris 473, eyelids 386/374
                p_eye_r_362 = np.array(landmarks[362])
                p_eye_r_263 = np.array(landmarks[263])
                p_iris_r = np.array(landmarks[473])
                p_eye_r_center = (p_eye_r_362 + p_eye_r_263) / 2.0
                v_iris_r_offset = p_iris_r - p_eye_r_center
                look_r_x = np.dot(v_iris_r_offset, v_right) / (face_scale * 0.04)
                look_r_y = np.dot(v_iris_r_offset, v_up) / (face_scale * 0.03)
                features_update["face_eye_r_look_x"] = max(-1.0, min(1.0, look_r_x))
                features_update["face_eye_r_look_y"] = max(-1.0, min(1.0, look_r_y))
                
                # Mouth Smile/Frown: corners 61, 291, lips center average 13, 14
                p_mouth_l = np.array(landmarks[61])
                p_mouth_r = np.array(landmarks[291])
                p_mouth_center = (np.array(landmarks[13]) + np.array(landmarks[14])) / 2.0
                smile_l = np.dot(p_mouth_l - p_mouth_center, v_up) / face_scale
                smile_r = np.dot(p_mouth_r - p_mouth_center, v_up) / face_scale
                smile_val = (smile_l + smile_r) / 2.0
                features_update["face_mouth_smile"] = max(-1.0, min(1.0, (smile_val - (-0.035)) / 0.065))
                
                # Inner Eyebrows Raise: eyebrows 70, 300, eyes centers eye_l_center, eye_r_center
                left_inner = np.dot(np.array(landmarks[70]) - p_eye_l_center, v_up) / face_scale
                right_inner = np.dot(np.array(landmarks[300]) - p_eye_r_center, v_up) / face_scale
                brow_inner = (left_inner + right_inner) / 2.0
                features_update["face_brow_inner_raise"] = max(0.0, min(1.0, (brow_inner - 0.13) / 0.07))
                
                # Nose Sneer: bridge 9 to tip 4
                sneer_dist = dist_3d(landmarks[9], landmarks[4]) / face_scale
                features_update["face_nose_sneer"] = max(0.0, min(1.0, (0.160 - sneer_dist) / 0.035))
                
                # Jaw Y (distance between nose tip 4 and chin 152)
                jaw_dist = dist_3d(landmarks[4], landmarks[152])
                features_update["face_jaw_y"] = max(0.0, min(1.0, (jaw_dist / face_scale - 0.7) / 0.3))
                
                # Jaw X (alignment of chin 152 between left/right nose projection)
                # Compute chin offset along right axis
                chin_vec = p_chin - p_nose
                jaw_x = np.dot(chin_vec, v_right) / face_scale
                features_update["face_jaw_x"] = max(-1.0, min(1.0, jaw_x / 0.1))

                # Store 3D coordinates for drawing (centered at nose, scaled)
                # We map x from [0, 1] to [-1, 1], y to [-1, 1], z to [-1, 1]
                # Nose becomes (0,0,0)
                nose_pt = landmarks[4]
                face_lms_3d = []
                # Subsample to keep viewport fast (say 120 key landmarks)
                key_indices = [
                    # Silhouette
                    10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378,
                    400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21,
                    54, 103, 67, 109,
                    # Lips Outer
                    61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 308, 324, 318, 402, 317,
                    14, 87, 178, 88, 95, 185, 40, 39, 37, 0, 267, 269, 270, 409,
                    # Left Eye
                    33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246,
                    # Right Eye
                    263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466,
                    # Eyebrows Left
                    70, 63, 105, 66, 107, 55, 117, 124, 46, 53,
                    # Eyebrows Right
                    300, 293, 334, 296, 336, 285, 346, 353, 276, 283,
                    # Nose
                    1, 2, 3, 4, 5, 6, 168, 197, 195, 94, 275,
                ]
                for idx in key_indices:
                    pt = landmarks[idx]
                    # Map: X right, Y depth, Z up
                    lx = (pt[0] - nose_pt[0]) * 2.0
                    ly = -(pt[2] - nose_pt[2]) * 2.0  # MediaPipe Z is depth, positive away
                    lz = -(pt[1] - nose_pt[1]) * 2.0  # MediaPipe Y is down, positive down
                    face_lms_3d.append((lx, ly, lz))

                # Draw facial landmarks on BGR frame for video preview
                for idx in key_indices:
                    lm = face_results.multi_face_landmarks[0].landmark[idx]
                    cx, cy = int(lm.x * w), int(lm.y * h)
                    cv2.circle(frame, (cx, cy), 1, (255, 220, 0), -1)

            # --- PROCESS HANDS ---
            if hand_results and hand_results.multi_hand_landmarks and hand_results.multi_handedness:
                for idx, hand_lms in enumerate(hand_results.multi_hand_landmarks):
                    handedness = hand_results.multi_handedness[idx].classification[0].label
                    # Note: MediaPipe returns mirrored label unless calibrated,
                    # but since we flipped the camera frame horizontally,
                    # 'Left' means user's Left Hand, 'Right' means Right Hand.
                    
                    landmarks = get_landmarks_list(hand_lms)
                    
                    # Hand scale = wrist (0) to middle finger MCP (9)
                    hand_scale = dist_3d(landmarks[0], landmarks[9])
                    if hand_scale == 0:
                        hand_scale = 1.0
                        
                    # Calculate Finger Curls
                    # Thumb curl: 4 to 2 (tip to MCP)
                    thumb_curl = calculate_finger_curl(4, 2, landmarks, hand_scale, min_r=0.4, max_r=0.95)
                    # Index curl: 8 to 5 (tip to MCP)
                    index_curl = calculate_finger_curl(8, 5, landmarks, hand_scale, min_r=0.4, max_r=1.35)
                    # Middle curl: 12 to 9
                    middle_curl = calculate_finger_curl(12, 9, landmarks, hand_scale, min_r=0.4, max_r=1.4)
                    # Ring curl: 16 to 13
                    ring_curl = calculate_finger_curl(16, 13, landmarks, hand_scale, min_r=0.4, max_r=1.35)
                    # Pinky curl: 20 to 17
                    pinky_curl = calculate_finger_curl(20, 17, landmarks, hand_scale, min_r=0.35, max_r=1.2)

                    # Hand location (normalized camera space centered at wrist)
                    wrist = landmarks[0]
                    # Map to Blender coordinates (X right, Y depth, Z up)
                    hx = (wrist[0] - 0.5) * 2.0
                    hy = -(wrist[2]) * 3.0  # Scale depth for more dramatic movement
                    hz = -(wrist[1] - 0.5) * 2.0

                    # Detect Gestures
                    fist = 1.0 if (index_curl > 0.75 and middle_curl > 0.75 and ring_curl > 0.75 and pinky_curl > 0.75) else 0.0
                    five = 1.0 if (index_curl < 0.25 and middle_curl < 0.25 and ring_curl < 0.25 and pinky_curl < 0.25 and thumb_curl < 0.25) else 0.0
                    peace = 1.0 if (index_curl < 0.3 and middle_curl < 0.3 and ring_curl > 0.7 and pinky_curl > 0.7) else 0.0
                    
                    # Thumbs up: thumb extended, others curled, and hand is oriented upright
                    # Y of thumb tip (4) is higher than wrist (0)
                    thumbs_up = 0.0
                    if thumb_curl < 0.3 and index_curl > 0.7 and middle_curl > 0.7 and ring_curl > 0.7 and pinky_curl > 0.7:
                        # Check if thumb tip is above wrist
                        if landmarks[4][1] < landmarks[0][1]:
                            thumbs_up = 1.0
                            
                    # OK: Thumb tip (4) and Index tip (8) are close, others extended
                    ok = 0.0
                    thumb_index_dist = dist_3d(landmarks[4], landmarks[8])
                    if (thumb_index_dist / hand_scale < 0.35) and middle_curl < 0.3 and ring_curl < 0.3 and pinky_curl < 0.3:
                        ok = 1.0

                    # Map landmarks to 3D Viewport Drawing Coordinates (relative to wrist)
                    lms_3d = []
                    for pt in landmarks:
                        lx = (pt[0] - wrist[0]) * 2.0
                        ly = -(pt[2] - wrist[2]) * 2.0
                        lz = -(pt[1] - wrist[1]) * 2.0
                        lms_3d.append((lx, ly, lz))

                    # Calculate palm rotation yaw, pitch, roll
                    p0 = np.array(landmarks[0])
                    p5 = np.array(landmarks[5])
                    p17 = np.array(landmarks[17])
                    
                    v_forward = p5 - p0
                    v_side = p17 - p5
                    
                    v_f_norm = np.linalg.norm(v_forward)
                    v_s_norm = np.linalg.norm(v_side)
                    if v_f_norm > 0.0001 and v_s_norm > 0.0001:
                        v_forward = v_forward / v_f_norm
                        v_side = v_side / v_s_norm
                        
                        v_normal = np.cross(v_forward, v_side)
                        v_n_norm = np.linalg.norm(v_normal)
                        if v_n_norm > 0.0001:
                            v_normal = v_normal / v_n_norm
                            v_side = np.cross(v_normal, v_forward)
                            
                            # Palm Orientation Euler Angles (radians)
                            h_yaw = math.atan2(v_normal[0], v_normal[2])
                            h_pitch = math.atan2(-v_normal[1], math.sqrt(v_normal[0]**2 + v_normal[2]**2))
                            h_roll = math.atan2(v_side[1], v_side[0])
                        else:
                            h_yaw, h_pitch, h_roll = 0.0, 0.0, 0.0
                    else:
                        h_yaw, h_pitch, h_roll = 0.0, 0.0, 0.0

                    # Update appropriate features
                    prefix = "hand_l_" if handedness == "Left" else "hand_r_"
                    
                    features_update[prefix + "present"] = 1.0
                    features_update[prefix + "x"] = hx
                    features_update[prefix + "y"] = hy
                    features_update[prefix + "z"] = hz
                    features_update[prefix + "yaw"] = h_yaw
                    features_update[prefix + "pitch"] = h_pitch
                    features_update[prefix + "roll"] = h_roll
                    features_update[prefix + "thumb_curl"] = thumb_curl
                    features_update[prefix + "index_curl"] = index_curl
                    features_update[prefix + "middle_curl"] = middle_curl
                    features_update[prefix + "ring_curl"] = ring_curl
                    features_update[prefix + "pinky_curl"] = pinky_curl
                    features_update[prefix + "gesture_fist"] = fist
                    features_update[prefix + "gesture_five"] = five
                    features_update[prefix + "gesture_peace"] = peace
                    features_update[prefix + "gesture_thumbs_up"] = thumbs_up
                    features_update[prefix + "gesture_ok"] = ok
                    
                    if handedness == "Left":
                        hand_l_detected = True
                        hand_l_lms_3d = lms_3d
                    else:
                        hand_r_detected = True
                        hand_r_lms_3d = lms_3d

                    # Draw hand skeleton on BGR frame for video preview
                    hand_connections = [
                        (0, 1), (1, 2), (2, 3), (3, 4), # Thumb
                        (0, 5), (5, 6), (6, 7), (7, 8), # Index
                        (9, 10), (10, 11), (11, 12),    # Middle
                        (13, 14), (14, 15), (15, 16),   # Ring
                        (0, 17), (17, 18), (18, 19), (19, 20), # Pinky
                        (5, 9), (9, 13), (13, 17)        # Knuckles
                    ]
                    skel_color = (0, 255, 0) if handedness == "Right" else (0, 0, 255)
                    for start, end in hand_connections:
                        lm1 = hand_lms.landmark[start]
                        lm2 = hand_lms.landmark[end]
                        pt1 = (int(lm1.x * w), int(lm1.y * h))
                        pt2 = (int(lm2.x * w), int(lm2.y * h))
                        cv2.line(frame, pt1, pt2, skel_color, 2)
                        
                    # Draw joints
                    for lm in hand_lms.landmark:
                        cx, cy = int(lm.x * w), int(lm.y * h)
                        cv2.circle(frame, (cx, cy), 4, (255, 255, 255), -1)
                        cv2.circle(frame, (cx, cy), 2, skel_color, -1)

            # Reset absent hand states
            if not hand_l_detected:
                for k in list(tracking_state.features.keys()):
                    if k.startswith("hand_l_"):
                        features_update[k] = 0.0
            if not hand_r_detected:
                for k in list(tracking_state.features.keys()):
                    if k.startswith("hand_r_"):
                        features_update[k] = 0.0
                        
            # Reset absent face states
            if not face_detected:
                for k in list(tracking_state.features.keys()):
                    if k.startswith("face_"):
                        features_update[k] = 0.0

            # Calculate thread FPS
            curr_time = time.time()
            fps_accum += 1
            if curr_time - fps_timer >= 1.0:
                tracking_state.fps = fps_accum / (curr_time - fps_timer)
                fps_accum = 0
                fps_timer = curr_time
                
            # Safely write to global state
            with tracking_state.lock:
                tracking_state.face_detected = face_detected
                tracking_state.hand_l_detected = hand_l_detected
                tracking_state.hand_r_detected = hand_r_detected
                
                # Update features
                for k, v in features_update.items():
                    tracking_state.features[k] = v
                    
                tracking_state.face_landmarks_3d = face_lms_3d
                tracking_state.hand_l_landmarks_3d = hand_l_lms_3d
                tracking_state.hand_r_landmarks_3d = hand_r_lms_3d

            # Resize the drawn frame to 320x240 and write to global state
            preview_small = cv2.resize(frame, (320, 240))
            with tracking_state.lock:
                tracking_state.preview_frame = preview_small

            # Sleep to match target FPS
            elapsed = time.time() - start_loop_time
            sleep_time = max(0.001, (1.0 / self.target_fps) - elapsed)
            time.sleep(sleep_time)

        # Release resources when done
        cap.release()
        mp_hands.close()
        mp_face_mesh.close()

        # Reset detection states
        with tracking_state.lock:
            tracking_state.face_detected = False
            tracking_state.hand_l_detected = False
            tracking_state.hand_r_detected = False
            tracking_state.preview_frame = None
            tracking_state.fps = 0.0
            for k in tracking_state.features.keys():
                tracking_state.features[k] = 0.0
