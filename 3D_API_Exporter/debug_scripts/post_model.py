import requests
import os

STRUCTURE_ID = "0603bb6c-5015-430d-9cdb-5769065b6b89"
FILE_PATH = "C:/Users/Oskar/test_monkey.glb" 
AUTH_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiIxMDYwZmY1NC00ZWI1LTQ1MGYtYjQwZi0wZmJkYThkYzJlMTYiLCJpYXQiOjE2Mzg5NTY3ODN9.9yL8H5ELPVLzP8J7hNVsk_JzIvbdDYxsua3DaQ54L3E"
url = f"http://vmck.sic.cz:3000/structures/{STRUCTURE_ID}/3Dobjects"
# url = f"https://webhook.site/96a5c4c6-ccf3-44b7-acec-09325a4bae1f/{STRUCTURE_ID}"
headers = {
    'Authorization': f'Bearer {AUTH_TOKEN}',
    'Accept': 'application/json'
}

payload_data = {
    'name': 'test_monkey',
    'format' : 'GLB'
}

if not os.path.exists(FILE_PATH):
    print(f"File not valid")
    exit()

try:
    with open(FILE_PATH, 'rb') as f:
        files_payload = {
            'model': ('test_monkey.glb', f, 'model/gltf-binary')
        }

        print("Sending POST")
        
        response = requests.post(
            url, 
            headers=headers, 
            data=payload_data, 
            files=files_payload,
            timeout=30
        )
        print(f"Status Code: {response.status_code}")
        print(f"Response Body: {response.text}")
        href = response.json().get("href")
        print(href)

except Exception as e:
    print(f"\nCRITICAL ERROR: {e}")