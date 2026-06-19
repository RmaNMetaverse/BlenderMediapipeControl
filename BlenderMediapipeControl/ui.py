import bpy
import gpu
from gpu_extras.batch import batch_for_shader
import mathutils

from .tracking import tracking_state, MediaPipeTrackerThread
from . import tracking
from .install import DependencyInstaller
from .mapping import MediaPipeMappingItem, parse_and_set_clipboard_target, set_mapping_target

# Global variable to store viewport draw handler
draw_handler = None
draw_handler_2d = None

# Detected cameras storage
detected_cameras = [("0", "Default Camera (0)", "Probed device 0")]

def get_cameras_callback(self, context):
    global detected_cameras
    return detected_cameras

def update_thread_flags(settings):
    from . import tracking
    if tracking.active_thread is not None:
        tracking.active_thread.track_face = settings.track_face
        tracking.active_thread.track_hands = settings.track_hands

def update_preview_image(context):
    import numpy as np
    
    # Read frame from tracking state
    frame = None
    with tracking_state.lock:
        if tracking_state.preview_frame is not None:
            frame = tracking_state.preview_frame.copy()
            
    if frame is not None:
        # Ensure the Blender image exists
        img_name = "MediaPipe_Preview"
        img = bpy.data.images.get(img_name)
        if not img:
            img = bpy.data.images.new(img_name, width=320, height=240, alpha=False)
            
        settings = context.scene.mediapipe_settings
        if settings.preview_image != img:
            settings.preview_image = img
            
        # Flip vertically for Blender coordinate system
        rgb = frame[::-1, :, ::-1] # Flip V and convert BGR to RGB
        h, w, c = rgb.shape
        rgba = np.dstack((rgb, np.ones((h, w), dtype=rgb.dtype)))
        pixels = (rgba.astype(np.float32) / 255.0).flatten()
        
        try:
            img.pixels.foreach_set(pixels)
            # Force load image pixels into GPU memory
            try:
                img.gl_load()
            except Exception:
                try:
                    img.gl_touch()
                except Exception:
                    pass
            img.tag_redraw()
        except Exception:
            pass

def set_point_size(size):
    try:
        gpu.state.point_size_set(size)
    except Exception:
        pass

def set_line_width(width):
    try:
        gpu.state.line_width_set(width)
    except Exception:
        pass

# 3D Viewport Drawing Callback
draw_error_printed = False

def draw_callback_3d(self, context):
    global draw_error_printed
    try:
        _draw_callback_3d_safe(self, context)
        draw_error_printed = False
    except Exception as e:
        if not draw_error_printed:
            import traceback
            print(f"Blender Mediapipe Control - Viewport Drawing Error:\n{traceback.format_exc()}")
            draw_error_printed = True

