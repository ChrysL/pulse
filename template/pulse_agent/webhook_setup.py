#!/usr/bin/env python3
"""
Strava Webhook Subscription Setup Script

This script creates/manages a webhook subscription with Strava API.
Run this AFTER deploying the webhook endpoints to Cloud Run.

Usage:
    # Create subscription
    python -m pulse_agent.webhook_setup

    # Delete subscription  
    python -m pulse_agent.webhook_setup --delete

    # View current subscription
    python -m pulse_agent.webhook_setup --view
"""

import os
import sys
import requests
import secrets
from dotenv import load_dotenv

load_dotenv()

# Configuration
STRAVA_CLIENT_ID = os.getenv("STRAVA_CLIENT_ID")
STRAVA_CLIENT_SECRET = os.getenv("STRAVA_CLIENT_SECRET")
CALLBACK_URL = os.getenv("CALLBACK_URL", "https://YOUR-CLOUD-RUN-URL.a.run.app/webhook/strava")

def generate_verify_token():
    """Generate a random verification token"""
    return secrets.token_urlsafe(32)

def create_subscription():
    """Create a new webhook subscription with Strava"""
    verify_token = generate_verify_token()
    
    print(f"Creating webhook subscription...")
    print(f"Callback URL: {CALLBACK_URL}")
    print(f"Verify Token: {verify_token}")
    print()
    
    # Create subscription
    response = requests.post(
        "https://www.strava.com/api/v3/push_subscriptions",
        data={
            "client_id": STRAVA_CLIENT_ID,
            "client_secret": STRAVA_CLIENT_SECRET,
            "callback_url": CALLBACK_URL,
            "verify_token": verify_token
        }
    )
    
    if response.status_code == 201:
        data = response.json()
        subscription_id = data.get("id")
        
        print("✅ Webhook subscription created successfully!")
        print(f"Subscription ID: {subscription_id}")
        print()
        print("🔧 IMPORTANT: Add these to your Cloud Run environment variables:")
        print(f"   STRAVA_WEBHOOK_VERIFY_TOKEN={verify_token}")
        print(f"   STRAVA_WEBHOOK_SUBSCRIPTION_ID={subscription_id}")
        print()
        print("Update Cloud Run:")
        print(f"   gcloud run services update YOUR_SERVICE_NAME \\")
        print(f"     --update-env-vars STRAVA_WEBHOOK_VERIFY_TOKEN={verify_token},STRAVA_WEBHOOK_SUBSCRIPTION_ID={subscription_id} \\")
        print(f"     --region us-central1")
        
    elif response.status_code == 200:
        print("⚠️  Subscription already exists")
        view_subscription()
        
    else:
        print(f"❌ Failed to create subscription: {response.status_code}")
        print(f"Response: {response.text}")
        sys.exit(1)

def view_subscription():
    """View existing webhook subscription"""
    response = requests.get(
        "https://www.strava.com/api/v3/push_subscriptions",
        params={
            "client_id": STRAVA_CLIENT_ID,
            "client_secret": STRAVA_CLIENT_SECRET
        }
    )
    
    if response.status_code == 200:
        subscriptions = response.json()
        
        if subscriptions:
            print("📋 Current webhook subscriptions:")
            for sub in subscriptions:
                print(f"   ID: {sub.get('id')}")
                print(f"   Callback URL: {sub.get('callback_url')}")
                print(f"   Created at: {sub.get('created_at')}")
                print()
        else:
            print("No active subscriptions found")
    else:
        print(f"❌ Failed to fetch subscriptions: {response.status_code}")
        print(f"Response: {response.text}")

def delete_subscription(subscription_id=None):
    """Delete webhook subscription"""
    if not subscription_id:
        subscription_id = os.getenv("STRAVA_WEBHOOK_SUBSCRIPTION_ID")
    
    if not subscription_id:
        print("❌ No subscription ID provided")
        print("Pass subscription ID or set STRAVA_WEBHOOK_SUBSCRIPTION_ID env var")
        sys.exit(1)
    
    print(f"Deleting subscription {subscription_id}...")
    
    response = requests.delete(
        f"https://www.strava.com/api/v3/push_subscriptions/{subscription_id}",
        params={
            "client_id": STRAVA_CLIENT_ID,
            "client_secret": STRAVA_CLIENT_SECRET
        }
    )
    
    if response.status_code == 204:
        print("✅ Subscription deleted successfully")
    else:
        print(f"❌ Failed to delete subscription: {response.status_code}")
        print(f"Response: {response.text}")

def main():
    """Main entry point"""
    if not STRAVA_CLIENT_ID or not STRAVA_CLIENT_SECRET:
        print("❌ Missing Strava API credentials")
        print("   Set STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET in .env")
        sys.exit(1)
    
    # Parse arguments
    if len(sys.argv) > 1:
        if sys.argv[1] == "--delete":
            subscription_id = sys.argv[2] if len(sys.argv) > 2 else None
            delete_subscription(subscription_id)
        elif sys.argv[1] == "--view":
            view_subscription()
        else:
            print("Unknown argument. Use --delete or --view")
            sys.exit(1)
    else:
        create_subscription()

if __name__ == "__main__":
    main()
