# System Design: Multi-Session Sales Agent

## Overview

A voice-based AI sales agent that maintains context across multiple conversations, progressively building rapport and tailoring its pitch based on accumulated knowledge about each prospect.

---

## High-Level Architecture

```
┌────────────────────────────────────────────────────────────────────────────┐
│                              SYSTEM OVERVIEW                               │
└────────────────────────────────────────────────────────────────────────────┘

    ┌─────────────┐         ┌─────────────┐         ┌─────────────┐
    │   Session 1 │────────▶│   Session 2 │────────▶│   Session 3 │
    │  Discovery  │         │    Pitch    │         │  Objection  │
    └─────────────┘         └─────────────┘         └─────────────┘
           │                       │                       │
           ▼                       ▼                       ▼
    ┌─────────────────────────────────────────────────────────────┐
    │                   PERSISTENT MEMORY (Mem0)                  │
    │  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐        │
    │  │ Facts   │  │ Intent  │  │Summary  │  │ Session │        │
    │  │ Spending│  │ Next    │  │ History │  │ Markers │        │
    │  └─────────┘  └─────────┘  └─────────┘  └─────────┘        │
    └─────────────────────────────────────────────────────────────┘
```

---

## Component Design

### 1. Voice Agent (`agent.py`)

**Responsibility**: Handle real-time voice conversations

```
┌──────────────────────────────────────────────────────────┐
│                     AGENT SESSION                        │
├──────────────────────────────────────────────────────────┤
│                                                          │
│   ┌─────────┐    ┌─────────┐    ┌─────────┐             │
│   │   VAD   │───▶│   STT   │───▶│   LLM   │             │
│   │ (Silero)│    │(Deepgram)    │(GPT-4o) │             │
│   └─────────┘    └─────────┘    └─────────┘             │
│                                       │                  │
│                                       ▼                  │
│                                 ┌─────────┐             │
│                                 │   TTS   │             │
│                                 │(OpenAI) │             │
│                                 └─────────┘             │
│                                                          │
│   Events:                                                │
│   • conversation_item_added → Capture transcript         │
│   • room.disconnected → Trigger memory storage           │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

### 2. Memory Layer (`memory.py`)

**Responsibility**: Persistent storage and retrieval of prospect data

```
┌──────────────────────────────────────────────────────────┐
│                    PROSPECT MEMORY                       │
├──────────────────────────────────────────────────────────┤
│                                                          │
│   ProspectMemory(prospect_id)                            │
│   │                                                      │
│   ├── add_conversation(user_msg, agent_msg)              │
│   │   └── Stores in Mem0 with user_id filter             │
│   │                                                      │
│   ├── get_full_profile()                                 │
│   │   └── Returns ALL memories for prospect              │
│   │                                                      │
│   ├── get_context(query)                                 │
│   │   └── Semantic search in memories                    │
│   │                                                      │
│   └── get_next_call_intent()                             │
│       └── Searches for follow-up/callback intent         │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

### 3. Prompt Builder (`prompt_builder.py`)

**Responsibility**: Generate context-aware prompts for each session

