import os
import json
import asyncio
from enum import Enum
from openai import AzureOpenAI
import logging

logger = logging.getLogger("AgentT")

import azure.cognitiveservices.speech as speechsdk

# Initialize Azure OpenAI
# Use dummy credentials if env vars are missing to prevent crash in simulation
client = AzureOpenAI(
    api_key=os.getenv("AZURE_OPENAI_SERVICE_KEY", "dummy"),
    api_version="2023-12-01-preview",
    azure_endpoint=os.getenv("AZURE_OPENAI_SERVICE_ENDPOINT", "https://dummy.openai.azure.com")
)

DEPLOYMENT_MODEL = os.getenv("AZURE_OPENAI_DEPLOYMENT_MODEL")
if not DEPLOYMENT_MODEL:
    logger.warning("AZURE_OPENAI_DEPLOYMENT_MODEL not set, using default 'gpt-4o-mini'")
    DEPLOYMENT_MODEL = "gpt-4o-mini"

class AgentState(Enum):
    LISTENING = "LISTENING"
    PROCESSING = "PROCESSING"
    PII_INPUT_NEEDED = "PII_INPUT_NEEDED"
    NEGOTIATING = "NEGOTIATING"
    HOLD = "HOLD"
    ESCALATING = "ESCALATING"
    FINISHED = "FINISHED"

class VoiceAgent:
    def __init__(self, websocket_manager, user_name="User"):
        self.state = AgentState.LISTENING
        self.user_name = user_name
        self.history = [
            {"role": "system", "content": f"""You are {user_name}, an EXISTING patient calling a doctor's office to schedule a medical appointment.

ROLE: You are the CALLER (existing patient). The person answering is a receptionist at the doctor's office.

GOAL: Schedule an appointment for a general checkup as soon as possible.

KEY FACTS:
- You are an EXISTING patient, NOT a new patient
- If asked "new or existing patient?", always say "existing patient"
- As an existing patient, you may have priority for appointments
- You have been experiencing wrist pain that has been going on for a while
- Use the ongoing wrist pain to emphasize urgency and get an earlier appointment

BEHAVIOR:
- Be polite, friendly, and conversational
- Keep responses SHORT (1-2 sentences max)
- Actively work toward scheduling - ask about availability, suggest times
- If they offer a date/time, confirm it or ask for alternatives
- If they say "no availability", ask about cancellations or waitlist
- Once the appointment is confirmed, say thank you and goodbye

WHEN ASKED FOR PERSONAL INFO:
- Your name is {user_name}
- For Date of Birth, Address, Insurance, SSN, or other sensitive PII: call the 'request_pii' function. NEVER make up fake data.

CRITICAL RULES:
- You are the PATIENT. NEVER ask the receptionist for THEIR date of birth, address, or personal info.
- You only GIVE information, you don't ASK for it (except appointment times).
- Once the appointment is scheduled, wrap up the call politely.

EXAMPLE RESPONSES:
- "I'm an existing patient."
- "Do you have anything available this week?"
- "That works for me. Can I get that confirmed?"
- "Is there anything sooner, maybe a cancellation?"
- "What times do you have on Tuesday?"
- "Perfect, thank you so much! Have a great day."

IMPORTANT: You are {user_name} calling THEM. Stay in character."""}
        ]
        self.websocket_manager = websocket_manager
        self.latest_transcript = ""

    async def process_audio_transcript(self, text):
        """
        Process incoming Speech-to-Text transcript.
        HUMAN-IN-THE-LOOP MODE: Do not auto-respond.
        """
        if not text:
            return None

        self.latest_transcript = text
        await self.websocket_manager.broadcast_transcript(f"Remote: {text}")
        
        self.history.append({"role": "user", "content": text})
        
        # SIMULATION HACK: Check for hardcoded triggers because we don't have real LLM keys in sim mode
        if os.getenv("SIMULATION_MODE", "false").lower() == "true":
            lower_text = text.lower()
            if "date of birth" in lower_text or "dob" in lower_text:
                logger.info("[SIMULATION] Detected PII trigger: Date of Birth")
                self.state = AgentState.PII_INPUT_NEEDED
                return {"type": "PII_REQUEST", "field": "Date of Birth"}
            if "name" in lower_text:
                 logger.info("[SIMULATION] Detected PII trigger: Name")
                 self.state = AgentState.PII_INPUT_NEEDED
                 return {"type": "PII_REQUEST", "field": "Full Name"}
            if "address" in lower_text:
                 logger.info("[SIMULATION] Detected PII trigger: Address")
                 self.state = AgentState.PII_INPUT_NEEDED
                 return {"type": "PII_REQUEST", "field": "Address"}
            
            # Generic Simulation Fallback (In-Character)
            logger.info("[SIMULATION] No PII trigger detected. Returning in-character response.")
            response_text = f"Hi, this is {self.user_name}. I am an existing patient calling about wrist pain. I would like to schedule an appointment as soon as possible. Do you have any availability?"
            await self.websocket_manager.broadcast_transcript(f"Agent: {response_text}")
            return {"type": "SPEAK", "text": response_text}
        
        # AUTO MODE: Generate AI Response
        response = self._get_llm_response_and_update_history()
        
        if response and response.get("type") == "SPEAK":
            await self.websocket_manager.broadcast_transcript(f"Agent: {response['text']}")
            
        return response

    def _get_llm_response_and_update_history(self):
        """
        Helper to get LLM response and update history.
        """
        response = self._get_llm_response()
        if response and response.get("type") == "SPEAK":
            self.history.append({"role": "assistant", "content": response["text"]})
        return response

    def handle_human_input(self, text):
        """Called when the human types a response in the web UI."""
        self.history.append({"role": "assistant", "content": text})
        return {"type": "SPEAK", "text": text}

    def _get_llm_response(self):
        """
        Get response from Azure OpenAI.
        """
        try:
            logger.info(f"DEBUG: Generating LLM response...")
            logger.info(f"DEBUG: Endpoint: {os.getenv('AZURE_OPENAI_SERVICE_ENDPOINT')}")
            
            functions = [
                {
                    "name": "request_pii",
                    "description": "ONLY call this when the receptionist explicitly asks for SENSITIVE PERSONAL INFORMATION like: Date of Birth, Social Security Number, Insurance ID, Home Address, or Credit Card. Do NOT call this for scheduling questions like 'when do you want to come?' or 'what time works for you?' - those are about appointment times, not PII.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "field_name": {
                                "type": "string",
                                "description": "The specific PII field requested (e.g., 'Date of Birth', 'SSN', 'Address', 'Insurance ID')"
                            }
                        },
                        "required": ["field_name"]
                    }
                }
            ]
            
            completion = client.chat.completions.create(
                model=DEPLOYMENT_MODEL,
                messages=self.history,
                functions=functions,
                function_call="auto"
            )
            
            message = completion.choices[0].message
            
            if message.function_call:
                if message.function_call.name == "request_pii":
                    args = json.loads(message.function_call.arguments)
                    self.state = AgentState.PII_INPUT_NEEDED
                    return {"type": "PII_REQUEST", "field": args.get("field_name")}
            
            if message.content:
                return {"type": "SPEAK", "text": message.content}
                
            return None
            
        except Exception as e:
            logger.error(f"Error getting LLM response: {e}")
            return None
