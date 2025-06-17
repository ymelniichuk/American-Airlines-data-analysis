import sqlite3
from collections import defaultdict, deque
import csv

'''split 2 = userA-airline+ (back and forth, longest convo is _)
split 1 = fully adjustable, edit assign_split1_backtrack and change numbers in
if len(user_ids) == __ and len(chain) >= __:

TAGGING SYSTEM WORKS:
S_ID_D

S - split 1 or 2
ID - unique ID
D - depth of tweet in convo, parent is 0

Split 2:
1. starts from root tweets, checks in_reply_to_status_id is null or missing in id_index,
skips tweets tweets visited already
2. follows replies w/reply_index, builds chain w depth, tracks user id/usernames
3. checks if 2 unique users, one is an airline
4. tags tweets
5. marks tweet as visited

Split 1:
1. start from every tweet in dataset
2. backtracks upward following the in_reply_to_status_id, for each tweets collects user_id
and screen_name. if screen_name is an ailrine, rejects entire chain. if tweet is missing within
the branch, allows but marks it as PARTIAL at end of tag
3. checks if chain has _ user ID (customizable number) and has >= _ tweets (customizable)
4. Tags tweets
5. marks tweets as checked

IMPORTANT: split 2  - split 2 is forward checking. Uses forward checking b/c 
we have clear convo structure and structure is part of definition for split 2. Direction matters.
Split 1 - uses back tracking to get full convos regardless of where they start. Helps avoid fragmented 
tags and gets full picture without needing a concrete structure (ex. could be A-B-C-A or B-C-A but will tag all instances)
    '''

DB_PATH = "../JBG030-GROUP32/fulldatasql.db"
AIRLINES = {"americanair", "british_airways", "klm", "lufthansa", "airfrance"}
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
        id_index[tweet_id] = (reply_to, user_id, screen_name.lower() if screen_name else None)
        if reply_to:
            reply_index[reply_to].append(tweet_id)
    print(f"Built reply index: {len(reply_index)} tweets have replies.")
    return id_index, reply_index


def is_airline(screen_name):
    return screen_name and screen_name.lower() in AIRLINES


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
        if is_airline(screen_name):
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


def assign_split1_backtrack(cursor):
    tag_map = {}
    conv_id = 1
    checked = set()

    AIRLINES = {"americanair", "britishairways", "klm", "lufthansa", "airfrance"}

    cursor.execute("""
        SELECT tweet_id, in_reply_to_status_id, user_id, user_screen_name
        FROM tweets
    """)
    rows = cursor.fetchall()
    tweets = {str(int(row[0])): row for row in rows}
    print(f"Loaded {len(tweets)} tweets for backtracking.")

    for tweet_id in tweets:
        if tweet_id in checked:
            continue

        chain = []
        user_ids = set()
        usernames = set()
        current_id = tweet_id
        partial = False

        while current_id:
            if current_id in checked:
                break
            if current_id not in tweets:
                partial = True
                break

            row = tweets[current_id]
            _, in_reply_to, user_id, screen_name = row
            if screen_name and screen_name.lower() in AIRLINES:
                break 

            if user_id is not None:
                user_ids.add(user_id)
            if screen_name:
                usernames.add(screen_name.lower())

            chain.append(current_id)
            checked.add(current_id)

            if in_reply_to:
                current_id = str(int(in_reply_to))
            else:
                break

        if len(user_ids) == 2 and len(chain) >= 3:
            prefix = f"1_{conv_id}_"
            if partial:
                prefix = f"1_{conv_id}_PARTIAL_"
            for depth, t_id in enumerate(reversed(chain)):
                tag_map[t_id] = f"{prefix}{depth}"
            print(f"Tagged Split 1 conv 1_{conv_id} with {len(chain)} tweets")
            conv_id += 1

    print(f"Split 1 finished: {conv_id - 1} conversations tagged.")
    return tag_map


def update_tags(cursor, tag_map):
    for tweet_id, tag in tag_map.items():
        cursor.execute(
            "UPDATE tweets SET conversation = ? WHERE tweet_id = ?",
            (tag, tweet_id)
        )


def export_tagged_conversations(cursor, output_path="tagged_conversations_new_clean.csv"):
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
    print(f"Loaded {len(tweets)} tweets")

    id_index, reply_index = build_indices(tweets)

    print("\nSplit 2")
    split2_tags, split2_visited = assign_split2_chains(id_index, reply_index)
    print(f"{len(split2_tags)} tweets for Split 2")
    update_tags(cursor, split2_tags)
    conn.commit()

    print("\nSplit 1")
    split1_tags = assign_split1_backtrack(cursor)
    print(f"{len(split1_tags)} tweets for Split 1")
    update_tags(cursor, split1_tags)
    conn.commit()

    export_tagged_conversations(cursor)

    conn.close()
    print("Done.")


if __name__ == "__main__":
    main()