```
┌──────────────────────────────────────────────────────────┐
│                    PROMPT SELECTION                      │
├──────────────────────────────────────────────────────────┤
│                                                          │
│   Input: prospect_id                                     │
│                                                          │
│   ┌─────────────────────────────────────────────┐        │
│   │ 1. Fetch full_profile from memory           │        │
│   │ 2. Fetch next_call_intent from memory       │        │
│   │ 3. Detect session type                      │        │
│   └─────────────────────────────────────────────┘        │
│                       │                                  │
│         ┌─────────────┼─────────────┐                    │
│         │             │             │                    │
│         ▼             ▼             ▼                    │
│   ┌─────────┐   ┌─────────┐   ┌─────────┐               │
│   │DISCOVERY│   │  PITCH  │   │OBJECTION│               │
│   │ PROMPT  │   │ PROMPT  │   │ PROMPT  │               │
│   └─────────┘   └─────────┘   └─────────┘               │
│         │             │             │                    │
│         └─────────────┴─────────────┘                    │
│                       │                                  │
│                       ▼                                  │
│         ┌───────────────────────────────┐                │
│         │ INJECT CONTEXT:               │                │
│         │ 🎯 Focus: {intent}            │                │
│         │ 📋 History: {full_profile}    │                │
│         └───────────────────────────────┘                │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

### 4. Memory Worker (`memory_worker.py`)

**Responsibility**: Post-call processing and intelligent storage

```
┌──────────────────────────────────────────────────────────┐
│                    POST-CALL PIPELINE                    │
├──────────────────────────────────────────────────────────┤
│                                                          │
│   Input: transcript (full call text)                     │
│                                                          │
│   ┌─────────────────────────────────────────────┐        │
│   │ Step 1: VALIDATE                            │        │
│   │ • Min length: 100 chars                     │        │
│   │ • Skip if too short                         │        │
│   └─────────────────────────────────────────────┘        │
│                       │                                  │
│                       ▼                                  │
│   ┌─────────────────────────────────────────────┐        │
│   │ Step 2: LLM EXTRACTION                      │        │
│   │                                             │        │
│   │ Extract from transcript:                    │        │
│   │ {                                           │        │
│   │   "summary": "Key facts about prospect",    │        │
│   │   "next_intent": "Focus for next call",     │        │
│   │   "call_quality": "good|incomplete|failed"  │        │
│   │ }                                           │        │
│   └─────────────────────────────────────────────┘        │
│                       │                                  │
│                       ▼                                  │
│   ┌─────────────────────────────────────────────┐        │
│   │ Step 3: STORE IN MEM0                       │        │
│   │                                             │        │
│   │ Message format:                             │        │
│   │ "Session {N}: {summary}"                    │        │
│   │ "Next call intent: {intent}"                │        │
│   └─────────────────────────────────────────────┘        │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

---

## Data Flow

### Intent & History Memory Engine

The memory system is designed around two core concepts: **Intent** (what to focus on next) and **History** (accumulated facts about the prospect).

#### Dual-Store Architecture

```
┌────────────────────────────────────────────────────────────────────┐
│                 INTENT & HISTORY MEMORY ENGINE                     │
├────────────────────────────────────────────────────────────────────┤
│                                                                    │
│   ┌───────────────────────┐     ┌───────────────────────┐         │
│   │   HISTORY STORE       │     │   INTENT STORE        │         │
│   │   (Summaries)         │     │   (Next Actions)      │         │
│   ├───────────────────────┤     ├───────────────────────┤         │
│   │ • Spending habits     │     │ • Follow up topics    │         │
│   │ • Location/work       │     │ • Objections to       │         │
│   │ • Cards they have     │     │   address             │         │
│   │ • Family decisions    │     │ • Callback requests   │         │
│   │ • Concerns raised     │     │ • Questions pending   │         │
│   └───────────────────────┘     └───────────────────────┘         │
│                                                                    │
│   Storage Format:                                                  │
│   ┌────────────────────────────────────────────────────────────┐  │
│   │ user_message: "Session 2: {HISTORY_SUMMARY}"               │  │
│   │ agent_response: "Next call intent: {INTENT_FOR_NEXT_CALL}" │  │
│   └────────────────────────────────────────────────────────────┘  │
│                                                                    │
└────────────────────────────────────────────────────────────────────┘
```

#### How Intent Works

**Intent** answers: *"What should this call focus on?"*

| Session | Example Intent Stored | Next Call Focus |
|---------|----------------------|-----------------|
| 1 → 2 | "Prospect orders 4x/week, ₹350 each" | Calculate their specific savings |
| 2 → 3 | "Wants to discuss with family" | Address family approval concerns |
| 3 → Close | "Ready to apply, needs help" | Guide through application |

#### How History Works

**History** answers: *"What do we know about this prospect?"*

Mem0 automatically consolidates related facts:
- Session 1: "Lives in Bangalore, orders 4x/week"
- Session 2: "Spends ₹72,800/year, interested in cashback"
- **Consolidated**: "Prospect lives in Bangalore, spends ₹72,800/year on food delivery, interested in 10% cashback"

#### Retrieval Patterns

```python
# Full Profile - ALL history (for prompts)
profile = memory.get_full_profile()

# Intent Search - focus for this call
intent = memory.get_next_call_intent()

# Contextual Search - specific topic
context = memory.get_context("objections and concerns")
```

