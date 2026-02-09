"""Web Observatory Server for UNTANGLE.

Provides real-time visibility into marathon execution via:
- REST API for status, metrics, history
- WebSocket for live event streaming
- Static file serving for dashboard UI
"""

import asyncio
import json
import threading
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

# Event buffer and state
_event_buffer: deque[dict] = deque(maxlen=1000)
_llm_calls: deque[dict] = deque(maxlen=100)  # Full LLM call history
_llm_reasoning: deque[dict] = deque(maxlen=50)  # Recent LLM reasoning/thinking
_files_touched: dict[str, dict] = {}  # path -> {action, timestamp}
_current_state: dict[str, Any] = {
    "phase": "init",
    "cycle": 0,
    "max_cycles": 10,
    "step_number": 0,
    "total_steps": 0,
    "current_step": None,
    "start_time": None,
    "metrics": {
        "cost": 0.0,
        "tokens": 0,
        "llm_calls": 0,
        "decisions": 0,
        "tools": 0,
    },
    "plan_steps": [],
    "current_iteration": None,  # Current tool loop iteration info
    "latest_reasoning": None,  # Most recent LLM reasoning
}

# WebSocket clients
_ws_clients: set[WebSocket] = set()
_ws_lock = asyncio.Lock()

# Store the uvicorn event loop for cross-thread broadcasting
_server_loop: asyncio.AbstractEventLoop | None = None


def _serialize_state(state: dict[str, Any]) -> dict[str, Any]:
    """Create a JSON-serializable copy of state, converting datetime objects."""
    result = {}
    for key, value in state.items():
        if isinstance(value, datetime):
            result[key] = value.isoformat()
        elif isinstance(value, dict):
            result[key] = _serialize_state(value)
        elif isinstance(value, list):
            result[key] = [_serialize_state(v) if isinstance(v, dict) else v for v in value]
        else:
            result[key] = value
    return result

# FastAPI app
app = FastAPI(title="UNTANGLE Observatory", version="1.0.0")


_heartbeat_task: asyncio.Task | None = None

HEARTBEAT_INTERVAL = 5  # seconds


async def _heartbeat_loop() -> None:
    """Broadcast status heartbeat every HEARTBEAT_INTERVAL seconds."""
    while True:
        await asyncio.sleep(HEARTBEAT_INTERVAL)
        try:
            # Calculate elapsed time
            elapsed = None
            if _current_state["start_time"]:
                elapsed = (datetime.now(timezone.utc) - _current_state["start_time"]).total_seconds()

            heartbeat = {
                "type": "heartbeat",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "data": {
                    "phase": _current_state["phase"],
                    "cycle": _current_state["cycle"],
                    "max_cycles": _current_state["max_cycles"],
                    "step_number": _current_state["step_number"],
                    "total_steps": _current_state["total_steps"],
                    "current_step": _current_state["current_step"],
                    "metrics": _current_state["metrics"],
                    "elapsed_seconds": elapsed,
                },
            }
            await _broadcast(heartbeat)
        except Exception:
            pass


@app.on_event("startup")
async def startup_event():
    """Capture the event loop on startup and start heartbeat."""
    global _server_loop, _heartbeat_task
    _server_loop = asyncio.get_running_loop()
    _heartbeat_task = asyncio.create_task(_heartbeat_loop())


@app.on_event("shutdown")
async def shutdown_event():
    """Cancel heartbeat task on shutdown."""
    global _heartbeat_task
    if _heartbeat_task:
        _heartbeat_task.cancel()
        try:
            await _heartbeat_task
        except asyncio.CancelledError:
            pass

# CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Event Handler (EventBus subscriber) ---

def on_event(event: Any) -> None:
    """Handle events from EventBus. Called synchronously from marathon process."""
    try:
        event_dict = {
            "type": event.type.value,
            "timestamp": event.timestamp.isoformat(),
            "data": event.data,
        }
        _event_buffer.append(event_dict)

        # Update state based on event type
        _update_state(event.type.value, event.data)

        # Schedule broadcast to WebSocket clients using the stored server loop
        if _server_loop is not None:
            asyncio.run_coroutine_threadsafe(_broadcast(event_dict), _server_loop)

    except Exception as e:
        print(f"Observatory event error: {e}")


