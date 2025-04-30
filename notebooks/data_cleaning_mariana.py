import os
import sqlite3
import json
from tqdm import tqdm
from googletrans import Translator, LANGUAGES
from langdetect import detect, DetectorFactory
from collections import defaultdict
import time

# Airline account IDs from the document
AIRLINE_ACCOUNTS = {
    'KLM': '56377143',
    'AirFrance': '106062176',
    'British_Airways': '18332190',
    'AmericanAir': '22536055',
    'Lufthansa': '124476322',
    'AirBerlin': '26223583',
    'AirBerlin_assist': '2182373406',
    'easyJet': '38676903',
    'RyanAir': '1542862735',
    'SingaporeAir': '253340062',
    'Qantas': '218730857',
    'EtihadAirways': '45621423',
    'VirginAtlantic': '20626359'
}

def verify_database_structure(db_path, table_name='tweets'):
    """Verify the database and table structure"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Check if table exists
    cursor.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table_name}'")
    if not cursor.fetchone():
        conn.close()
        raise ValueError(f"Table '{table_name}' does not exist")
    
    # Get column info
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = [col[1] for col in cursor.fetchall()]
    
    conn.close()
    return columns

def remove_user_name_column(db_path):
    """Remove the user_name column if it exists"""
    conn = None
    try:
        columns = verify_database_structure(db_path)
        
        if 'user_name' not in columns:
            print("'user_name' column does not exist in the table")
            return True  # Return True since there's nothing to do
            
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Get all columns except user_name
        columns_to_keep = [col for col in columns if col != 'user_name']
        columns_str = ', '.join(f'"{col}"' for col in columns_to_keep)
        
        print("\nCurrent table columns:", columns)
        print("Columns to keep:", columns_to_keep)
        
        # Start transaction
        conn.execute("BEGIN TRANSACTION")
        
        # 1. Create new table without user_name
        print("\nCreating new table structure...")
        cursor.execute(f"""
            CREATE TABLE tweets_new AS
            SELECT {columns_str}
            FROM tweets
            WHERE 1=0
        """)
        
        # 2. Copy data in batches
        cursor.execute("SELECT COUNT(*) FROM tweets")
        total_rows = cursor.fetchone()[0]
        batch_size = 100000
        
        with tqdm(total=total_rows, desc="Copying data") as pbar:
            for offset in range(0, total_rows, batch_size):
                cursor.execute(f"""
                    INSERT INTO tweets_new
                    SELECT {columns_str}
                    FROM tweets
                    LIMIT {batch_size} OFFSET {offset}
                """)
                pbar.update(min(batch_size, total_rows - offset))
        
        # 3. Drop old table and rename new one
        cursor.execute("DROP TABLE tweets")
        cursor.execute("ALTER TABLE tweets_new RENAME TO tweets")
        
        conn.commit()
        print("\nSuccessfully removed 'user_name' column")
        return True
        
    except Exception as e:
        print(f"\nError during column removal: {str(e)}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def remove_duplicates_with_stats(db_path):
    """Remove duplicate tweets based on tweet_text and user_screen_name"""
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Get original count
        cursor.execute("SELECT COUNT(*) FROM tweets")
        original_count = cursor.fetchone()[0]
        
        if original_count == 0:
            print("Table is empty - nothing to process")
            return (0, 0, 0)
        
        print(f"\nOriginal tweet count: {original_count:,}")
        
        # Create new table with only unique tweets
        print("Removing duplicates...")
        cursor.execute("""
            CREATE TABLE tweets_new AS
            SELECT *
            FROM (
                SELECT *, 
                       ROW_NUMBER() OVER (
                           PARTITION BY tweet_text, user_screen_name 
                           ORDER BY created_at DESC
                       ) AS rn
                FROM tweets
            )
            WHERE rn = 1
        """)
        
        # Get counts
        cursor.execute("SELECT COUNT(*) FROM tweets_new")
        new_count = cursor.fetchone()[0]
        duplicates_removed = original_count - new_count
        
        # Replace table
        cursor.execute("DROP TABLE tweets")
        cursor.execute("ALTER TABLE tweets_new RENAME TO tweets")
        
        conn.commit()
        
        print("\n" + "="*50)
        print(f"Duplicates removed: {duplicates_removed:,}")
        print(f"Unique tweets remaining: {new_count:,}")
        print("="*50)
        
        return (original_count, new_count, duplicates_removed)
        
    except Exception as e:
        print(f"Error: {str(e)}")
        if conn:
            conn.rollback()
        raise
    finally:
        if conn:
            conn.close()

DetectorFactory.seed = 0

def add_language_column(db_path):
    """Add and populate language column if it doesn't exist"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Check if lang column exists
    cursor.execute("PRAGMA table_info(tweets)")
    columns = [col[1] for col in cursor.fetchall()]
    
    # Add column if missing
    if 'lang' not in columns:
        print("Adding 'lang' column to tweets table...")
        try:
            cursor.execute("ALTER TABLE tweets ADD COLUMN lang TEXT")
            conn.commit()
        except sqlite3.Error as e:
            print(f"Error adding column: {e}")
            conn.close()
            return False
    
    # Count tweets needing language detection
    cursor.execute("SELECT COUNT(*) FROM tweets WHERE lang IS NULL OR lang = ''")
    count = cursor.fetchone()[0]
    
    if count > 0:
        print(f"Detecting languages for {count} tweets...")
        
        # Get tweets without language
        cursor.execute("SELECT id, text FROM tweets WHERE lang IS NULL OR lang = ''")
        tweets = cursor.fetchall()
        
        # Process in batches
        batch_size = 1000
        for i in tqdm(range(0, len(tweets), batch_size), desc="Detecting languages"):
            batch = tweets[i:i + batch_size]
            updates = []
            
            for tweet_id, text in batch:
                try:
                    if text and isinstance(text, str):
                        lang = detect(text)
                        updates.append((lang, tweet_id))
                    else:
                        updates.append(('und', tweet_id))
                except:
                    updates.append(('und', tweet_id))
            
            # Batch update
            cursor.executemany("UPDATE tweets SET lang = ? WHERE id = ?", updates)
            conn.commit()
    
    conn.close()
    return True