#### Intent vs History: When to Use

| Scenario | Use Intent | Use History |
|----------|:---------:|:-----------:|
| What should I focus on? | ✅ | |
| What are their spending habits? | | ✅ |
| Did they have objections? | | ✅ |
| What did they ask for next? | ✅ | |
| Building personalized pitch | | ✅ |

---

### Outbound Call Sequence

```
┌─────────┐     ┌─────────┐     ┌─────────┐     ┌─────────┐
│make_call│     │ agent   │     │ prompt  │     │ memory  │
│  .py    │     │  .py    │     │ builder │     │  .py    │
└────┬────┘     └────┬────┘     └────┬────┘     └────┬────┘
     │               │               │               │
     │ dispatch      │               │               │
     │──────────────>│               │               │
     │               │               │               │
     │               │ get_session_count()           │
     │               │──────────────────────────────>│
     │               │               │               │
     │               │<──────────────────────────────│
     │               │    session_number             │
     │               │               │               │
     │               │ build_prompt(id, session)     │
     │               │──────────────>│               │
     │               │               │ get_full_profile()
     │               │               │──────────────>│
     │               │               │<──────────────│
     │               │<──────────────│               │
     │               │  dynamic_prompt              │
     │               │               │               │
     │               │ START CALL    │               │
     │               │ (voice loop)  │               │
     │               │     ...       │               │
     │               │               │               │
     │               │ on_disconnect │               │
     │               │───────────────────────────────│
     │               │ process_call(transcript)      │
     │               │               │    store()   │
     │               │               │──────────────>│
     │               │               │               │
```

---

## Session Detection Algorithm

```python
def get_session_count(prospect_id):
    memory = get_full_profile(prospect_id)
    
    # No memory = new prospect
    if not memory:
        return 1
    
    # Check for explicit session markers
    if "session 2" in memory.lower():
        return 3  # Session 2 done, next is 3
    
    if "session 1" in memory.lower():
        # Check if multiple calls happened (Mem0 consolidates)
        if len(memory) > 400:
            return 3  # Long content = multiple calls
        return 2  # Just Session 1 done
    
    # Fallback: length-based
    if len(memory) > 500:
        return 3
    elif len(memory) > 100:
        return 2
    return 1
```

**Why length-based?**  
Mem0 consolidates related memories into single entries. We can't count separate entries, so content length indicates call count.

---

## Key Design Decisions

### 1. Storage-Time Intelligence
**Decision**: Extract structured data (summary, intent) when storing, not when reading.  
**Rationale**: Reduces token usage and latency at inference time. LLM extraction happens once per call, not every session start.

### 2. Full Profile Injection
**Decision**: Use `get_full_profile()` instead of semantic search for prompts.  
**Rationale**: Semantic search can miss important details. Full profile ensures all facts (spending amounts, family decisions) are available.

### 3. Sync Callback Pattern
**Decision**: Use synchronous callback with LiveKit's `room.on("disconnected")`.  
**Rationale**: LiveKit callbacks don't support async directly. Wrap async operations or run synchronously.

### 4. Session Markers in Storage
**Decision**: Prefix stored messages with "Session N:".  
**Rationale**: Enables reliable session detection even when Mem0 consolidates memories.

---

## Scaling Considerations

| Aspect | Current | At Scale |
|--------|---------|----------|
| Memory | Mem0 Cloud | Mem0 self-hosted or Redis |
| LLM | OpenAI API | Fine-tuned model or local |
| Agent | Single instance | LiveKit Cloud dispatch |
| Calls | Manual dispatch | CRM integration |

---

## Error Handling

| Scenario | Handling |
|----------|----------|
| Network issues during call | LiveKit auto-reconnects, agent retries |
| LLM extraction fails | Store generic summary, log error |
| Mem0 unavailable | Graceful degradation, use discovery prompt |
| Short/invalid transcript | Skip storage, log warning |

---

## Metrics to Track

- **Session progression rate**: % prospects reaching Session 3
- **Memory accuracy**: LLM extraction quality
- **Token efficiency**: Tokens per session (target: <2000 for Session 3)
- **Call quality distribution**: good/incomplete/failed ratio
