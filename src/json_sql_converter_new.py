import json
import sqlite3
import os
from datetime import datetime

def get_full_text(tweet):
    """Extract the full text from a tweet, handling truncated tweets appropriately"""
    # For retweets, get text from retweeted_status if available
    if 'retweeted_status' in tweet:
        original = tweet['retweeted_status']
        if original.get('truncated'):
            return original.get('extended_tweet', {}).get('full_text', original.get('text', ''))
        return original.get('text', '')
    
    # For regular tweets
    if tweet.get('truncated'):
        return tweet.get('extended_tweet', {}).get('full_text', tweet.get('text', ''))
    return tweet.get('text', '')

def store_tweet(cursor, tweet, file, is_original=True):
    """Store a tweet in the database with proper handling of all fields"""
    user = tweet['user']
    is_retweet = 'retweeted_status' in tweet
    is_quote = 'quoted_status' in tweet
    
    # Get full tweet text
    tweet_text = get_full_text(tweet)
    
    # Prepare nested JSON data
    entities = json.dumps(tweet.get('entities', {}))
    user_details = json.dumps({
        'followers_count': user.get('followers_count'),
        'friends_count': user.get('friends_count'),
        'listed_count': user.get('listed_count'),
        'created_at': user.get('created_at'),
        'location': user.get('location'),
        'description': user.get('description'),
        'protected': user.get('protected')
    })
    tweet_details = json.dumps({
        'lang': tweet.get('lang'),
        'source': tweet.get('source'),
        'truncated': tweet.get('truncated'),
        'timestamp_ms': tweet.get('timestamp_ms'),
        'coordinates': tweet.get('coordinates'),
        'place': tweet.get('place'),
        'contributors': tweet.get('contributors')
    })

    cursor.execute('''
        INSERT OR REPLACE INTO tweets 
        (created_at, tweet_id, tweet_text,
        user_id, user_screen_name, user_name, user_verified,
        retweet_count, favorite_count, reply_count, quote_count,
        is_retweet, is_quote, retweeted_status_id, quoted_status_id,
        in_reply_to_status_id, in_reply_to_user_id, in_reply_to_screen_name,
        entities, user_details, tweet_details, source_file) 
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        tweet['created_at'],
        tweet['id'],
        tweet_text,
        user.get('id'),
        user.get('screen_name'),
        user.get('name'),
        user.get('verified'),
        tweet.get('retweet_count', 0),
        tweet.get('favorite_count', 0),
        tweet.get('reply_count', 0),
        tweet.get('quote_count', 0),
        is_retweet if is_original else False,
        is_quote,
        tweet.get('retweeted_status', {}).get('id'),
        tweet.get('quoted_status', {}).get('id'),
        tweet.get('in_reply_to_status_id'),
        tweet.get('in_reply_to_user_id'),
        tweet.get('in_reply_to_screen_name'),
        entities,
        user_details,
        tweet_details,
        file
    ))

def init_database(db_path):
    """Initialize the database and create the tweets table if it doesn't exist"""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS tweets
                    (id INTEGER PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    tweet_id INTEGER NOT NULL,
                    tweet_text TEXT NOT NULL,
                    
                    -- User core data
                    user_id INTEGER,
                    user_screen_name TEXT,
                    user_name TEXT,
                    user_verified BOOLEAN,
                    
                    -- Engagement metrics
                    retweet_count INTEGER DEFAULT 0,
                    favorite_count INTEGER DEFAULT 0,
                    reply_count INTEGER DEFAULT 0,
                    quote_count INTEGER DEFAULT 0,
                    
                    -- Tweet type indicators
                    is_retweet BOOLEAN,
                    is_quote BOOLEAN,
                    retweeted_status_id INTEGER,
                    quoted_status_id INTEGER,
                    
                    -- Reply information
                    in_reply_to_status_id INTEGER,
                    in_reply_to_user_id INTEGER,
                    in_reply_to_screen_name TEXT,
                    
                    -- JSON blobs for nested data
                    entities TEXT,              -- URLs, hashtags, mentions, media
                    user_details TEXT,          -- Additional user information
                    tweet_details TEXT,         -- Additional tweet metadata
                    
                    -- Metadata
                    source_file TEXT NOT NULL,
                    import_timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    
    # Create indices for better query performance
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_tweet_id ON tweets(tweet_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_created_at ON tweets(created_at)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON tweets(user_id)')
    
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

                    # Store the current tweet
                    store_tweet(cursor, tweet, file)
                    
                    # If this is a retweet, also store the original tweet
                    if 'retweeted_status' in tweet:
                        store_tweet(cursor, tweet['retweeted_status'], file, is_original=True)
                    
                    total_processed += 1
                    if total_processed % 10000 == 0:
                        print(f"Processed {total_processed} tweets")
                        conn.commit()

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
    base_dir = os.path.dirname(os.path.dirname(script_dir))
    
    DB_PATH = os.path.join(base_dir, "JBG030-GROUP32", "fulldatasqldiff.db")
    DATA_DIR = os.path.join(base_dir, "JBG030-GROUP32", "data")
    
    # Remove existing database if it exists
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    if os.path.exists(os.path.join(base_dir, "JBG030-GROUP32", "fulldatasqldiff.db")):
        os.remove(os.path.join(base_dir, "JBG030-GROUP32", "fulldatasqldiff.db"))
    
    print(f"Database path: {DB_PATH}")
    print(f"Data directory: {DATA_DIR}")
    
    if not os.path.exists(DATA_DIR):
        raise FileNotFoundError(f"Data directory not found: {DATA_DIR}")
    
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    
    conn, cursor = init_database(DB_PATH)
    try:
        total_processed = process_tweets(conn, cursor, DATA_DIR)
        print(f"Total tweets processed: {total_processed}")
    finally:
        conn.close()

if __name__ == "__main__":
    main()