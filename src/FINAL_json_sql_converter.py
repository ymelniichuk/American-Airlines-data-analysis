import json
import sqlite3
import os
from datetime import datetime

def init_database(db_path):
    """Initialize the database and create the tweets table if it doesn't exist"""
    # Create database directory if it doesn't exist
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    
    # Connect to database (creates it if it doesn't exist)
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Create table with proper schema
    cursor.execute('''CREATE TABLE IF NOT EXISTS tweets
                      (id INTEGER PRIMARY KEY,
                       created_at TEXT,
                       id_str TEXT,
                       text TEXT,
                       truncated INTEGER,
                       in_reply_to_status_id INTEGER,
                       in_reply_to_user_id INTEGER,
                       user TEXT,
                       place TEXT,
                       retweeted_status TEXT,
                       counts TEXT,
                       entities TEXT,
                       lang TEXT,
                       source_file TEXT,
                       import_timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    
    # Create indices for better query performance
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_tweet_id ON tweets(id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_created_at ON tweets(created_at)')
    
    conn.commit()
    return conn, cursor

def process_tweets(conn, cursor, directory):
    """Process tweet files and insert into database"""
    total_processed = 0
    
    for file in os.listdir(directory):
        file_path = os.path.join(directory, file)
        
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

                    user = json.dumps({
                        'id': tweet.get('id'),
                        'screen_name': tweet.get('screen_name'),
                        'verified': tweet.get('verified'),
                        'followers_count': tweet.get('followers_count'),
                        'friends_count': tweet.get('friends_count'),
                        'statuses_count': tweet.get('statuses_count')
                    })
                    place = json.dumps(tweet.get('place', {}))
                    counts = json.dumps({
                        'quote_count': tweet.get('quote_count'),
                        'reply_count': tweet.get('reply_count'),
                        'retweet_count': tweet.get('retweet_count'),
                        'favorite_count': tweet.get('favorite_count')
                    })
                    entities= json.dumps(tweet.get('entities', {}))
                    retweeted_status = json.dumps(tweet.get('retweeted_status', {}))

                    cursor.execute('''INSERT OR IGNORE INTO tweets (
                                        created_at, id, id_str, text, truncated,
                                        in_reply_to_status_id, in_reply_to_user_id,
                                        retweeted_status, user, place, 
                                        counts, entities, lang, source_file
                                      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                                   (tweet.get('created_at'),
                                    tweet.get('id'),
                                    tweet.get('id_str'),
                                    tweet.get('text'),
                                    tweet.get('truncated'),
                                    tweet.get('in_reply_to_status_id'),
                                    tweet.get('in_reply_to_user_id'),
                                    retweeted_status,
                                    user,
                                    place,
                                    counts,
                                    entities,
                                    tweet.get('lang'),
                                    file))
                    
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
    # Get absolute paths relative to the script location
    script_dir = os.path.dirname(os.path.abspath(__file__))
    base_dir = os.path.dirname(os.path.dirname(script_dir))  # Go up two levels
    
    DB_PATH = os.path.join(base_dir, "JBG030-GROUP32", "fulldatasqlfinal.db")
    DATA_DIR = os.path.join(base_dir, "JBG030-GROUP32", "data")
    
    if os.path.exists(os.path.join(base_dir, "JBG030-GROUP32", "fulldatasqlfinal.db")):
        os.remove(os.path.join(base_dir, "JBG030-GROUP32", "fulldatasqlfinal.db"))
    
    # Debug path information
    print(f"Script directory: {script_dir}")
    print(f"Base directory: {base_dir}")
    print(f"Database path: {DB_PATH}")
    print(f"Data directory: {DATA_DIR}")
    
    # Verify data directory exists
    if not os.path.exists(DATA_DIR):
        raise FileNotFoundError(f"Data directory not found: {DATA_DIR}")
    
    # Ensure database directory exists
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    
    conn, cursor = init_database(DB_PATH)
    try:
        total_processed = process_tweets(conn, cursor, DATA_DIR)
        print(f"Total tweets processed: {total_processed}")
    finally:
        conn.close()

if __name__ == "__main__":
    main()