def group_tweets_by_language(db_path):
    """Group tweets by detected language"""
    if not add_language_column(db_path):
        print("Failed to process language data")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT 
            CASE WHEN lang IS NULL OR lang = '' THEN 'und' ELSE lang END as language_code,
            COUNT(*) as count 
        FROM tweets 
        GROUP BY language_code 
        ORDER BY count DESC
    """)
    
    results = cursor.fetchall()
    total_tweets = sum(count for _, count in results)
    
    print("\nLanguage Distribution:")
    print("=" * 50)
    for lang_code, count in results:
        lang_name = LANGUAGES.get(lang_code, f"Unknown ({lang_code})")
        print(f"{lang_name:<20} {count:>8} tweets ({count/total_tweets:.1%})")
    
    conn.close()

def translate_tweets(db_path, target_lang='en', batch_size=100):
    """Translate tweets to target language"""
    if not add_language_column(db_path):
        print("Cannot translate without language data")
        return 0
    
    translator = Translator()
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tweet_translations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tweet_id INTEGER,
            source_lang TEXT,
            target_lang TEXT,
            translated_text TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(tweet_id, target_lang)
        )
    """)
    
    query = """
        SELECT t.id, t.text, t.lang 
        FROM tweets t
        LEFT JOIN tweet_translations tr ON t.id = tr.tweet_id AND tr.target_lang = ?
        WHERE t.lang != ? 
        AND tr.tweet_id IS NULL
        AND (t.lang IS NOT NULL AND t.lang != 'und')
        LIMIT ?
    """
    cursor.execute(query, (target_lang, target_lang, batch_size))
    tweets = cursor.fetchall()
    
    if not tweets:
        print("No tweets need translation")
        conn.close()
        return 0
    
    print(f"\nTranslating {len(tweets)} tweets to {LANGUAGES.get(target_lang, target_lang)}...")
    
    translated_count = 0
    for tweet_id, text, source_lang in tqdm(tweets, desc="Translating"):
        try:
            if not text or not isinstance(text, str):
                continue
                
            time.sleep(1.5)  # Rate limiting
            translation = translator.translate(text, src=source_lang, dest=target_lang)
            
            cursor.execute("""
                INSERT OR IGNORE INTO tweet_translations
                (tweet_id, source_lang, target_lang, translated_text)
                VALUES (?, ?, ?, ?)
            """, (tweet_id, source_lang, target_lang, translation.text))
            
            translated_count += 1
            
        except Exception as e:
            print(f"\nError translating tweet {tweet_id}: {str(e)}")
            continue
    
    conn.commit()
    conn.close()
    return translated_count

def display_translations(db_path, target_lang='en', limit=10):
    """Display original and translated tweets"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    query = """
        SELECT t.id, t.text, t.lang, tr.translated_text
        FROM tweets t
        JOIN tweet_translations tr ON t.id = tr.tweet_id
        WHERE tr.target_lang = ?
        LIMIT ?
    """
    cursor.execute(query, (target_lang, limit))
    results = cursor.fetchall()
    
    if not results:
        print(f"No translations found for {LANGUAGES.get(target_lang, target_lang)}")
        conn.close()
        return
    
    print(f"\nSample Translations ({LANGUAGES.get(target_lang, target_lang)}):")
    print("=" * 70)
    for tweet_id, original_text, original_lang, translated_text in results:
        print(f"\nID: {tweet_id} | Original ({original_lang}):")
        print(original_text)
        print(f"\nTranslation ({target_lang}):")
        print(translated_text)
        print("-" * 70)
    
    conn.close()

def verify_database_structure(db_path):
    """Check what tables exist in the database"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # List all tables in the database
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = cursor.fetchall()
    
    print("Tables in database:")
    for table in tables:
        print(f"- {table[0]}")
    
    conn.close()
    return tables

def main():
    DB_PATH = "fulldatasql.db"
    if not os.path.exists(DB_PATH):
        print(f"Error: Database not found at {DB_PATH}")
        return
    
    print(f"\nDatabase: {DB_PATH}")
    print(f"Size: {os.path.getsize(DB_PATH)/(1024*1024):.2f} MB")
    tables = verify_database_structure(DB_PATH)

    if not tables:
         print("Database is empty - no tables found")
         return
    try:
        columns = verify_database_structure(DB_PATH)
        print("\nCurrent columns:", columns)
    except Exception as e:
        print(f"\nError: {e}")
        return
    
    # Execute all processing steps in sequence
    remove_duplicates_with_stats(DB_PATH)
    remove_user_name_column(DB_PATH)
    group_tweets_by_language(DB_PATH)
    
    # Translate to English by default
    translate_tweets(DB_PATH, target_lang='en', batch_size=100)
    
    # Show some sample translations
    display_translations(DB_PATH, target_lang='en', limit=5)

if __name__ == "__main__":
    main()