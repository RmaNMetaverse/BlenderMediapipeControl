# MediaPipe Blender Tracker Addon

A powerful, real-time hand and face tracking integration for Blender. This addon leverages Google MediaPipe and OpenCV to capture webcam data in a background thread and map features directly to Blender properties (such as Shape Keys, Modifiers, Geometry Nodes, Bones, and Object transforms).

---

## Features

- **Real-Time Tracking (Threaded)**: Captured in a separate daemon thread to ensure Blender's UI never freezes or stutters during tracking.
- **Viewport Visualization**: Renders an interactive 3D landmark mesh for the face and hand skeletons directly in the Blender 3D Viewport.
- **Flexible Mappings**:
  - **Source Data**:
    - **Face Mesh**: Mouth openness, mouth width, blink states (left/right eye), eyebrow raise (left/right), jaw displacement (X/Y), and head pose (Yaw, Pitch, Roll).
    - **Hands**: Wrist location, finger curl values (Thumb, Index, Middle, Ring, Pinky), and custom gesture triggers (Fist, Open Hand, Peace, Thumbs Up, OK).
  - **Targets**: Object transforms (Loc/Rot/Scale), Mesh Shape Keys, Modifier parameters (e.g., Displacement Strength), Geometry Nodes inputs, Armature Pose Bones, and custom Python data paths.
  - **Math Utilities**: Dynamic linear mapping between custom Source and Target min/max bounds, clamping, and inversion.

---

## Installation

### Method A: Direct Folder Link (Recommended for Developers)
1. Copy or link this `BlenderMediaPipe` folder into your Blender scripts/addons directory:
   - **Windows**: `%USERPROFILE%\AppData\Roaming\Blender Foundation\Blender\<Version>\scripts\addons\blender_mediapipe`
2. Open Blender, go to `Edit > Preferences > Add-ons`, search for **MediaPipe Blender Tracker**, and enable it.

### Method B: Zip Archive
1. Zip this entire directory (make sure the files `__init__.py`, `tracking.py`, etc., are at the top level of the zip structure).
2. In Blender, go to `Edit > Preferences > Add-ons > Install...` and select the `.zip` file.
3. Check the box to enable it.

---

## Setting Up Dependencies

This addon requires `mediapipe` and `opencv-python-headless`. To keep installation simple and clean, the addon installs these packages **locally** within its own folder, keeping your global Python environment untouched.

1. Once the addon is enabled, open the **3D Viewport sidebar (`N` key)**.
2. Look for the **MediaPipe** tab.
3. In the **Control Panel**, click the **Install MediaPipe & OpenCV** button.
4. A progress bar will show the installation status. Once completed, the "Start Tracker" button will become available.

---

## Quick Start: Mapping Mouth Open to Displacement Modifier

Here is a step-by-step example of mapping mouth movement to a displacement modifier strength:

1. **Add target object**: Create a Subdivision Cube (mesh) and add a **Displace Modifier** to it. Let's name the modifier `Displace`.
2. **Open Addon Panel**: In the 3D Viewport, press `N` and open the **MediaPipe** tab.
3. **Start tracking**: Press the **Start Tracker** button. If your webcam is active, you should see cyan face mesh dots and hand skeleton lines drawn over the world origin in the 3D viewport.
4. **Create a mapping**:
   - In the **Mappings List** section, click the `+` button. A mapping named `Mapping 0` will be created.
5. **Configure Mapping details**:
   - **Name**: `Mouth to Displacement`
   - **Source Type**: `Face Tracking`
   - **Source Feature**: `Mouth Open`
   - **Target Type**: `Modifier Property`
   - **Object**: Select the subdivision cube you created.
   - **Modifier**: Select `Displace` from the dropdown.
   - **Property**: Select `strength` from the dropdown (or type `strength` if not auto-populated).
6. **Adjust Limits**:
   - **Source Limits**: Set Min `0.0` (lips closed) and Max `1.0` (lips wide open).
   - **Target Limits**: Set Min `0.0` (no displacement) and Max `5.0` (maximum displacement strength).
7. **Observe**: Open your mouth in front of your webcam. The displacement modifier strength will dynamically scale between `0.0` and `5.0` in real-time!

---

## Configuration Options

### Control Panel
- **Start / Stop Tracker**: Toggles webcam video capture and MediaPipe processing.
- **Status Indicators**: Shows current FPS and displays connection/detection states for Face, Left Hand, and Right Hand.

### Tracking Settings
- **Camera Index**: System device index (usually `0` for integrated webcams, but you can set to `1`, `2`, etc. for external USB webcams).
- **Target FPS**: The maximum frame rate for tracking. Lowering this can reduce CPU usage.
- **Draw Landmarks**: Renders 3D overlay skeletons in the Viewport.
- **Anchor Object**: Select an Empty or a Camera. The 3D viewport skeletons will be drawn relative to this object's world matrix. If empty, they draw at `(0, 0, 0)`.

### Mapping Details
- **Target Types**:
  - **Object Transform**: Translate, rotate, or scale any object.
  - **Shape Key**: Drive mouth shapes or eye blinks on target rigs.
  - **Modifier Property**: Auto-inspects any modifier property (like Bevel width, Decimate ratio, Simple Deform angle).
  - **Geometry Nodes Input**: Dynamically retrieves modifier inputs, allowing you to feed hand coordinates or curls directly into a geometry node graph.
  - **Bone Transform**: Pose armature bones to animate custom rigs or skeletons directly.
  - **Custom Path**: Execute raw property updates for advanced parameters.
- **Range Mapping**: Map custom input values (like eyebrow height) to output ranges (like rotation angles). Turn on **Clamp** to enforce bounds or **Invert** to reverse the relationship.
