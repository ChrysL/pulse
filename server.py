import os
import logging
import uvicorn
from fastapi import FastAPI, Request, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import json
import jwt
from datetime import datetime, timedelta
from fastapi import Cookie, Header
from typing import Optional
import httpx
import re
import requests

# Import the CoachAgent and get_coach_agent factory
from pulse_agent.coach_agent import CoachAgent, get_coach_agent

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("server")

app = FastAPI(openapi_url=None)  # MCP types incompatible with OpenAPI generation

# Allow CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Authentication Configuration ──────────────────────────────────────────────
JWT_SECRET = os.environ.get("JWT_SECRET", "your-secret-key-change-in-production")
APP_PASSWORD = os.environ.get("APP_PASSWORD", "")
TOKEN_EXPIRY_HOURS = 24


def create_jwt_token(data: dict) -> str:
    """Create JWT token with expiration."""
    expiry = datetime.utcnow() + timedelta(hours=TOKEN_EXPIRY_HOURS)
    payload = {**data, "exp": expiry}
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def verify_jwt_token(token: str) -> Optional[dict]:
    """Verify and decode JWT token."""
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        logger.warning("Token expired")
        return None
    except jwt.InvalidTokenError:
        logger.warning("Invalid token")
        return None


def get_auth_token(
    authorization: Optional[str] = Header(None),
    auth_token: Optional[str] = Cookie(None),
) -> Optional[str]:
    """Extract token from Authorization header or cookie."""
    if authorization and authorization.startswith("Bearer "):
        return authorization.replace("Bearer ", "")
    return auth_token


# ── Date formatting helper ─────────────────────────────────────────────────────

def format_date_human(date_str: str) -> str:
    """Format ISO date string to human-readable like '3rd of January at 9:06 am'."""
    try:
        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        day = dt.day
        suffix = (
            "th"
            if 10 <= day % 100 <= 20
            else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
        )
        hour = dt.hour % 12 or 12
        am_pm = "am" if dt.hour < 12 else "pm"
        month = dt.strftime("%B")
        return f"{day}{suffix} of {month} at {hour}:{dt.minute:02d} {am_pm}"
    except Exception as e:
        logger.error(f"Error formatting date: {e}")
        return date_str


# ── Activity detail extractor (for the UI right panel) ────────────────────────

def get_activity_details(activity_id_str: str):
    """Fetch full activity details from Firestore given a string containing an ID."""
    try:
        id_match = re.search(r"ID:\s*(\d+)", activity_id_str)
        if not id_match:
            return None

        activity_id = id_match.group(1)
        logger.info(f"Extracted activity ID: {activity_id}")

        if os.getenv("USE_FIRESTORE") != "true":
            return None

        from pulse_agent.firestore_client import FirestoreClient
        from google.cloud import firestore as fs

        user_id = os.getenv("ADK_USER_ID")
        if not user_id:
            return None

        client = FirestoreClient()
        query = client.activities_ref.where(
            filter=fs.FieldFilter("id", "==", int(activity_id))
        )
        results = list(query.stream())

        if not results:
            logger.warning(f"Activity {activity_id} not found in Firestore")
            return None

        doc_ref = results[0]
        activity = doc_ref.to_dict()
        logger.info(f"Found activity: {activity.get('name')}")

        # ── Photo extraction ──────────────────────────────────────────────────
        photo_urls = []
        total_photo_count = activity.get("total_photo_count", 0)

        try:
            if "photo_urls_cached" in activity:
                photo_urls = activity.get("photo_urls_cached", [])
                logger.info(f"Using cached photo URLs ({len(photo_urls)} photos)")

            elif "photos" in activity:
                photos_field = activity.get("photos")

                if isinstance(photos_field, dict) and total_photo_count > 1:
                    logger.info(f"Activity has {total_photo_count} photos, fetching from Strava API...")
                    photo_urls = _fetch_photos_from_strava(activity_id, doc_ref)

                elif isinstance(photos_field, dict):
                    primary = photos_field.get("primary")
                    if primary and isinstance(primary, dict):
                        urls = primary.get("urls", {})
                        url = urls.get("600") or urls.get("100")
                        if url:
                            photo_urls = [url]

                elif isinstance(photos_field, list):
                    photo_urls = photos_field

            elif total_photo_count > 0:
                logger.info(f"No cached URLs, fetching {total_photo_count} photos from Strava API...")
                photo_urls = _fetch_photos_from_strava(activity_id, doc_ref)

        except Exception as photo_error:
            logger.warning(f"Photo extraction failed (non-critical): {photo_error}")
            photo_urls = []

        return {
            "id": activity.get("id"),
            "name": activity.get("name"),
            "type": activity.get("type"),
            "start_date": str(activity.get("start_date")),
            "distance": activity.get("distance", 0) / 1000,
            "moving_time": activity.get("moving_time", 0) / 60,
            "elapsed_time": activity.get("elapsed_time", 0) / 60,
            "total_elevation_gain": activity.get("total_elevation_gain", 0),
            "polyline": activity.get("map", {}).get("summary_polyline"),
            "photos": photo_urls if photo_urls else None,
        }

    except Exception as e:
        logger.error(f"Error extracting activity details: {e}")
        return None


