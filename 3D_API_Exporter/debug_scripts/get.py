import requests

url = "http://vmck.sic.cz:3000/structures/4b4eeb38-ff44-4bce-8839-cbfb05bde211"

headers = {
  'Authorization': 'Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiIxMDYwZmY1NC00ZWI1LTQ1MGYtYjQwZi0wZmJkYThkYzJlMTYiLCJpYXQiOjE2Mzg5NTY3ODN9.9yL8H5ELPVLzP8J7hNVsk_JzIvbdDYxsua3DaQ54L3E',
  'Accept': 'application/json',
  'Content-Type': 'text/plain'
}

response = requests.request("GET", url, headers=headers)

print(response.text)