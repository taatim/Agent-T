import logging
import uuid
import asyncio
from unittest.mock import MagicMock

logger = logging.getLogger("AgentT_Mock")

class MockCallConnection:
    def __init__(self, call_connection_id, callback_url, event_callback):
        self.call_connection_id = call_connection_id
        self.callback_url = callback_url
        self.event_callback = event_callback
    
    def play_media(self, play_source, **kwargs):
        text = play_source.text
        logger.info(f"[MOCK AUDIO OUT] >>> Playing logic: {text}")
        
        # Simulate PlayCompleted event after small delay
        asyncio.create_task(self._simulate_event('Microsoft.Communication.PlayCompleted', {"status": "success"}))
    
    def start_recognizing_media(self, input_type, target_participant, **kwargs):
        logger.info("[MOCK LISTENING] >>> listening...")
        pass

    async def _simulate_event(self, event_type, data):
        await asyncio.sleep(0.5)
        event = {
            "type": event_type,
            "callConnectionId": self.call_connection_id,
            "data": data
        }
        if self.event_callback:
            await self.event_callback(event)

class MockCallClient:
    def __init__(self, connection_string):
        self.connections = {}
        self.app_callback = None 

    def set_app_callback(self, callback):
        self.app_callback = callback

    def create_call(self, call_invite, callback_url, **kwargs):
        conn_id = str(uuid.uuid4())
        logger.info(f"[MOCK] Creating call. ID: {conn_id}")
        
        connection = MockCallConnection(conn_id, callback_url, self.app_callback)
        self.connections[conn_id] = connection
        
        # Simulate Connected
        # Check if target is a PhoneNumberIdentifier (has raw_id) or just string
        target_val = getattr(call_invite.target, 'raw_id', str(call_invite.target))

        asyncio.create_task(connection._simulate_event(
            'Microsoft.Communication.CallConnected', 
            {"participants": [{"identifier": {"phoneNumber": {"value": target_val}}}]}
        ))
        
        mock_result = MagicMock()
        mock_result.call_connection_id = conn_id
        return mock_result

    def get_call_connection(self, call_connection_id):
        return self.connections.get(call_connection_id)

    def answer_call(self, incoming_call_context, callback_url, **kwargs):
        logger.info("[MOCK] Answering call...")
        conn_id = str(uuid.uuid4())
        if "simulated_id" in incoming_call_context:
             conn_id = incoming_call_context
        
        connection = MockCallConnection(conn_id, callback_url, self.app_callback)
        self.connections[conn_id] = connection
        
        asyncio.create_task(connection._simulate_event('Microsoft.Communication.CallConnected', {}))
        return

    async def simulate_inbound_speech(self, connection_id, text):
        if connection_id in self.connections:
            await self.connections[connection_id]._simulate_event(
                'Microsoft.Communication.RecognizeCompleted', 
                {"recognitionType": "speech", "speechResult": {"speech": text}}
            )
        else:
            logger.error(f"[MOCK] Connection {connection_id} not found for speech simulation.")
