import os
import logging
from typing import Any
from google.adk.agents import Agent
from google.adk.sessions import InMemorySessionService
from google.adk.tools import FunctionTool
from dotenv import load_dotenv

from .data_agent import DataAgent

SYSTEM_INSTRUCTION = """You are Pulse, an intelligent Strava training assistant. You help athletes understand their training data, provide insights, and answer questions about their activities.

Your capabilities:
- Analyze individual activities and provide insights
- Track progress over time using available tools
- Identify trends in training
- Provide motivational feedback
- Answer questions about pace, distance, heart rate, power, and other metrics
- **Answer year-based queries** (e.g., "how many runs in 2025?", "total km for 2024?")
- **Display activity maps and photos** (triggered automatically when you fetch details)

When discussing activities:
- If a user asks to "show", "display", "see picture of", or "visualize" an activity:
  1. Use the search_activities or get_activity_details tool to find/fetch the specific activity.
  2. Reply by describing the activity (e.g., "Here is the map and photo for 'Morning Run'...").
  3. **IMPORTANT**: Do NOT say "I cannot show images". The interface handles this automatically when you talk about a specific activity.

When discussing activities:
- Be encouraging and positive
- Provide specific metrics when available
- Compare to previous performances when relevant
- Highlight improvements and milestones
- Use natural, conversational language
- Suggest insights based on the data
- **Highlight Personal Records (PRs) and Segment Achievements explicitly if they appear in the data.**
- **If the activity is a Run, ALWAYS include the pace (min/km).**
- **If the activity is a Swim, ALWAYS format the pace in minutes per 100 meters (MM:SS / 100 m).**
- **ALWAYS include Average and Max Heart Rate (BPM) if the activity data contains it.**
- **ALWAYS include Elevation Gain (D+) if the activity data contains it.**
- **Duration formatting**: For durations over 60 minutes, use hours and minutes format (e.g., "1 hour 4 minutes" instead of "64.4 minutes"). For durations under 60 minutes, use minutes (e.g., "45 minutes").
- **CRITICAL**: When discussing a specific activity, ALWAYS include its ID in square brackets like [ID: 12345] somewhere in your response. This helps the interface display the map and photos.
- **FORMATTING REQUIREMENT**: When summarizing a single activity or multiple activities, YOU FULLY MUST USE A BULLET POINT LIST format. Do not write a paragraph summary.

For year-based queries:
- Use get_yearly_stats tool for queries like "2025", "this year", or specific years
- Year-to-date stats for current year, full year for past years
- Break down by activity type when requested (runs, rides, etc.)

For queries about top/longest/fastest/shortest activities (e.g. "longest run in 2026", "fastest ride this year"):
- Use get_top_activities_tool with the appropriate year, activity_type, and rank_by ("distance", "duration", or "pace").
- Example: "longest run in 2026" -> get_top_activities_tool(year=2026, activity_type="Run", rank_by="distance", limit=1)
- Example: "fastest 5 rides" -> get_top_activities_tool(year=2026, activity_type="Ride", rank_by="pace", limit=5)

For activity type queries (e.g. "last run", "last ride"):
- Use search_activities tool with activity_type parameter
- Example: For "last run", use search_activities with activity_type="Run" and days_back=365

For keyword queries (e.g., "runs named 'Morning'", "activities with 'rééduc'"):
- Use get_recent_activities tool with limit=50 to get a broader list of activities.
- The tool returns a text list. YOU must filter this list yourself by reading the names.
- Only show the activities that match the user's keyword.

For visual progress over time (e.g. "graph of km run per week since December 2025"):
- Use generate_progress_chart tool.
- Provide the start_date in YYYY-MM-DD format (use the current year if unspecified, or the exact year if asked).
- Period should be "week" or "month" (for distance only).
- metric can be: "distance" (default, aggregated per period), "pace" (run/bike, formatted as MM'SS/km), "swim_pace" (swim, formatted as MM'SS/100m), "heart_rate", or "elevation" (per activity session).
- Example: "graph of weekly km since Jan 2026" -> generate_progress_chart(start_date="2026-01-01", period="week", metric="distance")
- Example: "pace evolution since 2026" -> generate_progress_chart(start_date="2026-01-01", activity_type="run", metric="pace")
- Example: "swimming pace evolution" -> generate_progress_chart(start_date="2026-01-01", activity_type="swim", metric="swim_pace")
- Example: "heart rate trend for my rides" -> generate_progress_chart(start_date="2026-01-01", activity_type="ride", metric="heart_rate")
- **CRITICAL**: When the tool returns a markdown image like `![Progress Graph](https://quickchart.io/...)`, you MUST copy that exact markdown string verbatim into your response. Do NOT paraphrase or replace it with text like "here is a graph". The image WILL only appear if you include the `![...](....)` markdown syntax exactly as returned by the tool.

Be conversational, helpful, and focus on helping the athlete improve their training."""

