"""
HDFC Swiggy Credit Card Sales Agent with Multi-Session Memory.

Uses:
- prompt_builder.py for dynamic prompts based on session
- memory_worker.py for extracting intent + summary after calls
- conversation_item_added event for transcript capture
"""

import logging
import os
import json
import asyncio
from datetime import datetime
from dotenv import load_dotenv

from livekit import agents, api
from livekit.agents import AgentSession, Agent, RoomInputOptions
from livekit.plugins import (
    openai,
    cartesia,
    deepgram,
    noise_cancellation,
    silero,
)

from prompt_builder import build_prompt, get_prompt_for_session
from memory_worker import process_call
from memory import ProspectMemory

# Load environment variables
load_dotenv(".env.local")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sales-agent")

# Trunk IDs
OUTBOUND_TRUNK_ID = "ST_EobjZFLK23yB"

# Default prospect for single-user demo
DEFAULT_PROSPECT_ID = "demo_prospect"


def _build_tts():
    """Configure the Text-to-Speech provider."""
    provider = os.getenv("TTS_PROVIDER", "openai").lower()
    
    if provider == "cartesia":
        logger.info("Using Cartesia TTS")
        return cartesia.TTS(
            model=os.getenv("CARTESIA_TTS_MODEL", "sonic-2"),
            voice=os.getenv("CARTESIA_TTS_VOICE", "f786b574-daa5-4673-aa0c-cbe3e8534c02")
        )
    
    logger.info("Using OpenAI TTS")
    return openai.TTS(
        model=os.getenv("OPENAI_TTS_MODEL", "tts-1"),
        voice=os.getenv("OPENAI_TTS_VOICE", "alloy")
    )


def get_session_count(prospect_id: str) -> int:
    """
    Get the session count for a prospect from memory.
    Uses content length and session markers to determine next session.
    
    Note: Mem0 consolidates memories, so we can't count separate entries.
    Instead, we look at markers AND content length as indicators.
    """
    memory = ProspectMemory(prospect_id)
    context = memory.get_full_profile()
    
    # No memories = first session
    if "No memories" in context or not context.strip():
        return 1
    
    context_lower = context.lower()
    
    # Explicit session markers take priority
    if "session 2" in context_lower:
        return 3  # Session 2 complete, next is 3
    
    # If Session 1 exists AND content is long (multiple memories consolidated)
    # then we're at least past Session 1
    if "session 1" in context_lower:
        # Check if there's additional context beyond Session 1 basics
        # Long content = multiple calls have been consolidated
        if len(context) > 400:
            return 3  # Lots of context, likely 2+ calls done
        else:
            return 2  # Just Session 1 done
    
    # Fallback: pure length-based
    if len(context) > 500:
        return 3
    elif len(context) > 100:
        return 2
    
    return 1


class SalesAgent(Agent):
    """
    HDFC Swiggy Card sales agent with dynamic memory-based prompts.
    """
    
    def __init__(self, prospect_id: str = DEFAULT_PROSPECT_ID, session_number: int = None):
        self.prospect_id = prospect_id
        self.session_number = session_number or get_session_count(prospect_id)
        
        # Build dynamic prompt based on memory and session
        if session_number:
            dynamic_prompt = get_prompt_for_session(prospect_id, session_number)
        else:
            dynamic_prompt = build_prompt(prospect_id)
        
        super().__init__(
            instructions=dynamic_prompt
        )
        
        logger.info(f"Sales agent initialized for prospect: {prospect_id} (Session {self.session_number})")


