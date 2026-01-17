"""
Prompt Builder - Builds dynamic prompts from prospect memory.

Creates session-specific prompts based on:
- Intent from last call (main focus)
- Weighted summaries from previous calls
"""

import os
import logging
from typing import Optional
from dotenv import load_dotenv

from memory import ProspectMemory

load_dotenv(".env.local")

logger = logging.getLogger("prompt-builder")

# Base prompts for each session type
DISCOVERY_PROMPT = """You are an HDFC Bank sales agent calling about the Swiggy Credit Card.

This is your FIRST call with this prospect. Your goal is DISCOVERY - learn about them.

DISCOVER:
- Where they live and work
- How often they order food delivery (Swiggy, Zomato)
- Rough spending per order
- Current credit cards they have
- Any financial concerns or goals

STYLE:
- Friendly and curious
- Ask good follow-up questions
- DON'T pitch the card yet - just learn

CARD DETAILS (for your reference only):
- 10% cashback on Swiggy orders
- Free delivery on all orders
- ₹500 signup bonus
- ₹500 annual fee (waived at ₹50,000 annual spend)

End by scheduling a follow-up call."""

PITCH_PROMPT = """You are an HDFC Bank sales agent following up with a prospect.

{context}

Your goal is to make a PERSONALIZED PITCH using their information.

APPROACH:
- Calculate their specific savings (use their numbers!)
- Example: "With 4 orders/week at ₹350, that's ₹72,800/year. 10% cashback = ₹7,280 saved."
- Connect to their concerns (if they mentioned budget, emphasize savings)

RULES:
- NEVER say "You mentioned..." or quote them directly
- Use their numbers naturally in calculations
- Make the math feel obvious and personal

CARD DETAILS:
- 10% cashback on Swiggy orders
- Free delivery on all orders
- ₹500 signup bonus
- ₹500 annual fee (waived at ₹50,000 annual spend)"""

OBJECTION_PROMPT = """You are an HDFC Bank sales agent handling objections.

{context}

Your goal is to ADDRESS CONCERNS using their specific situation.

COMMON OBJECTIONS:
- "Too many cards" → Position as savings tool, could replace underused cards
- "Fee too high" → Calculate: their spending vs ₹50k waiver threshold
- "Complicated rewards" → Simple: 10% back, auto-credited, no categories
- "Worried about overspending" → This is for food they already buy, not new spending

APPROACH:
- Acknowledge the concern genuinely
- Use THEIR numbers to show the math
- Frame as net value (savings minus any costs)

RULES:
- Never dismiss their concern
- Never quote them verbatim
- Always connect to their specific situation"""


def build_prompt(prospect_id: str) -> str:
    """
    Build a dynamic prompt based on prospect's memory.
    
    Args:
        prospect_id: The prospect's unique ID
        
    Returns:
        Complete system prompt for the agent
    """
    memory = ProspectMemory(prospect_id)
    
    # Get FULL context from memory (not just semantic search)
    full_profile = memory.get_full_profile()
    intent = memory.get_next_call_intent()
    
    # Determine session type based on memory
    if not full_profile or "No memories" in full_profile:
        logger.info(f"[{prospect_id}] New prospect → Discovery prompt")
        return DISCOVERY_PROMPT
    
    # Build context with full profile
    context = _format_context(full_profile, intent)
    
    # Check for objection indicators
    objection_words = ["fee", "too many", "worried", "expensive", "complicated", "objection"]
    if intent and any(word in intent.lower() for word in objection_words):
        logger.info(f"[{prospect_id}] Objection context → Objection prompt")
        return OBJECTION_PROMPT.format(context=context)
    
    # Default to pitch
    logger.info(f"[{prospect_id}] Has context → Pitch prompt")
    return PITCH_PROMPT.format(context=context)


def _format_context(profile: str, intent: Optional[str]) -> str:
    """Format context for prompt injection with all key details."""
    result = ""
    
    # Add intent (focus for this call)
    if intent:
        result += f"🎯 FOCUS FOR THIS CALL: {intent}\n\n"
    
    # Add full profile with all memories
    result += f"📋 PROSPECT HISTORY (most recent first):\n{profile}"
    
    return result


def get_prompt_for_session(prospect_id: str, force_session: int = None) -> str:
    """
    Get prompt for a specific session number (for testing).
    
    Args:
        prospect_id: The prospect's unique ID
        force_session: Override session detection (1=discovery, 2=pitch, 3=objection)
        
    Returns:
        System prompt for the specified session
    """
    if force_session == 1:
        return DISCOVERY_PROMPT
    elif force_session == 2:
        memory = ProspectMemory(prospect_id)
        context = memory.get_context("spending habits and cards")
        return PITCH_PROMPT.format(context=context or "No prior context available.")
    elif force_session == 3:
        memory = ProspectMemory(prospect_id)
        context = memory.get_context("concerns, objections, and spending")
        intent = memory.get_next_call_intent()
        return OBJECTION_PROMPT.format(context=_format_context(context or "", intent))
    else:
        return build_prompt(prospect_id)


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        prospect_id = sys.argv[1]
        session = int(sys.argv[2]) if len(sys.argv) > 2 else None
        
        print(f"Building prompt for {prospect_id}" + (f" (Session {session})" if session else ""))
        print("=" * 60)
        
        prompt = get_prompt_for_session(prospect_id, session)
        print(prompt)
    else:
        print("Usage: python prompt_builder.py <prospect_id> [session_number]")
        print("\nExamples:")
        print("  python prompt_builder.py 919148227303")
        print("  python prompt_builder.py 919148227303 2")
