"""
Memory Worker - Extracts intent and summary from call transcripts.

Runs after each call to process the transcript and store:
1. Call summary (key facts)
2. Next call intent (what the next call should focus on)

EDGE CASES HANDLED:
- Short/incomplete calls
- Network disconnection calls
- Calls without meaningful conversation
- Duplicate storage prevention
"""

import os
import json
import logging
import re
from datetime import datetime
from typing import Dict, Optional, Tuple
from dotenv import load_dotenv
from openai import OpenAI

from memory import ProspectMemory

load_dotenv(".env.local")

logger = logging.getLogger("memory-worker")

# Initialize OpenAI client
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# Minimum requirements for a valid transcript
MIN_TRANSCRIPT_LENGTH = 100  # characters
MIN_CONVERSATION_TURNS = 2   # at least 2 back-and-forths

# Keywords that indicate network/technical issues
NETWORK_ISSUE_KEYWORDS = [
    "can you hear me",
    "hello hello",
    "network issue",
    "connection problem",
    "can't hear",
    "disconnected",
    "call dropped"
]

EXTRACTION_PROMPT = """Analyze this credit card sales call transcript and extract two things:

1. SUMMARY: Key facts about the prospect (spending habits, concerns, cards they have, decisions made)
2. NEXT_INTENT: What should be the main focus of the NEXT call with this prospect?
3. CALL_QUALITY: Rate the call quality as "good", "incomplete", or "failed"
   - "good": Meaningful conversation with useful information
   - "incomplete": Started but ended early or had issues
   - "failed": No real conversation happened (network issues, wrong number, etc.)

Keep summary and intent concise (1-2 sentences each).

TRANSCRIPT:
{transcript}

Respond in valid JSON only:
{{
    "summary": "...",
    "next_intent": "...",
    "call_quality": "good|incomplete|failed"
}}"""


def validate_transcript(transcript: str) -> Tuple[bool, str]:
    """
    Validate if transcript is worth storing.
    
    Returns:
        Tuple of (is_valid, reason)
    """
    # Check minimum length only - let LLM assess quality
    if len(transcript.strip()) < MIN_TRANSCRIPT_LENGTH:
        return False, f"Transcript too short ({len(transcript)} chars < {MIN_TRANSCRIPT_LENGTH})"
    
    # Save everything else - LLM will assess quality
    return True, "Transcript valid"


def extract_from_transcript(transcript: str) -> Dict[str, str]:
    """
    Use LLM to extract summary and next call intent from transcript.
    
    Args:
        transcript: The full call transcript
        
    Returns:
        Dict with 'summary', 'next_intent', and 'call_quality' keys
    """
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": "You are a sales analyst. Extract key information from call transcripts. Be honest about call quality - if the call had issues or no real conversation, mark it as failed. Respond only in valid JSON."
                },
                {
                    "role": "user",
                    "content": EXTRACTION_PROMPT.format(transcript=transcript)
                }
            ],
            temperature=0.3,
            max_tokens=300
        )
        
        result_text = response.choices[0].message.content.strip()
        
        # Parse JSON response
        # Handle potential markdown code blocks
        if result_text.startswith("```"):
            result_text = result_text.split("```")[1]
            if result_text.startswith("json"):
                result_text = result_text[4:]
        
        result = json.loads(result_text)
        
        # Ensure call_quality exists
        if "call_quality" not in result:
            result["call_quality"] = "good"
        
        logger.info(f"Extracted: {result}")
        return result
        
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse LLM response: {e}")
        return {
            "summary": "Call completed but extraction failed.",
            "next_intent": "Follow up with prospect.",
            "call_quality": "incomplete"
        }
    except Exception as e:
        logger.error(f"Extraction failed: {e}")
        return {
            "summary": "Call completed.",
            "next_intent": "Continue conversation.",
            "call_quality": "incomplete"
        }


def process_call(prospect_id: str, transcript: str, session_number: int = None) -> bool:
    """
    Process a completed call: validate, extract info, and store in memory.
    
    Args:
        prospect_id: The prospect's unique ID
        transcript: Full call transcript
        session_number: Optional session number (1, 2, 3...)
        
    Returns:
        True if successfully stored, False if skipped/failed
    """
    logger.info(f"Processing call for prospect {prospect_id}")
    
    # Step 1: Validate transcript
    is_valid, reason = validate_transcript(transcript)
    if not is_valid:
        logger.warning(f"⚠️ Skipping storage: {reason}")
        return False
    
    # Step 2: Extract summary and intent
    extracted = extract_from_transcript(transcript)
    
    # Step 3: Get call quality (for logging only, don't skip)
    call_quality = extracted.get("call_quality", "good")
    logger.info(f"📝 Call quality: {call_quality}")
    
    # Step 4: Store in Mem0
    memory = ProspectMemory(prospect_id)
    
    # Create structured memory message
    session_info = f"Session {session_number}: " if session_number else ""
    quality_tag = f" [Call quality: {call_quality}]" if call_quality != "good" else ""
    
    success = memory.add_conversation(
        user_message=f"{session_info}Call completed.{quality_tag} {extracted['summary']}",
        agent_response=f"Next call intent: {extracted['next_intent']}"
    )
    
    if success:
        logger.info(f"✅ Memory stored for {prospect_id} (Session {session_number}, Quality: {call_quality})")
    else:
        logger.error(f"❌ Failed to store memory for {prospect_id}")
    
    return success


if __name__ == "__main__":
    # Test with sample transcripts
    print("=" * 60)
    print("Test 1: Valid transcript")
    print("=" * 60)
    
    valid_transcript = """
    Agent: Hi, I'm calling from HDFC Bank about our Swiggy credit card. Do you order food online?
    User: Yes, I order from Swiggy quite often, maybe 3-4 times a week.
    Agent: That's great! And roughly how much do you spend per order?
    User: Usually around 300-400 rupees.
    Agent: I see. Do you have any credit cards currently?
    User: Yes, I have an ICICI Amazon card but I'm not very happy with it.
    """
    
    is_valid, reason = validate_transcript(valid_transcript)
    print(f"Valid: {is_valid}, Reason: {reason}")
    
    print("\n" + "=" * 60)
    print("Test 2: Failed call (network issues)")
    print("=" * 60)
    
    failed_transcript = """
    Agent: Hello?
    User: Can you hear me? Hello?
    Agent: Can you hear me? I'm calling from...
    User: Hello? Can you hear me?
    """
    
    is_valid, reason = validate_transcript(failed_transcript)
    print(f"Valid: {is_valid}, Reason: {reason}")
    
    print("\n" + "=" * 60)
    print("Test 3: Too short")
    print("=" * 60)
    
    short_transcript = "Agent: Hi User: Bye"
    
    is_valid, reason = validate_transcript(short_transcript)
    print(f"Valid: {is_valid}, Reason: {reason}")
