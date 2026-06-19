bl_info = {
    "name": "Blender Mediapipe Control",
    "author": "Arman Jangmiri (aka RmaN)",
    "version": (1, 0, 0),
    "blender": (3, 0, 0),
    "location": "View3D > Sidebar > Mediapipe Control",
    "description": "Real-time hand and face tracking in Blender using MediaPipe. Map landmarks and gestures to modifiers, geometry nodes, shape keys, bones, and object properties.",
    "category": "Animation",
}

import bpy
from .mapping import MediaPipeMappingItem
from .ui import (
    MediaPipeAddonSettings,
    MEDIAPIPE_OT_start_tracking,
    MEDIAPIPE_OT_stop_tracking,
    MEDIAPIPE_OT_modal_listener,
    MEDIAPIPE_OT_add_mapping,
    MEDIAPIPE_OT_remove_mapping,
    MEDIAPIPE_OT_paste_target,
    MEDIAPIPE_OT_map_active_property,
    MEDIAPIPE_OT_install_dependencies,
    MEDIAPIPE_OT_install_progress_reporter,
    MEDIAPIPE_OT_scan_cameras,
    MEDIAPIPE_UL_mappings,
    MEDIAPIPE_PT_main,
    MEDIAPIPE_PT_installation,
    MEDIAPIPE_PT_tracking_settings,
    MEDIAPIPE_PT_mappings,
    MEDIAPIPE_PT_mapping_editor,
    draw_button_context_menu,
)

classes = [
    MediaPipeMappingItem,
    MediaPipeAddonSettings,
    MEDIAPIPE_OT_start_tracking,
    MEDIAPIPE_OT_stop_tracking,
    MEDIAPIPE_OT_modal_listener,
    MEDIAPIPE_OT_add_mapping,
    MEDIAPIPE_OT_remove_mapping,
    MEDIAPIPE_OT_paste_target,
    MEDIAPIPE_OT_map_active_property,
    MEDIAPIPE_OT_install_dependencies,
    MEDIAPIPE_OT_install_progress_reporter,
    MEDIAPIPE_OT_scan_cameras,
    MEDIAPIPE_UL_mappings,
    MEDIAPIPE_PT_main,
    MEDIAPIPE_PT_installation,
    MEDIAPIPE_PT_tracking_settings,
    MEDIAPIPE_PT_mappings,
    MEDIAPIPE_PT_mapping_editor,
]

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    
    # Register global settings in Scene
    bpy.types.Scene.mediapipe_settings = bpy.props.PointerProperty(type=MediaPipeAddonSettings)
    
    # Add right-click context menu integration
    bpy.types.UI_MT_button_context_menu.append(draw_button_context_menu)

def unregister():
    # Stop tracking if active during unregister
    try:
        if bpy.context.scene.mediapipe_settings.tracking_active:
            bpy.ops.mediapipe.stop_tracking()
    except Exception:
        pass
        
    # Unregister global settings
    if hasattr(bpy.types.Scene, "mediapipe_settings"):
        del bpy.types.Scene.mediapipe_settings
        
    # Remove right-click context menu integration
    bpy.types.UI_MT_button_context_menu.remove(draw_button_context_menu)
        
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register()