def _update_state(event_type: str, data: dict) -> None:
    """Update current state based on event."""
    if event_type == "phase_change":
        _current_state["phase"] = data.get("to_phase", _current_state["phase"])

    elif event_type == "cycle_update":
        _current_state["cycle"] = data.get("cycle", _current_state["cycle"])
        _current_state["max_cycles"] = data.get("max_cycles", _current_state["max_cycles"])
        _current_state["plan_steps"] = data.get("plan_steps", [])

    elif event_type == "step_update":
        _current_state["current_step"] = {
            "name": data.get("step_name"),
            "target": data.get("target"),
            "status": data.get("status"),
            "retry": data.get("retry", 0),
        }
        # Track step progress
        if "step_number" in data:
            _current_state["step_number"] = data["step_number"]
        if "total_steps" in data:
            _current_state["total_steps"] = data["total_steps"]

    elif event_type == "llm_call":
        _current_state["metrics"]["llm_calls"] += 1
        _current_state["metrics"]["tokens"] += data.get("tokens_in", 0) + data.get("tokens_out", 0)
        _current_state["metrics"]["cost"] += data.get("cost", 0)
        # Store full LLM call
        _llm_calls.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **data,
        })

    elif event_type == "tool_call":
        _current_state["metrics"]["tools"] += 1

    elif event_type == "decision":
        _current_state["metrics"]["decisions"] += 1

    elif event_type == "file_read":
        path = data.get("path", "")
        _files_touched[path] = {"action": "read", "timestamp": datetime.now(timezone.utc).isoformat()}

    elif event_type == "file_write":
        path = data.get("path", "")
        _files_touched[path] = {"action": "write", "timestamp": datetime.now(timezone.utc).isoformat()}

    elif event_type == "llm_reasoning":
        # Store LLM reasoning for the AI Thinking panel
        reasoning_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "iteration": data.get("iteration"),
            "reasoning": data.get("reasoning", ""),
            "tool_calls": data.get("tool_calls", []),
            "context": data.get("context", ""),
        }
        _llm_reasoning.append(reasoning_entry)
        _current_state["latest_reasoning"] = reasoning_entry

    elif event_type == "iteration_update":
        # Track tool loop iteration status
        _current_state["current_iteration"] = {
            "tool": data.get("tool"),
            "success": data.get("success"),
            "reasoning": data.get("reasoning"),
            "result_preview": data.get("result_preview", "")[:200],
            "next_action": data.get("next_action"),
        }


async def _broadcast(event: dict) -> None:
    """Broadcast event to all WebSocket clients."""
    async with _ws_lock:
        dead_clients = set()
        for ws in _ws_clients:
            try:
                await ws.send_json(event)
            except Exception:
                dead_clients.add(ws)
        _ws_clients.difference_update(dead_clients)


# --- REST Endpoints ---

@app.get("/api/status")
async def get_status() -> dict:
    """Get current execution status."""
    elapsed = None
    if _current_state["start_time"]:
        elapsed = (datetime.now(timezone.utc) - _current_state["start_time"]).total_seconds()

    return {
        "phase": _current_state["phase"],
        "cycle": _current_state["cycle"],
        "max_cycles": _current_state["max_cycles"],
        "current_step": _current_state["current_step"],
        "step_number": _current_state["step_number"],
        "total_steps": _current_state["total_steps"],
        "elapsed_seconds": elapsed,
        "plan_steps": _current_state["plan_steps"],
    }


@app.get("/api/metrics")
async def get_metrics() -> dict:
    """Get budget and execution metrics."""
    return _current_state["metrics"]


