"""
Record the Fiscal Assistant's answers for the X advert (render_assistant.py):
asks the live assistant each question in assistant_ads.json and stores its
answer word for word, without the "Next questions:" line and the sources list
(the video shows the answer itself), with the date recorded.

  python record_assistant.py            # re-record every question
  python record_assistant.py 2          # only the second question

Review the answers before committing: they go out on X as recorded.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

FILE = Path(__file__).with_name("assistant_ads.json")
API = "https://kenyadebtcounter.vercel.app/api/assistant"
EAT = timezone(timedelta(hours=3))


def ask(question: str) -> str:
    req = urllib.request.Request(API, data=json.dumps({"messages": [{"role": "user", "content": question}], "lang": "en"}).encode(),
                                 headers={"content-type": "application/json", "user-agent": "KenyaDebtCounterBot/1.0 (advert)"})
    with urllib.request.urlopen(req, timeout=180) as r:
        text = r.read().decode("utf-8")
    text = re.split(r"\n\s*\**\s*Sources:", text)[0]
    text = "\n".join(l for l in text.split("\n") if not re.match(r"^\s*\**\s*Next questions?\s*:", l, re.I))
    if "cut short" in text:
        raise RuntimeError("the answer was cut short; try again")
    return text.strip()


def main() -> None:
    ads = json.loads(FILE.read_text(encoding="utf-8"))
    only = {int(a) for a in sys.argv[1:]}
    for k, ad in enumerate(ads, 1):
        if only and k not in only:
            continue
        ad["answer"] = ask(ad["question"])
        ad["recorded"] = datetime.now(EAT).strftime("%d %b %Y")
        print(f"[{k}] {ad['question']}\n{ad['answer']}\n({len(ad['answer'].split())} words)\n")
    FILE.write_text(json.dumps(ads, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
