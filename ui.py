import bpy
import gpu
from gpu_extras.batch import batch_for_shader
import mathutils

from .tracking import tracking_state, MediaPipeTrackerThread
from . import tracking
from .install import DependencyInstaller
from .mapping import MediaPipeMappingItem

# Global variable to store viewport draw handler
draw_handler = None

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
def draw_callback_3d(self, context):
    settings = context.scene.mediapipe_settings
    if not settings.draw_landmarks:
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
        global draw_handler
        if draw_handler is None:
            draw_handler = bpy.types.SpaceView3D.draw_handler_add(draw_callback_3d, (self, context), 'WINDOW', 'POST_VIEW')
            
        # Start tracking thread
        tracking.active_thread = MediaPipeTrackerThread(
            camera_index=settings.camera_index,
            target_fps=settings.fps
        )
        tracking.active_thread.start()
        
        # Enable tracking setting
        settings.tracking_active = True
        
        # Start modal listener operator
        bpy.ops.mediapipe.modal_listener('INVOKE_DEFAULT')
        
        self.report({'INFO'}, f"MediaPipe: Tracking started (Camera {settings.camera_index})")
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
        global draw_handler
        if draw_handler is not None:
            bpy.types.SpaceView3D.draw_handler_remove(draw_handler, 'WINDOW')
            draw_handler = None
            
        self.report({'INFO'}, "MediaPipe: Tracking stopped")
        return {'FINISHED'}


class MEDIAPIPE_OT_modal_listener(bpy.types.Operator):
    bl_idname = "mediapipe.modal_listener"
    bl_label = "MediaPipe Tracking Listener"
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
    bl_label = "MediaPipe Installation Reporter"
    
    _timer = None
    
    def modal(self, context, event):
        if event.type == 'TIMER':
            status, progress, is_installing, err = DependencyInstaller.get_status()
            
            # Update area header or redraw panel to show progress
            context.area.tag_redraw()
            
            if not is_installing:
                if DependencyInstaller.is_installed():
                    self.report({'INFO'}, "MediaPipe and OpenCV installed successfully!")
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
            layout.label(text="", icon='POSE_DATA')


# PANELS

class MEDIAPIPE_PT_main(bpy.types.Panel):
    bl_label = "MediaPipe Tracker"
    bl_idname = "MEDIAPIPE_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "MediaPipe"
    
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
    bl_category = "MediaPipe"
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
    bl_label = "Tracking Settings"
    bl_idname = "MEDIAPIPE_PT_tracking_settings"
    bl_parent_id = "MEDIAPIPE_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "MediaPipe"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        settings = context.scene.mediapipe_settings
        
        col = layout.column(align=True)
        col.prop(settings, "camera_index", text="Camera Index")
        col.prop(settings, "fps", text="Target FPS")
        col.prop(settings, "draw_landmarks", text="Draw Viewport Mesh")
        col.prop(settings, "anchor_object", text="Draw Anchor Object")


class MEDIAPIPE_PT_mappings(bpy.types.Panel):
    bl_label = "Mappings List"
    bl_idname = "MEDIAPIPE_PT_mappings"
    bl_parent_id = "MEDIAPIPE_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "MediaPipe"
    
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
    bl_category = "MediaPipe"
    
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
        box_src.label(text="Source (MediaPipe Output)", icon='POSE_DATA')
        box_src.prop(mapping, "source_type", text="Type")
        box_src.prop(mapping, "source_prop", text="Feature")
        
        # Live value display
        with tracking_state.lock:
            val = tracking_state.features.get(mapping.source_prop, 0.0)
        box_src.label(text=f"Live Value: {val:.3f}", icon='PLAY')
        
        # --- TARGET SECTION ---
        box_tgt = layout.box()
        box_tgt.label(text="Target (Blender Property)", icon='OBJECT_DATA')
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
    camera_index: bpy.props.IntProperty(
        name="Camera Index",
        description="Index of the system video capture device (usually 0 for default webcam)",
        default=0,
        min=0
    )
    fps: bpy.props.IntProperty(
        name="Target FPS",
        description="Target capture and calculation rate for MediaPipe",
        default=30,
        min=5,
        max=60
    )
    draw_landmarks: bpy.props.BoolProperty(
        name="Draw Landmarks",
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
