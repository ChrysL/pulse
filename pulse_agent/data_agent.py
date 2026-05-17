import os
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
import httpx
import json
import urllib.parse
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

# Mock data
MOCK_ACTIVITIES = [
    {
        "id": 12345,
        "name": "Morning Run",
        "type": "Run",
        "sport_type": "Run",
        "start_date_local": "2025-01-09 07:30:00",
        "distance": 5000,
        "moving_time": 1800,
        "total_elevation_gain": 50,
        "average_heartrate": 150,
        "photo_url": "https://images.unsplash.com/photo-1543349689-9a4d426bee8e"
    },
    {
        "id": 12346,
        "name": "Evening Ride",
        "type": "Ride",
        "sport_type": "Ride",
        "start_date_local": "2025-01-08 18:00:00",
        "distance": 25000,
        "moving_time": 3600,
        "total_elevation_gain": 300,
        "average_heartrate": 140
    }
]

def format_duration(seconds: float) -> str:
    minutes = seconds / 60
    if minutes >= 60:
        hours = int(minutes // 60)
        mins = int(minutes % 60)
        hour_str = "hour" if hours == 1 else "hours"
        if mins > 0:
            min_str = "minute" if mins == 1 else "minutes"
            return f"{hours} {hour_str} {mins} {min_str}"
        return f"{hours} {hour_str}"
    else:
        min_str = "minute" if int(minutes) == 1 else "minutes"
        return f"{minutes:.0f} {min_str}"


class DataAgent:
    """Specialised sub-agent for data retrieval and aggregation."""

    def __init__(self, user_id: str) -> None:
        self.user_id = user_id
        self._init_db()

    def _init_db(self) -> None:
        self.firestore_client = None
        try:
            # We assume firestore_client is available in pulse_agent
            from .firestore_client import get_firestore_client
            client = get_firestore_client()
            if client:
                self.firestore_client = client
                logger.info(f"Firestore initialized for user {self.user_id}")
            else:
                logger.info("Firestore not enabled, using mock data")
        except Exception as e:
            logger.warning(f"Could not init Firestore: {e}")

    # Helper formatters
    def _format_activity_summary(self, activity: Dict[str, Any]) -> str:
        pace = ""
        if activity.get("distance", 0) > 0 and activity.get("moving_time", 0) > 0:
            pace_seconds = activity["moving_time"] / (activity["distance"] / 1000)
            pace_minutes = int(pace_seconds // 60)
            pace_secs = int(pace_seconds % 60)
            pace = f", Pace: {pace_minutes}:{pace_secs:02d} min/km"

        duration_str = format_duration(activity.get('moving_time', 0))
        start_date = activity.get("start_date_local", "")
        if isinstance(start_date, datetime):
            start_date = start_date.strftime("%Y-%m-%d %H:%M:%S")
            
        return (
            f"[ID: {activity['id']}] {activity['name']}, "
            f"Type: {activity.get('sport_type', activity.get('type'))}, "
            f"Date: {start_date}, "
            f"Distance: {activity.get('distance', 0)/1000:.2f}km, "
            f"Duration: {duration_str}{pace}"
        )

    def _generate_quickchart_url(self, activities: list[dict], ref_id: int = None) -> str:
        if not activities or len(activities) < 2: return ""
        activities = sorted(activities, key=lambda x: x.get("start_date_local", ""))
        labels, pace_data, hr_data, elev_data = [], [], [], []
        for a in activities:
            name = a.get("name", "Unnamed")
            if len(name) > 15: name = name[:12] + "..."
            if str(a.get("id")) == str(ref_id): name = "*" + name
            act_date = a.get("start_date_local", "")
            date_str = ""
            if hasattr(act_date, "strftime"): date_str = act_date.strftime("%b %d")
            elif isinstance(act_date, str) and len(act_date) >= 10: date_str = act_date[5:10]
            labels.append(f"{name} ({date_str})" if date_str else name)
            pace_sec = a.get("_pace")
            if not pace_sec and a.get("moving_time") and a.get("distance"):
                pace_sec = a["moving_time"] / (a["distance"]/1000)
            pace_data.append(int(pace_sec) if pace_sec else None)
            hr_data.append(int(a.get("average_heartrate", 0)) if a.get("average_heartrate") else None)
            elev_data.append(int(a.get("total_elevation_gain", 0)) if a.get("total_elevation_gain") else None)
            
        chart_config = {
            "type": "line",
            "data": {
                "labels": labels,
                "datasets": [
                    {"label": "Pace (min/km)", "data": pace_data, "yAxisID": "yPace", "borderColor": "rgb(255, 99, 132)", "fill": False},
                    {"label": "HR (bpm)", "data": hr_data, "yAxisID": "yHR", "borderColor": "rgb(54, 162, 235)", "fill": False},
                    {"label": "Elevation (m)", "data": elev_data, "yAxisID": "yElev", "borderColor": "rgb(128, 128, 128)", "fill": False, "borderDash": [5, 5]}
                ]
            },
            "options": {
                "title": {"display": True, "text": "Activity Comparison"},
                "scales": {
                    "yAxes": [
                        {"id": "yPace", "type": "linear", "position": "left", "ticks": {"reverse": True}},
                        {"id": "yHR", "type": "linear", "position": "right"},
                        {"id": "yElev", "display": False}
                    ]
                }
            }
        }
        json_str = json.dumps(chart_config)
        encoded = urllib.parse.quote(json_str)
        return f"\n**Visual Comparison:**\n![Comparison Graph](https://quickchart.io/chart?c={encoded}&w=800&h=400&bkg=white)\n"


    # ── ADK TOOLS ─────────────────────────────────────────────
    
    def get_recent_activities_tool(self, limit: int = 10) -> str:
        try:
            if self.firestore_client:
                activities = self.firestore_client.get_user_activities(self.user_id, limit=min(limit, 50))
            else:
                activities = MOCK_ACTIVITIES[:min(limit, len(MOCK_ACTIVITIES))]
            if not activities: return "No activities found."
            return "\n".join([self._format_activity_summary(a) for a in activities])
        except Exception as e:
            logger.error(f"Error: {e}")
            return f"Error: {e}"

    def get_activity_details_tool(self, activity_id: int) -> str:
        try:
            if self.firestore_client:
                activity = self.firestore_client.get_activity(self.user_id, activity_id)
            else:
                activity = next((a for a in MOCK_ACTIVITIES if a["id"] == activity_id), None)
            if not activity: return f"Activity {activity_id} not found."
            # Reuse summary logic for simplicity in tool
            return self._format_activity_summary(activity)
        except Exception as e:
            return f"Error: {e}"

    def get_user_stats_tool(self) -> str:
        try:
            if self.firestore_client:
                stats = self.firestore_client.get_user_stats(self.user_id)
                activity_count = stats.get("total_activities", 0)
                total_distance = stats.get("total_distance", 0)
                total_time = stats.get("total_time", 0)
                total_elevation = stats.get("total_elevation", 0)
            else:
                total_distance = sum(a["distance"] for a in MOCK_ACTIVITIES)
                total_time = sum(a["moving_time"] for a in MOCK_ACTIVITIES)
                total_elevation = sum(a.get("total_elevation_gain", 0) for a in MOCK_ACTIVITIES)
                activity_count = len(MOCK_ACTIVITIES)
            
            return "\n".join([
                "User Statistics:",
                f"Total Activities: {activity_count}",
                f"Total Distance: {total_distance/1000:.2f} km",
                f"Total Time: {total_time/3600:.1f} hours",
                f"Total Elevation: {total_elevation:.0f} m",
            ])
        except Exception as e:
            return f"Error: {e}"

    def search_activities_tool(self, days_back: int = 30, activity_type: Optional[str] = None) -> str:
        try:
            after_date = datetime.now() - timedelta(days=days_back)
            if self.firestore_client:
                activities = self.firestore_client.get_user_activities(
                    self.user_id, limit=100, after=after_date, activity_type=activity_type
                )
            else:
                activities = [a for a in MOCK_ACTIVITIES if not activity_type or a.get("sport_type", "").lower() == activity_type.lower()]
            if not activities: return f"No activities found in the last {days_back} days."
            return "\n".join([self._format_activity_summary(a) for a in activities[:10]])
        except Exception as e:
            return f"Error: {e}"

    def get_yearly_stats_tool(self, year: int, activity_type: Optional[str] = None) -> str:
        try:
            start_date = datetime(year, 1, 1)
            end_date = datetime.now() if year == datetime.now().year else datetime(year, 12, 31, 23, 59, 59)
            if self.firestore_client:
                activities = self.firestore_client.get_activities_by_date_range(
                    self.user_id, start_date=start_date, end_date=end_date, activity_type=activity_type
                )
            else:
                activities = MOCK_ACTIVITIES
            if not activities: return f"No activities found for {year}."
            total_dist = sum(a.get("distance", 0) for a in activities)
            total_time = sum(a.get("moving_time", 0) for a in activities)
            
            # Find top 3 longest activities
            sorted_by_dist = sorted(activities, key=lambda a: a.get("distance", 0), reverse=True)
            top_3 = "\n  ".join([self._format_activity_summary(a) for a in sorted_by_dist[:3]])
            
            return (
                f"Stats for {year} ({len(activities)} activities):\n"
                f"  Total Distance: {total_dist/1000:.2f} km\n"
                f"  Total Time: {total_time/3600:.1f} hours\n"
                f"  Top 3 Longest:\n  {top_3}"
            )
        except Exception as e:
            return f"Error: {e}"

    def get_top_activities_tool(
        self,
        year: int,
        activity_type: Optional[str] = None,
        rank_by: str = "distance",
        limit: int = 5
    ) -> str:
        """
        Find the top N activities for a given year, ranked by distance, duration, or pace.

        Args:
            year: The year to query (e.g. 2026)
            activity_type: Optional filter (e.g. "Run", "Swim", "Ride")
            rank_by: One of "distance", "duration", or "pace"
            limit: Number of top activities to return (default 5)
        """
        try:
            start_date = datetime(year, 1, 1)
            end_date = datetime.now() if year == datetime.now().year else datetime(year, 12, 31, 23, 59, 59)
            if self.firestore_client:
                activities = self.firestore_client.get_activities_by_date_range(
                    self.user_id, start_date=start_date, end_date=end_date, activity_type=activity_type
                )
            else:
                activities = MOCK_ACTIVITIES
            if not activities:
                return f"No {'`' + activity_type + '`' if activity_type else ''} activities found for {year}."

            rank_by = rank_by.lower()
            if rank_by == "duration":
                sorted_acts = sorted(activities, key=lambda a: a.get("moving_time", 0), reverse=True)
                label = "Longest (by duration)"
            elif rank_by == "pace":
                # Lower pace = faster; filter out activities with no distance
                valid = [a for a in activities if a.get("distance", 0) > 0 and a.get("moving_time", 0) > 0]
                sorted_acts = sorted(valid, key=lambda a: a["moving_time"] / (a["distance"] / 1000))
                label = "Fastest (by pace)"
            else:  # default: distance
                sorted_acts = sorted(activities, key=lambda a: a.get("distance", 0), reverse=True)
                label = "Longest (by distance)"

            top = sorted_acts[:limit]
            lines = [f"Top {len(top)} {label} {'`' + activity_type + '`' if activity_type else ''} activities in {year}:"]
            for i, a in enumerate(top, 1):
                lines.append(f"  {i}. {self._format_activity_summary(a)}")
            return "\n".join(lines)
        except Exception as e:
            return f"Error: {e}"


    def generate_progress_chart_tool(
        self,
        start_date: str,
        end_date: str = "",
        period: str = "week",
        activity_type: str = "run",
        metric: str = "distance"
    ) -> str:
        """
        Generate a progress chart for a given metric over time.

        Args:
            start_date: Start date in YYYY-MM-DD format (or just a year like "2026")
            end_date: End date in YYYY-MM-DD format (defaults to today)
            period: "week" or "month" for distance charts; ignored for per-activity metrics
            activity_type: Activity type to filter (e.g. "run", "swim", "ride", "all")
            metric: One of "distance", "pace", "heart_rate", "elevation"
        """
        from collections import defaultdict
        from datetime import date
        try:
            start_dt = datetime.fromisoformat(start_date.replace("Z", "")) if len(start_date) > 4 else datetime(int(start_date), 1, 1)
            end_dt = datetime.fromisoformat(end_date.replace("Z", "")) if end_date else datetime.now()

            if self.firestore_client:
                activities = self.firestore_client.get_activities_by_date_range(
                    self.user_id, start_dt, end_dt,
                    activity_type=None if activity_type.lower() == "all" else activity_type
                )
            else:
                activities = MOCK_ACTIVITIES

            if not activities:
                return f"No {activity_type} activities found."

            metric = metric.lower()

            # ── Per-activity metrics: pace, swim_pace, heart_rate, elevation ──
            if metric in ("pace", "swim_pace", "heart_rate", "elevation"):
                valid = []
                for a in activities:
                    act_date = a.get("start_date_local", "")
                    dt = datetime.fromisoformat(act_date.replace("Z", "")) if isinstance(act_date, str) else act_date
                    if metric == "pace":
                        dist = a.get("distance", 0)
                        mov = a.get("moving_time", 0)
                        if dist > 0 and mov > 0:
                            # Raw seconds/km (e.g. 330 = 5:30/km); JS callback formats as MM:SS
                            val = int(mov / (dist / 1000))
                            valid.append((dt, val))
                    elif metric == "swim_pace":
                        dist = a.get("distance", 0)
                        mov = a.get("moving_time", 0)
                        sport = a.get("sport_type", a.get("type", "")).lower()
                        if dist > 0 and mov > 0 and sport in ("swim", "openwaterswim"):
                            # Raw seconds/100m (e.g. 168 = 2:48/100m); JS callback formats as MM:SS
                            val = int(mov / (dist / 100))
                            valid.append((dt, val))
                    elif metric == "heart_rate":
                        hr = a.get("average_heartrate")
                        if hr:
                            valid.append((dt, round(float(hr), 1)))
                    elif metric == "elevation":
                        elev = a.get("total_elevation_gain", 0)
                        if elev:
                            valid.append((dt, round(float(elev), 1)))

                if not valid:
                    return f"No {metric} data found for {activity_type} activities."

                valid.sort(key=lambda x: x[0])
                labels = [d.strftime("%d/%m/%y") for d, _ in valid]
                data_points = [v for _, v in valid]

                metric_labels = {
                    "pace": "Pace (min/km)",
                    "swim_pace": "Swim Pace (min/100m)",
                    "heart_rate": "Avg HR (bpm)",
                    "elevation": "Elevation Gain (m)"
                }
                colors = {
                    "pace": "rgba(255, 99, 132, 0.8)",
                    "swim_pace": "rgba(0, 180, 220, 0.8)",
                    "heart_rate": "rgba(54, 162, 235, 0.8)",
                    "elevation": "rgba(128, 128, 128, 0.8)"
                }

                is_pace = metric in ("pace", "swim_pace")
                unit_label = "/100m" if metric == "swim_pace" else "/km"
                y_axis_label = metric_labels[metric]  # e.g. "Pace (min/km)"

                # Use a placeholder for the JS callback — json.dumps would quote a real
                # function string, making it a string rather than a function.  We replace
                # the placeholder AFTER serialisation, before URL-encoding.
                _CALLBACK_PLACEHOLDER = "__PACE_FMT_CB__"

                ticks_config: dict = {"reverse": False}
                if is_pace:
                    ticks_config["stepSize"] = 15   # 15-second grid lines
                    ticks_config["callback"] = _CALLBACK_PLACEHOLDER

                chart_config = {
                    "type": "line",
                    "data": {
                        "labels": labels,
                        "datasets": [{
                            "label": y_axis_label,
                            "data": data_points,
                            "borderColor": "rgba(255, 255, 255, 0.9)",
                            "backgroundColor": colors[metric].replace("0.8", "0.5"),
                            "pointBackgroundColor": colors[metric],
                            "pointBorderColor": "rgba(255, 255, 255, 0.9)",
                            "fill": True,
                            "tension": 0.3,
                            "pointRadius": 4,
                            "pointHoverRadius": 6,
                        }]
                    },
                    "options": {
                        "title": {
                            "display": True,
                            "text": f"{y_axis_label} Evolution ({activity_type.capitalize()})"
                        },
                        "scales": {
                            "yAxes": [{
                                "scaleLabel": {
                                    "display": True,
                                    "labelString": y_axis_label
                                },
                                "ticks": ticks_config
                            }]
                        }
                    }
                }

            else:
                # ── Aggregated distance per period ─────────────────────────────
                buckets = defaultdict(float)
                for act in activities:
                    dist_km = act.get("distance", 0) / 1000.0
                    act_date = act.get("start_date_local", "")
                    dt = datetime.fromisoformat(act_date.replace("Z", "")) if isinstance(act_date, str) else act_date
                    if period.lower() == "month":
                        key = (dt.year, dt.month)
                    else:
                        yr, week, _ = dt.isocalendar()
                        key = (yr, week)
                    buckets[key] += dist_km

                sorted_keys = sorted(buckets.keys())
                labels, data_points = [], []
                for k in sorted_keys:
                    data_points.append(round(buckets[k], 1))
                    if period.lower() == "month":
                        labels.append(f"{k[1]:02d}/{str(k[0])[-2:]}")
                    else:
                        monday = date.fromisocalendar(k[0], k[1], 1)
                        labels.append(monday.strftime("%d/%m/%y"))

                chart_config = {
                    "type": "bar",
                    "data": {
                        "labels": labels,
                        "datasets": [{"label": "Distance (km)", "data": data_points, "backgroundColor": "rgba(54, 162, 235, 0.7)"}]
                    },
                    "options": {"title": {"display": True, "text": f"Distance Progress ({period.capitalize()}ly)"}}
                }

            json_str = json.dumps(chart_config)

            # Inject the JS pace formatter: replace the quoted placeholder with
            # a real function literal so QuickChart evaluates it as code, not a string.
            # Input val is raw seconds; output is "MM:SS" (e.g. 330 → "5:30").
            if '"__PACE_FMT_CB__"' in json_str:
                pace_cb = (
                    'function(val){'
                    'var m=Math.floor(val/60);'
                    'var s=val%60;'
                    "return m+':'+(s<10?'0':'')+s;"
                    '}'
                )
                json_str = json_str.replace('"__PACE_FMT_CB__"', pace_cb)

            url = f"https://quickchart.io/chart?c={urllib.parse.quote(json_str)}&w=800&h=400&bkg=white"
            return f"![Progress Graph]({url})"
        except Exception as e:
            return f"Error: {e}"


