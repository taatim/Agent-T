import pytest
import asyncio
import json
from unittest.mock import MagicMock, AsyncMock
import negotiator
from negotiator import NegotiatorAgent, NegotiatorState
from app import ws_manager

@pytest.mark.asyncio
async def test_pii_trap_flow():
    """
    Test that when LLM requests PII:
    1. State changes to PII_TRAP
    2. Latency Masking text is returned
    3. WebSocket requests input
    4. Human Input is injected and spoken
    """
    # Mock dependencies
    mock_ws = MagicMock()
    mock_ws.broadcast_transcript = AsyncMock()
    mock_ws.request_pii = AsyncMock()
    
    conn_id = "test_conn_id"
    agent = NegotiatorAgent(mock_ws, conn_id)
    
    # SETUP: Transition to Listening so it accepts input
    agent.state = NegotiatorState.INTELLIGENT_LISTENING

    # Mock LLM response to force PII_REQUEST
    agent.voice_agent.process_audio_transcript = AsyncMock(return_value={
        "type": "PII_REQUEST",
        "field": "Date of Birth"
    })
    
    # Step 1 & 2: Receive Audio triggering PII
    logger_mock = MagicMock()
    
    # Simulate processing event
    action = await agent.process_event("RecognizeCompleted", "Do you have his date of birth?")
    
    assert agent.state == NegotiatorState.PII_TRAP
    assert action is not None
    assert action['type'] == 'PII_TRAP_sequence'
    assert "Of course" in action['masking_text']
    assert action['field'] == "Date of Birth"
    
    # Step 3 & 4: Human Input Injection
    # Call handle_human_input directly
    response = await agent.handle_human_input("January 1st 1990")
    
    assert response['type'] == 'SPEAK'
    assert "January 1st 1990" in response['text']
    assert "...here it is" in response['text']
    
    # Verify State transition back
    assert agent.state == NegotiatorState.NEGOTIATING

if __name__ == "__main__":
    import sys
    sys.exit(pytest.main(["-v", __file__]))
