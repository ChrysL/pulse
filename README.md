# Pulse - Intelligent Strava Agent

Pulse is an intelligent, AI-powered Strava assistant built using Google's **Agent Development Kit (ADK)**. It leverages the Gemma/Gemini family of models to provide conversational insights, track performance, and generate real-time metrics and progress graphs from your personal Strava data.

## Features
- **Conversational Analytics**: Ask Pulse about your stats, such as "How many runs did I do in 2025?" or "Show me my fastest 10km".
- **Progress Tracking**: Request visual graphs of your weekly or monthly progress (powered by QuickChart).
- **Smart Retrieval**: Search your activities by description, name, or metadata. Find similar runs to compare efforts.
- **Strava Webhooks**: Automatically syncs new activities as soon as they are uploaded to Strava.
- **Google Cloud Run Deployment**: Designed to be deployed as an autoscaling containerized agent.

## Architecture & Tech Stack
- **Framework**: Google ADK (Agentic Development Kit) Python SDK.
- **LLM**: Gemini (default: `gemini-2.5-flash`).
- **Database (Cache)**: Google Cloud Firestore to minimize Strava API calls and bypass rate limits.
- **Hosting**: Google Cloud Run.
- **Frontend/Client**: The agent operates as a backend MCP-style server (via HTTP endpoints and WebSockets) designed to be consumed by conversational UIs.

## Local Setup

### 1. Prerequisites
- Python 3.12+
- A Google Cloud Project (with Firestore and Vertex AI / GenAI APIs enabled).
- A Strava Developer Application (Client ID & Secret).

### 2. Environment Variables
Copy the example environment file and fill in your credentials.
```bash
cp .env.example .env
```
Ensure you provide your `GEMINI_API_KEY` and your specific Strava `ADK_USER_ID` (unique Strava Athlete ID)

### 3. Installation
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 4. Backfill Existing Data
Because Pulse relies heavily on Firestore to perform fast analytical queries across your entire history without hitting Strava's rate limits (100 req / 15 mins), you must backfill your Strava history.

```bash
# Sync your activity history (summary data)
python3 scripts/sync_strava_activities.py

# Backfill the detailed descriptions
./run_backfill.sh
```

### 5. Running Locally
Start the ADK server:
```bash
python3 server.py
```

## Deployment
This agent is packaged to run on Google Cloud Run. We use GCP Secret Manager to securely manage credentials instead of plain-text environment variables.

### 1. Create Secrets in GCP
Before your first deployment, create the secrets in your GCP project:
```bash
# Create the secrets
gcloud secrets create GEMINI_API_KEY --replication-policy="automatic"
gcloud secrets create STRAVA_CLIENT_SECRET --replication-policy="automatic"
gcloud secrets create APP_PASSWORD --replication-policy="automatic"

# Add your credentials as new secret versions
echo -n "YOUR_GEMINI_API_KEY_HERE" | gcloud secrets versions add GEMINI_API_KEY --data-file=-
echo -n "YOUR_STRAVA_CLIENT_SECRET_HERE" | gcloud secrets versions add STRAVA_CLIENT_SECRET --data-file=-
echo -n "YOUR_APP_PASSWORD_HERE" | gcloud secrets versions add APP_PASSWORD --data-file=-

# Grant Cloud Run access to the secrets (replace PROJECT_NUMBER with your actual project number)
# Ensure the Cloud Run default service account can access them
gcloud secrets add-iam-policy-binding GEMINI_API_KEY \
    --member="serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
    --role="roles/secretmanager.secretAccessor"

gcloud secrets add-iam-policy-binding STRAVA_CLIENT_SECRET \
    --member="serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
    --role="roles/secretmanager.secretAccessor"

gcloud secrets add-iam-policy-binding APP_PASSWORD \
    --member="serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
    --role="roles/secretmanager.secretAccessor"
```

### 2. Deploy
Use the provided deployment script. This script automatically binds the Secret Manager secrets to Cloud Run as standard environment variables, ensuring your Python code (`os.getenv()`) continues to work without modifications.

```bash
./deploy_with_secrets.sh
```

## License
MIT License. Feel free to fork and build your own Strava AI!
