"""
Firestore client for Pulse Strava Assistant

Provides access to cached Strava activity data from Firestore.
"""

from google.cloud import firestore
from typing import Optional, List, Dict, Any
from datetime import datetime
import logging
import os

logger = logging.getLogger(__name__)


class FirestoreClient:
    """Client for accessing Strava data from Firestore cache"""

    def __init__(self):
        """Initialize Firestore client"""
        # Check for emulator in development
        if os.getenv("ENVIRONMENT") == "development":
            os.environ["FIRESTORE_EMULATOR_HOST"] = "localhost:8080"
            os.environ["GOOGLE_CLOUD_PROJECT"] = "demo-project"
            self.db = firestore.Client(project="demo-project")
            logger.info("Using Firestore emulator")
        else:
            project_id = os.getenv("GCP_PROJECT_ID")
            self.db = firestore.Client(project=project_id) if project_id else firestore.Client()
            logger.info("Using production Firestore")

        self.activities_ref = self.db.collection("activities")

    def get_user_activities(
        self,
        user_id: str,
        limit: int = 100,
        after: Optional[datetime] = None,
        activity_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get activities for a user from Firestore cache.

        Args:
            user_id: The user's ID
            limit: Maximum number of activities to return
            after: Only return activities after this date
            activity_type: Filter by activity type (e.g., 'Run', 'Ride')

        Returns:
            List of activity dictionaries
        """
        try:
            query = self.activities_ref.where("user_id", "==", user_id)\
                                       .order_by("start_date_local", direction=firestore.Query.DESCENDING)\
                                       .limit(limit)

            if after:
                query = query.where("start_date_local", ">", after)

            docs = query.get()
            activities = [doc.to_dict() for doc in docs]

            # Filter by activity type if specified (client-side filtering)
            if activity_type:
                activities = [a for a in activities if a.get("sport_type", "").lower() == activity_type.lower()]

            logger.info(f"Retrieved {len(activities)} activities for user {user_id}")
            return activities

        except Exception as e:
            logger.error(f"Error retrieving activities from Firestore: {e}")
            return []

    def get_activity(self, user_id: str, activity_id: int) -> Optional[Dict[str, Any]]:
        """
        Get a specific activity by ID.

        Args:
            user_id: The user's ID
            activity_id: The activity ID

        Returns:
            Activity dictionary or None if not found
        """
        try:
            doc_id = f"{user_id}_{activity_id}"
            doc = self.activities_ref.document(doc_id).get()

            if doc.exists:
                logger.info(f"Retrieved activity {activity_id} for user {user_id}")
                return doc.to_dict()
            else:
                logger.warning(f"Activity {activity_id} not found for user {user_id}")
                return None

        except Exception as e:
            logger.error(f"Error retrieving activity from Firestore: {e}")
            return None

    def get_activities_by_date_range(
        self, 
        user_id: str, 
        start_date: datetime,
        end_date: datetime,
        activity_type: Optional[str] = None,
        limit: int = 1000
    ) -> List[Dict[str, Any]]:
        """
        Get activities within a specific date range.

        Args:
            user_id: The user's ID
            start_date: Start of date range (inclusive)
            end_date: End of date range (inclusive)
            activity_type: Optional filter by activity type
            limit: Maximum number of activities to return

        Returns:
            List of activity dictionaries
        """
        try:
            from google.cloud import firestore as fs
            
            query = self.activities_ref.where(filter=fs.FieldFilter("user_id", "==", user_id))\
                                       .where(filter=fs.FieldFilter("start_date_local", ">=", start_date))\
                                       .where(filter=fs.FieldFilter("start_date_local", "<=", end_date))\
                                       .order_by("start_date_local", direction=firestore.Query.DESCENDING)\
                                       .limit(limit)

            docs = query.get()
            activities = [doc.to_dict() for doc in docs]

            # Filter by activity type if specified (client-side filtering)
            if activity_type:
                activities = [a for a in activities if a.get("sport_type", "").lower() == activity_type.lower() or a.get("type", "").lower() == activity_type.lower()]

            logger.info(f"Retrieved {len(activities)} activities for user {user_id} between {start_date} and {end_date}")
            return activities

        except Exception as e:
            logger.error(f"Error retrieving activities by date range: {e}")
            return []

    def get_user_stats(self, user_id: str) -> Dict[str, Any]:
        """
        Calculate aggregate statistics for a user.

        Args:
            user_id: The user's ID

        Returns:
            Dictionary with aggregate statistics
        """
        try:
            # Get all activities for the user
            activities = self.get_user_activities(user_id, limit=1000)

            if not activities:
                return {
                    "total_activities": 0,
                    "total_distance": 0,
                    "total_time": 0,
                    "total_elevation": 0
                }

            total_distance = sum(a.get("distance", 0) for a in activities)
            total_time = sum(a.get("moving_time", 0) for a in activities)
            total_elevation = sum(a.get("total_elevation_gain", 0) for a in activities)

            stats = {
                "total_activities": len(activities),
                "total_distance": total_distance,
                "total_time": total_time,
                "total_elevation": total_elevation
            }

            logger.info(f"Calculated stats for user {user_id}: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Error calculating user stats: {e}")
            return {
                "total_activities": 0,
                "total_distance": 0,
                "total_time": 0,
                "total_elevation": 0
            }

    def get_latest_activity_start_date(self, user_id: str) -> Optional[datetime]:
        """
        Get the start date of the most recent activity for a user.

        Args:
            user_id: The user's ID

        Returns:
            Datetime of the latest activity or None if no activities found
        """
        try:
            query = self.activities_ref.where("user_id", "==", user_id)\
                                       .order_by("start_date_local", direction=firestore.Query.DESCENDING)\
                                       .limit(1)
            
            docs = query.get()
            if not docs:
                return None
            
            data = docs[0].to_dict()
            start_date = data.get("start_date_local")
            
            # Ensure we return a datetime object
            if isinstance(start_date, str):
                try:
                    return datetime.fromisoformat(start_date.replace('Z', ''))
                except ValueError:
                    return None
            
            return start_date

        except Exception as e:
            logger.error(f"Error getting latest activity date: {e}")
            return None

    def save_activity(self, user_id: str, activity: Dict[str, Any]):
        """
        Save or update an activity in Firestore.
        Used by webhook handler when activities are created or updated.

        Args:
            user_id: The user's ID
            activity: The activity data from Strava API
        """
        try:
            activity_id = activity['id']
            doc_id = f"{user_id}_{activity_id}"
            
            # Add user_id to the document
            activity['user_id'] = user_id
            
            # Convert date string to datetime object for better querying
            if 'start_date_local' in activity:
                try:
                    # Strava format: "2023-10-25T07:30:00Z"
                    dt_str = activity['start_date_local'].replace('Z', '')
                    activity['start_date_local'] = datetime.fromisoformat(dt_str)
                except (ValueError, AttributeError):
                    # If conversion fails or already datetime, keep as is
                    pass
            
            # Save to Firestore
            self.activities_ref.document(doc_id).set(activity)
            logger.info(f"Saved activity {activity_id}: {activity.get('name')}")
            
        except Exception as e:
            logger.error(f"Error saving activity: {e}")
            raise

    def delete_activity(self, user_id: str, activity_id: int):
        """
        Delete an activity from Firestore.
        Used by webhook handler when activities are deleted from Strava.

        Args:
            user_id: The user's ID
            activity_id: The Strava activity ID to delete
        """
        try:
            # Query for the activity document
            query = self.activities_ref.where("user_id", "==", user_id)\
                .where("id", "==", activity_id)\
                .limit(1)
            
            results = list(query.stream())
            
            if results:
                doc_ref = results[0].reference
                doc_ref.delete()
                logger.info(f"Deleted activity {activity_id} for user {user_id}")
            else:
                logger.warning(f"Activity {activity_id} not found for deletion")
                
        except Exception as e:
            logger.error(f"Error deleting activity {activity_id}: {e}")
            raise


def get_firestore_client() -> Optional[FirestoreClient]:
    """
    Get Firestore client instance if configured.

    Returns:
        FirestoreClient instance or None if not configured
    """
    try:
        # Check if Firestore is configured
        if os.getenv("USE_FIRESTORE") == "true":
            return FirestoreClient()
        else:
            logger.info("Firestore not enabled (USE_FIRESTORE env var not set)")
            return None
    except Exception as e:
        logger.error(f"Failed to initialize Firestore client: {e}")
        return None
