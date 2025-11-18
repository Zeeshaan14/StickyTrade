import os
from datetime import datetime, timedelta, timezone
import json
from playwright.sync_api import sync_playwright, TimeoutError

STORAGE_PATH = "discord_storage.json"
OUTPUT_PATH = "extracted_messages.json"
SERVER_ID = "1356151845273206837"
CHANNEL_ID = "1440290380263456910"

def load_processed_ids(path=OUTPUT_PATH):
    """Load already saved message IDs from JSON file to avoid duplicates."""
    if not os.path.exists(path):
        return set()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return set(item["id"] for item in data if "id" in item)
    except Exception as e:
        print(f"Warning: Could not load processed IDs from {path}: {e}")
        return set()

def extract_new_messages(messages, one_day_ago, known_ids):
    new_msgs = []
    new_msgs_data = []
    last_username = None  # to remember last username seen
    
    for message in messages:
        msg_id = message.get_attribute("data-list-item-id") or message.get_attribute("id")
        if not msg_id or msg_id in known_ids:
            continue  # skip already processed or invalid messages
        known_ids.add(msg_id)

        username_span = message.query_selector('span.headerText_c19a55 > span.username_c19a55')
        if username_span:
            username = username_span.inner_text()
            last_username = username
        else:
            username = last_username if last_username else "Unknown"

        time_element = message.query_selector('time')
        if not time_element:
            continue
        timestamp_str = time_element.get_attribute('datetime')
        if not timestamp_str:
            continue

        message_time = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
        if message_time >= one_day_ago:
            content_div = message.query_selector('div[class*="messageContent"]')
            if content_div:
                content_text = content_div.inner_text()
                print(f"Timestamp: {message_time.isoformat()}")
                print(f"Username: {username}")
                print("Message content:")
                print(content_text)
                print("-" * 40)

                entry = {
                    "id": msg_id,
                    "timestamp": message_time.isoformat(),
                    "username": username,
                    "content": content_text
                }
                new_msgs.append(msg_id)
                new_msgs_data.append(entry)

    if new_msgs_data:
        append_messages_to_file(new_msgs_data, OUTPUT_PATH)

    return new_msgs

def append_messages_to_file(messages, path=OUTPUT_PATH):
    """Append a list of message dicts to a JSON file. If file doesn't exist, create it as a list."""
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                try:
                    existing = json.load(f)
                    if not isinstance(existing, list):
                        existing = []
                except json.JSONDecodeError:
                    existing = []
        else:
            existing = []

        existing.extend(messages)

        with open(path, "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Failed to append messages to {path}: {e}")

def run():
    # Load already processed message IDs to prevent duplicates across script runs
    processed_message_ids = load_processed_ids()
    known_message_ids = set(processed_message_ids)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, slow_mo=50)
        context = None

        if os.path.exists(STORAGE_PATH):
            context = browser.new_context(storage_state=STORAGE_PATH)
            print("Loaded saved storage state, skipping manual login.")
        else:
            context = browser.new_context()

        page = context.new_page()

        if not os.path.exists(STORAGE_PATH):
            page.goto("https://discord.com/login")
            print("Please log in manually in the opened browser window.")
            input("After login completes, press Enter here to save session...")
            context.storage_state(path=STORAGE_PATH)
            print("Storage state saved.")

        page.goto(f"https://discord.com/channels/{SERVER_ID}/{CHANNEL_ID}")
        page.wait_for_selector('div[class*="messageContent"]', timeout=60000)

        one_day_ago = datetime.now(timezone.utc) - timedelta(days=1)

        existing_messages = page.query_selector_all('div.message__5126c')
        extract_new_messages(existing_messages, one_day_ago, known_message_ids)

        print("Started monitoring new messages in real-time...\n")

        try:
            while True:
                try:
                    page.wait_for_selector('div.message__5126c', timeout=60000)
                    all_messages = page.query_selector_all('div.message__5126c')
                    extract_new_messages(all_messages, one_day_ago, known_message_ids)
                except TimeoutError:
                    continue
        except KeyboardInterrupt:
            print("Stopped monitoring due to user interrupt.")

        # Uncomment if you want manual close prompt
        # input("Press Enter to close the browser...")
        # browser.close()

if __name__ == "__main__":
    run()
