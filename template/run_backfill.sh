#!/usr/bin/env bash
# Run this script to backfill Strava descriptions inside the Firestore database.
# Be careful not to exceed Strava's API limit of 100 requests per 15 minutes!

cd "$(dirname "$0")"

echo "Syncing max 80 activities to stay under Strava's API limit..."
PYTHONPATH=. python3 scripts/backfill_descriptions.py --limit 80

echo "✅ Sync complete! You can run this script again in 15 minutes."
