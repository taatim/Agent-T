import os
from dotenv import load_dotenv

# Load env vars BEFORE importing any other local modules (like agent_logic)
# because they might init clients at import time using os.getenv
load_dotenv(override=True)

import logging
from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from azure.communication.callautomation import (
    CallAutomationClient, 
    CallInvite, 
    PhoneNumberIdentifier,
    TextSource
)
import asyncio
import json

from negotiator import NegotiatorAgent, NegotiatorState
from mocks.mock_call_client import MockCallClient 
# ^^ Ensure this import is available even if not used directly in real mode, 
# but we will use logic to switch.


# Logger setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("AgentT")

app = FastAPI()

# Mounts
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Websocket Manager
from fastapi import WebSocket, WebSocketDisconnect

class WebSocketManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket connected. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(f"WebSocket disconnected. Total: {len(self.active_connections)}")

    async def broadcast_transcript(self, message: str):
        for connection in self.active_connections:
            try:
                await connection.send_json({"type": "transcript", "data": message})
            except Exception as e:
                logger.error(f"Error broadcasting: {e}")

    async def request_pii(self, field: str):
        logger.info(f"Broadcasting INPUT_NEEDED for: {field}")
        for connection in self.active_connections:
            try:
                await connection.send_json({"type": "INPUT_NEEDED", "field": field})
            except Exception as e:
                logger.error(f"Error requesting PII: {e}")

    async def broadcast_status(self, status: str):
        for connection in self.active_connections:
            try:
                await connection.send_json({"type": "status_update", "status": status})
            except Exception as e:
                logger.error(f"Error broadcasting status: {e}")

ws_manager = WebSocketManager()

# Configuration
ACS_CONNECTION_STRING = os.getenv("ACS_CONNECTION_STRING")
CALLBACK_URI_HOST = os.getenv("CALLBACK_URI_HOST")
ACS_PHONE_NUMBER = os.getenv("ACS_PHONE_NUMBER")
TARGET_PHONE_NUMBER = os.getenv("TARGET_PHONE_NUMBER")
SIMULATION_MODE = os.getenv("SIMULATION_MODE", "false").lower() == "true"

# Initialize ACS Client
logger.info(f"Starting App. Simulation Mode: {SIMULATION_MODE}")

# CONFIG DEBUGGING
logger.info("----- CONFIGURATION CHECK -----")
logger.info(f"ACS_CONNECTION_STRING present: {bool(ACS_CONNECTION_STRING)}")
logger.info(f"CALLBACK_URI_HOST: {CALLBACK_URI_HOST}")
logger.info(f"Target Phone: {TARGET_PHONE_NUMBER}")
logger.info(f"Speech Endpoint: {os.getenv('AZURE_SPEECH_SERVICE_ENDPOINT')}")
logger.info(f"OpenAI Endpoint: {os.getenv('AZURE_OPENAI_SERVICE_ENDPOINT')}")
logger.info(f"OpenAI Model: {os.getenv('AZURE_OPENAI_DEPLOYMENT_MODEL')}")
logger.info(f"OpenAI Key present: {bool(os.getenv('AZURE_OPENAI_SERVICE_KEY'))}")
logger.info(f"Speech Key present: {bool(os.getenv('SPEECH_KEY'))}")
logger.info(f"Speech Region: {os.getenv('SPEECH_REGION')}")
logger.info("-------------------------------")

if SIMULATION_MODE:
    logger.info("Using Mock Call Client")
    acs_client = MockCallClient(ACS_CONNECTION_STRING) 
    # In mock, we might need a way to trigger events back to the app
    # The MockCallClient needs to know where to send events if it was a real service 
    # it would post to webhook. Here we can simulate that loop or direct call.
    # For now, we rely on the webhook endpoint receiving simulated posts if we fully mock network
    # OR we let the mock client call a callback function directly if we pass it.
    # For now, we rely on the webhook endpoint receiving simulated posts if we fully mock network
    # OR we let the mock client call a callback function directly if we pass it.
else:
    if not ACS_CONNECTION_STRING:
        raise ValueError("ACS_CONNECTION_STRING is missing")
    acs_client = CallAutomationClient.from_connection_string(ACS_CONNECTION_STRING)

# Store active agents by connection ID
call_agents = {}

