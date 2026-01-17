"""
Memory layer for multi-session prospect tracking using Mem0.
Provides persistent memory across calls for intelligent sales conversations.

Uses Mem0 v2 API with proper filter structure.
"""

import os
import logging
from typing import Optional, List, Dict, Any
from dotenv import load_dotenv

load_dotenv(".env.local")

logger = logging.getLogger("prospect-memory")

# Lazy import to avoid issues if mem0ai not installed yet
_client = None

def _get_client():
    """Lazily initialize Mem0 client."""
    global _client
    if _client is None:
        try:
            from mem0 import MemoryClient
            api_key = os.getenv("MEM0_API_KEY")
            if not api_key:
                logger.warning("MEM0_API_KEY not set. Memory features disabled.")
                return None
            _client = MemoryClient(api_key=api_key)
            logger.info("Mem0 client initialized successfully")
        except ImportError:
            logger.warning("mem0ai not installed. Run: pip install mem0ai")
            return None
        except Exception as e:
            logger.error(f"Failed to initialize Mem0: {e}")
            return None
    return _client


class ProspectMemory:
    """
    Memory manager for credit card sales prospects.
    
    Automatically extracts and stores facts from conversations,
    enabling intelligent context-aware responses across sessions.
    """
    
    def __init__(self, prospect_id: str):
        """
        Initialize memory for a specific prospect.
        
        Args:
            prospect_id: Unique identifier (e.g., phone number or customer ID)
        """
        self.prospect_id = prospect_id
        self.client = _get_client()
        
    def add_conversation(self, user_message: str, agent_response: str) -> bool:
        """
        Store a conversation turn. Mem0 auto-extracts relevant facts.
        
        Args:
            user_message: What the prospect said
            agent_response: What the agent replied
            
        Returns:
            True if stored successfully, False otherwise
        """
        if not self.client:
            return False
            
        try:
            messages = [
                {"role": "user", "content": user_message},
                {"role": "assistant", "content": agent_response}
            ]
            # Use v1 API for adding memories (simpler)
            self.client.add(messages, user_id=self.prospect_id)
            logger.info(f"Stored conversation for prospect {self.prospect_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to store memory: {e}")
            return False
    
    def get_context(self, query: str = "credit card sales pitch") -> str:
        """
        Retrieve relevant context for the current conversation.
        Uses v2 search API with proper filter format.
        
        Args:
            query: What context to retrieve (e.g., "spending habits", "objections")
            
        Returns:
            Formatted context string for injection into system prompt
        """
        if not self.client:
            return ""
            
        try:
            # v2 search API with proper filter format
            results = self.client.search(
                query=query,
                filters={
                    "user_id": self.prospect_id
                }
            )
            
            # Handle response format - could be dict with 'memories' or 'results' key
            memories = []
            if isinstance(results, dict):
                memories = results.get("memories", results.get("results", []))
            elif isinstance(results, list):
                memories = results
            
            if not memories:
                return "No prior context available. This appears to be a new prospect."
            
            # Format memories for context injection
            context_lines = []
            for m in memories[:10]:  # Limit to top 10
                if isinstance(m, dict) and "memory" in m:
                    context_lines.append(f"- {m['memory']}")
                elif isinstance(m, str):
                    context_lines.append(f"- {m}")
            
            return "Previous interactions with this prospect:\n" + "\n".join(context_lines)
            
        except Exception as e:
            logger.error(f"Failed to retrieve memory: {e}")
            return ""
    
    def get_full_profile(self) -> str:
        """
        Get complete prospect profile for debugging or detailed context.
        Uses v2 get_all API with proper filter format.
        
        Returns:
            All stored memories for this prospect
        """
        if not self.client:
            return "Memory system not available"
            
        try:
            # v2 API with simple filter format (not AND wrapper for single filter)
            response = self.client.get_all(
                filters={"user_id": self.prospect_id}
            )
            
            # Handle response format
            memories = []
            if isinstance(response, dict):
                memories = response.get("results", response.get("memories", []))
            elif isinstance(response, list):
                memories = response
            
            if not memories:
                return "No memories stored for this prospect yet."
            
            lines = []
            for m in memories:
                if isinstance(m, dict) and "memory" in m:
                    lines.append(f"- {m['memory']}")
                elif isinstance(m, str):
                    lines.append(f"- {m}")
            
            return f"Full profile for {self.prospect_id}:\n" + "\n".join(lines)
            
        except Exception as e:
            logger.error(f"Failed to get profile: {e}")
            return f"Error retrieving profile: {e}"
    
    def get_next_call_intent(self) -> Optional[str]:
        """
        Get what the prospect wanted to discuss in the next call.
        
        Returns:
            The intent/topic for this call, or None if unknown
        """
        if not self.client:
            return None
            
        try:
            results = self.client.search(
                query="what did the user want to discuss next time, follow up, callback, next call",
                filters={"user_id": self.prospect_id},
                top_k=3
            )
            
            memories = []
            if isinstance(results, dict):
                memories = results.get("memories", results.get("results", []))
            elif isinstance(results, list):
                memories = results
            
            if memories:
                # Return the most relevant intent
                top_memory = memories[0]
                if isinstance(top_memory, dict):
                    return top_memory.get("memory", "")
                return str(top_memory)
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get next call intent: {e}")
            return None


# Convenience function for quick context retrieval
def get_prospect_context(prospect_id: str, query: str = "credit card sales") -> str:
    """Quick helper to get prospect context without instantiating class."""
    memory = ProspectMemory(prospect_id)
    return memory.get_context(query)


if __name__ == "__main__":
    # Quick test
    import sys
    
    if len(sys.argv) > 1:
        prospect_id = sys.argv[1]
        memory = ProspectMemory(prospect_id)
        
        print("="*50)
        print(f"Prospect: {prospect_id}")
        print("="*50)
        
        print("\n📋 Full Profile:")
        print(memory.get_full_profile())
        
        print("\n🎯 Next Call Intent:")
        intent = memory.get_next_call_intent()
        print(intent if intent else "No specific intent found")
        
        print("\n💬 Sales Context:")
        print(memory.get_context("credit card offers and objections"))
    else:
        print("Usage: python memory.py <prospect_id>")
        print("\nExample:")
        print("  python memory.py 919876543210")
