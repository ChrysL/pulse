import os
import sys
import asyncio
import httpx
import time
from dotenv import load_dotenv

# Add parent dir to path so we can format imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Load env variables
load_dotenv()
os.environ["USE_FIRESTORE"] = "true"

from pulse_agent.firestore_client import FirestoreClient
from pulse_agent.strava_sync import refresh_access_token

async def fetch_detailed_activity(activity_id: int, access_token: str):
    """Fetch full activity details from Strava API"""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"https://www.strava.com/api/v3/activities/{activity_id}",
                headers={"Authorization": f"Bearer {access_token}"}
            )
            
            if response.status_code == 200:
                return response.json()
            elif response.status_code == 429:
                print(f"Rate limited by Strava for activity {activity_id}!")
                return "RATE_LIMIT"
            else:
                print(f"Failed to fetch activity {activity_id}: {response.status_code}")
                return None
                
    except Exception as e:
        print(f"Error fetching activity {activity_id}: {e}")
        return None

async def main(limit: int = 100):
    user_id = os.environ.get("ADK_USER_ID")
    if not user_id:
        print("Missing ADK_USER_ID environment variable.")
        return
        
    client = FirestoreClient()
    print("Fetching activities from Firestore...")
    activities = client.get_user_activities(user_id, limit=2000)
    
    # Filter activities that don't have the 'description' key at all
    # Even if they have no description, the Detailed API will return description: null or ""
    # We want to skip ones we already fetched.
    missing_desc = [a for a in activities if "description" not in a]
    
    print(f"Found {len(missing_desc)} activities missing 'description' field.")
    
    if not missing_desc:
        print("All activities appear to be fully synced.")
        return
        
    # We enforce a limit to avoid rate limit (100 per 15 mins)
    to_sync = missing_desc[:limit]
    print(f"Will sync {len(to_sync)} activities to respect rate limits.")
    
    access_token = refresh_access_token()
    if not access_token:
        print("Failed to get Strava access token.")
        return
        
    success_count = 0
    
    for i, act in enumerate(to_sync):
        act_id = act.get('id')
        print(f"[{i+1}/{len(to_sync)}] Fetching detailed data for {act_id} ('{act.get('name')}')")
        
        detailed_act = await fetch_detailed_activity(act_id, access_token)
        
        if detailed_act == "RATE_LIMIT":
            print("Stopping sync due to hitting Strava API limits. Try again in 15 minutes.")
            break
            
        if detailed_act:
            # Overwrite the Firestore document with the detailed activity data
            # The client's save_activity will update all fields
            try:
                client.save_activity(user_id, detailed_act)
                success_count += 1
            except Exception as e:
                print(f"Failed to save to Firestore: {e}")
                
        # Sleep slightly to avoid spamming the API too fast
        time.sleep(1.0)
        
    print(f"\nSuccessfully backfilled {success_count} activities.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Backfill missing Strava descriptions")
    parser.add_argument("--limit", type=int, default=80, help="Max activities to sync (default: 80 to avoid rate limits)")
    args = parser.parse_args()
    
    asyncio.run(main(limit=args.limit))