# We need a way to pass the callback handler to the mock client if we are in sim mode
# so it can inject events.
if SIMULATION_MODE and isinstance(acs_client, MockCallClient):
    # Retrieve the logic function or wrapper to pass events
    async def internal_event_handler(event_data):
        await process_event_logic(event_data)
    
    acs_client.set_app_callback(internal_event_handler)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_json()
            if data.get("type") == "human_input":
                # Route to the appropriate agent. 
                # For now, we broadcast or send to the single active agent.
                # In single user mode, we just grab the first agent or last active.
                if call_agents:
                    # In a real app we'd need session mapping.
                    agent = list(call_agents.values())[-1] # Pick the latest
                    response = await agent.handle_human_input(data.get("text"))
                    
                    if response and response.get("type") == "SPEAK":
                        # We need to tell the mock client/ACS to speak this
                        # agent.connection_id
                        logger.info(f"Agent Speaking: {response['text']}")
                        await ws_manager.broadcast_transcript(f"Agent: {response['text']}")
                        
                        if SIMULATION_MODE:
                            # Just log it or simulate play complete
                             pass
                        else:
                             # Real ACS TextToSpeech call
                             await execute_action(response, agent.connection_id)
                             
            elif data.get("type") == "simulate_speech":
                # Trigger inbound speech for simulation
                text = data.get("text")
                if SIMULATION_MODE and call_agents:
                     conn_id = list(call_agents.keys())[-1]
                     await acs_client.simulate_inbound_speech(conn_id, text)

    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket Error: {e}")
    finally:
        ws_manager.disconnect(websocket)

from pydantic import BaseModel
from typing import Optional

class CallRequest(BaseModel):
    user_name: str
    target_phone: str  # Required - always from user input

@app.post("/call")
async def initiate_call(request: CallRequest):
    """Start the call to the doctor's office."""
    # Always use target_phone from user input
    target_val = request.target_phone
    source_val = ACS_PHONE_NUMBER or "+15550000000"
    
    target = PhoneNumberIdentifier(target_val)
    source = PhoneNumberIdentifier(source_val)
    
    callback_uri = f"{CALLBACK_URI_HOST}/api/callbacks"
    
    call_invite = CallInvite(target=target, source_caller_id_number=source)
    
    logging.info(f"Initiating call to {target_val} as {request.user_name}...")
    
    cog_endpoint = os.getenv("AZURE_SPEECH_SERVICE_ENDPOINT")
    if not cog_endpoint:
        logging.error("AZURE_SPEECH_SERVICE_ENDPOINT is not set.")
        raise ValueError("AZURE_SPEECH_SERVICE_ENDPOINT configuration missing.")

    # CallAutomationCreateCallOptions is implicit in kwargs for create_call in Python SDK
    # verifying usage: create_call(call_invite, callback_url, cognitive_services_endpoint=...)
    
    try:
        result = acs_client.create_call(
            call_invite, 
            callback_url=callback_uri,
            cognitive_services_endpoint=cog_endpoint
        )
        
        logging.info(f"Call initiated. Connection ID: {result.call_connection_id}")
        
        # Initialize Negotiator Agent with User Name and Target Phone
        call_agents[result.call_connection_id] = NegotiatorAgent(
            ws_manager, 
            result.call_connection_id, 
            request.user_name,
            callback_phone=ACS_PHONE_NUMBER,
            target_phone=target_val
        )
        
        return {"call_connection_id": result.call_connection_id}
    except Exception as e:
        logger.error(f"Failed to initiate call: {e}")
        # Return error response?
        # FastAPI handles exceptions but good to log
        raise e

@app.post("/hangup")
async def hangup_call():
    """End all active calls and clean up state."""
    logger.info("Hangup requested. Clearing all agents.")
    current_calls = list(call_agents.keys())
    for call_id in current_calls:
        try:
            # terminating call in ACS/Mock
            # In simulation, we might need explicit cleanup if mock client keeps state
            logger.info(f"Terminating call {call_id}")
            # If we had access to call object, we'd call hang_up()
            # For now, just remove from memory
        except Exception as e:
            logger.error(f"Error hanging up {call_id}: {e}")
            
    call_agents.clear()
    
    # Notify frontend
    await ws_manager.broadcast_transcript("System: Call ended.")
    return {"status": "all calls terminated"}

@app.post("/api/callbacks")
async def callback_handler(request: Request):
    """Handle ACS Webhooks."""
    raw_json = await request.json()
    logger.info(f"Raw Webhook Payload: {json.dumps(raw_json)}")
    
    # Normalize to list
    if isinstance(raw_json, list):
        events = raw_json
    else:
        events = [raw_json]
    
    for event in events:
        await process_event_logic(event)
    
    return {"status": "ok"}

