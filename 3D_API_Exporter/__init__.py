bl_info = {
    "name": "Věnná města českých královen Export",
    "author": "wladaosk",
    "version": (1, 0),
    "blender": (5, 0, 1),
    "location": "View3D > N Panel > VMCK Export",
    "description": "Creates a structure in the API and uploads selected 3D Objects to it",
    "category": "Import-Export",
}

import bpy
import requests
import json
import os
from contextlib import ExitStack 

# API
BASE_URL = "http://vmck.sic.cz:3000"
# BASE_URL = "https://webhook.site/96a5c4c6-ccf3-44b7-acec-09325a4bae1f"
AUTH_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiIxMDYwZmY1NC00ZWI1LTQ1MGYtYjQwZi0wZmJkYThkYzJlMTYiLCJpYXQiOjE2Mzg5NTY3ODN9.9yL8H5ELPVLzP8J7hNVsk_JzIvbdDYxsua3DaQ54L3E"

class VMCKExporter:
    """Class for handling all the export logic"""
    
    def __init__(self, operator, context):
        self.op = operator
        self.context = context
        self.props = context.scene.vmck_props
        # List of temp files for closing
        self.temp_files = []
        self.headers = {'Authorization': f'Bearer {AUTH_TOKEN}'}

    def report(self, type, message):
        """Helper function for logging in Blender"""
        self.op.report({type}, message)
        print(f"[{type}] {message}")

    def export_glb_model(self):
        """Exportes the scene into glb"""
        filename = "model_export.glb"
        filepath = os.path.join(bpy.app.tempdir, filename)
        
        try:
            bpy.ops.export_scene.gltf(
                filepath=filepath,
                export_format='GLB',
                use_selection=True,
                export_apply=True
            )
            self.temp_files.append(filepath)
            return filepath, filename
        except Exception as e:
            raise Exception(f"Export to GLB failed: {e}")

    def process_textures(self):
        """Prepares all the necessary textures for export and saves them"""
        # List of tuples (path, type)
        texture_data = []
        
        # Gathering materials
        materials = set()
        for obj in self.context.selected_objects:
            if obj.type == 'MESH':
                for slot in obj.material_slots:
                    if slot.material: materials.add(slot.material)
        
        # Mapping Blender -> API
        tex_map = {
            'Base Color': 'basecolor', 'Normal': 'normal',
            'Roughness': 'roughness', 'Metallic': 'metallic'
        }

        self.report('INFO', f"Processing textures from {len(materials)} materials...")

        for mat in materials:
            if not mat.use_nodes: continue
            nodes = mat.node_tree.nodes
            principled = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if not principled: continue

            for socket_name, api_type in tex_map.items():
                socket = principled.inputs.get(socket_name)
                if socket and socket.is_linked:
                    node = socket.links[0].from_node
                    if node.type == 'TEX_IMAGE' and node.image:
                        path = self._save_image(node.image, api_type)
                        if path:
                            texture_data.append((path, api_type))
                            self.temp_files.append(path)
        
        return texture_data

    def _save_image(self, image, prefix):
        """Method for saving one image"""
        clean_name = image.name.split('.')[0].replace(" ", "_")
        filename = f"{prefix}_{clean_name}.png"
        filepath = os.path.join(bpy.app.tempdir, filename)
        
        try:
            original = image.filepath_raw
            image.file_format = 'PNG'
            image.save_render(filepath)
            image.filepath_raw = original
            return filepath
        except Exception as e:
            print(f"Error saving texture {image.name}: {e}")
            return None

    def create_structure_record(self):
        """Creates record of structure for API"""
        url = f"{BASE_URL}/structures"
        loc_data = {
            "lat": self.props.geo_lat,
            "lan": self.props.geo_lat, 
            "lon": self.props.geo_lon, 
            "alt": self.props.geo_alt
        }
        payload = {
            "public": False, 
            "city": self.props.struct_city,
            "name": self.props.struct_name, 
            "description": self.props.struct_desc,
            
            "location": json.dumps(loc_data), 
            
            "properties": json.dumps([]) 
        }
        
        self.report('INFO', "Sending metadata...")
        resp = requests.post(url, headers=self.headers, json=payload)
        
        if resp.status_code in [200, 201]:
            struct_id = resp.json().get('id')
            print(f"Structure ID: {struct_id}")
            return struct_id
        else:
            raise Exception(f"API Error (Structure): {resp.text}")
        # fake_id = "DEBUG-ID-123"
        # return fake_id

    def upload_model_only(self, struct_id, glb_path, glb_name):
        """Uploads ONLY the GLB model and returns the new Object ID"""
        url = f"{BASE_URL}/structures/{struct_id}/3Dobjects"
        
        form_data = {
            'name': self.props.struct_name,
            'format': 'GLB'
        }

        self.report('INFO', f"Uploading to {struct_id}")

        with open(glb_path, 'rb') as f_glb:
            files_payload = {'model': (glb_name, f_glb, 'model/gltf-binary')}
            
            req_headers = self.headers.copy()
            if 'Content-Type' in req_headers: del req_headers['Content-Type']
            
            resp = requests.post(url, headers=req_headers, data=form_data, files=files_payload, timeout=60)
            
            if resp.status_code in [200, 201]:
                data = resp.json()
                obj_id = data.get('id')
                self.report('INFO', f"Model Uploaded! Object ID: {obj_id}")
                return obj_id
            else:
                raise Exception(f"Model Upload Error ({resp.status_code}): {resp.text}")
            
    def upload_textures_sequentially(self, object_id, texture_data_list):
        """
        Uploads textures one by one.
        texture_data_list: list of tuples (filepath, texture_type)
        """
        if not texture_data_list:
            return

        url = f"{BASE_URL}/3Dobjects/{object_id}/textures"
        self.report('INFO', f"Uploading {len(texture_data_list)} textures...")

        count = 0
        for t_path, t_type in texture_data_list:
            t_name = os.path.basename(t_path)
            
            if not os.path.exists(t_path): continue

            with open(t_path, 'rb') as f_tex:
                files_payload = {
                    'texture': (t_name, f_tex, 'image/png'),
                    'textureType': (None, t_type)
                }
                req_headers = self.headers.copy()
                if 'Content-Type' in req_headers: del req_headers['Content-Type']

                try:
                    resp = requests.post(
                        url, 
                        headers=req_headers, 
                        files=files_payload, 
                        timeout=30
                    )
                    
                    if resp.status_code in [200, 201]:
                        count += 1
                        print(f"Texture {t_name} ({t_type}) uploaded.")
                    else:
                        print(f"Failed {t_name}: {resp.status_code} - {resp.text}")
                        
                except Exception as e:
                    print(f"Error uploading {t_name}: {e}")
        
        self.report('INFO', f"Uploaded {count}/{len(texture_data_list)} textures.")
    
    def cleanup(self):
        """Deletes temp files"""
        for path in self.temp_files:
            try:
                os.remove(path)
            except:
                pass

