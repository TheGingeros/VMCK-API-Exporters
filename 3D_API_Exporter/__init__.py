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
AUTH_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiIxMDYwZmY1NC00ZWI1LTQ1MGYtYjQwZi0wZmJkYThkYzJlMTYiLCJpYXQiOjE2Mzg5NTY3ODN9.9yL8H5ELPVLzP8J7hNVsk_JzIvbdDYxsua3DaQ54L3E"


class VMCKExporter:
    """Class for handling all the export logic"""
    
    def __init__(self, operator, context):
        self.op = operator
        self.context = context
        self.props = context.scene.vmck_props
        # List of temp files for closing
        self.temp_files = []
        self.headers = {'Authorization': f'Bearer {AUTH_TOKEN}', 'Accept': 'application/json'}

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
        texture_paths = []
        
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
            
            # Find Principled BSDF
            nodes = mat.node_tree.nodes
            principled = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if not principled: continue

            for socket_name, api_type in tex_map.items():
                socket = principled.inputs.get(socket_name)
                if socket and socket.is_linked:
                    node = socket.links[0].from_node
                    if node.type == 'TEX_IMAGE' and node.image:
                        # Saving
                        path = self._save_image(node.image, api_type)
                        if path:
                            texture_paths.append(path)
                            self.temp_files.append(path)
        
        return texture_paths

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

    def upload_bulk_data(self, struct_id, glb_path, glb_name, texture_paths):
        """Bulk upload of model and its textures"""
        url = f"{BASE_URL}/structures/{struct_id}/3Dobjects"
        
        # Using ExistStack for opening multiple files and closing them, AI was used here for the advice
        with ExitStack() as stack:
            multipart_payload = []
            multipart_payload.append(('name', (None, self.props.struct_name)))
            multipart_payload.append(('properties', (None, '[]')))
            # 1. Add model
            try:
                f_glb = stack.enter_context(open(glb_path, 'rb'))
                multipart_payload.append(('model', (glb_name, f_glb, 'model/gltf-binary')))
                print(f"Adding model: {glb_name} ({os.path.getsize(glb_path)} bytes)")
            except Exception as e:
                print(f"ERROR while reading GLB: {e}")
                raise e
            
            # 2. Add textures
            for t_path in texture_paths:
                f_tex = stack.enter_context(open(t_path, 'rb'))
                t_name = os.path.basename(t_path)
                multipart_payload.append(('textures', (t_name, f_tex, 'image/png')))
                print(f"Adding textures: {t_name}")
            # 3. POST
            self.report('INFO', f"Uploading via Multipart...")
            
            try:
                resp = requests.post(url, headers=self.headers, files=multipart_payload)
                
                print(f"Status Code: {resp.status_code}")
                print(f"Response Body: {resp.text}")
                
                if resp.status_code in [200, 201]:
                    self.report('INFO', "Successfully completed!")
                else:
                    raise Exception(f"Upload failed ({resp.status_code}): {resp.text}")
                    
            except Exception as e:
                print(f"CRITICAL ERROR during request: {e}")
                raise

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

        # Check if something is selected
        if not context.selected_objects:
            self.report({'ERROR'}, "Nothing selected!")
            return {'CANCELLED'}
        if not props.struct_name.strip():
            self.report({'ERROR'}, "Name missing!")
            return {'CANCELLED'}

        # Lets init our exporter
        exporter = VMCKExporter(self, context)

        try:
            # Export model
            glb_path, glb_name = exporter.export_glb_model()
            
            #  Export textures
            tex_paths = exporter.process_textures()
            
            # API Structure
            struct_id = exporter.create_structure_record()

            # API upload data
            if struct_id:
                exporter.upload_bulk_data(struct_id, glb_path, glb_name, tex_paths)
                self.report({'INFO'}, f"{struct_id}")

        except Exception as e:
            self.report({'ERROR'}, str(e))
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

class VIEW3D_PT_VmckPanel(bpy.types.Panel):
    bl_label = "VMCK Export"
    bl_idname = "VIEW3D_PT_vmck_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'VMCK Export'

    def draw(self, context):
        layout = self.layout
        props = context.scene.vmck_props
        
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


        layout.separator()
        layout.operator("wm.upload_bulk", icon='EXPORT')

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