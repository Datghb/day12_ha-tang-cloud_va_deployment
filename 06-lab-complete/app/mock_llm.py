"""Local mock LLM so the final project builds from its own Docker context."""
import random
import time


MOCK_RESPONSES = {
    "docker": ["Container packages the app and dependencies so it runs consistently."],
    "deploy": ["Deployment puts your agent on a reachable runtime with config, logs, and health checks."],
    "health": ["The agent is healthy and ready for traffic."],
    "default": [
        "This is a mock AI response. Swap this function for a real LLM call in production.",
        "Your production agent received the question and returned a safe mock answer.",
    ],
}


def ask(question: str, delay: float = 0.1) -> str:
    time.sleep(delay + random.uniform(0, 0.03))
    question_lower = question.lower()
    for keyword, responses in MOCK_RESPONSES.items():
        if keyword in question_lower:
            return random.choice(responses)
    return random.choice(MOCK_RESPONSES["default"])