def _draw_callback_3d_safe(self, context):
    settings = context.scene.mediapipe_settings
    if not settings.show_3d_landmarks:
        return
        
    # Get anchor object matrix (default to Identity if none selected)
    anchor_mat = mathutils.Matrix.Identity(4)
    if settings.anchor_object:
        anchor_mat = settings.anchor_object.matrix_world
        
    with tracking_state.lock:
        face_pts = tracking_state.face_landmarks_3d.copy()
        hand_l_pts = tracking_state.hand_l_landmarks_3d.copy()
        hand_r_pts = tracking_state.hand_r_landmarks_3d.copy()
        
    # Setup GPU shader
    try:
        shader = gpu.shader.from_builtin('3D_UNIFORM_COLOR')
    except Exception:
        try:
            shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        except Exception:
            try:
                shader = gpu.shader.from_builtin('3D_FLAT_COLOR')
            except Exception:
                return # shader fallback failed
            
    shader.bind()
    
    # 1. DRAW FACE (Points)
    if face_pts:
        world_pts = [anchor_mat @ mathutils.Vector(pt) for pt in face_pts]
        shader.uniform_float("color", (0.1, 0.8, 0.9, 0.8)) # Cyan
        set_point_size(3.0)
        batch = batch_for_shader(shader, 'POINTS', {"pos": world_pts})
        batch.draw(shader)
        
    # 2. DRAW HANDS (Points & Lines)
    hand_connections = [
        # Thumb
        (0, 1), (1, 2), (2, 3), (3, 4),
        # Index
        (0, 5), (5, 6), (6, 7), (7, 8),
        # Middle
        (9, 10), (10, 11), (11, 12),
        # Ring
        (13, 14), (14, 15), (15, 16),
        # Pinky
        (0, 17), (17, 18), (18, 19), (19, 20),
        # Knuckles connection
        (5, 9), (9, 13), (13, 17)
    ]
    
    for pts, color in [(hand_l_pts, (1.0, 0.3, 0.3, 0.9)), (hand_r_pts, (0.3, 1.0, 0.3, 0.9))]:
        if pts:
            world_pts = [anchor_mat @ mathutils.Vector(pt) for pt in pts]
            
            # Joints
            shader.uniform_float("color", color)
            set_point_size(6.0)
            batch = batch_for_shader(shader, 'POINTS', {"pos": world_pts})
            batch.draw(shader)
            
            # Lines
            line_pts = []
            for start, end in hand_connections:
                if start < len(world_pts) and end < len(world_pts):
                    line_pts.append(world_pts[start])
                    line_pts.append(world_pts[end])
            
            if line_pts:
                set_line_width(2.0)
                batch_lines = batch_for_shader(shader, 'LINES', {"pos": line_pts})
                batch_lines.draw(shader)


# 2D Viewport Drawing Callback (Webcam Feed Overlay)
draw_error_2d_printed = False

def draw_callback_2d(self, context):
    global draw_error_2d_printed
    try:
        _draw_callback_2d_safe(self, context)
        draw_error_2d_printed = False
    except Exception as e:
        if not draw_error_2d_printed:
            import traceback
            print(f"Blender Mediapipe Control - Viewport 2D Drawing Error:\n{traceback.format_exc()}")
            draw_error_2d_printed = True

def _draw_callback_2d_safe(self, context):
    settings = context.scene.mediapipe_settings
    if not settings.show_viewport_preview:
        return
        
    img = bpy.data.images.get("MediaPipe_Preview")
    if not img:
        return
        
    import gpu
    from gpu_extras.batch import batch_for_shader
    
    # Load texture from Blender Image
    texture = gpu.texture.from_image(img)
    if not texture:
        return
        
    try:
        shader = gpu.shader.from_builtin('2D_IMAGE')
    except Exception:
        try:
            shader = gpu.shader.from_builtin('IMAGE')
        except Exception:
            return
            
    shader.bind()
    
    # Top-right corner positioning
    width = context.region.width
    height = context.region.height
    
    w = 240
    h = 180
    
    x = width - w - 20
    y = height - h - 20
    
    if x < 0: x = 0
    if y < 0: y = 0
    
    vertices = (
        (x, y), (x + w, y),
        (x, y + h), (x + w, y + h)
    )
    tex_coords = (
        (0, 0), (1, 0),
        (0, 1), (1, 1)
    )
    
    batch = batch_for_shader(shader, 'TRI_STRIP', {"pos": vertices, "texCoord": tex_coords})
    shader.uniform_sampler("image", texture)
    batch.draw(shader)


# OPERATORS

