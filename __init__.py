bl_info = {
    "name": "MMDScale",
    "author": "RedialC",
    "version": (1, 0, 6),
    "blender": (2, 93, 0),
    "location": "Dope Sheet / Graph Editor / 3D View > N panel > MMDScale",
    "description": "Scale keyframes around a pivot while keeping originally-adjacent (i+1) pairs locked (后一=前一+1).",
    "category": "Animation",
}

import bpy
from bpy.types import Operator, Panel
from bpy.props import BoolProperty, FloatProperty

ADJ_TOL = 1e-6

# ----------------------------- Core -----------------------------

def _scale_key_time_x(kfp, scale, pivot):
    # Change x of key and its handles only
    for p in (kfp.handle_left, kfp.co, kfp.handle_right):
        p.x = (p.x - pivot) * scale + pivot

def _shift_key_time_x(kfp, dx):
    kfp.handle_left.x += dx
    kfp.co.x += dx
    kfp.handle_right.x += dx

def _process_action(action, scale, pivot):
    if not action:
        return 0, 0
    changed = 0
    pairs_fixed = 0
    for fcu in action.fcurves:
        pts = list(fcu.keyframe_points)
        if not pts:
            continue
        # Keep original order by original frame for adjacency check
        orig = sorted(((k.co.x, k) for k in pts), key=lambda t: (t[0], id(t[1])))

        # Step 1: scale around pivot
        for _, k in orig:
            _scale_key_time_x(k, scale, pivot)
        changed += len(orig)

        # Step 2: enforce originally-adjacent (i+1) pairs to still be 1 frame apart
        if len(orig) >= 2:
            for i in range(len(orig) - 1):
                f_prev_orig, k_prev = orig[i]
                f_next_orig, k_next = orig[i + 1]
                # Only if both original frames are integers and next==prev+1
                if abs(round(f_prev_orig) - f_prev_orig) < ADJ_TOL and abs(round(f_next_orig) - f_next_orig) < ADJ_TOL:
                    prev_i = int(round(f_prev_orig))
                    next_i = int(round(f_next_orig))
                    if next_i == prev_i + 1:
                        desired = k_prev.co.x + 1.0
                        dx = desired - k_next.co.x
                        if abs(dx) > ADJ_TOL:
                            _shift_key_time_x(k_next, dx)
                            pairs_fixed += 1
    return changed, pairs_fixed

def _process_object(obj, scale, pivot, include_shape_keys=True):
    total_s = 0
    total_l = 0
    # Object/bone action
    ad = getattr(obj, "animation_data", None)
    if ad and ad.action:
        s, l = _process_action(ad.action, scale, pivot)
        total_s += s; total_l += l
    # Shape Keys action
    if include_shape_keys:
        sk = getattr(getattr(obj, "data", None), "shape_keys", None)
        if sk and getattr(sk, "animation_data", None) and sk.animation_data.action:
            s, l = _process_action(sk.animation_data.action, scale, pivot)
            total_s += s; total_l += l
    return total_s, total_l

# ----------------------------- Operator -----------------------------

class MMDScale_OT_Run(Operator):
    bl_idname = "mmdscale.run"
    bl_label = "MMDScale: Scale Now"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        sc = context.scene
        scale = sc.mmdscale_scale
        pivot = sc.mmdscale_pivot
        include_shape_keys = sc.mmdscale_include_shape_keys
        only_selected = sc.mmdscale_only_selected

        if only_selected:
            targets = [o for o in context.selected_objects if o is not None]
        else:
            targets = [o for o in context.view_layer.objects if o.visible_get()]

        if not targets:
            self.report({'WARNING'}, "No objects to process (select at least one).")
            return {'CANCELLED'}

        total_s = total_l = 0
        for ob in targets:
            s, l = _process_object(ob, scale, pivot, include_shape_keys)
            total_s += s; total_l += l

        if sc.mmdscale_verbose_log:
            print("[MMDScale] Done. Keys scaled: %d, adjacent pairs re-locked: %d" % (total_s, total_l))
        self.report({'INFO'}, "Scaled %d keys, kept %d adjacent pairs." % (total_s, total_l))
        return {'FINISHED'}

# ----------------------------- UI Panels -----------------------------

class _MMDScale_PT_Base:
    bl_region_type = 'UI'
    bl_category = 'MMDScale'
    bl_label = 'MMDScale'

    def draw(self, context):
        sc = context.scene
        layout = self.layout
        col = layout.column(align=True)
        col.prop(sc, "mmdscale_scale")
        col.prop(sc, "mmdscale_pivot")
        col.prop(sc, "mmdscale_include_shape_keys")
        col.prop(sc, "mmdscale_only_selected")
        col.prop(sc, "mmdscale_verbose_log")
        layout.separator()
        layout.operator(MMDScale_OT_Run.bl_idname, icon='TIME')

class MMDScale_PT_Dopesheet(_MMDScale_PT_Base, Panel):
    bl_space_type = 'DOPESHEET_EDITOR'

class MMDScale_PT_Graph(_MMDScale_PT_Base, Panel):
    bl_space_type = 'GRAPH_EDITOR'

class MMDScale_PT_View3D(_MMDScale_PT_Base, Panel):
    bl_space_type = 'VIEW_3D'

# ----------------------------- Properties -----------------------------

def _add_scene_props():
    sc = bpy.types.Scene
    if not hasattr(sc, "mmdscale_scale"):
        sc.mmdscale_scale = FloatProperty(
            name="Scale",
            description="时间轴缩放倍数（X 轴） / Time scale factor (X)",
            default=2.0,
            min=0.0001,
            soft_max=10.0,
        )
    if not hasattr(sc, "mmdscale_pivot"):
        sc.mmdscale_pivot = FloatProperty(
            name="Pivot Frame",
            description="枢轴帧（围绕此帧缩放） / Pivot frame around which to scale",
            default=1.0,
            soft_min=-1e8,
            soft_max=1e8,
        )
    if not hasattr(sc, "mmdscale_include_shape_keys"):
        sc.mmdscale_include_shape_keys = BoolProperty(
            name="Include Shape Keys",
            description="同时处理形态键动画 / Also process Shape Keys animation",
            default=True,
        )
    if not hasattr(sc, "mmdscale_only_selected"):
        sc.mmdscale_only_selected = BoolProperty(
            name="Only Selected Objects",
            description="仅处理选中物体 / Only process selected objects",
            default=True,
        )
    if not hasattr(sc, "mmdscale_verbose_log"):
        sc.mmdscale_verbose_log = BoolProperty(
            name="Verbose Log",
            description="在控制台打印统计 / Print summary to console",
            default=False,
        )

def _remove_scene_props():
    sc = bpy.types.Scene
    for name in (
        "mmdscale_scale",
        "mmdscale_pivot",
        "mmdscale_include_shape_keys",
        "mmdscale_only_selected",
        "mmdscale_verbose_log",
    ):
        if hasattr(sc, name):
            delattr(sc, name)

# ----------------------------- Register -----------------------------

classes = (
    MMDScale_OT_Run,
    MMDScale_PT_Dopesheet,
    MMDScale_PT_Graph,
    MMDScale_PT_View3D,
)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    _add_scene_props()
    # Gentle migration: if scene pivot equals old default 0.0, set to 1.0
    try:
        scn = bpy.context.scene
        if abs(getattr(scn, "mmdscale_pivot", 1.0) - 0.0) < 1e-8:
            scn.mmdscale_pivot = 1.0
    except Exception:
        pass

def unregister():
    _remove_scene_props()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

if __name__ == "__main__":
    register()