def _fetch_photos_from_strava(activity_id: str, doc_ref) -> list:
    """Fetch all photos for an activity from the Strava API and cache them."""
    strava_client_id = os.getenv("STRAVA_CLIENT_ID")
    strava_client_secret = os.getenv("STRAVA_CLIENT_SECRET")
    strava_refresh_token = os.getenv("STRAVA_REFRESH_TOKEN")

    if not strava_refresh_token:
        return []

    token_response = requests.post(
        "https://www.strava.com/oauth/token",
        data={
            "client_id": strava_client_id,
            "client_secret": strava_client_secret,
            "refresh_token": strava_refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=5,
    )

    if token_response.status_code != 200:
        return []

    access_token = token_response.json()["access_token"]
    photos_response = requests.get(
        f"https://www.strava.com/api/v3/activities/{activity_id}/photos",
        headers={"Authorization": f"Bearer {access_token}"},
        params={"photo_sources": "true", "size": "600"},
        timeout=10,
    )

    if photos_response.status_code != 200:
        return []

    photo_urls = []
    for photo in photos_response.json():
        if isinstance(photo, dict):
            urls = photo.get("urls", {})
            url = urls.get("600") or urls.get("100")
            if url:
                photo_urls.append(url)

    if photo_urls:
        doc_ref.reference.update({"photo_urls_cached": photo_urls})
        logger.info(f"Fetched and cached {len(photo_urls)} photo URLs")

    return photo_urls


# ── Status endpoint ────────────────────────────────────────────────────────────

@app.get("/api/status")
async def get_status():
    """Check agent status and configuration."""
    firestore_status = "unknown"
    try:
        from pulse_agent.firestore_client import get_firestore_client
        client = get_firestore_client()
        firestore_status = "connected" if client else "not_configured (mock data)"
    except Exception as e:
        firestore_status = f"error: {str(e)}"

    return {
        "status": "online",
        "firestore": firestore_status,
        "configuration": {
            "ADK_USER_ID": "set" if os.environ.get("ADK_USER_ID") else "missing",
            "STRAVA_CLIENT_ID": "set" if os.environ.get("STRAVA_CLIENT_ID") else "missing",
            "STRAVA_WEBHOOK_VERIFY_TOKEN": "set" if os.environ.get("STRAVA_WEBHOOK_VERIFY_TOKEN") else "missing",
            "ENVIRONMENT": os.environ.get("ENVIRONMENT", "production"),
        },
        "timestamp": datetime.now().isoformat(),
    }


# ── Authentication endpoints ───────────────────────────────────────────────────

@app.post("/api/login")
async def login(request: Request):
    """Handle user login with password."""
    try:
        body = await request.json()
        password = body.get("password", "")

        if not APP_PASSWORD:
            logger.warning("APP_PASSWORD not set, denying login")
            raise HTTPException(status_code=401, detail="Authentication not configured")

        if password == APP_PASSWORD:
            token = create_jwt_token({"authenticated": True})
            response = JSONResponse(content={"success": True, "message": "Login successful"})
            response.set_cookie(
                key="auth_token",
                value=token,
                httponly=True,
                max_age=TOKEN_EXPIRY_HOURS * 3600,
                samesite="lax",
            )
            return response

        raise HTTPException(status_code=401, detail="Invalid password")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {e}")
        raise HTTPException(status_code=500, detail="Login failed")


@app.post("/api/logout")
async def logout():
    """Handle user logout."""
    response = JSONResponse(content={"success": True, "message": "Logged out"})
    response.delete_cookie("auth_token")
    return response


@app.get("/api/check-auth")
async def check_auth(token: Optional[str] = None):
    """Check if user is authenticated."""
    token = get_auth_token(token)
    if token and verify_jwt_token(token):
        return {"authenticated": True}
    return {"authenticated": False}


# ── Chat endpoint ──────────────────────────────────────────────────────────────

@app.post("/chat")
async def chat(
    request: Request,
    authorization: Optional[str] = Header(None),
    auth_token: Optional[str] = Cookie(None),
):
    """Main chat endpoint — routes messages through the ADK 2.0 CoachAgent."""
    try:
        body = await request.json()
        message = body.get("message", "")
        session_id = body.get("session_id") or body.get("sessionId")
        logger.info(f"Chat message (session_id: {session_id}): {message[:100]}...")

        # Optionally inject activity context supplied by the frontend
        activity_context = body.get("activityContext", None)
        context_msg = ""
        if activity_context:
            try:
                context_msg = (
                    f"\n\n[Context: User is viewing activity "
                    f"{activity_context.get('name')} (ID: {activity_context.get('id')})]\n"
                )
            except Exception as e:
                logger.warning(f"Failed to process activity context: {e}")

        full_prompt = message + context_msg

        activity_data = None
        active_session_id = session_id
        try:
            logger.info(f"Sending prompt to CoachAgent: {full_prompt[:100]}...")
            user_id = os.getenv("ADK_USER_ID", "default_user")

            agent = get_coach_agent(user_id=user_id)
            response_text, active_session_id = await agent.chat(full_prompt, session_id=session_id)

            # Extract [ID: N] tag to populate the right-panel activity sidebar
            id_match = re.search(r"\[ID:\s*(\d+)\]", response_text)
            if id_match:
                activity_id = id_match.group(1)
                logger.info(f"Extracted activity ID from agent response: {activity_id}")
                activity_data = get_activity_details(f"ID: {activity_id}")
                response_text = response_text.replace(id_match.group(0), "").strip()

        except Exception as e:
            logger.error(f"Agent error: {e}", exc_info=True)
            response_text = f"I'm having trouble thinking right now. Error details: {str(e)}"

        return {
            "text": response_text,
            "activity": activity_data,
            "session_id": active_session_id,
        }

    except Exception as e:
        logger.error(f"Error in chat: {e}", exc_info=True)
        return JSONResponse(status_code=500, content={"error": str(e)})


# ── Strava webhook endpoints ───────────────────────────────────────────────────

@app.get("/webhook/strava")
async def webhook_verify(request: Request):
    """
    Handle Strava webhook subscription verification.
    Strava sends a GET with hub.challenge that must be echoed back.
    """
    try:
        params = request.query_params
        mode = params.get("hub.mode")
        verify_token = params.get("hub.verify_token")
        challenge = params.get("hub.challenge")

        logger.info(f"Webhook verification: mode={mode}, challenge={challenge}")

        expected_token = os.environ.get("STRAVA_WEBHOOK_VERIFY_TOKEN")
        if mode == "subscribe":
            if expected_token and verify_token != expected_token:
                logger.warning("Webhook verification failed: token mismatch")
                raise HTTPException(status_code=403, detail="Forbidden")
            logger.info(f"Webhook verification successful, returning challenge: {challenge}")
            return JSONResponse(content={"hub.challenge": challenge})

        raise HTTPException(status_code=403, detail="Forbidden")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in webhook verification: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/webhook/strava")
async def webhook_receive(request: Request):
    """
    Receive and process Strava webhook events (create / update / delete).
    Always returns 200 to prevent Strava from retrying.
    """
    try:
        event_data = await request.json()
        logger.info(f"Received webhook event: {event_data}")

        object_type = event_data.get("object_type")
        aspect_type = event_data.get("aspect_type")
        object_id = event_data.get("object_id")
        owner_id = event_data.get("owner_id")

        if object_type != "activity":
            logger.info(f"Ignoring non-activity event: {object_type}")
            return {"status": "ignored", "reason": f"non-activity type: {object_type}"}

        user_id = os.environ.get("ADK_USER_ID", "test-user")
        if str(owner_id) != str(user_id):
            logger.info(f"Ignoring event for different user: {owner_id} != {user_id}")
            return {"status": "ignored", "reason": f"user mismatch: {owner_id} != {user_id}"}

        from pulse_agent.firestore_client import FirestoreClient
        client = FirestoreClient()

        if aspect_type in ("create", "update"):
            logger.info(f"{aspect_type.capitalize()}ing activity {object_id}")
            activity = await fetch_activity_from_strava(object_id)
            if activity:
                client.save_activity(user_id, activity)
                logger.info(f"Saved activity {object_id} to Firestore")

        elif aspect_type == "delete":
            logger.info(f"Deleting activity {object_id}")
            client.delete_activity(user_id, object_id)
            logger.info(f"Deleted activity {object_id} from Firestore")

        return {"status": "success"}

    except Exception as e:
        logger.error(f"Error processing webhook event: {e}")
        return {"status": "error", "message": str(e)}


async def fetch_activity_from_strava(activity_id: int):
    """Fetch full activity details from the Strava API."""
    try:
        from pulse_agent.strava_sync import refresh_access_token
        access_token = refresh_access_token()

        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"https://www.strava.com/api/v3/activities/{activity_id}",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if response.status_code == 200:
                return response.json()
            logger.error(f"Failed to fetch activity {activity_id}: {response.status_code}")
            return None

    except Exception as e:
        logger.error(f"Error fetching activity from Strava: {e}")
        return None


# ── Strava OAuth callback ──────────────────────────────────────────────────────

@app.get("/exchange_token")
async def exchange_token(code: str = None, scope: str = None):
    """
    Handle OAuth callback from Strava.
    Exchanges the authorization code for access + refresh tokens and logs them.
    """
    if not code:
        return JSONResponse(status_code=400, content={"error": "No authorization code provided"})

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://www.strava.com/oauth/token",
                data={
                    "client_id": os.environ.get("STRAVA_CLIENT_ID"),
                    "client_secret": os.environ.get("STRAVA_CLIENT_SECRET"),
                    "code": code,
                    "grant_type": "authorization_code",
                },
            )

            if response.status_code == 200:
                token_data = response.json()
                logger.info("=" * 60)
                logger.info("STRAVA OAUTH SUCCESS!")
                logger.info(f"Access Token:  {token_data.get('access_token')}")
                logger.info(f"Refresh Token: {token_data.get('refresh_token')}")
                logger.info(f"Athlete ID:    {token_data.get('athlete', {}).get('id')}")
                logger.info(f"Expires At:    {token_data.get('expires_at')}")
                logger.info("Update your .env with STRAVA_ACCESS_TOKEN and STRAVA_REFRESH_TOKEN")
                logger.info("=" * 60)
                return JSONResponse(content={
                    "success": True,
                    "message": "Authorization successful! Check Cloud Run logs for tokens.",
                    "athlete_id": token_data.get("athlete", {}).get("id"),
                    "scopes": scope,
                })

            logger.error(f"Token exchange failed: {response.status_code} - {response.text}")
            return JSONResponse(
                status_code=400,
                content={"error": "Failed to exchange token", "details": response.text},
            )

    except Exception as e:
        logger.error(f"OAuth error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


# ── Frontend serving ───────────────────────────────────────────────────────────

frontend_path = os.path.join(os.path.dirname(__file__), "frontend", "dist")

if os.path.exists(frontend_path):
    logger.info(f"Serving frontend from {frontend_path}")
    app.mount(
        "/assets",
        StaticFiles(directory=os.path.join(frontend_path, "assets")),
        name="assets",
    )

    @app.get("/")
    async def serve_root():
        return FileResponse(os.path.join(frontend_path, "index.html"))

    @app.get("/agent-icon.png")
    async def serve_agent_icon():
        icon_path = os.path.join(frontend_path, "agent-icon.png")
        if os.path.exists(icon_path):
            return FileResponse(icon_path)
        raise HTTPException(status_code=404, detail="Icon not found")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api") or full_path.startswith("chat"):
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse(os.path.join(frontend_path, "index.html"))

else:
    logger.warning(f"Frontend not found at {frontend_path}")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run(app, host="0.0.0.0", port=port)
