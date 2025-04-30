import json
import sqlite3
import os
from datetime import datetime

def init_database(db_path):
    """Initialize the database and create the tweets table if it doesn't exist"""
    
    # Create database directory if it doesn't exist
    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    # Connect to database (creates it if it doesn't exist) + cursor for executing
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    #table schema
    #tweet_id: numeric tweet ID
    # created_at: original tweet timestamp
    # text: tweet text
    # truncated: if tweet shortened
    # full_text: full text if truncated
    # in_reply_to_status_id: id of tweet this replies to
    #  in_reply_to_user_id: user ID this replies to
    #quoted_stats_id: ID of quoted tweet

    cursor.execute('''CREATE TABLE IF NOT EXISTS tweets
                   (tweet_id INTEGER PRIMARY KEY,
                   id_str TEXT,
                   created_at TEXT NOT NULL,
                   text TEXT NOT NULL,
                   truncated INTEGER NOT NULL,
                   full_text TEXT,
                   in_reply_to_status_id INTEGER,
                   in_reply_to_user_id INTEGER,
                   quoted_status_id INTEGER,
                   user_id INTEGER,
                   user_verified INTEGER,
                   user_followers_count INTEGER,
                   user_favourites_count INTEGER,
                   user_statuses_count INTEGER,
                   user_created_at TEXT,
                   place_country TEXT,
                   place_country_code TEXT,
                   place_full_name TEXT,
                   place_name TEXT,
                   place_city TEXT,
                   retweeted_status_id INTEGER,
                   quote_count INTEGER,
                   reply_count INTEGER,
                   retweet_count INTEGER,
                   favorite_count INTEGER,
                   hashtags TEXT,
                   user_mentions TEXT,
                   lang TEXT,
                   source_file TEXT NOT NULL,
                   import_timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    
    # Create indices for better query performance
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_tweet_created ON tweets(created_at)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_in_reply ON tweets(in_reply_to_status_id)')
    
    conn.commit()
    return conn, cursor

def process_tweets(conn, cursor, directory):
    """Process tweet files and insert into database"""
    total_processed = 0
    
    #iterates every file in data folder 
    for file in os.listdir(directory):
        file_path = os.path.join(directory, file)

        #skip empty line
        if os.stat(file_path).st_size == 0:
            print(f"Skipping empty file: {file}")
            continue

        print(f"Processing: {file}")
        with open(file_path, encoding="utf-8", errors="replace") as tweets:
            for line in tweets:
                if not line.strip():
                    continue

                try:
                    tweet = json.loads(line)

                    if not tweet.get('id') or not tweet.get('user'):
                        continue

                    created_at = tweet['created_at']
                    tweet_id = tweet['id']
                    id_str = tweet.get('id_str')

                    text = tweet.get('text', '')
                    
                    #chatgpt, ensure correctness
                    truncated = 1 if tweet.get('truncated') else 0
                    if truncated:
                        full_text = (
                            tweet.get('extended_tweet', {}).get('full_text') or
                            tweet.get('full_text') or
                            text
                        )
                    else:
                        full_text = text

                    in_reply_to_status_id = tweet.get('in_reply_to_status_id')
                    in_reply_to_user_id = tweet.get('in_reply_to_user_id')
                    quoted_status_id = tweet.get('quoted_status_id')

                    #takes nested user object user key (convenience)
                    u = tweet['user']
                    user_id = u.get('id')
                    user_verified = u.get('verified')
                    user_followers_count = u.get('followers_count')
                    user_favourites_count = u.get('favourites_count')
                    user_statuses_count = u.get('statuses_count')
                    user_created_at = u.get('created_at')

                    p = tweet.get('place') or {}
                    place_country = p.get('country')
                    place_country_code = p.get('country_code')
                    place_full_name = p.get('full_name')
                    place_name = p.get('name')
                    place_city = p.get('name')

                    retweeted_status_id = tweet.get('retweeted_status', {}).get('id')

                    quote_count = tweet.get('quote_count')
                    reply_count = tweet.get('reply_count')
                    retweet_count = tweet.get('retweet_count')
                    favorite_count = tweet.get('favorite_count')

                    ents = tweet.get('entities', {})
                    hashtags = json.dumps([h['text'] for h in ents.get('hashtags', [])])
                    mentions = json.dumps([m['screen_name'] for m in ents.get('user_mentions', [])])

                    lang = tweet.get('lang')

                    cursor.execute('''
                    INSERT OR IGNORE INTO tweets (
                                   tweet_id, id_str, created_at, text, truncated, full_text,
                                   in_reply_to_status_id, in_reply_to_user_id, quoted_status_id,
                                   user_id, user_verified, user_followers_count, user_favourites_count,
                                   user_statuses_count, user_created_at,
                                   place_country, place_country_code, place_full_name, place_name, place_city,
                                   retweeted_status_id,
                                   quote_count, reply_count, retweet_count, favorite_count,
                                   hashtags, user_mentions,
                                   lang, source_file) 
                                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ''', (
                      tweet_id, id_str, created_at,
                      text, truncated, full_text,
                      in_reply_to_status_id, in_reply_to_user_id, quoted_status_id,
                      user_id, user_verified, user_followers_count, user_favourites_count,
                      user_statuses_count, user_created_at,
                      place_country, place_country_code, place_full_name, place_name, place_city,
                      retweeted_status_id,
                      quote_count, reply_count, retweet_count, favorite_count,
                      hashtags, mentions,
                      lang, file
                    ))
                    
                    total_processed += 1
                    if total_processed % 10000 == 0:
                        print(f"Processed {total_processed} tweets")

                except json.JSONDecodeError as e:
                    print(f"JSON error in file {file}: {str(e)[:100]}")
                    continue
                except Exception as e:
                    print(f"Error processing tweet in {file}: {str(e)[:100]}")
                    continue
                    
        conn.commit()
        print(f"Committed file: {file}")

    return total_processed

def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    base_dir = os.path.dirname(os.path.dirname(script_dir))  # Go up two levels
    
    DB_PATH = os.path.join(base_dir, "JBG030-GROUP32", "fulldatasqldiff.db")
    DATA_DIR = os.path.join(base_dir, "JBG030-GROUP32", "data")
    
    if os.path.exists(os.path.join(base_dir, "JBG030-GROUP32", "fulldatasqldiff.db")):
        os.remove(os.path.join(base_dir, "JBG030-GROUP32", "fulldatasqldiff.db"))

    print(f"Script directory: {script_dir}")
    print(f"Base directory: {base_dir}")
    print(f"Database path: {DB_PATH}")
    print(f"Data directory: {DATA_DIR}")

    if not os.path.exists(DATA_DIR):
        raise FileNotFoundError(f"Data directory not found: {DATA_DIR}")

    conn, cursor = init_database(DB_PATH)
    try:
        total = process_tweets(conn, cursor, DATA_DIR)
        print(f"Total tweets processed: {total}")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
