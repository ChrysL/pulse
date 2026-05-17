import os
import requests
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

CLIENT_ID = os.getenv("STRAVA_CLIENT_ID")
CLIENT_SECRET = os.getenv("STRAVA_CLIENT_SECRET")

if not CLIENT_ID or not CLIENT_SECRET:
    print("❌ Error: STRAVA_CLIENT_ID or STRAVA_CLIENT_SECRET not found in .env")
    exit(1)

print(f"Using Client ID: {CLIENT_ID}")

# 1. Generate Auth URL
# Strava requires the domain to match. usually 'localhost' or '127.0.0.1'
redirect_uri = "http://localhost/exchange_token" 
scope = "activity:read_all,read"

auth_url = (
    f"https://www.strava.com/oauth/authorize"
    f"?client_id={CLIENT_ID}"
    f"&response_type=code"
    f"&redirect_uri={redirect_uri}"
    f"&approval_prompt=force"
    f"&scope={scope}"
)

print("\n" + "="*60)
print("             STRAVA TOKEN GENERATOR")
print("="*60)

print("\n--- Step 1: Check Settings ---")
print("Ensure your Strava App 'Authorization Callback Domain' is set to: localhost")

print("\n--- Step 2: Authorize ---")
print("Open this URL in your browser:")
print(f"\n{auth_url}\n")

print("Instructions:")
print("1. Click the link above (or copy-paste it).")
print("2. Click 'Authorize' on the Strava page.")
print("3. You will be redirected to a page (it might say 'This site can't be reached' - that is NORMAL).")
print("4. Look at the URL in your browser's address bar.")
print("5. Find the 'code=' part (e.g., ...&code=a1b2c3d4...&...)")
print("6. Copy ONLY the code part.")

# 2. Get Code
code = input("\nPaste the Authorization Code here: ").strip()

# 3. Exchange for Token
print("\n--- Step 3: Exchanging Code for Token ---")
token_url = "https://www.strava.com/oauth/token"
payload = {
    'client_id': CLIENT_ID,
    'client_secret': CLIENT_SECRET,
    'code': code,
    'grant_type': 'authorization_code'
}

try:
    res = requests.post(token_url, data=payload)
    if res.status_code == 200:
        data = res.json()
        refresh_token = data['refresh_token']
        print("\n✅ SUCCESS! Here is your new Refresh Token:")
        print("-" * 40)
        print(refresh_token)
        print("-" * 40)
        print("\nI will now update your .env file automatically...")
        
        # Read .env
        with open('.env', 'r') as f:
            lines = f.readlines()
            
        # Write back with updated token
        with open('.env', 'w') as f:
            updated = False
            for line in lines:
                if line.startswith('STRAVA_REFRESH_TOKEN='):
                    f.write(f'STRAVA_REFRESH_TOKEN={refresh_token}\n')
                    updated = True
                else:
                    f.write(line)
            if not updated:
                f.write(f'\nSTRAVA_REFRESH_TOKEN={refresh_token}\n')
                
        print("✅ .env file updated!")
        print("You can now run the sync script.")
        
    else:
        print("\n❌ FAILED to exchange token.")
        print(f"Status: {res.status_code}")
        print(f"Response: {res.text}")
        
except Exception as e:
    print(f"Error: {e}")
