import logging
import asyncio
from enum import Enum
import json
import os

from agent_logic import VoiceAgent, AgentState

logger = logging.getLogger("AgentT")

class NegotiatorState(Enum):
    CONNECTION = "CONNECTION"
    INTELLIGENT_LISTENING = "INTELLIGENT_LISTENING"
    PII_TRAP = "PII_TRAP"
    NEGOTIATING = "NEGOTIATING"
    ON_HOLD = "ON_HOLD"
    LEAVING_VOICEMAIL = "LEAVING_VOICEMAIL"
    FINISHED = "FINISHED"

class NegotiatorAgent:
    def __init__(self, ws_manager, connection_id, user_name="User", callback_phone=None, target_phone=None):
        self.state = NegotiatorState.CONNECTION
        self.ws_manager = ws_manager
        self.connection_id = connection_id
        self.callback_phone = callback_phone or "+15551234567"
        self.target_phone = target_phone  # Store the actual dialed number for recognition
        # Reuse existing VoiceAgent for LLM handling and history
        self.voice_agent = VoiceAgent(ws_manager, user_name)
        self.temp_user_input = None
        self.is_first_interaction = True  # Track if we need to greet after first speech

    async def transition_to(self, new_state: NegotiatorState):
        logger.info(f"Transitioning from {self.state} to {new_state}")
        self.state = new_state
        await self.ws_manager.broadcast_transcript(f"System: State changed to {new_state.value}")

    async def process_event(self, event_type, data):
        """
        Main Event Loop for the Negotiator.
        """
        logger.info(f"Negotiator processing event: {event_type} in state {self.state}")

        if event_type == 'CallConnected':
            await self.transition_to(NegotiatorState.INTELLIGENT_LISTENING)
            # Don't speak immediately - start listening for the called party to say hello
            return {"type": "LISTEN"}

        if event_type == 'RecognizeCompleted':
            text = data
            # REMOVED unconditional broadcast to avoid duplicate with VoiceAgent
            # await self.ws_manager.broadcast_transcript(f"Remote: {text}")
            
            # If this is the first interaction, called party just said hello
            if self.is_first_interaction:
                # Log explicitly here since we return early
                await self.ws_manager.broadcast_transcript(f"Remote: {text}")
                
                self.is_first_interaction = False
                user = self.voice_agent.user_name
                logger.info(f"Called party spoke first: '{text}'. Agent now introducing itself as {user}.")
                return {"type": "SPEAK", "text": f"Hi, this is {user}. I'd like to schedule an appointment for a general checkup please. What's your earliest availability?"}
            
            # VM DETECTION
            vm_triggers = ["record your message", "after the tone", "leave a message", "not available", "please leave a message"]
            if any(t in text.lower() for t in vm_triggers):
                logger.info(f"Voicemail keyword detected: '{text}'")
                await self.transition_to(NegotiatorState.LEAVING_VOICEMAIL)
                user = self.voice_agent.user_name
                await self.transition_to(NegotiatorState.LEAVING_VOICEMAIL)
                user = self.voice_agent.user_name
                return {"type": "SPEAK", "text": f"Hi, this is {user}. I'm calling to schedule a general checkup. Please call me back at {self.callback_phone}. Thank you."}

            # Check for hold indicators
            hold_indicators = ["hold", "please wait", "one moment", "just a moment", "hold music", "your call is important", "next available", "brief moment"]
            lower_text = text.lower()
            is_hold = any(indicator in lower_text for indicator in hold_indicators)
            
            if is_hold and self.state != NegotiatorState.ON_HOLD:
                # Log the text causing the hold transition
                await self.ws_manager.broadcast_transcript(f"Remote: {text}")
                
                await self.transition_to(NegotiatorState.ON_HOLD)
                logger.info(f"Hold detected: '{text}'. Waiting patiently...")
                await self.ws_manager.broadcast_transcript("System: On hold. Waiting for receptionist...")
                # Just listen again, don't speak
                return {"type": "LISTEN"}
            
            # If we were on hold but now someone is talking to us
            if self.state == NegotiatorState.ON_HOLD:
                # Check if it's still hold music/messages or if someone returned
                if not is_hold:
                    # Log the text causing the return
                    await self.ws_manager.broadcast_transcript(f"Remote: {text}")

                    await self.transition_to(NegotiatorState.INTELLIGENT_LISTENING)
                    logger.info("Receptionist returned from hold.")
                    await self.ws_manager.broadcast_transcript("System: Someone returned. Resuming conversation.")
                else:
                    # Still on hold, keep waiting. 
                    # Optionally log "Remote: [Music]" or just ignore to avoid spamming the log with repeated hold messages?
                    # Let's log unique ones or just debug
                    logger.info(f"Still on hold... heard '{text}'")
                    return {"type": "LISTEN"}
            
            if self.state == NegotiatorState.INTELLIGENT_LISTENING or self.state == NegotiatorState.NEGOTIATING:
                response = await self.voice_agent.process_audio_transcript(text)
                
                if response:
                    if response.get('type') == 'PII_REQUEST':
                        # TRIGGER PII TRAP
                        await self.transition_to(NegotiatorState.PII_TRAP)
                        
                        # Latency Masking - say "hold on" while getting real info
                        return {
                            "type": "PII_TRAP_sequence", 
                            "masking_text": "Of course, hold on just a second, let me get that for you.",
                            "field": response['field']
                        }
                    
                    elif response.get('type') == 'SPEAK':
                        # Add filler word to mask LLM latency
                        return {
                            "type": "SPEAK_WITH_FILLER",
                            "filler": "Umm...",
                            "text": response['text']
                        }
            
            elif self.state == NegotiatorState.PII_TRAP:
                # Ignore audio while waiting for human input
                pass
        
        return None

    async def handle_human_input(self, text):
        """
        Step 3 & 4 of PII Trap.
        """
        if self.state == NegotiatorState.PII_TRAP:
            # Injection
            logger.info("Injecting Human PII Input...")
            
            # Step 4: Security - we do not log this text in history persistently or we sanitize it
            # The VoiceAgent.handle_human_input appends to history. We might want to override that behavior 
            # OR we accept that for this POC we rely on the fact we delete it "immediately after speaking" implies 
            # we just don't keep it long term. 
            # For strict requirement: "Delete the user text immediately after speaking."
            
            # We form the sentence
            to_speak = f"...here it is: {text}"
            
            # We return this to be spoken
            # We then transition back to Listening/Negotiating
            await self.transition_to(NegotiatorState.NEGOTIATING)
            return {"type": "SPEAK", "text": to_speak}
        
        else:
            # Normal human input
            # VoiceAgent now returns a dict {'type': 'SPEAK', 'text': text}
            return self.voice_agent.handle_human_input(text)
