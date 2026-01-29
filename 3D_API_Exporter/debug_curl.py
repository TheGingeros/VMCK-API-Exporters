import subprocess
import requests
import json
import os

# --- NASTAVENÍ ---
# Cesta k vašemu GLB souboru (UPRAVTE!)
FILE_PATH = r"C:\Users\Oskar\test_monkey.glb" 

# Server info
BASE_URL = "http://vmck.sic.cz:3000"
AUTH_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiIxMDYwZmY1NC00ZWI1LTQ1MGYtYjQwZi0wZmJkYThkYzJlMTYiLCJpYXQiOjE2Mzg5NTY3ODN9.9yL8H5ELPVLzP8J7hNVsk_JzIvbdDYxsua3DaQ54L3E"
HEADERS = {'Authorization': f'Bearer {AUTH_TOKEN}'}

def run_debug():
    if not os.path.exists(FILE_PATH):
        print(f"❌ CHYBA: Soubor {FILE_PATH} neexistuje! Upravte cestu ve skriptu.")
        return

    print("1. Vytvářím prázdnou strukturu pro test...")
    # Vytvoříme novou strukturu, ať testujeme na čistém stole
    struct_payload = {
        "public": False,
        "city": "DebugCity",
        "name": "Debug Monkey",
        "description": "CURL Test",
        "location": json.dumps({"lat": 50.0, "lan": 50.0, "lon": 15.0, "alt": 200}),
        "properties": json.dumps([])
    }
    
    try:
        resp = requests.post(f"{BASE_URL}/structures", headers=HEADERS, json=struct_payload)
        if resp.status_code not in [200, 201]:
            print(f"❌ Chyba vytváření struktury: {resp.text}")
            return
        
        struct_id = resp.json().get('id')
        print(f"✅ Struktura vytvořena. ID: {struct_id}")
    except Exception as e:
        print(f"❌ Chyba spojení: {e}")
        return

    print("\n2. Spouštím cURL upload (obcházím Python requests)...")
    # Sestavíme příkaz pro systémový cURL
    # -F znamená "Form data" (multipart)
    curl_cmd = [
        "curl",
        "-X", "POST",
        f"{BASE_URL}/structures/{struct_id}/3Dobjects",
        "-H", f"Authorization: Bearer {AUTH_TOKEN}",
        "-F", "name=MonkeyTest",
        "-F", "properties={}",
        "-F", f"model=@{FILE_PATH}"  # Zavináč říká cURLu "načti tento soubor"
    ]
    
    print(f"Příkaz: {' '.join(curl_cmd)}")
    
    try:
        # Spustíme příkaz v příkazové řádce Windows
        result = subprocess.run(curl_cmd, capture_output=True, text=True)
        
        print(f"\n--- VÝSTUP Z CURL ---")
        print(f"Návratový kód: {result.returncode}")
        print(f"Odpověď serveru: {result.stdout}")
        print(f"Chyby (pokud jsou): {result.stderr}")
        print("---------------------")
        
    except FileNotFoundError:
        print("❌ Chyba: Nemáte nainstalovaný 'curl'. (Na Windows 10/11 je standardně).")
        return

    print("\n3. Ověřuji výsledek...")
    verify_resp = requests.get(f"{BASE_URL}/structures/{struct_id}", headers=HEADERS)
    data = verify_resp.json()
    
    model_info = data.get('model')
    if not model_info and 'defaultObject' in data:
         model_info = data['defaultObject'].get('model')

    if model_info:
        print(f"🎉 ÚSPĚCH! Model byl nahrán přes cURL.")
        print(f"Filename: {model_info.get('filename')}")
        print("ZÁVĚR: Chyba je v Python knihovně 'requests', server je v pořádku.")
    else:
        print(f"💀 NEÚSPĚCH. Ani cURL to nedokázal.")
        print("ZÁVĚR: Chyba je na straně SERVERU (validace, limity, práva).")

if __name__ == "__main__":
    run_debug()