class MEDIAPIPE_OT_start_tracking(bpy.types.Operator):
    bl_idname = "mediapipe.start_tracking"
    bl_label = "Start Tracking"
    bl_description = "Start the webcam MediaPipe tracking thread"
    
    def execute(self, context):
        if not DependencyInstaller.is_installed():
            self.report({'ERROR'}, "Dependencies not installed. Please install them in the MediaPipe panel.")
            return {'CANCELLED'}
            
        settings = context.scene.mediapipe_settings
        
        # Stop existing thread if running
        if tracking.active_thread is not None:
            tracking.active_thread.stop()
            tracking.active_thread = None
            
        # Register Viewport Drawing
        global draw_handler, draw_handler_2d
        if draw_handler is None:
            draw_handler = bpy.types.SpaceView3D.draw_handler_add(draw_callback_3d, (self, context), 'WINDOW', 'POST_VIEW')
        if draw_handler_2d is None:
            draw_handler_2d = bpy.types.SpaceView3D.draw_handler_add(draw_callback_2d, (self, context), 'WINDOW', 'POST_PIXEL')
            
        # Start tracking thread
        try:
            camera_idx = int(settings.camera_device)
        except ValueError:
            camera_idx = 0
            
        tracking.active_thread = MediaPipeTrackerThread(
            camera_index=camera_idx,
            target_fps=settings.fps,
            track_face=settings.track_face,
            track_hands=settings.track_hands
        )
        tracking.active_thread.start()
        
        # Enable tracking setting
        settings.tracking_active = True
        
        # Start modal listener operator
        bpy.ops.mediapipe.modal_listener('INVOKE_DEFAULT')
        
        self.report({'INFO'}, f"Blender Mediapipe Control: Tracking started (Camera {settings.camera_device})")
        return {'FINISHED'}


class MEDIAPIPE_OT_stop_tracking(bpy.types.Operator):
    bl_idname = "mediapipe.stop_tracking"
    bl_label = "Stop Tracking"
    bl_description = "Stop webcam tracking"
    
    def execute(self, context):
        settings = context.scene.mediapipe_settings
        settings.tracking_active = False
        
        # Stop thread
        if tracking.active_thread is not None:
            tracking.active_thread.stop()
            tracking.active_thread = None
            
        # Remove draw callback
        global draw_handler, draw_handler_2d
        if draw_handler is not None:
            bpy.types.SpaceView3D.draw_handler_remove(draw_handler, 'WINDOW')
            draw_handler = None
        if draw_handler_2d is not None:
            bpy.types.SpaceView3D.draw_handler_remove(draw_handler_2d, 'WINDOW')
            draw_handler_2d = None
            
        # Clear preview image to black
        img = bpy.data.images.get("MediaPipe_Preview")
        if img:
            try:
                img.pixels.foreach_set([0.0] * (320 * 240 * 4))
                img.tag_redraw()
            except Exception:
                pass

        self.report({'INFO'}, "Blender Mediapipe Control: Tracking stopped")
        return {'FINISHED'}


class MEDIAPIPE_OT_modal_listener(bpy.types.Operator):
    bl_idname = "mediapipe.modal_listener"
    bl_label = "Blender Mediapipe Control Tracking Listener"
    bl_description = "Listens to background MediaPipe data and applies it to Blender in the main thread"
    
    _timer = None
    
    def modal(self, context, event):
        settings = context.scene.mediapipe_settings
        
        # Cancel condition: tracking turned off or thread stopped
        if not settings.tracking_active or tracking.active_thread is None or not tracking.active_thread.running:
            self.cancel(context)
            return {'FINISHED'}
            
        if event.type == 'TIMER':
            # Apply mappings
            from .mapping import apply_mappings
            apply_mappings(context, settings)
            
            # Update video preview image in main thread
            if settings.show_preview:
                update_preview_image(context)
                
            # Tag redrawing for viewports
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()
                    
        return {'PASS_THROUGH'}
        
    def execute(self, context):
        wm = context.window_manager
        # Check timer interval - 0.01 sec is ~100hz updates
        self._timer = wm.event_timer_add(0.01, window=context.window)
        wm.modal_handler_add(self)
        return {'RUNNING_MODAL'}
        
    def cancel(self, context):
        wm = context.window_manager
        if self._timer:
            wm.event_timer_remove(self._timer)
            self._timer = None


# Mappings management operators

class MEDIAPIPE_OT_add_mapping(bpy.types.Operator):
    bl_idname = "mediapipe.add_mapping"
    bl_label = "Add Mapping"
    bl_description = "Add a new feature mapping"
    
    def execute(self, context):
        settings = context.scene.mediapipe_settings
        mapping = settings.mappings.add()
        mapping.name = f"Mapping {len(settings.mappings)}"
        settings.active_mapping_index = len(settings.mappings) - 1
        return {'FINISHED'}