async def process_event_logic(event):
    event_type = event.get('type')
    data = event.get('data', {})
    call_connection_id = event.get('callConnectionId') or data.get('callConnectionId')
    
    agent = call_agents.get(call_connection_id)
    
    if event_type == 'Microsoft.Communication.CallDisconnected':
         logger.info(f"Received CallDisconnected for {call_connection_id}")
         call_agents.pop(call_connection_id, None)
         await ws_manager.broadcast_transcript("System: Call Disconnected.")
         await ws_manager.broadcast_status("DISCONNECTED")
         return

    if not agent:
        logger.warning(f"Event received for unknown connection: {call_connection_id}")
        return

    # Check for meaningful data
    # RecognizeCompleted has text in 'result' -> 'text' or similar depending on version...
    # But in our Mock, we pass text directly in 'data' -> 'speechResult' -> 'speech' sometimes?
    # Let's standardize:
    payload = None
    
    # MOCK Standardization matches Azure shape roughly
    if event_type == 'Microsoft.Communication.RecognizeCompleted':
        # data might be the whole recognition result
        # In mock, we sent {"recognitionType": "speech", "speechResult": {"speech": text}}
        if 'speechResult' in data:
            payload = data['speechResult'].get('speech')
        else:
            payload = data
            
        # Trigger Agent Logic
        action = await agent.process_event('RecognizeCompleted', payload)
        if action:
            await execute_action(action, call_connection_id)
            
    elif event_type == 'Microsoft.Communication.CallConnected':
        action = await agent.process_event('CallConnected', None)
        if action:
            await execute_action(action, call_connection_id)

    elif event_type == 'Microsoft.Communication.PlayStarted':
        # Mark playback as active to prevent recognition restarts from interrupting
        if agent:
             agent.playback_active = True
        logger.info(f"PlayStarted for {call_connection_id}. Playback Active = True.")

    elif event_type == 'Microsoft.Communication.PlayCompleted':
        # After agent finishes speaking, start listening for user speech
        # "Always On" - maintain listening even if in PII_TRAP
        if agent:
             agent.playback_active = False
             
             # Check if we just left a voicemail - if so, HANG UP
             if hasattr(agent, 'state') and agent.state == NegotiatorState.LEAVING_VOICEMAIL:
                 logger.info(f"Voicemail left. Hanging up call {call_connection_id}.")
                 await ws_manager.broadcast_transcript("System: Voicemail left. Hanging up.")
                 conn = acs_client.get_call_connection(call_connection_id)
                 if conn:
                     conn.hang_up(is_for_everyone=True)
                 return

        logger.info(f"PlayCompleted for {call_connection_id}. Playback Active = False. Starting speech recognition...")
        
        conn = acs_client.get_call_connection(call_connection_id)
        if conn and agent:
            from azure.communication.callautomation import RecognizeInputType
            from azure.communication.callautomation import PhoneNumberIdentifier as ACSPhoneNumberIdentifier
            target_phone = agent.target_phone
            try:
                conn.start_recognizing_media(
                    input_type=RecognizeInputType.SPEECH,
                    target_participant=ACSPhoneNumberIdentifier(target_phone),
                    speech_language="en-US",
                    end_silence_timeout=1,
                    initial_silence_timeout=10
                )
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Failed to start recognition: {error_msg}")
                if "8522" in error_msg or "Participant not found" in error_msg:
                    await ws_manager.broadcast_transcript(f"System: Error - Participant not found. The phone number {target_phone} may be invalid or not connected.")
                else:
                    await ws_manager.broadcast_transcript(f"System: Error starting speech recognition - {error_msg}")
                # Hang up the call
                try:
                    conn.hang_up(is_for_everyone=True)
                except:
                    pass
                await ws_manager.broadcast_status("DISCONNECTED")

    elif event_type == 'Microsoft.Communication.RecognizeFailed':
        # Handle recognition failure - restart listening
        error_code = data.get('resultInformation', {}).get('subCode', 0)
        error_msg = data.get('resultInformation', {}).get('message', 'Unknown error')
        
        # Check if we are currently speaking (PlayStarted but not PlayCompleted)
        # If so, DO NOT restart recognition, as it might interrupt the playback
        if agent and getattr(agent, 'playback_active', False):
             logger.info(f"RecognizeFailed ({error_code}) during active playback. Suppressing restart to avoid interruption.")
             return

        # Silence timeout (8510/8511) is normal "keep-alive" behavior
        if error_code in [8510, 8511]:
            logger.info(f"Silence timeout ({error_code}). Restarting recognition to stay 'Always On'...")
        else:
            logger.warning(f"RecognizeFailed for {call_connection_id}: {error_code} - {error_msg}")
            await ws_manager.broadcast_transcript(f"System: Recognition failed ({error_code}).")

        # Restart listening unless it's a fatal error
        if error_code in [8510, 8511]:  # Silence timeouts - restart
            conn = acs_client.get_call_connection(call_connection_id)
            if conn:
                from azure.communication.callautomation import RecognizeInputType
                from azure.communication.callautomation import PhoneNumberIdentifier as ACSPhoneNumberIdentifier
                target_phone = agent.target_phone
                conn.start_recognizing_media(
                    input_type=RecognizeInputType.SPEECH,
                    target_participant=ACSPhoneNumberIdentifier(target_phone),
                    speech_language="en-US",
                    end_silence_timeout=1,
                    initial_silence_timeout=15,
                    interrupt_prompt=False, # Ensure we don't cut off any playing audio
                    interrupt_call_media_operation=False
                )

    elif event_type == 'Microsoft.Communication.CallDisconnected':
        logger.info(f"Received CallDisconnected for {call_connection_id}")
        # Notify agent logic to cleanup (optional)
        # But crucially, notify frontend and remove agent
        if agent:
             call_agents.pop(call_connection_id, None)
             await ws_manager.broadcast_transcript("System: Call Disconnected.")
             await ws_manager.broadcast_status("DISCONNECTED")

