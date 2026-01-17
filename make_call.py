"""
Make an outbound call to a prospect with memory tracking.

Shows:
- Session number
- Previous call intent
- Previous summaries

Usage:
    python make_call.py --to +919876543210
    python make_call.py --to +919876543210 --session 2
"""

import argparse
import asyncio
import os
import random
import json
import sys
from dotenv import load_dotenv
from livekit import api

# Add parent dir to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from memory import ProspectMemory
from prompt_builder import build_prompt

load_dotenv(".env.local")


def get_session_info(prospect_id: str) -> dict:
    """Get session info from memory."""
    memory = ProspectMemory(prospect_id)
    
    # Get context and intent
    context = memory.get_full_profile()
    intent = memory.get_next_call_intent()
    
    # Determine session number (same logic as agent.py)
    if "No memories" in context or not context.strip():
        session = 1
    else:
        context_lower = context.lower()
        
        # Explicit session markers take priority
        if "session 2" in context_lower:
            session = 3  # Session 2 complete, next is 3
        elif "session 1" in context_lower:
            # Check content length - long content means multiple calls
            if len(context) > 400:
                session = 3  # Multiple calls done
            else:
                session = 2  # Just Session 1 done
        else:
            # Fallback: pure length-based
            if len(context) > 500:
                session = 3
            elif len(context) > 100:
                session = 2
            else:
                session = 1
    
    return {
        "session": session,
        "intent": intent,
        "context": context
    }


async def main():
    parser = argparse.ArgumentParser(description="Make an outbound sales call with memory.")
    parser.add_argument("--to", required=True, help="Phone number to call (e.g., +91...)")
    parser.add_argument(
        "--prospect-id", 
        help="Prospect ID for memory tracking (defaults to phone number)"
    )
    parser.add_argument(
        "--session",
        type=int,
        choices=[1, 2, 3],
        help="Force specific session (1=Discovery, 2=Pitch, 3=Objection)"
    )
    args = parser.parse_args()

    phone_number = args.to.strip()
    if not phone_number.startswith("+"):
        print("Error: Phone number must start with '+' and country code.")
        return

    # Use phone number as prospect ID if not specified
    prospect_id = args.prospect_id or phone_number.replace("+", "")

    url = os.getenv("LIVEKIT_URL")
    api_key = os.getenv("LIVEKIT_API_KEY")
    api_secret = os.getenv("LIVEKIT_API_SECRET")

    if not all([url, api_key, api_secret]):
        print("Error: LiveKit credentials missing in .env.local")
        return

    # Get memory info
    print("\n" + "=" * 50)
    print("📊 PROSPECT MEMORY STATUS")
    print("=" * 50)
    
    info = get_session_info(prospect_id)
    session_number = args.session or info["session"]
    
    session_names = {1: "Discovery", 2: "Pitch", 3: "Objection Handling"}
    
    print(f"🆔 Prospect ID: {prospect_id}")
    print(f"📞 Phone: {phone_number}")
    print(f"🔢 Session: {session_number} ({session_names.get(session_number, 'Unknown')})")
    
    print("\n🎯 Previous Intent:")
    if info["intent"]:
        print(f"   {info['intent']}")
    else:
        print("   [No previous intent - new prospect]")
    
    print("\n📝 Previous Summaries:")
    if "No memories" in info["context"]:
        print("   [No previous calls - starting fresh]")
    else:
        # Extract and display summaries
        lines = info["context"].split("\n")
        for line in lines[1:6]:  # Skip header, show up to 5 items
            if line.strip():
                print(f"   {line.strip()}")
    
    print("\n" + "-" * 50)
    
    # Make the call
    lk_api = api.LiveKitAPI(url=url, api_key=api_key, api_secret=api_secret)
    room_name = f"call-{phone_number.replace('+', '')}-{random.randint(1000, 9999)}"

    try:
        metadata = {
            "phone_number": phone_number,
            "prospect_id": prospect_id
        }
        if args.session:
            metadata["session"] = args.session
        
        dispatch_request = api.CreateAgentDispatchRequest(
            agent_name="voice-assistant",
            room=room_name,
            metadata=json.dumps(metadata)
        )
        
        dispatch = await lk_api.agent_dispatch.create_dispatch(dispatch_request)

        print(f"\n✅ Call Dispatched!")
        print(f"   Room: {room_name}")
        print(f"   Dispatch ID: {dispatch.id}")
        print("-" * 50)
        print("Transcript will be processed after the call ends.")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
    
    finally:
        await lk_api.aclose()


if __name__ == "__main__":
    asyncio.run(main())