class MEDIAPIPE_OT_remove_mapping(bpy.types.Operator):
    bl_idname = "mediapipe.remove_mapping"
    bl_label = "Remove Mapping"
    bl_description = "Remove the selected feature mapping"
    
    @classmethod
    def poll(cls, context):
        settings = context.scene.mediapipe_settings
        return settings.active_mapping_index >= 0 and settings.active_mapping_index < len(settings.mappings)
        
    def execute(self, context):
        settings = context.scene.mediapipe_settings
        idx = settings.active_mapping_index
        settings.mappings.remove(idx)
        settings.active_mapping_index = min(idx, len(settings.mappings) - 1)
        return {'FINISHED'}


class MEDIAPIPE_OT_paste_target(bpy.types.Operator):
    bl_idname = "mediapipe.paste_target"
    bl_label = "Paste Copied Blender Path"
    bl_description = "Automatically parse and assign the target property from your clipboard"
    
    @classmethod
    def poll(cls, context):
        settings = context.scene.mediapipe_settings
        return settings.active_mapping_index >= 0 and settings.active_mapping_index < len(settings.mappings)
        
    def execute(self, context):
        settings = context.scene.mediapipe_settings
        mapping = settings.mappings[settings.active_mapping_index]
        clipboard = context.window_manager.clipboard
        active_obj_name = context.active_object.name if context.active_object else ""
        
        success, message = parse_and_set_clipboard_target(mapping, clipboard, active_obj_name)
        if success:
            self.report({'INFO'}, message)
        else:
            self.report({'WARNING'}, f"Failed to parse clipboard: {message}")
            
        return {'FINISHED'}


class MEDIAPIPE_OT_map_active_property(bpy.types.Operator):
    bl_idname = "mediapipe.map_active_property"
    bl_label = "Map to MediaPipe Active Item"
    bl_description = "Map this property as the target for the active MediaPipe mapping"
    bl_options = {'INTERNAL', 'UNDO'}
    
    id_type: bpy.props.StringProperty()
    id_name: bpy.props.StringProperty()
    path_from_id: bpy.props.StringProperty()
    prop_identifier: bpy.props.StringProperty()
    prop_index: bpy.props.IntProperty(default=-1)
    
    def execute(self, context):
        settings = context.scene.mediapipe_settings
        
        # Ensure we have at least one mapping, create one if not
        if not settings.mappings:
            mapping = settings.mappings.add()
            mapping.name = f"Mapping {len(settings.mappings)}"
            settings.active_mapping_index = 0
            
        idx = settings.active_mapping_index
        if idx < 0 or idx >= len(settings.mappings):
            settings.active_mapping_index = len(settings.mappings) - 1
            idx = settings.active_mapping_index
            
        mapping = settings.mappings[idx]
        
        set_mapping_target(
            mapping,
            id_type=self.id_type,
            id_name=self.id_name,
            path_from_id=self.path_from_id,
            prop_identifier=self.prop_identifier,
            prop_index=self.prop_index
        )
        
        # Set descriptive mapping name if it is default
        if mapping.name.startswith("Mapping ") or mapping.name == "New Mapping":
            mapping.name = f"{self.prop_identifier} ({self.id_name})"
            
        self.report({'INFO'}, f"Successfully mapped target to '{self.prop_identifier}' on {self.id_type} '{self.id_name}'")
        return {'FINISHED'}


def draw_button_context_menu(self, context):
    """Draw entry in Blender's right-click button context menu."""
    ptr = getattr(context, "button_pointer", None)
    prop = getattr(context, "button_prop", None)
    if not ptr or not prop:
        return
        
    id_data = getattr(ptr, "id_data", None)
    if not id_data:
        return
        
    layout = self.layout
    layout.separator()
    
    op = layout.operator(
        "mediapipe.map_active_property",
        text="Map to MediaPipe Active Item",
        icon='POSE_HLT'
    )
    op.id_type = id_data.rna_type.name
    op.id_name = id_data.name
    op.path_from_id = ptr.path_from_id()
    op.prop_identifier = prop.identifier
    op.prop_index = getattr(context, "button_prop_index", -1)


