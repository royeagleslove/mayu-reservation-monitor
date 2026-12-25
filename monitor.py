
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
    for attempt in range(3):
        try:
            response = requests.get(
                URL,
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=30
            )
            response.raise_for_status()
            break
        except requests.exceptions.RequestException:
            if attempt == 2:
                raise
            import time
            time.sleep(10)

    response.encoding = response.apparent_encoding
    response.raise_for_status()

    response.encoding = response.apparent_encoding
    soup = BeautifulSoup(response.text, "html.parser")
    page_text = soup.get_text(" ", strip=True)

    # 空白や改行の違いをなくして見出しを探す
    normalized_text = re.sub(r"\s+", "", page_text)

    start = normalized_text.find("スケジュール")
    end = normalized_text.find("セラピストコメント")

    if start == -1 or end == -1 or end <= start:
        print("ページタイトル:", soup.title.get_text(strip=True) if soup.title else "不明")
        print("スケジュール見出し:", start)
        print("コメント見出し:", end)
        raise RuntimeError("スケジュール欄を取得できません。ページ構造を確認してください。")

    schedule_text = normalized_text[
        start + len("スケジュール"):end
    ]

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
                entries.append(
                    f"{date_match.group()} {time_match.group()}"
                )
    else:
        for match in TIME_PATTERN.finditer(schedule_text):
            entries.append(match.group())

    if not entries:
        print("取得したスケジュール欄:", schedule_text)
        print("数字の時間表記が見つかりませんでした。")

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
            "Title": "Grow Reservation Available"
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