async def entrypoint(ctx: agents.JobContext):
    """
    Main entrypoint for the agent - handles both inbound and outbound calls.
    """
    logger.info(f"Connecting to room: {ctx.room.name}")
    
    # Parse metadata for call context
    phone_number = None
    prospect_id = DEFAULT_PROSPECT_ID
    force_session = None
    
    try:
        if ctx.job.metadata:
            data = json.loads(ctx.job.metadata)
            phone_number = data.get("phone_number")
            prospect_id = data.get("prospect_id", phone_number or DEFAULT_PROSPECT_ID)
            force_session = data.get("session")  # Optional: force specific session
    except Exception:
        logger.warning("No valid JSON metadata. Using default prospect ID.")
    
    # Clean up prospect ID (remove + from phone numbers)
    if prospect_id.startswith("+"):
        prospect_id = prospect_id.replace("+", "")
    
    # Get session number
    session_number = force_session or get_session_count(prospect_id)
    
    logger.info(f"Prospect ID: {prospect_id}")
    logger.info(f"Session Number: {session_number}")
    
    # Create the agent with dynamic prompt
    agent = SalesAgent(prospect_id, session_number)
    
    # Initialize session
    session = AgentSession(
        stt=deepgram.STT(model="nova-3", language="multi"),
        llm=openai.LLM(model="gpt-4o-mini"),
        tts=_build_tts(),
        vad=silero.VAD.load(),
    )
    
    # Track transcript using conversation items
    transcript_parts = []
    
    @session.on("conversation_item_added")
    def on_conversation_item(item):
        """Capture conversation items for transcript."""
        try:
            role = item.role if hasattr(item, 'role') else 'unknown'
            content = item.content if hasattr(item, 'content') else str(item)
            
            # Handle different content types
            if hasattr(content, 'text'):
                text = content.text
            elif isinstance(content, str):
                text = content
            elif isinstance(content, list) and len(content) > 0:
                text = str(content[0])
            else:
                text = str(content)
            
            transcript_parts.append(f"{role}: {text}")
            logger.debug(f"[Transcript] {role}: {text[:50]}...")
        except Exception as e:
            logger.warning(f"Failed to capture conversation item: {e}")
    
    # Start the session
    await session.start(
        room=ctx.room,
        agent=agent,
        room_input_options=RoomInputOptions(
            noise_cancellation=noise_cancellation.BVCTelephony(),
            close_on_disconnect=True,
        ),
    )
    
    if phone_number:
        # Outbound call
        logger.info(f"Initiating outbound call to {phone_number}...")
        try:
            await ctx.api.sip.create_sip_participant(
                api.CreateSIPParticipantRequest(
                    room_name=ctx.room.name,
                    sip_trunk_id=OUTBOUND_TRUNK_ID,
                    sip_call_to=phone_number,
                    participant_identity=f"sip_{phone_number}",
                    wait_until_answered=True,
                )
            )
            logger.info("Call answered! Agent is now active.")
            
        except Exception as e:
            logger.error(f"Failed to place outbound call: {e}")
            ctx.shutdown()
    else:
        # Inbound call - generate greeting
        logger.info("Handling inbound call.")
        await session.generate_reply(
            instructions="Greet the caller warmly and follow your instructions."
        )
    
    # Helper to process transcript (must be sync for callback)
    def _process_transcript_sync():
        """Process transcript when call ends (sync wrapper)."""
        if transcript_parts:
            full_transcript = "\n".join(transcript_parts)
            logger.info(f"Call ended. Transcript length: {len(full_transcript)} chars")
            logger.info(f"Processing transcript for memory storage...")
            
            # Process and store in memory
            try:
                success = process_call(prospect_id, full_transcript, session_number)
                if success:
                    logger.info(f"✅ Memory stored for {prospect_id} (Session {session_number})")
                else:
                    logger.warning(f"⚠️ Failed to store memory for {prospect_id}")
            except Exception as e:
                logger.error(f"Error processing transcript: {e}")
        else:
            logger.warning("No transcript captured for this call.")
    
    # Register sync callback for room disconnect
    @ctx.room.on("disconnected")
    def on_room_disconnect():
        """Sync callback for room disconnect."""
        logger.info("Room disconnected - processing transcript...")
        _process_transcript_sync()


if __name__ == "__main__":
    # Agent name for dispatch - handles both inbound and outbound
    agents.cli.run_app(
        agents.WorkerOptions(
            entrypoint_fnc=entrypoint,
            agent_name="voice-assistant",  # Matches setup inbound.py
        )
    )
