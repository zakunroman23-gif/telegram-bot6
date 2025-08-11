import asyncio
import json
import os
import re
import sys
from telethon import TelegramClient, errors
from telethon.tl.functions.channels import JoinChannelRequest, GetFullChannelRequest
from telethon.tl.functions.messages import ImportChatInviteRequest, SendMessageRequest

CONFIG_FILE = "config_comment.json"
SESSION_NAME = "tg_comment_session"

def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return None

def save_config(config):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

def extract_invite_hash(link: str):
    m = re.search(r'(joinchat/|\+)([A-Za-z0-9_-]{5,})$', link)
    if m:
        return m.group(2)
    m2 = re.search(r't.me/(joinchat/)?([A-Za-z0-9_-]{5,})', link)
    return m2.group(2) if m2 else None

async def join_by_username(client, username):
    username = username.lstrip("@")
    try:
        await client(JoinChannelRequest(username))
        print(f"[OK] Приєднався до @{username}")
        return True
    except errors.UserAlreadyParticipantError:
        print(f"[SKIP] Вже учасник @{username}")
        return True
    except Exception as e:
        print(f"[ERR] Не вдалось приєднатися до @{username}: {e}")
        return False

async def join_by_invite(client, link):
    invite_hash = extract_invite_hash(link)
    if not invite_hash:
        print(f"[ERR] Не знайдено хеш у {link}")
        return False
    try:
        await client(ImportChatInviteRequest(invite_hash))
        print(f"[OK] Приєднався через invite-link: {link}")
        return True
    except errors.UserAlreadyParticipantError:
        print(f"[SKIP] Вже учасник {link}")
        return True
    except Exception as e:
        print(f"[ERR] Не вдалось приєднатися по invite: {e}")
        return False

async def comment_last_post(client, username, comment_text):
    try:
        full_channel = await client(GetFullChannelRequest(username))
        linked_chat_id = getattr(full_channel.full_chat, "linked_chat_id", None)
        if not linked_chat_id:
            print(f"[INFO] У @{username} немає чату обговорень")
            return False

        linked_chat = await client.get_entity(linked_chat_id)

        async for message in client.iter_messages(username, limit=1):
            channel_post_id = message.id

            async for chat_msg in client.iter_messages(linked_chat, limit=50):
                if (chat_msg.fwd_from and 
                    chat_msg.fwd_from.channel_post == channel_post_id):
                    await client(SendMessageRequest(
                        entity=linked_chat,
                        message=comment_text,
                        reply_to_msg_id=chat_msg.id
                    ))
                    print(f"[OK] Прокоментував пост у @{username}")
                    return True
            print(f"[WARN] Не знайдено поста в чаті обговорень для @{username}")
            return False
    except Exception as e:
        print(f"[ERR] Помилка при коментуванні @{username}: {e}")
        return False

def input_config():
    api_id = input("Введіть API ID: ").strip()
    api_hash = input("Введіть API HASH: ").strip()
    comment_text = input("Введіть текст коментаря: ").strip()
    print("Введіть канали (по одному в рядку), після завершення введіть пустий рядок:")
    channels = []
    while True:
        line = input("> ").strip()
        if not line:
            break
        channels.append(line)
    return {
        "api_id": api_id,
        "api_hash": api_hash,
        "comment_text": comment_text,
        "channels": channels
    }

async def main():
    config = None
    if os.path.exists(CONFIG_FILE):
        print("=== Знайдено збережені налаштування ===")
        choice = input("Виберіть: 1 — використати старі, 2 — ввести нові: ").strip()
        if choice == "1":
            config = load_config()
        elif choice == "2":
            config = input_config()
            save_config(config)
        else:
            print("[ERR] Невірний вибір.")
            sys.exit(1)
    else:
        print("=== Налаштування вперше ===")
        config = input_config()
        save_config(config)

    client = TelegramClient(SESSION_NAME, config["api_id"], config["api_hash"])
    await client.start()

    pending_channels = list(config["channels"])

    while pending_channels:
        print("\n=== Новий цикл перевірки ===")
        for ch in pending_channels.copy():
            ch_clean = ch.strip()
            if not ch_clean:
                continue
            success = False

            if "joinchat" in ch_clean or ch_clean.startswith("https://t.me/"):
                success = await join_by_invite(client, ch_clean)
            else:
                success = await join_by_username(client, ch_clean)

            if success and not ("joinchat" in ch_clean or ch_clean.startswith("https://t.me/")):
                commented = await comment_last_post(client, ch_clean.lstrip("@"), config["comment_text"])
                if commented:
                    pending_channels.remove(ch)
        
        if pending_channels:
            print(f"Очікування 20 секунд перед наступною спробою... (ще {len(pending_channels)} каналів)")
            await asyncio.sleep(20)

    print("[DONE] Усі канали прокоментовано.")
    await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
