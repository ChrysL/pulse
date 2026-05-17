import os
import time
import requests
import logging
from datetime import datetime
from dotenv import load_dotenv
from .firestore_client import get_firestore_client

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Strava API Configuration
STRAVA_AUTH_URL = "https://www.strava.com/oauth/token"
STRAVA_API_URL = "https://www.strava.com/api/v3"
CLIENT_ID = os.getenv("STRAVA_CLIENT_ID")
CLIENT_SECRET = os.getenv("STRAVA_CLIENT_SECRET")
REFRESH_TOKEN = os.getenv("STRAVA_REFRESH_TOKEN")
USER_ID = os.getenv("ADK_USER_ID")

def get_access_token():
    """Exchange refresh token for a new access token."""
    if not all([CLIENT_ID, CLIENT_SECRET, REFRESH_TOKEN]):
        logger.error("Missing Strava credentials in .env")
        return None

    payload = {
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
        'refresh_token': REFRESH_TOKEN,
        'grant_type': 'refresh_token',
        'f': 'json'
    }

    try:
        response = requests.post(STRAVA_AUTH_URL, data=payload, timeout=10)
        response.raise_for_status()
        return response.json()['access_token']
    except Exception as e:
        logger.error(f"Failed to get access token: {e}")
        return None

def refresh_access_token():
    """
    Refresh and return a new Strava access token.
    Alias for get_access_token() for use by webhook handlers.
    """
    return get_access_token()

def check_rate_limits(response):
    """
    Check Strava rate limits and sleep if necessary.
    Strava limits: 100 requests every 15 minutes, 1000 requests per day.
    """
    try:
        # Headers format: "usage,limit" e.g., "10,100"
        usage_15m, usage_daily = map(int, response.headers.get('X-RateLimit-Usage', '0,0').split(','))
        limit_15m, limit_daily = map(int, response.headers.get('X-RateLimit-Limit', '100,1000').split(','))

        logger.info(f"Rate Limit Usage: 15m={usage_15m}/{limit_15m}, Daily={usage_daily}/{limit_daily}")

        # Safety brake: If we are at 90% of the 15m limit, sleep until the window resets (approx)
        if usage_15m >= (limit_15m * 0.9):
            logger.warning("Approaching 15-minute rate limit. Sleeping for 60 seconds...")
            time.sleep(60)
        
        # Daily limit check
        if usage_daily >= (limit_daily * 0.95):
            logger.error("Approaching daily rate limit. Stopping sync.")
            return False

        return True

    except Exception as e:
        logger.warning(f"Could not parse rate limit headers: {e}")
        return True

def sync_activities(force_full=False):
    """Fetch activities from Strava and save to Firestore."""
    firestore_client = get_firestore_client()
    if not firestore_client:
        logger.error("Firestore not configured. Cannot sync.")
        return

    access_token = get_access_token()
    if not access_token:
        return

    headers = {'Authorization': f"Bearer {access_token}"}
    page = 1
    per_page = 30
    
    # Check for latest activity to perform incremental sync
    latest_date = None if force_full else firestore_client.get_latest_activity_start_date(USER_ID)
    params = {'page': page, 'per_page': per_page}
    
    if latest_date:
        # Start from the beginning of that day to catch any other activities on the same day
        start_of_day = latest_date.replace(hour=0, minute=0, second=0, microsecond=0)
        after_timestamp = int(start_of_day.timestamp())
        params['after'] = after_timestamp
        logger.info(f"Incremental sync: Fetching activities after {start_of_day} (timestamp: {after_timestamp})")
    else:
        mode = "Full sync (forced)" if force_full else "Full sync"
        logger.info(f"{mode}: Fetching all activities")

    logger.info("Starting Strava sync...")

    while True:
        try:
            params['page'] = page
            logger.info(f"Fetching page {page}...")
            response = requests.get(
                f"{STRAVA_API_URL}/athlete/activities",
                headers=headers,
                params=params,
                timeout=10
            )
            response.raise_for_status()

            # Check rate limits
            if not check_rate_limits(response):
                break

            activities = response.json()
            if not activities:
                logger.info("No more activities found.")
                break

            for activity in activities:
                activity_id = activity['id']
                doc_id = f"{USER_ID}_{activity_id}"
                
                # Add user_id to the document
                activity['user_id'] = USER_ID
                
                # Convert date string to datetime object for better querying
                if 'start_date_local' in activity:
                    try:
                        # Strava format: "2023-10-25T07:30:00Z"
                        dt_str = activity['start_date_local'].replace('Z', '')
                        activity['start_date_local'] = datetime.fromisoformat(dt_str)
                    except ValueError:
                        pass

                # Save to Firestore
                firestore_client.activities_ref.document(doc_id).set(activity)
                logger.info(f"Saved activity {activity_id}: {activity.get('name')}")

            page += 1
            # Be nice to the API
            time.sleep(1)

        except Exception as e:
            logger.error(f"Error during sync: {e}")
            break

    logger.info("Sync completed.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description='Sync Strava activities to Firestore')
    parser.add_argument('--full', action='store_true', help='Force a full sync (ignore existing data)')
    args = parser.parse_args()
    
    sync_activities(force_full=args.full)
