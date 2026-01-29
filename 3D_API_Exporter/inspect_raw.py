# AI SLOP for upload verification, not official part of the semestral work

import requests
import json

BASE_URL = "http://vmck.sic.cz:3000"
AUTH_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiIxMDYwZmY1NC00ZWI1LTQ1MGYtYjQwZi0wZmJkYThkYzJlMTYiLCJpYXQiOjE2Mzg5NTY3ODN9.9yL8H5ELPVLzP8J7hNVsk_JzIvbdDYxsua3DaQ54L3E"

# ID vaší struktury
TARGET_ID = "ab6f4df3-31c3-426c-b056-ba0066154907" 

headers = {
    'Authorization': f'Bearer {AUTH_TOKEN}',
    'Accept': 'application/json'
}

def inspect_raw():
    print(f"--- RENTGENUJI STRUKTURU: {TARGET_ID} ---")
    try:
        response = requests.get(f"{BASE_URL}/structures/{TARGET_ID}", headers=headers)
        
        if response.status_code == 200:
            data = response.json()
            # Tady vypíšeme úplně všechno formátovaně
            print(json.dumps(data, indent=4, ensure_ascii=False))
        else:
            print(f"Chyba serveru: {response.status_code}")
            print(response.text)

    except Exception as e:
        print(f"Chyba: {e}")

if __name__ == "__main__":
    inspect_raw()