# Dependency Installer operators

class MEDIAPIPE_OT_install_dependencies(bpy.types.Operator):
    bl_idname = "mediapipe.install_dependencies"
    bl_label = "Install Python Dependencies"
    bl_description = "Install MediaPipe and OpenCV packages locally inside the addon"
    
    def execute(self, context):
        success = DependencyInstaller.install(force=True)
        if success:
            bpy.ops.mediapipe.install_progress_reporter('INVOKE_DEFAULT')
        else:
            self.report({'WARNING'}, "Dependency installation is already running.")
        return {'FINISHED'}


class MEDIAPIPE_OT_install_progress_reporter(bpy.types.Operator):
    bl_idname = "mediapipe.install_progress_reporter"
    bl_label = "Blender Mediapipe Control Installation Reporter"
    
    _timer = None
    
    def modal(self, context, event):
        if event.type == 'TIMER':
            status, progress, is_installing, err = DependencyInstaller.get_status()
            
            # Update area header or redraw panel to show progress
            context.area.tag_redraw()
            
            if not is_installing:
                if DependencyInstaller.is_installed():
                    self.report({'INFO'}, "Blender Mediapipe Control dependencies installed successfully!")
                else:
                    self.report({'ERROR'}, f"Installation failed. Check error log in panel.")
                self.cancel(context)
                return {'FINISHED'}
                
        return {'PASS_THROUGH'}
        
    def execute(self, context):
        wm = context.window_manager
        self._timer = wm.event_timer_add(0.2, window=context.window)
        wm.modal_handler_add(self)
        return {'RUNNING_MODAL'}
        
    def cancel(self, context):
        wm = context.window_manager
        if self._timer:
            wm.event_timer_remove(self._timer)
            self._timer = None


# Operator to scan system cameras
class MEDIAPIPE_OT_scan_cameras(bpy.types.Operator):
    bl_idname = "mediapipe.scan_cameras"
    bl_label = "Scan Cameras"
    bl_description = "Scan system for connected camera devices"
    
    def execute(self, context):
        global detected_cameras
        if not DependencyInstaller.is_installed():
            self.report({'ERROR'}, "Dependencies not installed. Please install them first.")
            return {'CANCELLED'}
            
        try:
            import cv2
        except ImportError:
            self.report({'ERROR'}, "OpenCV could not be imported. Please reinstall dependencies.")
            return {'CANCELLED'}
            
        found = []
        import sys
        # On Windows, try to use pygrabber to get friendly camera names and scan all connected cameras
        if sys.platform == 'win32':
            try:
                from .install import LIB_DIR
                if LIB_DIR not in sys.path:
                    sys.path.append(LIB_DIR)
                import importlib
                importlib.invalidate_caches()
                
                from pygrabber.dshow_graph import FilterGraph
                graph = FilterGraph()
                devices = graph.get_input_devices()
                for i, name in enumerate(devices):
                    found.append((str(i), f"{name} (Index {i})", f"Device index {i}"))
            except Exception as e:
                print(f"Blender Mediapipe Control - PyGrabber scan failed: {e}")
                
        if not found:
            # Fallback to OpenCV probe (scan up to 10 indices)
            for i in range(10):
                try:
                    if sys.platform == 'win32':
                        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
                    else:
                        cap = cv2.VideoCapture(i)
                except Exception:
                    continue
                if cap.isOpened():
                    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    found.append((str(i), f"Camera {i} ({w}x{h})", f"Device index {i}"))
                    cap.release()
                    
        if not found:
            found = [("0", "Default Camera (0)", "Probed device 0")]
            
        detected_cameras = found
        self.report({'INFO'}, f"Scan finished: found {len(found)} devices")
        return {'FINISHED'}


# UI LISTS

