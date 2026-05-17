
import requests
import os
import argparse
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.getenv("STRAVA_CLIENT_ID")
CLIENT_SECRET = os.getenv("STRAVA_CLIENT_SECRET")
VERIFY_TOKEN = os.getenv("STRAVA_WEBHOOK_VERIFY_TOKEN", "your-verify-token")

API_URL = "https://www.strava.com/api/v3/push_subscriptions"

def delete_subscription(sub_id):
    print(f"Deleting subscription {sub_id}...")
    url = f"{API_URL}/{sub_id}?client_id={CLIENT_ID}&client_secret={CLIENT_SECRET}"
    resp = requests.delete(url)
    if resp.status_code == 204:
        print("✅ Subscription deleted successfully.")
    else:
        print(f"❌ Failed to delete: {resp.text}")

def create_subscription(callback_url):
    print(f"Creating subscription for {callback_url}...")
    params = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "callback_url": callback_url,
        "verify_token": VERIFY_TOKEN
    }
    resp = requests.post(API_URL, data=params)
    if resp.status_code == 201:
        print(f"✅ Subscription created! ID: {resp.json().get('id')}")
    else:
        print(f"❌ Failed to create: {resp.text}")
        print("Note: Strava will send a GET request to verify the URL immediately. Make sure the server is healthy.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Manage Strava Webhooks")
    parser.add_argument("--delete", type=int, help="ID of subscription to delete")
    parser.add_argument("--create", type=str, help="Full Callback URL to subscribe (e.g., https://.../webhook/strava)")
    
    args = parser.parse_args()
    
    if args.delete:
        delete_subscription(args.delete)
    elif args.create:
        create_subscription(args.create)
    else:
        print("Please specify --delete <ID> or --create <URL>")
