import os
import sys
import time
import signal
import threading
from azure.communication.callautomation import CallAutomationClient, CallInvite, PhoneNumberIdentifier

# Hard timeout to prevent runaway billing
TIMEOUT_SECONDS = 60

def force_terminate(call_connection_id, client):
    print(f"\n[GUARDRAIL] Timeout reached ({TIMEOUT_SECONDS}s). Terminating call {call_connection_id}...")
    try:
        client.get_call_connection(call_connection_id).hang_up(is_for_everyone=True)
        print("Call terminated successfully.")
    except Exception as e:
        print(f"Error terminating call: {e}")
    os._exit(1)

def main():
    connection_string = os.getenv("ACS_CONNECTION_STRING")
    if not connection_string:
        print("Error: ACS_CONNECTION_STRING not set.")
        return

    acs_client = CallAutomationClient.from_connection_string(connection_string)
    
    target_phone = os.getenv("TARGET_PHONE_NUMBER")
    source_phone = os.getenv("ACS_PHONE_NUMBER")
    
    if not target_phone or not source_phone:
        print("Please set TARGET_PHONE_NUMBER and ACS_PHONE_NUMBER env vars.")
        return

    print(f"Dialing {target_phone} from {source_phone}...")
    
    call_invite = CallInvite(
        target=PhoneNumberIdentifier(target_phone),
        source_caller_id_number=PhoneNumberIdentifier(source_phone)
    )
    
    # Needs a callback URL to application
    callback_uri = os.getenv("CALLBACK_URI_HOST") + "/api/callbacks"
    
    try:
        call_result = acs_client.create_call(
            call_invite,
            callback_url=callback_uri
        )
        print(f"Call initiated. ID: {call_result.call_connection_id}")
        
        # Start Timer
        timer = threading.Timer(TIMEOUT_SECONDS, force_terminate, [call_result.call_connection_id, acs_client])
        timer.start()
        
        print(f"Call active. Guardrail set for {TIMEOUT_SECONDS} seconds.")
        print("Press Ctrl+C to hang up early.")
        
        # Keep main thread alive or wait for user input
        while True:
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\nManually terminating...")
        if 'call_result' in locals():
            acs_client.get_call_connection(call_result.call_connection_id).hang_up(is_for_everyone=True)
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    main()
