import os
import sqlite3
import json
from tqdm import tqdm
from googletrans import Translator, LANGUAGES
from langdetect import detect, DetectorFactory
import time

# Set seed for consistent language detection
DetectorFactory.seed = 0

# Airline account IDs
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

def remove_columns(db_path, columns_to_remove):
    """Remove specified columns from the database, handling nested JSON structures"""
    conn = None
    try:
        # Verify current structure
        current_columns = verify_database_structure(db_path)
        
        # Check which columns actually exist and need to be removed
        columns_to_remove = [col for col in columns_to_remove if col in current_columns]
        
        if not columns_to_remove:
            print("None of the specified columns exist in the table")
            return True
            
        print(f"\nRemoving columns: {', '.join(columns_to_remove)}")
        
        # Get columns to keep
        columns_to_keep = [col for col in current_columns if col not in columns_to_remove]
        columns_str = ', '.join(f'"{col}"' for col in columns_to_keep)
        
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Start transaction
        conn.execute("BEGIN TRANSACTION")
        
        # 1. Create new table without the columns
        print("Creating new table structure...")
        cursor.execute(f"""
            CREATE TABLE tweets_new AS
            SELECT {columns_str}
            FROM tweets
            WHERE 1=0
        """)
        
        # 2. Copy data in batches with JSON processing
        cursor.execute("SELECT COUNT(*) FROM tweets")
        total_rows = cursor.fetchone()[0]
        batch_size = 10000
        
        with tqdm(total=total_rows, desc="Copying data") as pbar:
            for offset in range(0, total_rows, batch_size):
                # Get batch of tweets
                cursor.execute(f"""
                    SELECT * FROM tweets 
                    LIMIT {batch_size} OFFSET {offset}
                """)
                batch = cursor.fetchall()
                columns = [col[0] for col in cursor.description]
                
                # Process each tweet to clean JSON fields if needed
                processed_rows = []
                for row in batch:
                    row_dict = dict(zip(columns, row))
                    
                    # Handle user_details JSON if we're keeping it
                    if 'user_details' in columns_to_keep and 'user_name' in columns_to_remove:
                        try:
                            if row_dict['user_details']:
                                user_details = json.loads(row_dict['user_details'])
                                if 'name' in user_details:
                                    del user_details['name']
                                row_dict['user_details'] = json.dumps(user_details)
                        except:
                            pass
                    
                    # Handle tweet_details JSON if we're keeping it
                    if 'tweet_details' in columns_to_keep:
                        try:
                            if row_dict['tweet_details']:
                                tweet_details = json.loads(row_dict['tweet_details'])
                                if 'place' in tweet_details and tweet_details['place'] and isinstance(tweet_details['place'], dict):
                                    if 'name' in tweet_details['place']:
                                        del tweet_details['place']['name']
                                row_dict['tweet_details'] = json.dumps(tweet_details)
                        except:
                            pass
                    
                    # Create tuple of values in the correct order for the new table
                    processed_row = tuple(row_dict[col] for col in columns_to_keep)
                    processed_rows.append(processed_row)
                
                # Insert processed batch
                if processed_rows:
                    placeholders = ', '.join(['?'] * len(columns_to_keep))
                    cursor.executemany(f"""
                        INSERT INTO tweets_new VALUES ({placeholders})
                    """, processed_rows)
                
                pbar.update(len(batch))
        
        # 3. Drop old table and rename new one
        cursor.execute("DROP TABLE tweets")
        cursor.execute("ALTER TABLE tweets_new RENAME TO tweets")
        
        # Recreate indexes
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tweet_id ON tweets(tweet_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_created_at ON tweets(created_at)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON tweets(user_id)')
        
        conn.commit()
        print(f"\nSuccessfully removed columns: {', '.join(columns_to_remove)}")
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
        
        # Recreate indexes
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tweet_id ON tweets(tweet_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_created_at ON tweets(created_at)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON tweets(user_id)')
        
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

def ensure_language_column(db_path):
    """Ensure the language column exists and is populated, checking nested JSON if needed"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Check if lang column exists at root level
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
        cursor.execute("SELECT id, tweet_text, tweet_details FROM tweets WHERE lang IS NULL OR lang = ''")
        tweets = cursor.fetchall()
        
        # Process in batches with tqdm
        batch_size = 1000
        pbar = tqdm(total=len(tweets), desc="Detecting languages")
        
        updates = []
        for tweet_id, tweet_text, tweet_details in tweets:
            try:
                # First try to get language from tweet_details JSON
                lang = None
                try:
                    if tweet_details:
                        details = json.loads(tweet_details)
                        lang = details.get('lang')
                except:
                    pass
                
                # If not in JSON or invalid, detect from text
                if not lang or lang == 'und':
                    if tweet_text and isinstance(tweet_text, str):
                        lang = detect(tweet_text)
                    else:
                        lang = 'und'
                
                updates.append((lang, tweet_id))
                
            except Exception as e:
                updates.append(('und', tweet_id))
            
            # Batch update periodically
            if len(updates) >= batch_size:
                cursor.executemany("UPDATE tweets SET lang = ? WHERE id = ?", updates)
                conn.commit()
                pbar.update(len(updates))
                updates = []
        
        # Process remaining updates
        if updates:
            cursor.executemany("UPDATE tweets SET lang = ? WHERE id = ?", updates)
            conn.commit()
            pbar.update(len(updates))
        
        pbar.close()
    
    conn.close()
    return True

def group_tweets_by_language(db_path):
    """Group tweets by language status with detailed categorization"""
    if not ensure_language_column(db_path):
        print("Failed to process language data")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Get detailed language distribution
    cursor.execute("""
        SELECT 
            CASE 
                WHEN lang IS NULL THEN 'null'
                WHEN lang = '' THEN 'empty'
                WHEN lang = 'und' THEN 'undetermined'
                ELSE lang 
            END as language_status,
            COUNT(*) as count 
        FROM tweets 
        GROUP BY language_status 
        ORDER BY 
            CASE 
                WHEN language_status = 'null' THEN 0
                WHEN language_status = 'empty' THEN 1
                WHEN language_status = 'undetermined' THEN 2
                ELSE 3
            END,
            count DESC
    """)
    
    results = cursor.fetchall()
    total_tweets = sum(count for _, count in results)
    
    print("\nDetailed Language Distribution:")
    print("=" * 60)
    print(f"{'Language Status':<20} {'Count':>10} {'Percentage':>15}")
    print("-" * 60)
    
    for status, count in results:
        percentage = count / total_tweets * 100
        if status in ['null', 'empty', 'undetermined']:
            print(f"{status:<20} {count:>10,} {percentage:>14.1f}%")
        else:
            lang_name = LANGUAGES.get(status, f"Unknown ({status})")
            print(f"{lang_name:<20} {count:>10,} {percentage:>14.1f}%")
    
    conn.close()

def translate_with_language_validation(db_path, target_lang='en', batch_size=100):
    """Translate only tweets with valid language detection"""
    if not ensure_language_column(db_path):
        print("Cannot translate without language data")
        return 0

    translator = Translator()
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Create translations table if not exists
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

    # Select only properly detected language tweets that haven't been translated
    query = """
        SELECT t.id, t.tweet_text, t.lang 
        FROM tweets t
        LEFT JOIN tweet_translations tr ON t.id = tr.tweet_id AND tr.target_lang = ?
        WHERE t.lang NOT IN ('', 'und') 
        AND t.lang IS NOT NULL
        AND tr.tweet_id IS NULL
        AND t.lang != ?
        LIMIT ?
    """
    cursor.execute(query, (target_lang, target_lang, batch_size))
    tweets = cursor.fetchall()

    if not tweets:
        print("\nNo translatable tweets found (all valid language tweets already translated)")
        conn.close()
        return 0

    print(f"\nTranslating {len(tweets)} tweets to {LANGUAGES.get(target_lang, target_lang)}...")

    translated_count = 0
    for tweet_id, tweet_text, source_lang in tqdm(tweets, desc="Translating"):
        try:
            if not tweet_text or not isinstance(tweet_text, str):
                continue
            time.sleep(1.5)
            
            # Perform translation
            translation = translator.translate(tweet_text, src=source_lang, dest=target_lang)

            # Store translation
            cursor.execute("""
                INSERT OR IGNORE INTO tweet_translations
                (tweet_id, source_lang, target_lang, translated_text)
                VALUES (?, ?, ?, ?)
            """, (tweet_id, source_lang, target_lang, translation.text))

            translated_count += 1
            conn.commit()

        except Exception as e:
            print(f"\nError translating tweet {tweet_id}: {str(e)}")
            continue

    conn.close()
    return translated_count

def display_translation_samples(db_path, target_lang='en', limit=5):
    """Display sample translations with original text"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    query = """
        SELECT t.id, t.tweet_text, t.lang, tr.translated_text
        FROM tweets t
        JOIN tweet_translations tr ON t.id = tr.tweet_id
        WHERE tr.target_lang = ?
        LIMIT ?
    """
    cursor.execute(query, (target_lang, limit))
    results = cursor.fetchall()

    if not results:
        print(f"\nNo translations found for {LANGUAGES.get(target_lang, target_lang)}")
        conn.close()
        return

    print(f"\nSample Translations ({LANGUAGES.get(target_lang, target_lang)}):")
    print("=" * 100)
    for tweet_id, original_text, original_lang, translated_text in results:
        print(f"\nID: {tweet_id} | Original ({original_lang}):")
        print(original_text)
        print(f"\nTranslation ({target_lang}):")
        print(translated_text)
        print("-" * 100)

    conn.close()

def main():
    DB_PATH = "/Users/marianavall/DBL Challenge/JBG030-group32/notebooks/fulldatasql.db"
    
    # Verify database exists
    if not os.path.exists(DB_PATH):
        print(f"Error: Database not found at {DB_PATH}")
        return
    
    print(f"\nDatabase: {DB_PATH}")
    print(f"Size: {os.path.getsize(DB_PATH)/(1024*1024):.2f} MB")
    
    #Remove unwanted columns
    columns_to_remove = ['user_name']  
    remove_columns(DB_PATH, columns_to_remove)
    
    #Remove duplicates
    remove_duplicates_with_stats(DB_PATH)
    
    #Analyze language distribution
    group_tweets_by_language(DB_PATH)
    
    #Translate only valid language tweets
    translated_count = translate_with_language_validation(DB_PATH, target_lang='en', batch_size=100)
    print(f"\nTotal tweets translated: {translated_count}")
    
    #Show samples
    display_translation_samples(DB_PATH, target_lang='en', limit=5)

if __name__ == "__main__":
    main()