
import os
import re
import json
import requests
from pathlib import Path
from bs4 import BeautifulSoup

# 監視するプロフィールページ
URL = "https://aromamore.tokyo/item_10003959.html"

# 通知先
NTFY_TOPIC = os.environ.get("NTFY_TOPIC")

# 前回の監視結果を保存するファイル
STATE_FILE = Path("state.json")

# 時刻の形式
# 例：10:00～16:00 / 12:00～
TIME_PATTERN = re.compile(
    r"(?<!\d)(?:[01]?\d|2[0-3]):[0-5]\d"
    r"(?:\s*[〜～~ー－-]\s*(?:[01]?\d|2[0-3]):[0-5]\d)?"
)

# 日付の形式
DATE_PATTERN = re.compile(
    r"\d{1,2}/\d{1,2}(?:\s*[（(][月火水木金土日祝][）)])?"
)


def get_schedule():
    response = requests.get(
        URL,
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    page_text = soup.get_text(" ", strip=True)

    start = page_text.find("スケジュール")
    end = page_text.find("セラピストコメント", start + 1)

    if start == -1 or end == -1:
        raise RuntimeError("スケジュール欄を確認できませんでした")

    schedule_text = page_text[start + len("スケジュール"):end]

    dates = list(DATE_PATTERN.finditer(schedule_text))
    entries = []

    if dates:
        for i, date_match in enumerate(dates):
            segment_end = (
                dates[i + 1].start()
                if i + 1 < len(dates)
                else len(schedule_text)
            )
            segment = schedule_text[date_match.start():segment_end]

            for time_match in TIME_PATTERN.finditer(segment):
                date_text = date_match.group()
                time_text = time_match.group()

                # 満枠・お休みではなく、数字の時間だけを記録
                entries.append(f"{date_text} {time_text}")
    else:
        for match in TIME_PATTERN.finditer(schedule_text):
            entries.append(match.group())

    return sorted(set(entries))


def save_state(entries):
    STATE_FILE.write_text(
        json.dumps(entries, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def send_notification(new_entries):
    if not NTFY_TOPIC:
        raise RuntimeError("NTFY_TOPICが設定されていません")

    message = "新しい予約可能時間が掲載されました。\n\n"
    message += "\n".join(new_entries)
    message += f"\n\n確認ページ：{URL}"

    response = requests.post(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers={
            "Title": "Grow予約 空き時間のお知らせ",
            "Priority": "high"
        },
        timeout=30
    )
    response.raise_for_status()


def main():
    current_entries = get_schedule()

    if STATE_FILE.exists():
        previous_entries = json.loads(
            STATE_FILE.read_text(encoding="utf-8")
        )
    else:
        previous_entries = None

    # 初回は現在の状態を保存するだけで通知しない
    if previous_entries is None:
        save_state(current_entries)
        print("初回登録完了。次回から新しい時間を監視します。")
        return

    # 新しく追加された時間だけを抽出
    new_entries = sorted(
        set(current_entries) - set(previous_entries)
    )

    if new_entries:
        send_notification(new_entries)
        print("新しい時間を通知しました:", new_entries)
    else:
        print("新しい時間はありません。")

    save_state(current_entries)


if __name__ == "__main__":
    main()