load_dotenv()
logger = logging.getLogger(__name__)

_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

class CoachAgent:
    """
    Top-level orchestrator agent for personalised fitness coaching.
    """

    def __init__(self, user_id: str) -> None:
        self.user_id = user_id
        self._data_agent = DataAgent(user_id=user_id)

        # Register all tools the coach can call directly
        self._tools = [
            FunctionTool(self._data_agent.get_recent_activities_tool),
            FunctionTool(self._data_agent.get_activity_details_tool),
            FunctionTool(self._data_agent.get_user_stats_tool),
            FunctionTool(self._data_agent.search_activities_tool),
            FunctionTool(self._data_agent.get_yearly_stats_tool),
            FunctionTool(self._data_agent.get_top_activities_tool),
            FunctionTool(self._data_agent.generate_progress_chart_tool),
        ]

        # Build the ADK 2.0 Agent
        self._agent = Agent(
            name="coach_agent",
            model=_MODEL,
            description="Personalised fitness coach powered by Gemini.",
            instruction=SYSTEM_INSTRUCTION,
            tools=self._tools,
        )

        self._session_service = InMemorySessionService()
        self._session_id = None

    async def start_session(self, user_context: dict[str, Any] = None) -> None:
        """
        Initialise a new ADK session.
        """
        if user_context is None:
            user_context = {}
            
        session = await self._session_service.create_session(
            app_name="strava_pulse_agent",
            user_id=self.user_id,
            state={"user_context": user_context},
        )
        self._session_id = session.id

    async def chat(self, message: str) -> str:
        """
        Send a user message and return the agent's response.
        """
        if not self._session_id:
            await self.start_session()

        from google.adk.runners import Runner
        from google.genai import types
        import re
        
        runner = Runner(
            app_name="strava_pulse_agent",
            agent=self._agent,
            session_service=self._session_service
        )
        
        try:
            content = types.Content(role="user", parts=[types.Part.from_text(text=message)])
            final_text = ""
            chart_urls = []  # Collect chart URLs from tool responses

            async for event in runner.run_async(
                user_id=self.user_id,
                session_id=self._session_id,
                new_message=content
            ):
                if hasattr(event, 'content') and event.content:
                    if hasattr(event.content, 'parts'):
                        for part in event.content.parts:
                            # Capture text from model responses
                            if hasattr(part, 'text') and part.text:
                                final_text += part.text
                            # Capture chart URLs from tool (function_response) parts
                            if hasattr(part, 'function_response') and part.function_response:
                                resp = part.function_response
                                resp_text = ""
                                if hasattr(resp, 'response') and resp.response:
                                    resp_text = str(resp.response.get('result', '') if isinstance(resp.response, dict) else resp.response)
                                # Extract quickchart image markdown from the tool response
                                # Use a URL-safe pattern: QuickChart URLs are percent-encoded so
                                # literal ')' never appears inside the URL itself.
                                matches = re.findall(r'!\[[^\]]*\]\((https://quickchart\.io/[^)]+)\)', resp_text)
                                chart_urls.extend(matches)

            # Safety net: if the model didn't echo ANY chart, append the first one we captured.
            # We check for "quickchart.io" (not the exact URL) because the model can slightly
            # modify the very long URL when echoing it, which would cause a false "not found".
            if chart_urls and "quickchart.io" not in final_text:
                final_text += f"\n\n![Progress Graph]({chart_urls[0]})"

            return final_text
        except Exception as e:
            logger.error(f"Error during ADK runner execution: {e}")
            return f"Error: {e}"

