
import os
import re
import json
import requests
from bs4 import BeautifulSoup
from pathlib import Path

URL = "https://aromamore.tokyo/item_10003959.html"
STATE_FILE = Path("state.json")
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "")

def get_schedule():
    response = requests.get(URL, timeout=30)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    text = soup.get_text(" ", strip=True)

    start = text.find("スケジュール")
    end = text.find("セラピストコメント", start)

    if start == -1 or end == -1:
        raise ValueError("スケジュール欄を取得できません")

    schedule = text[start:end]

    dates = list(re.finditer(r'(\d{1,2})/(\d{1,2})\s*\([^)]*\)', schedule))
    result = {}

    for i, match in enumerate(dates):
        section_end = dates[i + 1].start() if i + 1 < len(dates) else len(schedule)
        section = schedule[match.end():section_end]

        times = re.findall(
            r'(\d{1,2}:\d{2}\s*[〜～])',
            section
        )

        date = f"{int(match.group(1)):02d}/{int(match.group(2)):02d}"

        if times:
            result[date] = sorted(set(t.strip() for t in times))

    return result

def main():
    current = get_schedule()

    if STATE_FILE.exists():
        previous = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    else:
        previous = None

    if previous is None:
        print("初回確認：現在の状態を保存します")
    else:
        new_slots = []

        for date, times in current.items():
            old_times = previous.get(date, [])
            for time in times:
                if time not in old_times:
                    new_slots.append(f"{date} {time}")

        if new_slots:
            message = "本城まゆさんの新着予約枠\n" + "\n".join(new_slots)
            print(message)

            if NTFY_TOPIC:
                requests.post(
                    f"https://ntfy.sh/{NTFY_TOPIC}",
                    data=message.encode("utf-8"),
                    headers={"Title": "予約空き通知"},
                    timeout=20
                ).raise_for_status()
        else:
            print("新しい予約可能時間はありません")

    STATE_FILE.write_text(
        json.dumps(current, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

if __name__ == "__main__":
    main()