class MEDIAPIPE_UL_mappings(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname):
        if self.layout_type in {'DEFAULT', 'COMPACT'}:
            row = layout.row(align=True)
            row.prop(item, "active", text="")
            row.prop(item, "name", text="", emboss=False)
            
            # Mini tag for mapping type
            status_text = f"{item.source_type} -> {item.target_type}"
            row.label(text=status_text, icon='FORWARD')
        elif self.layout_type in {'GRID'}:
            layout.alignment = 'CENTER'
            layout.label(text="", icon='POSE_HLT')


# PANELS

class MEDIAPIPE_PT_main(bpy.types.Panel):
    bl_label = "Blender Mediapipe Control"
    bl_idname = "MEDIAPIPE_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Mediapipe Control"
    
    def draw(self, context):
        layout = self.layout
        settings = context.scene.mediapipe_settings
        
        # Connection status / controls
        box = layout.box()
        box.label(text="Control Panel", icon='CAMERA_DATA')
        
        if settings.tracking_active:
            row = box.row(align=True)
            row.operator("mediapipe.stop_tracking", icon='QUIT', text="Stop Tracker")
            
            # FPS indicator
            with tracking_state.lock:
                fps = tracking_state.fps
                face_ok = tracking_state.face_detected
                hand_l_ok = tracking_state.hand_l_detected
                hand_r_ok = tracking_state.hand_r_detected
                
            status_row = box.row(align=True)
            status_row.alignment = 'CENTER'
            status_row.label(text=f"Tracker FPS: {fps:.1f}", icon='TIME')
            
            det_row = box.row(align=True)
            det_row.label(text="Face Detected" if face_ok else "No Face", icon='USER' if face_ok else 'RADIOBUT_OFF')
            det_row.label(text="Hand L" if hand_l_ok else "No Hand L", icon='POSE_HLT' if hand_l_ok else 'RADIOBUT_OFF')
            det_row.label(text="Hand R" if hand_r_ok else "No Hand R", icon='POSE_HLT' if hand_r_ok else 'RADIOBUT_OFF')
        else:
            if DependencyInstaller.is_installed():
                box.operator("mediapipe.start_tracking", icon='PLAY', text="Start Tracker")
            else:
                box.label(text="Dependencies not installed!", icon='ERROR')
                box.operator("mediapipe.install_dependencies", icon='IMPORT', text="Install MediaPipe & OpenCV")


class MEDIAPIPE_PT_installation(bpy.types.Panel):
    bl_label = "Installation & Setup"
    bl_idname = "MEDIAPIPE_PT_installation"
    bl_parent_id = "MEDIAPIPE_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Mediapipe Control"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        status, progress, is_installing, err = DependencyInstaller.get_status()
        
        box = layout.box()
        if DependencyInstaller.is_installed():
            box.label(text="Status: Core Libraries Installed", icon='CHECKBOX_HLT')
            box.operator("mediapipe.install_dependencies", icon='FILE_REFRESH', text="Reinstall/Update")
        else:
            box.label(text="Status: Dependencies Missing", icon='PANEL_CLOSE')
            box.operator("mediapipe.install_dependencies", icon='IMPORT', text="Install Libraries (Local)")
            
        if is_installing:
            col = box.column(align=True)
            col.label(text=status)
            col.progress(factor=progress)
            
        if err:
            box.label(text="Error Log:", icon='ERROR')
            row = box.row()
            # Multi-line display of errors
            text_area = row.column()
            for line in err.split('\n')[:5]:  # limit lines
                text_area.label(text=line)


