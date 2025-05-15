import sqlite3
import csv
from collections import defaultdict, deque

'''this code checks if split 1 type tweets exist in original database, to check cleaned database change db_path'''

DB_PATH = "../JBG030-GROUP32/fulldatasql.db"
AIRLINES = {"americanair", "britishairways", "klm", "lufthansa", "airfrance"}
OUTPUT_CSV = "matching_trees.csv"


def is_airline(screen_name):
    return screen_name and screen_name.lower() in AIRLINES


def build_indices(tweets):
    id_index = {}
    reply_index = defaultdict(list)
    for tweet_id, reply_to, user_id, screen_name in tweets:
        tweet_id = str(int(tweet_id))
        reply_to = str(int(reply_to)) if reply_to else None
        id_index[tweet_id] = (reply_to, user_id, screen_name.lower() if screen_name else None)
        if reply_to:
            reply_index[reply_to].append(tweet_id)
    return id_index, reply_index


def scan_two_user_trees(id_index, reply_index):
    matches = []

    for root_id in id_index:
        root_id = str(root_id)
        queue = deque([root_id])
        seen = set()
        user_ids = set()
        tree_tweets = []

        while queue:
            current_id = queue.popleft()
            current_id = str(current_id)

            if current_id in seen or current_id not in id_index:
                continue

            reply_to, user_id, screen_name = id_index[current_id]
            if is_airline(screen_name) or user_id is None:
                break

            user_ids.add(user_id)
            if len(user_ids) > 2:
                break 

            seen.add(current_id)
            tree_tweets.append((current_id, user_id, screen_name, reply_to))

            for reply_id in reply_index.get(current_id, []):
                queue.append(str(reply_id))

        if len(user_ids) == 2 and len(tree_tweets) >= 3:
            print(f"found A-B-A+ style: {len(tree_tweets)} tweets")
            matches.extend(tree_tweets)

    if matches:
        with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["tweet_id", "user_id", "screen_name", "in_reply_to_status_id"])
            writer.writerows(matches)
        print(f"\n Exported {len(matches)} tweets to: {OUTPUT_CSV}")
    else:
        print("\n No A-B-A+ style 2-user trees found.")


def main():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Load tweets with minimal needed fields
    cursor.execute("""
        SELECT tweet_id, in_reply_to_status_id, user_id, user_screen_name
        FROM tweets
    """)
    tweets = cursor.fetchall()
    print(f"Loaded {len(tweets)} tweets from database.")

    id_index, reply_index = build_indices(tweets)
    print(f"Indexed {len(id_index)} tweets. Starting scan...\n")

    scan_two_user_trees(id_index, reply_index)

    conn.close()


if __name__ == "__main__":
    main()
