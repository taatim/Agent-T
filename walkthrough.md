# Agent T - Active Negotiator Evolution Walkthrough

## Completed Features
1. **Interactive State Machine (`negotiator.py`)**:
   - Implemented `NegotiatorAgent` with states: `CONNECTION`, `INTELLIGENT_LISTENING`, `PII_TRAP`, `NEGOTIATING`.
   - Transitions handles "Latency Masking" and "Human Handoff".

2. **Simulation Mode**:
   - `MockCallClient` simulates Azure Communication Services.
   - Env var `SIMULATION_MODE=true` switches between real/mock.
   - Frontend allows injecting "Doctor's questions".
   - **Simulation Logic**: Hardcoded PII triggers ("date of birth", "name") added to `agent_logic.py` to test the trap without real LLM keys.

3. **PII Trap ("The Mouth" & "The Brain")**:
   - Detects PII requests via LLM function calling (or simulation triggers).
   - Speaks "Of course, hold on..." (Latency Masking).
   - Websocket pushes `INPUT_NEEDED` to frontend.
   - Frontend Modal collects sensitive data.
   - Agent speaks injected data immediately without storage.

4. **Session Management (Hang Up & Reconnect)**:
   - **Hang Up Button**: Added to frontend to terminate active calls.
   - **State Cleanup**: `/hangup` endpoint clears `call_agents` registry.
   - **Stability Fix**: Resolved server crash by ensuring `static` directory exists.

## Verification Results
### Automated Tests
Run via `docker run --rm ... agent-t python -m pytest test_integration.py`
```
test_integration.py .                                                    [100%]
======================== 1 passed, 2 warnings in 1.61s =========================
```

### Manual Verification Steps (Simulation Mode)
1. **Start Container**:
   ```bash
   docker run -p 8000:8000 -e SIMULATION_MODE=true --env-file .env agent-t
   ```
2. **Open Frontend**: `http://localhost:8000`
3. **Initiate Call**: Click "INITIATE CALL". Status changes to connected.
4. **Trigger PII Trap**:
   - In "Simulation Tools" input: "Do you have his date of birth?"
   - Click "Inject Audio".
5. **Observe**:
   - **Modal pops up "⚠️ HUMAN INPUT REQUIRED: Date of Birth"**
   - ![PII Modal](file:///Users/taatimannem/.gemini/antigravity/brain/52cb44c1-84bc-46b9-bd9a-a039bcbc340c/after_injection_state_1767540676038.png)
   - Live Feed shows "Agent: Of course, hold on..."
6. **Secure Submit**:
   - Type "January 1st 1990" in modal.
   - Click "SECURE SUBMIT".
   - Live Feed shows "Agent: ...here it is: January 1st 1990"
7. **Hang Up & Reconnect**:
   - Click **HANG UP**. Status confirms "Call ended".
   - Click **INITIATE CALL** immediately.
   - Status confirms "Call initiated successfully".

## Critical Files
- [negotiator.py](file:///Volumes/Expansion/development/generalapps/agentT/negotiator.py)
- [app.py](file:///Volumes/Expansion/development/generalapps/agentT/app.py)
- [templates/index.html](file:///Volumes/Expansion/development/generalapps/agentT/templates/index.html)
- [agent_logic.py](file:///Volumes/Expansion/development/generalapps/agentT/agent_logic.py)
