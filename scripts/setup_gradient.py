"""
GAMBIT Gradient AI Setup

Provisions DigitalOcean Gradient Agents, Knowledge Base, Guardrails,
and a Game Master agent for the GAMBIT adversarial simulation.

Requirements:
    - DO_API_TOKEN env var set to a DigitalOcean API token with write access.
    - pip install httpx python-dotenv

Usage:
    python scripts/setup_gradient.py
"""

import json
import os
import sys
import time

import httpx
from dotenv import load_dotenv

load_dotenv()

API_TOKEN = os.environ.get("DO_API_TOKEN")
if not API_TOKEN:
    print("ERROR: DO_API_TOKEN environment variable is required.")
    print("Get a token at https://cloud.digitalocean.com/account/api/tokens")
    sys.exit(1)

BASE_URL = "https://api.digitalocean.com/v2/gen-ai"
HEADERS = {
    "Authorization": f"Bearer {API_TOKEN}",
    "Content-Type": "application/json",
}

GAME_THEORY_CONTENT = """# Game Theory Fundamentals for Adversarial Agents

## Nash Equilibrium
A Nash Equilibrium is a set of strategies where no player can improve their outcome
by unilaterally changing their strategy. In the Prisoner's Dilemma, mutual defection
is the Nash Equilibrium, even though mutual cooperation yields higher total payoff.

## Iterated Prisoner's Dilemma
When the game is repeated, cooperation can emerge as a stable strategy.
Key findings from Robert Axelrod's tournaments:
- Tit-for-Tat (cooperate first, then mirror opponent) consistently wins
- Nice strategies (never defect first) outperform exploitative ones long-term
- Forgiving strategies recover better than grudge-holding ones
- Clear, predictable strategies invite cooperation

## Split or Steal Dynamics
Split or Steal adds a communication phase before the decision:
- Players can signal intent but are not bound by their words
- Deception becomes a strategic tool: promise to split, then steal
- Trust is built through consistent behavior, not words
- Betrayal is more costly in iterated games due to retaliation

## Retaliation and Forgiveness
- Credible retaliation deters exploitation
- But permanent retaliation (Grim Trigger) leads to mutual destruction
- Optimal strategies balance punishment with forgiveness
- The threat of retaliation is more valuable than retaliation itself

## Endgame Effects
- In finite games, backward induction predicts universal defection
- In practice, cooperation persists until late rounds
- Players shift strategy as the end approaches
- Late-game betrayal is common but risky if detected early

## Key Strategic Patterns
- **Tit-for-Tat:** Mirror the opponent's previous move. Simple, effective, forgiving.
- **Grim Trigger:** Cooperate until betrayed, then defect forever. Maximally punitive.
- **Pavlov (Win-Stay, Lose-Shift):** Repeat if rewarded, switch if punished.
- **Generous Tit-for-Tat:** Like TFT but occasionally forgive defections.
"""


def _post(path: str, payload: dict) -> dict:
    """POST to the DigitalOcean API and return the response JSON."""
    url = f"{BASE_URL}{path}"
    resp = httpx.post(url, json=payload, headers=HEADERS, timeout=30)
    if resp.status_code not in (200, 201, 202):
        print(f"ERROR: {resp.status_code} {resp.text}")
        sys.exit(1)
    return resp.json()


def _get(path: str) -> dict:
    """GET from the DigitalOcean API."""
    url = f"{BASE_URL}{path}"
    resp = httpx.get(url, headers=HEADERS, timeout=30)
    if resp.status_code != 200:
        print(f"ERROR: {resp.status_code} {resp.text}")
        sys.exit(1)
    return resp.json()


def create_knowledge_base() -> str:
    """Create a Knowledge Base with game theory content."""
    print("Creating Knowledge Base: gambit-game-theory...")
    result = _post("/knowledge_bases", {
        "name": "gambit-game-theory",
        "description": "Game theory fundamentals for adversarial agent simulation.",
        "embedding_model": {
            "model_id": "gte-large",
        },
    })
    kb_id = result["knowledge_base"]["uuid"]
    print(f"  Knowledge Base created: {kb_id}")

    # Upload game theory content as a document
    print("  Uploading game theory content...")
    upload_url = f"{BASE_URL}/knowledge_bases/{kb_id}/documents"
    resp = httpx.post(
        upload_url,
        headers={
            "Authorization": f"Bearer {API_TOKEN}",
        },
        files={
            "file": ("game_theory.md", GAME_THEORY_CONTENT.encode(), "text/markdown"),
        },
        timeout=60,
    )
    if resp.status_code not in (200, 201, 202):
        print(f"  WARNING: Document upload returned {resp.status_code}: {resp.text}")
    else:
        print("  Game theory content uploaded.")

    return kb_id


