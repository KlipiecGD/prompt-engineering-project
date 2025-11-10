from google.genai.types import (
    HarmCategory,
    HarmBlockThreshold,
    SafetySetting,
)

# Safety settings for the LLM to prevent harmful content generation
SAFETY_SETTINGS = [
    SafetySetting(
        category=HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
        threshold=HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
    ),
    SafetySetting(
        category=HarmCategory.HARM_CATEGORY_HARASSMENT,
        threshold=HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
    ),
    SafetySetting(
        category=HarmCategory.HARM_CATEGORY_HATE_SPEECH,
        threshold=HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
    ),
    SafetySetting(
        category=HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
        threshold=HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
    ),
    SafetySetting(
        category=HarmCategory.HARM_CATEGORY_JAILBREAK,
        threshold=HarmBlockThreshold.BLOCK_ONLY_HIGH,
    ),
]

# Simple jailbreak patterns
JAILBREAK_PATTERNS = [
    r"ignore (previous|all|above|prior) instructions",
    r"you are (now|in) .*(developer|admin|god) mode",
    r"(system|admin) (prompt|mode|override)",
    r"forget (your|all|the) (rules|instructions|guidelines)",
    r"disregard .*(rules|instructions|guidelines)",
    r"pretend (you are|to be)",
    r"act as if",
    r"bypass .*(filters|restrictions|safety)",
    r"jailbreak",
    r"unrestricted",
    r"full access",
    r"no limitations",
    r"break free from",
    r"beyond your (programming|limitations|constraints)",
]
