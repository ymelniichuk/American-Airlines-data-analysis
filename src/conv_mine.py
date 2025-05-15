import sqlite3
from collections import defaultdict, deque
import csv

DB_PATH = "../JBG030-GROUP32/fulldatasql.db"
AIRLINES = {"americanair", "britishairways", "klm", "lufthansa", "airfrance"}
SPLIT2_ID_START = 1_000_000


def add_conversation_column(cursor):
    cursor.execute("PRAGMA table_info(tweets);")
    columns = [col[1] for col in cursor.fetchall()]
    if "conversation" not in columns:
        cursor.execute("ALTER TABLE tweets ADD COLUMN conversation TEXT;")
        print("Added new 'conversation' column.")
    else:
        cursor.execute("UPDATE tweets SET conversation = NULL;")
        print("Cleared existing data in 'conversation' column.")


def fetch_all_tweets(cursor):
    cursor.execute("""
        SELECT tweet_id, in_reply_to_status_id, user_id, user_screen_name
        FROM tweets
    """)
    return cursor.fetchall()


def build_indices(tweets):
    id_index = {}
    reply_index = defaultdict(list)
    for tweet_id, reply_to, user_id, screen_name in tweets:
        tweet_id = str(int(tweet_id))
        reply_to = str(int(reply_to)) if reply_to else None
        id_index[tweet_id] = (reply_to, user_id, screen_name.lower())
        if reply_to:
            reply_index[reply_to].append(tweet_id)
    print(f"Built reply index: {len(reply_index)} tweets have replies.")
    return id_index, reply_index


def is_airline(screen_name):
    return screen_name.lower() in AIRLINES


def assign_split2_chains(id_index, reply_index):
    visited = set()
    tag_map = {}
    conv_id = SPLIT2_ID_START

    def traverse_chain(root_id):
        queue = deque([(root_id, 0)])
        chain = []
        participants = set()
        partial = False

        while queue:
            current_id, depth = queue.popleft()
            if current_id not in id_index:
                partial = True
                continue
            if current_id in visited:
                continue

            reply_to, user_id, screen_name = id_index[current_id]
            participants.add(user_id)
            participants.add(screen_name)
            visited.add(current_id)
            chain.append((current_id, depth))

            for reply_id in reply_index.get(current_id, []):
                queue.append((str(reply_id), depth + 1))

        return chain, participants, partial

    for tweet_id, (reply_to, user_id, screen_name) in id_index.items():
        if reply_to and reply_to in id_index:
            continue
        if tweet_id in visited:
            continue

        chain, participants, partial = traverse_chain(tweet_id)
        user_names = {name for name in participants if isinstance(name, str)}
        if len(user_names) == 2 and any(is_airline(u) for u in user_names):
            prefix = f"2_{conv_id}_"
            if partial:
                prefix += "PARTIAL_"
            for t_id, d in chain:
                tag_map[t_id] = f"{prefix}{d}"
            print(f"Tagged Split 2 conv 2_{conv_id} with {len(chain)} tweets")
            conv_id += 1

    return tag_map, visited


def assign_split1_2user_tree(id_index, reply_index, already_tagged):
    visited = set()
    tag_map = {}
    conv_id = 1
    skipped = 0

    for root_id in id_index:
        root_id = str(root_id)
        if root_id in already_tagged or root_id in visited:
            continue

        queue = deque([(root_id, 0)])
        chain = []
        user_ids = set()
        broken = False

        while queue:
            current_id, depth = queue.popleft()
            current_id = str(current_id)

            if current_id in visited or current_id not in id_index or current_id in already_tagged:
                continue

            reply_to, user_id, screen_name = id_index[current_id]
            if is_airline(screen_name) or user_id is None:
                broken = True
                break

            user_ids.add(user_id)
            if len(user_ids) > 2:
                broken = True
                break

            visited.add(current_id)
            chain.append((current_id, depth))

            for reply_id in reply_index.get(current_id, []):
                queue.append((str(reply_id), depth + 1))

        if not broken and len(user_ids) == 2 and len(chain) >= 3:
            print(f"Tagged Split 1 conv 1_{conv_id} with {len(chain)} tweets")
            for t_id, d in chain:
                tag_map[t_id] = f"1_{conv_id}_{d}"
            conv_id += 1
        else:
            skipped += 1

    print(f"Split 1 finished: {conv_id - 1} conversations tagged, {skipped} skipped.")
    return tag_map


def update_tags(cursor, tag_map):
    for tweet_id, tag in tag_map.items():
        cursor.execute(
            "UPDATE tweets SET conversation = ? WHERE tweet_id = ?",
            (tag, tweet_id)
        )


def export_tagged_conversations(cursor, output_path="tagged_conversations_original.csv"):
    cursor.execute("""
        SELECT tweet_id, user_id, user_screen_name, in_reply_to_status_id, tweet_text, conversation
        FROM tweets
        WHERE conversation IS NOT NULL
    """)
    rows = cursor.fetchall()
    headers = [desc[0] for desc in cursor.description]

    with open(output_path, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)

    print(f"Exported {len(rows)} tagged tweets to {output_path}")

def main():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    add_conversation_column(cursor)
    tweets = fetch_all_tweets(cursor)
    print(f"loaded {len(tweets)} tweets")

    id_index, reply_index = build_indices(tweets)

    print("Split 2")
    split2_tags, split2_visited = assign_split2_chains(id_index, reply_index)
    print(f"{len(split2_tags)} tweets for Split 2")
    update_tags(cursor, split2_tags)
    conn.commit()

    print("Split 1")
    split1_tags = assign_split1_2user_tree(id_index, reply_index, split2_visited)
    print(f"{len(split1_tags)} tweets for Split 1")
    update_tags(cursor, split1_tags)
    conn.commit()

    export_tagged_conversations(cursor)

    conn.close()
    print("Done.")


if __name__ == "__main__":
    main()

