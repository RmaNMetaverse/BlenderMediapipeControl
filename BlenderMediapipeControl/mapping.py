import bpy
import math
from .tracking import tracking_state

# Dynamic Enums Callback Functions
def get_modifiers_callback(self, context):
    items = []
    obj = self.target_object
    if obj:
        for mod in obj.modifiers:
            items.append((mod.name, mod.name, f"Modifier: {mod.name} ({mod.type})"))
    if not items:
        items.append(("", "None", "No modifiers found"))
    return items

def get_modifier_props_callback(self, context):
    items = []
    obj = self.target_object
    mod_name = self.target_modifier
    if obj and mod_name:
        mod = obj.modifiers.get(mod_name)
        if mod:
            # Dynamically inspect editable float, int, boolean properties of the modifier via RNA
            for prop in mod.rna_type.properties:
                if prop.type in ('FLOAT', 'INT', 'BOOLEAN') and not prop.is_readonly:
                    items.append((prop.identifier, prop.name, f"Property: {prop.identifier} ({prop.type})"))
    if not items:
        items.extend([
            ("strength", "Strength", "Strength value"),
            ("factor", "Factor", "Factor value"),
            ("angle", "Angle", "Angle value"),
        ])
    return items

def get_shape_keys_callback(self, context):
    items = []
    obj = self.target_object
    if obj and obj.data and hasattr(obj.data, "shape_keys") and obj.data.shape_keys:
        for kb in obj.data.shape_keys.key_blocks:
            items.append((kb.name, kb.name, f"Shape Key: {kb.name}"))
    if not items:
        items.append(("", "None", "No shape keys found"))
    return items

def get_gn_inputs_callback(self, context):
    items = []
    obj = self.target_object
    mod_name = self.target_modifier
    if obj and mod_name:
        mod = obj.modifiers.get(mod_name)
        if mod and mod.type == 'NODES' and mod.node_group:
            # Check for Blender 4.0+ node group interface
            if hasattr(mod.node_group, "interface"):
                for item in mod.node_group.interface.items:
                    if item.item_type == 'SOCKET' and item.in_out == 'INPUT':
                        if item.socket_type not in ('NodeSocketGeometry', 'NodeSocketMaterial', 'NodeSocketObject', 'NodeSocketCollection'):
                            items.append((item.name, item.name, f"Input: {item.name}"))
            else:
                # Blender 3.X fallback
                for inp in mod.node_group.inputs:
                    if inp.type not in ('GEOMETRY', 'IMAGE', 'MATERIAL', 'OBJECT', 'TEXTURE', 'COLLECTION'):
                        items.append((inp.name, inp.name, f"Input: {inp.name}"))
    if not items:
        items.append(("", "None", "No inputs found"))
    return items

def get_bones_callback(self, context):
    items = []
    obj = self.target_object
    if obj and obj.type == 'ARMATURE':
        for bone in obj.pose.bones:
            items.append((bone.name, bone.name, f"Pose Bone: {bone.name}"))
    if not items:
        items.append(("", "None", "No bones found"))
    return items

