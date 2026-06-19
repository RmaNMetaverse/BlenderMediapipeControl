# Blender MediaPipe Control

A powerful, real-time hand, finger skeleton, and face mesh tracking integration for Blender. This addon leverages Google MediaPipe and OpenCV in an asynchronous background thread to capture webcam data and map tracking features (such as shape keys, pose bones, modifiers, geometry nodes, and object transforms) directly to Blender properties.

Created and maintained by **Arman Jangmiri (aka RmaN)**.

---

## Key Features

- **Asynchronous Background Threading**: Captures and processes frames in a separate daemon thread so Blender's user interface never stutters or freezes.
- **Friendly Camera Selection (Windows)**: Scans and detects connected cameras (including USB webcams, virtual cameras, and DroidCam) and lists their actual hardware names (e.g. `c922 Pro Stream Webcam`) in a simple dropdown on Windows via `pygrabber`.
- **2D Viewport Overlay**: Renders a real-time webcam video feed in the top-right corner of the 3D Viewport with tracking indicators (face mesh points and hand skeleton joints) overlaid.
- **3D Viewport Landmarks Toggle**: Allows toggling real-time 3D face mesh dots and hand skeleton lines drawn over viewport objects.
- **Independent Feature Toggles**: Turn Face Mesh tracking and/or Hand tracking on or off independently depending on your project needs.
- **Extensive Tracking Parameters**:
  - **Face Mesh**: Mouth open, mouth width, eye blinks (left/right), eyebrow raise (left/right), jaw movements (X/Y), and full head rotation (Yaw, Pitch, Roll).
  - **Hands**: Wrist location (X, Y, Z depth), finger curl parameters (Thumb, Index, Middle, Ring, Pinky), and custom gesture recognition (Fist, Open Hand, Peace Sign, Thumbs Up, OK Sign).
- **Advanced Target Mapping**:
  - Map variables to Object transforms, Mesh Shape Keys, Modifier properties, Geometry Nodes socket inputs, Pose Bones, or custom Python paths.
  - Linear mapping (min/max range conversion) with optional clamping and value inversion.
- **Isolated Local Dependencies**: Automatically bootstraps `pip` and downloads/installs required Python packages (`opencv-python-headless`, `mediapipe==0.10.9`, and `pygrabber`) inside the addon's local `libs/` folder, keeping your global Python environment untouched.

---

## Repository Structure

The repository is organized as follows:
- **`BlenderMediapipeControl/`**: The main addon directory containing the source code (`__init__.py`, `ui.py`, `tracking.py`, `install.py`, `mapping.py`, `blender_manifest.toml`, etc.). This is the folder that you zip up to install in Blender.
- **`README.md`**: This guide.
- **`.gitignore`**: Git filter.

---

## Installation

### Step 1: Zip the Addon Folder
1. Compress the [BlenderMediapipeControl/](file:///G:/Desktop/BlenderMediaPipe/BlenderMediapipeControl) folder into a `.zip` archive (e.g., `BlenderMediapipeControl.zip`).
2. Verify that the files `__init__.py`, `blender_manifest.toml`, etc., are located at the top level of the zip's internal structure.

### Step 2: Install in Blender
1. Open Blender 4.2+ (or Blender 5.0).
2. Go to `Edit > Preferences > Get Extensions`.
3. Click the dropdown arrow in the top-right corner and select **Install from Disk...**.
4. Select your `BlenderMediapipeControl.zip` and click **Install**.
5. Enable the extension.

### Step 3: Install Core Dependencies
1. Open the sidebar panel in the 3D Viewport (`N` key) and click the **Mediapipe Control** tab.
2. In the **Control Panel / Installation & Setup** section, click **Install Python Dependencies**.
3. A progress bar will show the installation status. Once completed, the status will update to **Core Libraries Installed** and the **Start Tracker** button will activate.

---

## Quick Start: Driving a Modifier with Mouth Movement

1. **Setup Target Object**: Add a cube to your scene, add a **Subdivision Surface** modifier, and then add a **Displace Modifier** named `Displace`.
2. **Scan Webcams**: Open the sidebar panel (`N` key), go to **Tracking & Preview Settings**, click the refresh/scan button, and select your camera (e.g., `c922 Pro Stream Webcam`) from the dropdown.
3. **Start Tracking**: Click **Start Tracker**. Your webcam will activate and you will see a 2D preview overlay in the top-right corner of the 3D Viewport.
4. **Create a Mapping**:
   - In the **Mappings List** section, click the `+` button to add a mapping.
5. **Configure Details**:
   - **Name**: `Mouth to Displace`
   - **Source Type**: `Face Tracking`
   - **Feature**: `Mouth Open`
   - **Target Type**: `Modifier Property`
   - **Object**: Select your cube.
   - **Modifier**: Select `Displace`.
   - **Property**: Choose `strength` (or type `strength`).
6. **Set Limits**:
   - Source Limits: Min `0.0` (closed) / Max `1.0` (fully open).
   - Target Limits: Min `0.0` (default size) / Max `4.0` (high displacement).
7. **Test it out**: Open your mouth in front of your webcam. The displacement modifier strength will dynamically scale between `0.0` and `4.0` in real-time!

---

## License

This Blender extension is licensed under the GPL-2.0-or-later license.