async def execute_action(action, connection_id):
    """Execute action returned by agent (Speak, Hangup, etc)"""
    if action['type'] == 'SPEAK':
        text = action['text']
        logger.info(f"Agent says: {text}")
        conn = acs_client.get_call_connection(connection_id)
        if conn:
            # Play media using real TextSource from SDK
            conn.play_media(TextSource(text=text, voice_name="en-US-AvaMultilingualNeural"))
    
    elif action['type'] == 'SPEAK_WITH_FILLER':
        # Play filler + main response together to sound more natural
        filler = action.get('filler', 'Umm...')
        text = action['text']
        full_text = f"{filler} {text}"
        logger.info(f"Agent says (with filler): {full_text}")
        conn = acs_client.get_call_connection(connection_id)
        if conn:
            conn.play_media(TextSource(text=full_text, voice_name="en-US-AvaMultilingualNeural"))
    
    elif action['type'] == 'PII_TRAP_sequence':
        # Immediate Masking Speak
        logger.info(f"Executing PII TRAP Sequence. Masking text: {action['masking_text']}")
        conn = acs_client.get_call_connection(connection_id)
        if conn:
             # Mark playback active immediately
             if call_agents.get(connection_id):
                 call_agents[connection_id].playback_active = True
             conn.play_media(TextSource(text=action['masking_text'], voice_name="en-US-AvaMultilingualNeural"))
        
        # Trigger frontend modal
        await ws_manager.request_pii(action['field'])

    elif action['type'] == 'SPEAK_PII':
        # Speak the injected PII
        logger.info(f"DEBUG: SPEAK_PII_ACTION - Received PII text to speak: '{action['text']}'")
        text = f"...here it is: {action['text']}"
        logger.info(f"DEBUG: Generating speech for: '{text}'")
        conn = acs_client.get_call_connection(connection_id)
        if conn:
             if call_agents.get(connection_id):
                 call_agents[connection_id].playback_active = True
             logger.info("DEBUG: Calling conn.play_media() for PII response...")
             conn.play_media(TextSource(text=text, voice_name="en-US-AndrewMultilingualNeural"))
             logger.info("DEBUG: conn.play_media() called successfully.")
        await ws_manager.request_pii(field)

    elif action['type'] == 'LISTEN':
        # Start speech recognition to listen for caller
        logger.info(f"Starting speech recognition for {connection_id}")
        conn = acs_client.get_call_connection(connection_id)
        agent = call_agents.get(connection_id)
        if conn and agent:
            from azure.communication.callautomation import RecognizeInputType
            from azure.communication.callautomation import PhoneNumberIdentifier as ACSPhoneNumberIdentifier
            target_phone = agent.target_phone
            conn.start_recognizing_media(
                input_type=RecognizeInputType.SPEECH,
                target_participant=ACSPhoneNumberIdentifier(target_phone),
                speech_language="en-US",
                end_silence_timeout=1.5,
                initial_silence_timeout=15
            )