@app.get("/api/events")
async def get_events(limit: int = 100, offset: int = 0, event_type: str | None = None) -> dict:
    """Get historical events with optional filtering."""
    events = list(_event_buffer)

    if event_type:
        events = [e for e in events if e["type"] == event_type]

    total = len(events)
    events = events[offset:offset + limit]

    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "events": events,
    }


@app.get("/api/llm-calls")
async def get_llm_calls(limit: int = 20) -> dict:
    """Get full LLM call history (not truncated)."""
    calls = list(_llm_calls)[-limit:]
    return {
        "total": len(_llm_calls),
        "calls": calls,
    }


@app.get("/api/files")
async def get_files() -> dict:
    """Get files touched in current session."""
    return {
        "files": [
            {"path": path, **info}
            for path, info in sorted(_files_touched.items(), key=lambda x: x[1]["timestamp"], reverse=True)
        ]
    }


@app.get("/api/current-step")
async def get_current_step() -> dict:
    """Get current step details."""
    return _current_state["current_step"] or {"name": None, "target": None, "status": "idle"}


@app.get("/api/reasoning")
async def get_reasoning(limit: int = 20) -> dict:
    """Get recent LLM reasoning/thinking entries."""
    entries = list(_llm_reasoning)[-limit:]
    return {
        "total": len(_llm_reasoning),
        "latest": _current_state.get("latest_reasoning"),
        "current_iteration": _current_state.get("current_iteration"),
        "entries": entries,
    }


# --- WebSocket ---

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """WebSocket endpoint for real-time events."""
    await websocket.accept()

    async with _ws_lock:
        _ws_clients.add(websocket)

    try:
        # Send current state on connect (serialize to handle datetime objects)
        await websocket.send_json({
            "type": "init",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": {
                "state": _serialize_state(_current_state),
                "recent_events": list(_event_buffer)[-50:],
            },
        })

        # Keep connection alive
        while True:
            try:
                # Wait for ping/pong or client messages
                await asyncio.wait_for(websocket.receive_text(), timeout=30)
            except asyncio.TimeoutError:
                # Send ping to keep connection alive
                await websocket.send_json({"type": "ping"})

    except WebSocketDisconnect:
        pass
    finally:
        async with _ws_lock:
            _ws_clients.discard(websocket)


# --- Static Files ---

STATIC_DIR = Path(__file__).parent / "static"


@app.get("/")
async def get_dashboard() -> HTMLResponse:
    """Serve the dashboard HTML."""
    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text())
    return HTMLResponse(content="<h1>Dashboard not found</h1>", status_code=404)


# --- Server Control ---

_server_thread: threading.Thread | None = None


def set_start_time(start_time: datetime) -> None:
    """Set the start time for the marathon timer.

    Called from marathon.py when resuming a marathon to restore the
    original start time for accurate elapsed time display.
    """
    _current_state["start_time"] = start_time


def start_server(port: int = 8080, daemon: bool = True) -> threading.Thread:
    """Start the observatory server in a background thread."""
    import uvicorn

    global _server_thread

    # Set start time only if not already set (preserve on resume)
    if _current_state["start_time"] is None:
        _current_state["start_time"] = datetime.now(timezone.utc)

    # Subscribe to EventBus
    try:
        from src.cli.events import EventBus
        bus = EventBus()
        bus.subscribe(on_event)
    except Exception as e:
        print(f"Warning: Could not subscribe to EventBus: {e}")

    def run_server():
        uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")

    _server_thread = threading.Thread(target=run_server, daemon=daemon)
    _server_thread.start()

    return _server_thread


def run_server(port: int = 8080) -> None:
    """Run the observatory server (blocking)."""
    import uvicorn

    # Set start time only if not already set (preserve on resume)
    if _current_state["start_time"] is None:
        _current_state["start_time"] = datetime.now(timezone.utc)

    # Subscribe to EventBus
    try:
        from src.cli.events import EventBus
        bus = EventBus()
        bus.subscribe(on_event)
    except Exception as e:
        print(f"Warning: Could not subscribe to EventBus: {e}")

    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