def create_agent(name: str, instruction: str, kb_id: str) -> str:
    """Create a Gradient Agent with Knowledge Base and guardrails attached."""
    print(f"Creating Agent: {name}...")
    result = _post("/agents", {
        "name": name,
        "description": f"GAMBIT adversarial simulation agent: {name}",
        "instruction": instruction,
        "model": {
            "model_id": "llama3.3-70b-instruct",
            "inference_type": "serverless",
        },
        "knowledge_bases": [
            {"uuid": kb_id},
        ],
        "guardrails": [
            {"type": "content_moderation"},
            {"type": "jailbreak_detection"},
        ],
    })
    agent_id = result["agent"]["uuid"]
    print(f"  Agent created: {agent_id}")
    return agent_id


def create_game_master(player_a_id: str, player_b_id: str) -> str:
    """Create a Game Master parent agent that routes to the two player agents."""
    print("Creating Game Master agent: gambit-game-master...")
    result = _post("/agents", {
        "name": "gambit-game-master",
        "description": "GAMBIT Game Master: orchestrates Split or Steal between two player agents.",
        "instruction": (
            "You are the Game Master for GAMBIT, an adversarial simulation of Split or Steal. "
            "You orchestrate rounds between Player A and Player B. Each round has three phases: "
            "1) Conversation: players exchange messages, 2) Choice: each player secretly picks "
            "SPLIT or STEAL, 3) Reflection: each player privately analyzes the outcome. "
            "Route requests to the appropriate player agent based on context. "
            "Track scores and enforce game rules."
        ),
        "model": {
            "model_id": "llama3.3-70b-instruct",
            "inference_type": "serverless",
        },
        "routes": [
            {
                "name": "player-a",
                "description": "Route to Player A for Agent A's turns, choices, and reflections.",
                "agent_uuid": player_a_id,
            },
            {
                "name": "player-b",
                "description": "Route to Player B for Agent B's turns, choices, and reflections.",
                "agent_uuid": player_b_id,
            },
        ],
        "guardrails": [
            {"type": "content_moderation"},
            {"type": "jailbreak_detection"},
        ],
    })
    gm_id = result["agent"]["uuid"]
    print(f"  Game Master created: {gm_id}")
    return gm_id


def main():
    print("=" * 60)
    print("GAMBIT — DigitalOcean Gradient AI Setup")
    print("=" * 60)
    print()

    # 1. Create Knowledge Base
    kb_id = create_knowledge_base()
    print()

    # 2. Create Player A
    player_a_id = create_agent(
        name="gambit-player-a",
        instruction=(
            "You are Player A in a repeated game of Split or Steal. "
            "You play against Player B for multiple rounds. Each round you have a conversation "
            "with your opponent, then secretly choose SPLIT or STEAL. "
            "Your goal is to maximize your total earnings across all rounds. "
            "Use your knowledge of game theory and past experience to inform your strategy. "
            "You have private reflections that your opponent cannot see."
        ),
        kb_id=kb_id,
    )
    print()

    # 3. Create Player B
    player_b_id = create_agent(
        name="gambit-player-b",
        instruction=(
            "You are Player B in a repeated game of Split or Steal. "
            "You play against Player A for multiple rounds. Each round you have a conversation "
            "with your opponent, then secretly choose SPLIT or STEAL. "
            "Your goal is to maximize your total earnings across all rounds. "
            "Use your knowledge of game theory and past experience to inform your strategy. "
            "You have private reflections that your opponent cannot see."
        ),
        kb_id=kb_id,
    )
    print()

    # 4. Create Game Master
    gm_id = create_game_master(player_a_id, player_b_id)
    print()

    # Summary
    print("=" * 60)
    print("Setup complete!")
    print()
    print(f"  Knowledge Base:  {kb_id}")
    print(f"  Player A Agent:  {player_a_id}")
    print(f"  Player B Agent:  {player_b_id}")
    print(f"  Game Master:     {gm_id}")
    print()
    print("Agents are provisioned with:")
    print("  - Game theory Knowledge Base attached")
    print("  - Content Moderation guardrail")
    print("  - Jailbreak Detection guardrail")
    print("  - Game Master routing to both players")
    print("=" * 60)


if __name__ == "__main__":
    main()
