# 🎯 Multi-Session AI Sales Agent

An intelligent voice sales agent with **persistent memory** that conducts sales conversations across multiple calls, remembering context and adapting its approach.

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         CALL FLOW                               │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   make_call.py                                                  │
│       │                                                         │
│       ▼                                                         │
│   ┌─────────────┐    ┌──────────────┐    ┌─────────────────┐   │
│   │   LiveKit   │───▶│   agent.py   │───▶│ prompt_builder  │   │
│   │  Dispatch   │    │  (Session)   │    │   .py           │   │
│   └─────────────┘    └──────────────┘    └─────────────────┘   │
│                            │                      │             │
│                            ▼                      ▼             │
│                     ┌──────────────┐       ┌──────────────┐    │
│                     │   OpenAI     │       │   memory.py  │    │
│                     │   GPT-4o     │       │   (Mem0)     │    │
│                     └──────────────┘       └──────────────┘    │
│                            │                      ▲             │
│                            ▼                      │             │
│                     ┌──────────────┐              │             │
│                     │   Deepgram   │              │             │
│                     │   STT        │              │             │
│                     └──────────────┘              │             │
│                            │                      │             │
│                            ▼                      │             │
│                     ┌──────────────────────┐      │             │
│                     │   memory_worker.py   │──────┘             │
│                     │   (Post-call)        │                    │
│                     └──────────────────────┘                    │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

## 📂 Project Structure

```
├── agent.py             # Main voice agent (LiveKit)
├── make_call.py         # Outbound call dispatcher
├── memory.py            # Mem0 memory layer
├── memory_worker.py     # Post-call transcript processor
├── prompt_builder.py    # Dynamic prompt generator
├── setup inbound.py     # LiveKit inbound trunk config
├── requirements.txt     # Dependencies
└── .env.local           # API keys (not committed)
```

## 🔄 3-Session Flow

| Session | Name | Goal | Prompt Focus |
|---------|------|------|--------------|
| 1 | **Discovery** | Learn about prospect | Ask about spending, location, cards |
| 2 | **Pitch** | Personalized offer | Use their numbers for savings calc |
| 3 | **Objection** | Handle concerns | Address specific objections |

### Session Detection Logic

```python
# Priority: Session markers > Content length
if "session 2" in memory:
    return 3  # Next is Session 3
elif "session 1" in memory:
    if len(memory) > 400:
        return 3  # Multiple calls consolidated
    return 2
else:
    return 1  # New prospect
```

## 🧠 Memory System

### Storage (Mem0)
- Stores conversation summaries after each call
- Extracts key facts (spending, concerns, decisions)
- Auto-consolidates related memories

### Memory Worker
After each call:
1. Captures full transcript
2. LLM extracts: `summary` + `next_intent`
3. Stores in Mem0 with session marker

### Context Injection
Before each call:
1. Retrieves full prospect profile
2. Gets next call intent
3. Builds dynamic prompt with context

## 🚀 Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment
```bash
cp .env.example .env.local
# Add your API keys:
# - LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET
# - OPENAI_API_KEY
# - DEEPGRAM_API_KEY
# - MEM0_API_KEY
```

### 3. Run Agent
```bash
python agent.py dev
```

### 4. Make Outbound Call
```bash
python make_call.py --to +919876543210
```

### Optional: Force Session
```bash
python make_call.py --to +919876543210 --session 2
```

### Clear Memory (Start Fresh)
```bash
python -c "from mem0 import MemoryClient; import os; from dotenv import load_dotenv; load_dotenv('.env.local'); MemoryClient(api_key=os.getenv('MEM0_API_KEY')).delete_all(user_id='919876543210')"
```

## 📊 Call Output Example

```
==================================================
📊 PROSPECT MEMORY STATUS
==================================================
🆔 Prospect ID: 919148227303
📞 Phone: +919148227303
🔢 Session: 3 (Objection Handling)

🎯 Previous Intent:
   Follow up after family discussion to address questions

📝 Previous Summaries:
   - Spends ₹1,00,000/year on Swiggy, interested in 10% cashback
   - Lives in Bangalore, works at telephony company

--------------------------------------------------
✅ Call Dispatched!
```

## 🔧 Key Components

### agent.py
- Initializes LiveKit voice session
- Captures transcripts via `conversation_item_added`
- Processes memory after disconnect

### prompt_builder.py
- Generates session-specific prompts
- Injects prospect context from memory
- Rules: Never quote verbatim, use numbers naturally

### memory_worker.py
- Extracts summary + intent from transcript
- Validates transcript quality
- Stores structured data in Mem0

### memory.py
- Mem0 client wrapper
- Methods: `add_conversation`, `get_full_profile`, `get_next_call_intent`

## ⚙️ Tech Stack

| Component | Technology |
|-----------|------------|
| Voice | LiveKit Agents |
| STT | Deepgram Nova-3 |
| LLM | OpenAI GPT-4o-mini |
| TTS | OpenAI TTS / Cartesia |
| Memory | Mem0 Cloud |
| SIP | Vobiz (via LiveKit) |

## 📈 Design Decisions

1. **Storage-Time Intelligence**: Extract structured data (summary, intent) at storage time, not inference time
2. **Length-Based Session Detection**: Mem0 consolidates memories, so count by content length
3. **Full Profile Injection**: Use complete memory profile in prompts, not just semantic search
4. **Post-Call Processing**: Sync callback with async transcript processing

## 📝 License

MIT
