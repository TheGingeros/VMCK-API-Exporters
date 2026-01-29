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

# API
BASE_URL = "http://vmck.sic.cz:3000"
AUTH_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiIxMDYwZmY1NC00ZWI1LTQ1MGYtYjQwZi0wZmJkYThkYzJlMTYiLCJpYXQiOjE2Mzg5NTY3ODN9.9yL8H5ELPVLzP8J7hNVsk_JzIvbdDYxsua3DaQ54L3E"