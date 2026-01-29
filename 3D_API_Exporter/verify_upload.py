# AI SLOP for upload verification, not official part of the semestral work

import requests
import json

BASE_URL = "http://vmck.sic.cz:3000"
AUTH_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiIxMDYwZmY1NC00ZWI1LTQ1MGYtYjQwZi0wZmJkYThkYzJlMTYiLCJpYXQiOjE2Mzg5NTY3ODN9.9yL8H5ELPVLzP8J7hNVsk_JzIvbdDYxsua3DaQ54L3E"

# ZDE VLOŽTE ID, KTERÉ VÁM VYPSAL BLENDER
TARGET_ID = "73ea1a0a-c9bf-4ee8-a5fd-fc9c7c35c203" 

headers = {
    'Authorization': f'Bearer {AUTH_TOKEN}',
    'Accept': 'application/json'
}

def check_specific_structure():
    print(f"--- Kontroluji ID: {TARGET_ID} ---")
    
    try:
        response = requests.get(f"{BASE_URL}/structures/{TARGET_ID}", headers=headers)
        
        if response.status_code == 200:
            data = response.json()
            
            print(f"\nJméno: {data.get('name')}")
            print(f"Město: {data.get('city')}")
            
            # --- BEZPEČNÉ HLEDÁNÍ MODELU ---
            model_info = data.get('model') # Zkusíme, jestli je přímo v rootu
            
            # Pokud není, zkusíme defaultObject, ale opatrně
            if not model_info:
                default_obj = data.get('defaultObject')
                if default_obj: # Důležitá kontrola, zda defaultObject existuje
                    model_info = default_obj.get('model')
            
            print("-" * 30)
            if model_info:
                print(f"✅ MODEL: NALEZEN")
                print(f"   Soubor: {model_info.get('filename')}")
                print(f"   ID: {model_info.get('id')}")
            else:
                print("❌ MODEL: NENÍ PŘIPOJEN")
                print("   (Struktura existuje, ale upload modelu selhal nebo neproběhl)")

            # --- VÝPIS TEXTUR ---
            textures = []
            if data.get('defaultObject'):
                textures = data['defaultObject'].get('textures', [])
            
            if textures:
                print(f"✅ TEXTURY: {len(textures)} souborů")
            else:
                print("ℹ️ TEXTURY: Žádné")

        elif response.status_code == 404:
            print("❌ Chyba 404: Toto ID neexistuje.")
        else:
            print(f"❌ Chyba serveru: {response.status_code}")
            print(response.text)

    except Exception as e:
        print(f"Chyba ve skriptu: {e}")

if __name__ == "__main__":
    check_specific_structure()