def get_source_props_callback(self, context):
    items = []
    if self.source_type == 'FACE':
        items = [
            ("face_mouth_open", "Mouth Open", "Mouth openness (0-1)"),
            ("face_mouth_width", "Mouth Width", "Mouth width (0-1)"),
            ("face_eyebrow_l_raise", "Left Eyebrow Raise", "Raise of the left eyebrow (0-1)"),
            ("face_eyebrow_r_raise", "Right Eyebrow Raise", "Raise of the right eyebrow (0-1)"),
            ("face_eye_l_blink", "Left Eye Blink", "Left eye blink (0-1)"),
            ("face_eye_r_blink", "Right Eye Blink", "Right eye blink (0-1)"),
            ("face_yaw", "Head Yaw (Turn L/R)", "Head yaw angle in radians"),
            ("face_pitch", "Head Pitch (Look U/D)", "Head pitch angle in radians"),
            ("face_roll", "Head Roll (Tilt)", "Head roll angle in radians"),
            ("face_jaw_y", "Jaw Y (Open)", "Jaw height coordinate (0-1)"),
            ("face_jaw_x", "Jaw X (Side-to-Side)", "Jaw side-to-side coordinate (-1 to 1)"),
            ("face_eye_l_look_x", "Left Eye Look X", "Left eye gaze look direction X (-1 to 1)"),
            ("face_eye_l_look_y", "Left Eye Look Y", "Left eye gaze look direction Y (-1 to 1)"),
            ("face_eye_r_look_x", "Right Eye Look X", "Right eye gaze look direction X (-1 to 1)"),
            ("face_eye_r_look_y", "Right Eye Look Y", "Right eye gaze look direction Y (-1 to 1)"),
            ("face_mouth_smile", "Mouth Smile/Frown", "Mouth smile/frown direction (-1 to 1)"),
            ("face_brow_inner_raise", "Inner Eyebrow Raise", "Inner eyebrows raise (0-1)"),
            ("face_nose_sneer", "Nose Sneer/Wrinkle", "Nose sneer/wrinkle expression (0-1)"),
        ]
    else:
        # Hands
        prefix = "hand_l_" if self.source_type == 'LEFT_HAND' else "hand_r_"
        name_prefix = "Left Hand " if self.source_type == 'LEFT_HAND' else "Right Hand "
        items = [
            (prefix + "present", name_prefix + "Present", "1.0 if hand is in frame, 0.0 otherwise"),
            (prefix + "x", name_prefix + "Wrist X", "Wrist X coordinate in camera space"),
            (prefix + "y", name_prefix + "Wrist Y", "Wrist Y (depth) coordinate in camera space"),
            (prefix + "z", name_prefix + "Wrist Z", "Wrist Z coordinate in camera space"),
            (prefix + "thumb_curl", name_prefix + "Thumb Curl", "Curl value of the thumb (0-1)"),
            (prefix + "index_curl", name_prefix + "Index Finger Curl", "Curl value of the index finger (0-1)"),
            (prefix + "middle_curl", name_prefix + "Middle Finger Curl", "Curl value of the middle finger (0-1)"),
            (prefix + "ring_curl", name_prefix + "Ring Finger Curl", "Curl value of the ring finger (0-1)"),
            (prefix + "pinky_curl", name_prefix + "Pinky Finger Curl", "Curl value of the pinky finger (0-1)"),
            (prefix + "yaw", name_prefix + "Palm Yaw", "Palm orientation yaw angle in radians"),
            (prefix + "pitch", name_prefix + "Palm Pitch", "Palm orientation pitch angle in radians"),
            (prefix + "roll", name_prefix + "Palm Roll", "Palm orientation roll angle in radians"),
            (prefix + "gesture_fist", name_prefix + "Gesture: Fist", "1.0 if hand is in a fist, 0.0 otherwise"),
            (prefix + "gesture_five", name_prefix + "Gesture: Open Hand", "1.0 if hand is open, 0.0 otherwise"),
            (prefix + "gesture_peace", name_prefix + "Gesture: Peace", "1.0 if hand is in a peace sign, 0.0 otherwise"),
            (prefix + "gesture_thumbs_up", name_prefix + "Gesture: Thumbs Up", "1.0 if hand is in a thumbs up sign, 0.0 otherwise"),
            (prefix + "gesture_ok", name_prefix + "Gesture: OK Sign", "1.0 if hand is in an OK sign, 0.0 otherwise"),
        ]
    return items

def update_source_type(self, context):
    """Callback when source_type changes. Resets source_prop if invalid in new items list."""
    items = get_source_props_callback(self, context)
    if items:
        valid_keys = {item[0] for item in items}
        if self.source_prop not in valid_keys:
            self.source_prop = items[0][0]