class MEDIAPIPE_PT_tracking_settings(bpy.types.Panel):
    bl_label = "Tracking & Preview Settings"
    bl_idname = "MEDIAPIPE_PT_tracking_settings"
    bl_parent_id = "MEDIAPIPE_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Mediapipe Control"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        settings = context.scene.mediapipe_settings
        
        # Camera device list and Scan button
        box_cam = layout.box()
        box_cam.label(text="Webcam Setup", icon='CAMERA_DATA')
        row = box_cam.row(align=True)
        row.prop(settings, "camera_device", text="")
        row.operator("mediapipe.scan_cameras", icon='FILE_REFRESH', text="")
        
        box_cam.prop(settings, "fps", text="Target FPS")
        
        # Toggles
        box_toggle = layout.box()
        box_toggle.label(text="Tracking Features", icon='FILTER')
        col_t = box_toggle.column(align=True)
        col_t.prop(settings, "track_face")
        col_t.prop(settings, "track_hands")
        
        # Viewport visualization settings
        box_viz = layout.box()
        box_viz.label(text="Viewport Visualizer", icon='RESTRICT_VIEW_OFF')
        col_v = box_viz.column(align=True)
        col_v.prop(settings, "show_3d_landmarks", text="Show 3D Landmarks")
        col_v.prop(settings, "anchor_object", text="Anchor Object")

        # Video Preview monitor
        box_preview = layout.box()
        box_preview.label(text="Video Preview Monitor", icon='IMAGE_DATA')
        box_preview.prop(settings, "show_preview", text="Show Live Feed in Panel")
        if settings.show_preview and settings.preview_image:
            box_preview.template_ID_preview(settings, "preview_image", new="", open="", unlink="")
        box_preview.prop(settings, "show_viewport_preview", text="Show Overlay in Viewport")


class MEDIAPIPE_PT_mappings(bpy.types.Panel):
    bl_label = "Mappings List"
    bl_idname = "MEDIAPIPE_PT_mappings"
    bl_parent_id = "MEDIAPIPE_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Mediapipe Control"
    
    def draw(self, context):
        layout = self.layout
        settings = context.scene.mediapipe_settings
        
        row = layout.row()
        row.template_list("MEDIAPIPE_UL_mappings", "", settings, "mappings", settings, "active_mapping_index", rows=4)
        
        col = row.column(align=True)
        col.operator("mediapipe.add_mapping", icon='ADD', text="")
        col.operator("mediapipe.remove_mapping", icon='REMOVE', text="")


class MEDIAPIPE_PT_mapping_editor(bpy.types.Panel):
    bl_label = "Mapping Details"
    bl_idname = "MEDIAPIPE_PT_mapping_editor"
    bl_parent_id = "MEDIAPIPE_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Mediapipe Control"
    
    def draw(self, context):
        layout = self.layout
        settings = context.scene.mediapipe_settings
        
        idx = settings.active_mapping_index
        if idx < 0 or idx >= len(settings.mappings):
            layout.label(text="Select or create a mapping above.")
            return
            
        mapping = settings.mappings[idx]
        
        # Config name
        layout.prop(mapping, "name")
        layout.prop(mapping, "active", text="Mapping Active")
        
        # --- SOURCE SECTION ---
        box_src = layout.box()
        box_src.label(text="Source (MediaPipe Output)", icon='POSE_HLT')
        box_src.prop(mapping, "source_type", text="Type")
        box_src.prop(mapping, "source_prop", text="Feature")
        
        # Live value display
        with tracking_state.lock:
            val = tracking_state.features.get(mapping.source_prop, 0.0)
            
        row_live = box_src.row(align=True)
        row_live.label(text=f"Live Value: {val:.3f}", icon='PLAY')
        row_live.prop(settings, "show_all_live_values", text="All Values", toggle=True, icon='HIDE_OFF' if settings.show_all_live_values else 'HIDE_ON')
        
        if settings.show_all_live_values:
            box_all = box_src.box()
            box_all.label(text="All Detected Features:", icon='INFO')
            grid = box_all.grid_flow(columns=2, align=True)
            with tracking_state.lock:
                features_copy = tracking_state.features.copy()
            for key, value in sorted(features_copy.items()):
                is_active = (key == mapping.source_prop)
                lbl_text = f"* {key}: {value:.3f}" if is_active else f"{key}: {value:.3f}"
                grid.label(text=lbl_text, icon='PLAY' if is_active else 'DOT')
        
        # --- TARGET SECTION ---
        box_tgt = layout.box()
        box_tgt.label(text="Target (Blender Property)", icon='OBJECT_DATA')
        box_tgt.operator("mediapipe.paste_target", text="Auto-Assign from Clipboard", icon='COPY_ID')
        box_tgt.prop(mapping, "target_type", text="Target Type")
        
        # Dynamic inputs based on target type
        ttype = mapping.target_type
        box_tgt.prop(mapping, "target_object", text="Object")
        
        if ttype == 'OBJECT':
            box_tgt.prop(mapping, "target_transform", text="Transform")
        elif ttype == 'SHAPE_KEY':
            box_tgt.prop(mapping, "target_shape_key", text="Shape Key")
        elif ttype == 'MODIFIER':
            box_tgt.prop(mapping, "target_modifier", text="Modifier")
            box_tgt.prop(mapping, "target_modifier_prop", text="Property")
        elif ttype == 'GEOMETRY_NODE':
            box_tgt.prop(mapping, "target_modifier", text="Modifier (Geo Nodes)")
            box_tgt.prop(mapping, "target_gn_input", text="Node Input")
        elif ttype == 'BONE':
            box_tgt.prop(mapping, "target_bone", text="Pose Bone")
            box_tgt.prop(mapping, "target_transform", text="Transform")
        elif ttype == 'CUSTOM':
            box_tgt.prop(mapping, "target_custom_path", text="Path (bpy.data...)")
            
        # --- MATH RANGE SECTION ---
        box_math = layout.box()
        box_math.label(text="Range Mapping", icon='IPO_BEZIER')
        
        col = box_math.column(align=True)
        col.label(text="Source Range limits:")
        row = col.row()
        row.prop(mapping, "src_min", text="Min")
        row.prop(mapping, "src_max", text="Max")
        
        col2 = box_math.column(align=True)
        col2.label(text="Target Range limits:")
        row2 = col2.row()
        row2.prop(mapping, "dst_min", text="Min")
        row2.prop(mapping, "dst_max", text="Max")
        
        box_math.prop(mapping, "clamp")
        box_math.prop(mapping, "invert")


