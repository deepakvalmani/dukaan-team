import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agents  # loads .env  # noqa: E402
from google import genai  # noqa: E402
import os  # noqa: E402

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
for m in client.models.list():
    name = m.name.replace("models/", "")
    if "gemini" in name and "generateContent" in (getattr(m, "supported_actions", None) or ["generateContent"]):
        print(name)