class MediaPipeMappingItem(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty(name="Name", default="New Mapping")
    active: bpy.props.BoolProperty(name="Active", default=True)
    
    # Source Setup
    source_type: bpy.props.EnumProperty(
        name="Source Type",
        items=[
            ('FACE', 'Face Tracking', 'Tracking features of the face'),
            ('LEFT_HAND', 'Left Hand', 'Tracking features of the left hand'),
            ('RIGHT_HAND', 'Right Hand', 'Tracking features of the right hand'),
        ],
        default='FACE',
        update=update_source_type
    )
    
    # Source property will be populated dynamically in the UI
    source_prop: bpy.props.EnumProperty(
        name="Source Feature",
        items=get_source_props_callback
    )
    
    # Target Setup
    target_type: bpy.props.EnumProperty(
        name="Target Type",
        items=[
            ('OBJECT', 'Object Transform', 'Map value to Object Location, Rotation or Scale'),
            ('SHAPE_KEY', 'Shape Key', 'Map value to a mesh Shape Key value'),
            ('MODIFIER', 'Modifier Property', 'Map value to a modifier parameter'),
            ('GEOMETRY_NODE', 'Geometry Nodes Input', 'Map value to a Geometry Nodes modifier input'),
            ('BONE', 'Bone Transform', 'Map value to Pose Bone transforms'),
            ('CUSTOM', 'Custom Python Path', 'Map value to a custom bpy data path'),
        ],
        default='OBJECT'
    )
    
    target_object: bpy.props.PointerProperty(
        name="Target Object",
        type=bpy.types.Object
    )
    
    target_modifier: bpy.props.EnumProperty(
        name="Modifier",
        items=get_modifiers_callback
    )
    
    target_modifier_prop: bpy.props.EnumProperty(
        name="Property",
        items=get_modifier_props_callback
    )
    
    target_shape_key: bpy.props.EnumProperty(
        name="Shape Key",
        items=get_shape_keys_callback
    )
    
    target_gn_input: bpy.props.EnumProperty(
        name="Node Input",
        items=get_gn_inputs_callback
    )
    
    target_bone: bpy.props.EnumProperty(
        name="Pose Bone",
        items=get_bones_callback
    )
    
    target_transform: bpy.props.EnumProperty(
        name="Transform",
        items=[
            ('LOC_X', 'Location X', 'Location X coordinate'),
            ('LOC_Y', 'Location Y', 'Location Y coordinate'),
            ('LOC_Z', 'Location Z', 'Location Z coordinate'),
            ('ROT_X', 'Rotation X (Euler)', 'Rotation Euler X (Radians)'),
            ('ROT_Y', 'Rotation Y (Euler)', 'Rotation Euler Y (Radians)'),
            ('ROT_Z', 'Rotation Z (Euler)', 'Rotation Euler Z (Radians)'),
            ('SCALE_X', 'Scale X', 'Scale X coordinate'),
            ('SCALE_Y', 'Scale Y', 'Scale Y coordinate'),
            ('SCALE_Z', 'Scale Z', 'Scale Z coordinate'),
        ],
        default='LOC_X'
    )
    
    target_custom_path: bpy.props.StringProperty(
        name="Custom Path",
        description="A Python data path starting from bpy.data. E.g. scenes['Scene'].camera.lens",
        default=""
    )
    
    # Mapping Math
    src_min: bpy.props.FloatProperty(name="Source Min", default=0.0)
    src_max: bpy.props.FloatProperty(name="Source Max", default=1.0)
    dst_min: bpy.props.FloatProperty(name="Target Min", default=0.0)
    dst_max: bpy.props.FloatProperty(name="Target Max", default=1.0)
    
    clamp: bpy.props.BoolProperty(name="Clamp Output", default=True, description="Clamp the output value to Target Min/Max")
    invert: bpy.props.BoolProperty(name="Invert Mapping", default=False, description="Invert the source value calculation")


# Track which mapping has already printed an error to avoid console spamming
errored_mappings = set()

def apply_mappings(context, settings):
    """Loop through all active mappings, calculate output, and apply to Blender properties."""
    
    # Fetch a thread-safe copy of tracking features
    with tracking_state.lock:
        features = tracking_state.features.copy()
        
    for mapping in settings.mappings:
        if not mapping.active:
            continue
            
        # Get source value
        src_prop = mapping.source_prop
        if src_prop not in features:
            continue
            
        val = features[src_prop]
        
        # Calculate raw mapped value
        src_min = mapping.src_min
        src_max = mapping.src_max
        dst_min = mapping.dst_min
        dst_max = mapping.dst_max
        
        # Invert source value if requested
        if mapping.invert:
            val = (src_max + src_min) - val
            
        # Linear map
        if src_max != src_min:
            t = (val - src_min) / (src_max - src_min)
        else:
            t = 0.0
            
        if mapping.clamp:
            t = max(0.0, min(1.0, t))
            
        mapped_val = dst_min + t * (dst_max - dst_min)
        
        # Apply to target
        obj = mapping.target_object
        ttype = mapping.target_type
        
        try:
            if ttype == 'OBJECT':
                if not obj:
                    continue
                tf = mapping.target_transform
                if tf == 'LOC_X': obj.location.x = mapped_val
                elif tf == 'LOC_Y': obj.location.y = mapped_val
                elif tf == 'LOC_Z': obj.location.z = mapped_val
                elif tf == 'ROT_X': obj.rotation_euler.x = mapped_val
                elif tf == 'ROT_Y': obj.rotation_euler.y = mapped_val
                elif tf == 'ROT_Z': obj.rotation_euler.z = mapped_val
                elif tf == 'SCALE_X': obj.scale.x = mapped_val
                elif tf == 'SCALE_Y': obj.scale.y = mapped_val
                elif tf == 'SCALE_Z': obj.scale.z = mapped_val
                
            elif ttype == 'SHAPE_KEY':
                if not obj or not obj.data or not hasattr(obj.data, "shape_keys") or not obj.data.shape_keys:
                    continue
                kb_name = mapping.target_shape_key
                kb = obj.data.shape_keys.key_blocks.get(kb_name)
                if kb:
                    kb.value = mapped_val
                    
            elif ttype == 'MODIFIER':
                if not obj:
                    continue
                mod_name = mapping.target_modifier
                prop_name = mapping.target_modifier_prop
                mod = obj.modifiers.get(mod_name)
                if mod and hasattr(mod, prop_name):
                    setattr(mod, prop_name, mapped_val)
                    
            elif ttype == 'GEOMETRY_NODE':
                if not obj:
                    continue
                mod_name = mapping.target_modifier
                socket_name = mapping.target_gn_input
                mod = obj.modifiers.get(mod_name)
                if mod and mod.type == 'NODES' and mod.node_group:
                    # Find matching input socket identifier
                    found = False
                    # Blender 4.0+ API
                    if hasattr(mod.node_group, "interface"):
                        for item in mod.node_group.interface.items:
                            if item.item_type == 'SOCKET' and item.in_out == 'INPUT' and item.name == socket_name:
                                mod[item.identifier] = mapped_val
                                found = True
                                break
                    # Blender 3.X fallback
                    if not found:
                        for inp in mod.node_group.inputs:
                            if inp.name == socket_name:
                                mod[inp.identifier] = mapped_val
                                found = True
                                break
                    # Direct index fallback
                    if not found:
                        try:
                            mod[socket_name] = mapped_val
                        except KeyError:
                            pass
                            
            elif ttype == 'BONE':
                if not obj or obj.type != 'ARMATURE':
                    continue
                bone_name = mapping.target_bone
                pose_bone = obj.pose.bones.get(bone_name)
                if pose_bone:
                    tf = mapping.target_transform
                    if tf == 'LOC_X': pose_bone.location.x = mapped_val
                    elif tf == 'LOC_Y': pose_bone.location.y = mapped_val
                    elif tf == 'LOC_Z': pose_bone.location.z = mapped_val
                    elif tf == 'SCALE_X': pose_bone.scale.x = mapped_val
                    elif tf == 'SCALE_Y': pose_bone.scale.y = mapped_val
                    elif tf == 'SCALE_Z': pose_bone.scale.z = mapped_val
                    elif tf.startswith('ROT_'):
                        if pose_bone.rotation_mode == 'QUATERNION':
                            euler = pose_bone.rotation_quaternion.to_euler()
                            if tf == 'ROT_X': euler.x = mapped_val
                            elif tf == 'ROT_Y': euler.y = mapped_val
                            elif tf == 'ROT_Z': euler.z = mapped_val
                            pose_bone.rotation_quaternion = euler.to_quaternion()
                        elif pose_bone.rotation_mode == 'AXIS_ANGLE':
                            axis_angle = list(pose_bone.rotation_axis_angle)
                            # Rotation axis angle is (angle, x, y, z)
                            # Difficult to map directly, so convert to euler first
                            # or warn, but let's fall back to euler:
                            import mathutils
                            q = mathutils.Quaternion(axis_angle[1:], axis_angle[0])
                            euler = q.to_euler()
                            if tf == 'ROT_X': euler.x = mapped_val
                            elif tf == 'ROT_Y': euler.y = mapped_val
                            elif tf == 'ROT_Z': euler.z = mapped_val
                            q_new = euler.to_quaternion()
                            pose_bone.rotation_axis_angle = (q_new.angle, q_new.axis.x, q_new.axis.y, q_new.axis.z)
                        else: # Euler rotation mode
                            if tf == 'ROT_X': pose_bone.rotation_euler.x = mapped_val
                            elif tf == 'ROT_Y': pose_bone.rotation_euler.y = mapped_val
                            elif tf == 'ROT_Z': pose_bone.rotation_euler.z = mapped_val
                            
            elif ttype == 'CUSTOM':
                path = mapping.target_custom_path.strip()
                if path:
                    # Execute safe evaluation to set the property
                    # Format: objects['Cube'].location.x
                    if path.startswith('bpy.data.'):
                        full_path = path
                    else:
                        full_path = f"bpy.data.{path}"
                    
                    # Split into object and attribute
                    # e.g., bpy.data.scenes["Scene"].camera.lens -> target is bpy.data.scenes["Scene"].camera, attr is lens
                    # We can use rsplit('.', 1)
                    if '.' in full_path:
                        obj_path, attr = full_path.rsplit('.', 1)
                        # Evaluate target object
                        target = eval(obj_path)
                        # Set attribute
                        setattr(target, attr, mapped_val)
                    
            # If we reach here without exception, it was successful!
            if mapping.name in errored_mappings:
                print(f"Blender Mediapipe Control - Mapping '{mapping.name}' recovered (Success)")
                errored_mappings.remove(mapping.name)
                
        except Exception as e:
            if mapping.name not in errored_mappings:
                import traceback
                print(f"Blender Mediapipe Control - Mapping Error in '{mapping.name}':\n{traceback.format_exc()}")
                errored_mappings.add(mapping.name)


import re

def set_mapping_target(mapping, id_type, id_name, path_from_id, prop_identifier, prop_index):
    """Sets target fields on a MediaPipeMappingItem based on resolved ID block and path details."""
    import re
    if id_type == 'Object':
        obj = bpy.data.objects.get(id_name)
        if not obj:
            mapping.target_type = 'CUSTOM'
            mapping.target_custom_path = f"objects['{id_name}'].{path_from_id}.{prop_identifier}"
            if prop_index >= 0:
                mapping.target_custom_path += f"[{prop_index}]"
            return
            
        mapping.target_object = obj
        
        # Check if the path is empty (direct object property)
        if not path_from_id:
            mapping.target_type = 'OBJECT'
            tf = None
            if prop_identifier == 'location':
                tf = ['LOC_X', 'LOC_Y', 'LOC_Z'][prop_index] if 0 <= prop_index < 3 else 'LOC_X'
            elif prop_identifier == 'rotation_euler':
                tf = ['ROT_X', 'ROT_Y', 'ROT_Z'][prop_index] if 0 <= prop_index < 3 else 'ROT_X'
            elif prop_identifier == 'scale':
                tf = ['SCALE_X', 'SCALE_Y', 'SCALE_Z'][prop_index] if 0 <= prop_index < 3 else 'SCALE_X'
            
            if tf:
                mapping.target_transform = tf
            else:
                mapping.target_type = 'CUSTOM'
                mapping.target_custom_path = f"objects['{id_name}'].{prop_identifier}"
                if prop_index >= 0:
                    mapping.target_custom_path += f"[{prop_index}]"
                    
        # Check if it's a modifier
        elif path_from_id.startswith('modifiers['):
            parts = re.split(r'["\']', path_from_id)
            if len(parts) >= 2:
                mod_name = parts[1]
                mod = obj.modifiers.get(mod_name)
                
                # Check modifier type (fall back to MODIFIER if not found or not NODES)
                if mod and mod.type == 'NODES':
                    mapping.target_type = 'GEOMETRY_NODE'
                    mapping.target_modifier = mod_name
                    socket_name = prop_identifier
                    if mod.node_group:
                        if hasattr(mod.node_group, "interface"):
                            for item in mod.node_group.interface.items:
                                if item.item_type == 'SOCKET' and item.in_out == 'INPUT' and item.identifier == prop_identifier:
                                    socket_name = item.name
                                    break
                        else:
                            for inp in mod.node_group.inputs:
                                if inp.identifier == prop_identifier:
                                    socket_name = inp.name
                                    break
                    mapping.target_gn_input = socket_name
                else:
                    mapping.target_type = 'MODIFIER'
                    mapping.target_modifier = mod_name
                    mapping.target_modifier_prop = prop_identifier
            else:
                mapping.target_type = 'CUSTOM'
                mapping.target_custom_path = f"objects['{id_name}'].{path_from_id}.{prop_identifier}"
                if prop_index >= 0:
                    mapping.target_custom_path += f"[{prop_index}]"
                        
        # Check if it's a pose bone
        elif path_from_id.startswith('pose.bones['):
            parts = re.split(r'["\']', path_from_id)
            if len(parts) >= 2:
                bone_name = parts[1]
                mapping.target_type = 'BONE'
                mapping.target_bone = bone_name
                tf = None
                if prop_identifier == 'location':
                    tf = ['LOC_X', 'LOC_Y', 'LOC_Z'][prop_index] if 0 <= prop_index < 3 else 'LOC_X'
                elif prop_identifier in ('rotation_euler', 'rotation_quaternion', 'rotation_axis_angle'):
                    tf = ['ROT_X', 'ROT_Y', 'ROT_Z'][prop_index] if 0 <= prop_index < 3 else 'ROT_X'
                    if prop_identifier == 'rotation_quaternion' and prop_index >= 0:
                        tf = ['ROT_X', 'ROT_X', 'ROT_Y', 'ROT_Z'][prop_index] if 0 <= prop_index < 4 else 'ROT_X'
                elif prop_identifier == 'scale':
                    tf = ['SCALE_X', 'SCALE_Y', 'SCALE_Z'][prop_index] if 0 <= prop_index < 3 else 'SCALE_X'
                
                if tf:
                    mapping.target_transform = tf
                else:
                    mapping.target_type = 'CUSTOM'
                    mapping.target_custom_path = f"objects['{id_name}'].{path_from_id}.{prop_identifier}"
                    if prop_index >= 0:
                        mapping.target_custom_path += f"[{prop_index}]"
            else:
                mapping.target_type = 'CUSTOM'
                mapping.target_custom_path = f"objects['{id_name}'].{path_from_id}.{prop_identifier}"
                if prop_index >= 0:
                    mapping.target_custom_path += f"[{prop_index}]"
        else:
            mapping.target_type = 'CUSTOM'
            mapping.target_custom_path = f"objects['{id_name}'].{path_from_id}.{prop_identifier}"
            if prop_index >= 0:
                mapping.target_custom_path += f"[{prop_index}]"
                        
    elif id_type == 'Key':
        key_name = ""
        if path_from_id.startswith('key_blocks['):
            parts = re.split(r'["\']', path_from_id)
            if len(parts) >= 2:
                key_name = parts[1]
        
        target_obj = None
        for o in bpy.data.objects:
            if o.data and hasattr(o.data, "shape_keys") and o.data.shape_keys:
                if key_name in o.data.shape_keys.key_blocks:
                    target_obj = o
                    break
                    
        # Fall back to active object if it has shape keys
        if not target_obj:
            active_obj = bpy.context.active_object if hasattr(bpy.context, "active_object") else None
            if active_obj and active_obj.data and hasattr(active_obj.data, "shape_keys") and active_obj.data.shape_keys:
                target_obj = active_obj
                
        if key_name:
            mapping.target_type = 'SHAPE_KEY'
            if target_obj:
                mapping.target_object = target_obj
            mapping.target_shape_key = key_name
        else:
            mapping.target_type = 'CUSTOM'
            mapping.target_custom_path = f"shape_keys['{id_name}'].key_blocks['{key_name}'].value"
    else:
        coll_name = id_type.lower() + "s"
        if id_type == 'Material': coll_name = 'materials'
        elif id_type == 'Light': coll_name = 'lights'
        elif id_type == 'Camera': coll_name = 'cameras'
        elif id_type == 'World': coll_name = 'worlds'
        elif id_type == 'Scene': coll_name = 'scenes'
        
        mapping.target_type = 'CUSTOM'
        path_suffix = f".{path_from_id}" if path_from_id else ""
        prop_suffix = f".{prop_identifier}" if prop_identifier else ""
        index_suffix = f"[{prop_index}]" if prop_index >= 0 else ""
        mapping.target_custom_path = f"{coll_name}['{id_name}']{path_suffix}{prop_suffix}{index_suffix}"

def parse_and_set_clipboard_target(mapping, clipboard_text, active_obj_name):
    """Parses standard Blender copy data path text and assigns the target parameters."""
    clipboard_text = clipboard_text.strip()
    if not clipboard_text:
        return False, "Clipboard is empty"
        
    id_type = 'Object'
    id_name = active_obj_name
    path_from_id = ""
    prop_identifier = ""
    prop_index = -1
    
    if clipboard_text.startswith('bpy.data.'):
        rest = clipboard_text[9:] # strip 'bpy.data.'
        if '[' in rest:
            coll_part, name_and_remainder = rest.split('[', 1)
            coll_map = {
                'objects': 'Object',
                'materials': 'Material',
                'lights': 'Light',
                'cameras': 'Camera',
                'scenes': 'Scene',
                'worlds': 'World',
                'shape_keys': 'Key'
            }
            coll_singular = coll_part.rstrip('s')
            found_type = None
            for k, v in coll_map.items():
                if coll_part.startswith(k):
                    found_type = v
                    break
            if found_type:
                id_type = found_type
            else:
                id_type = coll_singular.capitalize()
                
            quote_char = name_and_remainder[0]
            if quote_char in ('"', "'"):
                name_part, remainder = name_and_remainder[1:].split(quote_char, 1)
                id_name = name_part
                if remainder.startswith(']'):
                    remainder = remainder[1:]
                if remainder.startswith('.'):
                    remainder = remainder[1:]
                remainder_path = remainder
            else:
                name_part, remainder = name_and_remainder.split(']', 1)
                id_name = name_part
                if remainder.startswith('.'):
                    remainder = remainder[1:]
                remainder_path = remainder
        else:
            return False, "Invalid bpy.data path format"
    else:
        if not active_obj_name:
            return False, "No active object to resolve relative path"
        remainder_path = clipboard_text
        
    index_match = re.search(r'\[(\d+)\]$', remainder_path)
    if index_match:
        prop_index = int(index_match.group(1))
        remainder_path = remainder_path[:index_match.start()]
        
    if '.' in remainder_path:
        path_from_id, prop_identifier = remainder_path.rsplit('.', 1)
    else:
        path_from_id = ""
        prop_identifier = remainder_path
        
    if 'shape_keys' in path_from_id:
        id_type = 'Key'
        if 'key_blocks[' in path_from_id:
            shape_key_parts = path_from_id.split('key_blocks[')
            if len(shape_key_parts) >= 2:
                key_part = shape_key_parts[1]
                quote_char = key_part[0]
                if quote_char in ('"', "'"):
                    key_name = key_part[1:].split(quote_char)[0]
                    path_from_id = f'key_blocks["{key_name}"]'
                    
    set_mapping_target(mapping, id_type, id_name, path_from_id, prop_identifier, prop_index)
    return True, f"Mapped target to {id_type} '{id_name}'"