# ADDON SETTINGS PropertyGroup

class MediaPipeAddonSettings(bpy.types.PropertyGroup):
    camera_device: bpy.props.EnumProperty(
        name="Camera Device",
        description="Select the system camera device to use for tracking",
        items=get_cameras_callback
    )
    track_face: bpy.props.BoolProperty(
        name="Track Face",
        description="Enable facial landmarks tracking",
        default=True,
        update=lambda self, context: update_thread_flags(self)
    )
    track_hands: bpy.props.BoolProperty(
        name="Track Hands",
        description="Enable hands and fingers tracking",
        default=True,
        update=lambda self, context: update_thread_flags(self)
    )
    show_preview: bpy.props.BoolProperty(
        name="Show Video Preview",
        description="Display real-time webcam video feed with skeleton overlay inside the panel",
        default=True
    )
    show_viewport_preview: bpy.props.BoolProperty(
        name="Show Viewport Overlay",
        description="Display real-time webcam video feed in the top-right corner of the 3D Viewport",
        default=True
    )
    preview_image: bpy.props.PointerProperty(
        name="Preview Image",
        description="Internal pointer property to hold webcam preview frame",
        type=bpy.types.Image
    )
    fps: bpy.props.IntProperty(
        name="Target FPS",
        description="Target capture and calculation rate for MediaPipe",
        default=30,
        min=5,
        max=60
    )
    show_3d_landmarks: bpy.props.BoolProperty(
        name="Show 3D Landmarks",
        description="Draw detected face/hand landmarks in the 3D viewport",
        default=True
    )
    anchor_object: bpy.props.PointerProperty(
        name="Anchor Object",
        description="Reference object to draw landmarks relative to. If empty, draws at world origin.",
        type=bpy.types.Object
    )
    tracking_active: bpy.props.BoolProperty(
        name="Tracking Active",
        default=False
    )
    
    # Mappings list
    mappings: bpy.props.CollectionProperty(type=MediaPipeMappingItem)
    active_mapping_index: bpy.props.IntProperty(
        name="Active Mapping Index",
        default=-1
    )
    show_all_live_values: bpy.props.BoolProperty(
        name="Show All Live Values",
        description="Display real-time readout of all MediaPipe tracking features in the panel",
        default=False
    )