class WM_OT_UploadBulk(bpy.types.Operator):
    bl_idname = "wm.upload_bulk"
    bl_label = "Upload Structure"
    bl_description = "exportes and posts everthing to the server"

    def execute(self, context):
        props = context.scene.vmck_props
        exporter = VMCKExporter(self, context)
        
        try:
            struct_id = None
            if props.mode == 'NEW':
                if not props.struct_name.strip():
                    self.report({'ERROR'}, "Name is required!")
                    return {'CANCELLED'}

                struct_id = exporter.create_structure_record()
                if struct_id:
                    props.structure_id = struct_id
                    props.mode = 'APPEND'
                    self.report({'INFO'}, f"Linked to Structure: {struct_id}")
            else: 
                if not props.structure_id.strip():
                    self.report({'ERROR'}, "Missing Structure ID!")
                    return {'CANCELLED'}
                struct_id = props.structure_id

            if struct_id:
                # Export files
                glb_path, glb_name = exporter.export_glb_model()
                tex_data = exporter.process_textures()
                
                # Upload model
                object_id = exporter.upload_model_only(struct_id, glb_path, glb_name)
                
                # Upload textures
                if object_id and tex_data:
                    exporter.upload_textures_sequentially(object_id, tex_data)

        except Exception as e:
            self.report({'ERROR'}, str(e))
            import traceback
            traceback.print_exc()
            return {'CANCELLED'}
        finally:
            exporter.cleanup()

        return {'FINISHED'}
    
class VMCKProperties(bpy.types.PropertyGroup):
    struct_name: bpy.props.StringProperty(name="Name", default="", description="required") # type: ignore
    struct_desc: bpy.props.StringProperty(name="Description", default="") # type: ignore
    struct_city: bpy.props.StringProperty(name="City", default="") # type: ignore
    geo_lat: bpy.props.FloatProperty(name="Lat", default=50.209, min=-90.0, max=90.0) # type: ignore
    geo_lon: bpy.props.FloatProperty(name="Lon", default=15.832, min=-180.0, max=180.0) # type: ignore
    geo_alt: bpy.props.FloatProperty(name="Alt", default=235.0, description="Altitude (m.n.m)") # type: ignore
    structure_id: bpy.props.StringProperty(name="Structure ID", description="If filled, uploads to existing structure",default="") # type: ignore
    mode: bpy.props.EnumProperty(name="Mode",items=[('NEW', "Create New Structure", "Creates a new building record"),('APPEND', "Add/Update to Existing", "Uploads model to existing Structure ID"),],default='NEW') # type: ignore
class VIEW3D_PT_VmckPanel(bpy.types.Panel):
    bl_label = "VMCK Export"
    bl_idname = "VIEW3D_PT_vmck_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'VMCK Export'

    def draw(self, context):
        layout = self.layout
        props = context.scene.vmck_props
        
        layout.prop(props, "mode", expand=True)
        layout.separator()

        if props.mode == 'NEW':
            box_main = layout.box()
            box_main.label(text="Structure info:", icon='INFO')
            box_main.prop(props, "struct_city")
            box_main.prop(props, "struct_name")
            box_main.prop(props, "struct_desc")
        
            layout.separator()

            box_geo = layout.box()
            box_geo.label(text="Location (GPS):", icon='WORLD')

            col = box_geo.column(align=True)
            row1 = col.row(align=True)
            row1.prop(props, "geo_lat")
            row1.prop(props, "geo_lon")
            
            row2 = col.row(align=True)
            row2.prop(props, "geo_alt")
        else:
            box = layout.box()
            box.label(text="Existing Structure:", icon='LINKED')
            box.prop(props, "structure_id")
            
            if not props.structure_id:
                box.label(text="Paste ID here or upload as New first", icon='ERROR')


        layout.separator()
        btn_text = "Create & Upload" if props.mode == 'NEW' else "Upload Model"
        layout.operator("wm.upload_bulk", text=btn_text, icon='EXPORT')

classes = (VMCKProperties, WM_OT_UploadBulk, VIEW3D_PT_VmckPanel)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.vmck_props = bpy.props.PointerProperty(type=VMCKProperties)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.vmck_props

if __name__ == "__main__":
    register()