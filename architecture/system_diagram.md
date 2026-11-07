# Pulse AI Coach — System Architecture (ADK 2.0 Production)

This document describes the complete architecture and real-time execution flow of the **Pulse Strava AI Coach**, built on **Google ADK 2.0** + **Gemini 2.5 Flash**.

---

## 🏗️ System Overview

This diagram represents your exact production topology. The application uses a single-agent orchestrator (`CoachAgent`) that directly triggers highly optimized database tools from `DataAgent` in-memory.

```mermaid
graph TD
    subgraph "🌐 Client Layer"
        U(["👤 Athlete"])
        UI["React Chat UI\n(Vite + TypeScript)\nMarkdown · Map Sidebars · Pace Charts"]
    end

    subgraph "🔐 Auth Layer"
        JWT["JWT Cookie Auth\n24h expiry · HS256"]
        SM[("🔑 Secret Manager\nCloud Run env-vars\nGemini API · Strava Secret")]
    end

    subgraph "🚀 FastAPI Server — server.py"
        EP_CHAT["POST /chat\nOrchestrate conversation"]
        EP_AUTH["POST /api/login\nGET /api/check-auth"]
        EP_WH["POST /webhook/strava\nActivity sync webhook"]
        EP_STAT["GET /api/status\nHealth check"]
    end

    subgraph "🧠 Agent Layer — pulse_agent/"
        CA["CoachAgent\n(google_adk.Agent)\nSystem prompt orchestrator"]
        Runner["ADK Runner\nExecutes local tool flow"]
        DA["DataAgent\nPython tool helper class"]
        
        CA -- "Registers Tools" --> DA
    end

    subgraph "💾 Data Layer"
        FS[("📦 Firestore\nUser activity cache")]
        SA[["🏃 Strava API v3\nOAuth token refresh\nPhoto downloads"]]
    end

    %% Client Interactions
    U -->|1. Interactive Chat| UI
    UI -->|2. HTTP POST| EP_CHAT
    EP_CHAT -->|3. run_async| Runner

    %% Agent Invocation
    Runner <-->|4. Runs agent / returns tool calls| CA
    Runner -->|5. Executes local tools| DA
    
    %% Data retrieval
    DA -->|6. Queries Cache| FS
    EP_WH -->|7. Trigger Incremental Sync| FS
    EP_WH -->|8. Fetch New Activity| SA
    DA -.->|9. Sync Scripts / Photos| SA
    SA -->|10. Webhook Event: Activity Upload| EP_WH
```

---

## 🔄 Real-Time Chat & Tool Execution Flow

This sequence diagram illustrates exactly how `server.py` routes chats through the ADK 2.0 `Runner` and triggers the local in-process `DataAgent` tools to query Firestore.

```mermaid
sequenceDiagram
    autonumber
    actor Athlete as 👤 Athlete
    participant UI as 📱 React Chat UI
    participant Server as 🚀 FastAPI Server (server.py)
    participant Runner as 🤖 ADK Runner (coach_agent.py)
    participant Gemini as 🧠 Gemini 2.5 Flash
    participant DA as 📊 DataAgent (data_agent.py)
    participant DB as 📦 Firestore Cache

    Athlete->>UI: Types "What was my last run?"
    UI->>Server: POST /chat { message: "..." }
    Server->>Runner: chat(message) inside FastAPI context
    
    Note over Runner, Gemini: 1. Intent Matching
    Runner->>Gemini: Prompt + Registered Python Tool Schemas
    Gemini->>Runner: Yields ToolRequest: get_recent_activities_tool(limit=1)
    
    Note over Runner, DA: 2. Local In-Memory Tool Execution
    Runner->>DA: Invokes method: get_recent_activities_tool(limit=1)
    DA->>DB: Query user partitioned collection
    DB-->>DA: Return raw activity dictionary
    DA-->>Runner: Return formatted summary text
    
    Note over Runner, Gemini: 3. Output Synthesis
    Runner->>Gemini: Return FunctionResponse(text)
    Gemini-->>Runner: Stream final conversational markdown
    
    Note over Runner: 4. Visual Safeguard Check
    Runner->>Runner: Domain check: is 'quickchart.io' in text?
    
    Runner-->>Server: Return final response payload
    Server-->>UI: Response: { text: "...", activity: { map, photos } }
    UI->>Athlete: Renders chat response + Side Panel Map
```

---

## 📊 QuickChart Visual Formatting Hack

Since standard JSON serialization (`json.dumps`) quotes all function literals (which crashes Chart.js formatting parameters), we use the **Placeholder Injection Pattern** to support perfect `MM:SS` ticks for running and swimming:

```mermaid
flowchart TD
    A["1. Create Chart Configuration Dict"] -->|callback: '__PACE_FMT_CB__'| B["2. Run json.dumps()"]
    B -->|Quotes string: '\"__PACE_FMT_CB__\"'| C["3. Post-Serialization String Replace"]
    C -->|Inject unquoted JS: function(val){...}| D["4. URL-Encode configuration string"]
    D -->|Send as image parameter| E["5. Public QuickChart URL rendered in browser"]
```

---

## ⚡ Firestore Caching Paradigm (Rate Limit Protection)

To shield the agent from Strava API's strict rate limits (**100 requests per 15 minutes**), data fetching is split into a **read-optimized path** and an **event-driven write path**:

```
[Read-Optimized Path (Chat / Low Latency)]
Athlete Chat ──> FastAPI ──> DataAgent ──> Firestore Cache (Sub-second query)

[Event-Driven Write Path (Sync / Background)]
Strava Activity Upload ──> Webhook Trigger ──> FastAPI Webhook ──> Firestore Upsert
```
