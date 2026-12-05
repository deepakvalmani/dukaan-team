import os
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agents  # loads .env  # noqa: E402
from google import genai  # noqa: E402

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
for model in sys.argv[1:] or ["gemini-3.5-flash-lite", "gemini-3.5-flash"]:
    ok = 0
    t0 = time.time()
    for i in range(12):
        try:
            client.models.generate_content(model=model, contents="Say OK",
                                           config={"response_mime_type": "application/json",
                                                   "system_instruction": 'Return {"ok": true}'})
            ok += 1
        except Exception as exc:  # noqa: BLE001
            msg = str(exc).replace("\n", " ")
            print(f"{model}: call {i+1} failed after {ok} ok: {msg[:300]}")
            break
    print(f"{model}: {ok}/12 quick calls ok in {time.time()-t0:.1f}s")
