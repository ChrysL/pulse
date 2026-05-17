#!/bin/bash
set -e

PROJECT_ID="strava-agent-476119"
SERVICE_NAME="pulse-agent"
REGION="us-central1"

echo "Deploying $SERVICE_NAME to Google Cloud Run in project $PROJECT_ID..."

# Ensure we're targeting the correct project
gcloud config set project "$PROJECT_ID"

# Deploy to Cloud Run while binding secrets from Secret Manager
# The --remove-env-vars flag ensures that if these were previously set as plain-text env vars, they are cleared so the secret binding doesn't conflict.
gcloud run deploy "$SERVICE_NAME" \
  --source . \
  --region "$REGION" \
  --project "$PROJECT_ID" \
  --remove-env-vars="GEMINI_API_KEY,STRAVA_CLIENT_SECRET,APP_PASSWORD" \
  --update-secrets="GEMINI_API_KEY=GEMINI_API_KEY:latest,STRAVA_CLIENT_SECRET=STRAVA_CLIENT_SECRET:latest,APP_PASSWORD=APP_PASSWORD:latest"

echo "Deployment complete! Cloud Run will now securely fetch secrets from Secret Manager at runtime."
