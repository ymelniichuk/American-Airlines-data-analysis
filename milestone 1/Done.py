
#############
# - Removes punctuation, extra whitespace and tweets not related to the selected airlines.
# - Detects how much of each language was used.
# - Removes user_name and place_name columns.
# - Removes duplications.
#############

import os
import sqlite3
import json
from tqdm import tqdm
import requests
from langdetect import detect, DetectorFactory
import time
import asyncio
import traceback
import pandas as pd
import re
from datetime import datetime
import shutil
import aiohttp
from concurrent.futures import ThreadPoolExecutor
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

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

LANGUAGES = {
    'en': 'English',
    'es': 'Spanish',
    'fr': 'French',
    'de': 'German',
    'it': 'Italian',
    'pt': 'Portuguese',
    'nl': 'Dutch',
    'ru': 'Russian',
    'ja': 'Japanese',
    'ko': 'Korean',
    'zh': 'Chinese',
    'ar': 'Arabic',
    'hi': 'Hindi',
    'id': 'Indonesian',
    'tr': 'Turkish',
    'pl': 'Polish',
    'th': 'Thai',
    'vi': 'Vietnamese',
    'sv': 'Swedish',
    'da': 'Danish',
    'fi': 'Finnish',
    'no': 'Norwegian',
    'cs': 'Czech',
    'el': 'Greek',
    'he': 'Hebrew',
    'ro': 'Romanian',
    'hu': 'Hungarian',
    'uk': 'Ukrainian',
    'bn': 'Bengali',
    'fa': 'Persian',
    'in': 'Indonesian'
}

# Database configuration
SQLITE_PRAGMAS = {
    'journal_mode': 'WAL',
    'cache_size': -10000,  # 10MB
    'synchronous': 'NORMAL',
    'temp_store': 'MEMORY'
}

# --- Database Utilities ---

def optimize_database_connection(conn):
    """Apply performance optimizations to a SQLite connection"""
    cursor = conn.cursor()
    for pragma, value in SQLITE_PRAGMAS.items():
        cursor.execute(f"PRAGMA {pragma}={value}")
    conn.commit()

def verify_database_structure(db_path, table_name='tweets'):
    """Verify the database and table structure"""
    conn = sqlite3.connect(db_path)
    optimize_database_connection(conn)
    cursor = conn.cursor()
    try:
        cursor.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table_name}'")
        if not cursor.fetchone():
            raise ValueError(f"Table '{table_name}' does not exist")

        cursor.execute(f"PRAGMA table_info({table_name})")
        columns = [col[1] for col in cursor.fetchall()]
        return columns
    finally:
        conn.close()

# --- Column Removal (Optimized) ---

def remove_columns(db_path, columns_to_remove):
    """Optimized column removal using direct SQL"""
    conn = None
    try:
        current_columns = verify_database_structure(db_path)
        actual_columns_to_remove = [col for col in columns_to_remove if col in current_columns]

        if not actual_columns_to_remove:
            logger.info("None of the specified columns exist in the table")
            return True

        logger.info(f"Removing columns: {', '.join(actual_columns_to_remove)}")

        conn = sqlite3.connect(db_path)
        optimize_database_connection(conn)
        cursor = conn.cursor()

        # Get columns to keep with their types
        cursor.execute(f"PRAGMA table_info(tweets)")
        column_defs = []
        columns_to_keep = []
        for col_info in cursor.fetchall():
            if col_info[1] not in actual_columns_to_remove:
                columns_to_keep.append(col_info[1])
                column_defs.append(f'"{col_info[1]}" {col_info[2]}')

        # Create new table with only needed columns
        temp_table = "tweets_temp_" + str(int(time.time()))
        cursor.execute(f"CREATE TABLE {temp_table} ({', '.join(column_defs)})")

        # Copy data in batches
        batch_size = 2000000
        cursor.execute("SELECT COUNT(*) FROM tweets")
        total_rows = cursor.fetchone()[0]

        # Prepare the column list for SELECT and INSERT
        select_columns = ', '.join(f'"{col}"' for col in columns_to_keep)

        with tqdm(total=total_rows, desc="Copying data") as pbar:
            for offset in range(0, total_rows, batch_size):
                cursor.execute(f"""
                    INSERT INTO {temp_table} ({select_columns})
                    SELECT {select_columns} FROM tweets
                    LIMIT {batch_size} OFFSET {offset}
                """)
                pbar.update(batch_size)

        # Replace original table
        cursor.execute("DROP TABLE tweets")
        cursor.execute(f"ALTER TABLE {temp_table} RENAME TO tweets")

        # Recreate indexes
        logger.info("Recreating indexes...")
        if 'tweet_id' in columns_to_keep:
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_tweet_id ON tweets(tweet_id)')
        if 'created_at' in columns_to_keep:
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_created_at ON tweets(created_at)')
        if 'user_id' in columns_to_keep:
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON tweets(user_id)')

        conn.commit()
        logger.info(f"Successfully removed columns: {', '.join(actual_columns_to_remove)}")
        return True

    except Exception as e:
        logger.error(f"Error during column removal: {traceback.format_exc()}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

# --- Duplicate Removal (Optimized) ---

def remove_duplicates_with_stats(db_path):
    """Optimized duplicate removal using direct SQL window functions"""
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        optimize_database_connection(conn)
        cursor = conn.cursor()

        # Verify required columns
        cursor.execute("PRAGMA table_info(tweets)")
        columns = [col[1] for col in cursor.fetchall()]
        required_cols = ['tweet_text', 'user_screen_name', 'created_at']
        if not all(col in columns for col in required_cols):
            missing = [col for col in required_cols if col not in columns]
            logger.error(f"Missing required columns for duplicate removal: {missing}")
            return (0, 0, 0)

        cursor.execute("SELECT COUNT(*) FROM tweets")
        original_count = cursor.fetchone()[0]

        if original_count == 0:
            logger.info("Table is empty - nothing to process for duplicates")
            return (0, 0, 0)

        logger.info(f"Original tweet count: {original_count:,}")

        # Create temp table with deduplicated data
        temp_table = "tweets_dedup_" + str(int(time.time()))
        sql_create_temp_ids = f"""
            CREATE TEMP TABLE _rowids_to_keep_ AS
            SELECT MAX(t.rowid) as id_to_keep
            FROM tweets t
            INNER JOIN (
                SELECT tweet_text, user_screen_name, MAX(created_at) as max_created_at
                FROM tweets
                GROUP BY tweet_text, user_screen_name
            ) AS grouped_tweets
            ON t.tweet_text = grouped_tweets.tweet_text
            AND t.user_screen_name = grouped_tweets.user_screen_name
            AND t.created_at = grouped_tweets.max_created_at
            GROUP BY t.tweet_text, t.user_screen_name, t.created_at;
        """
        logger.info("Identifying rows to keep for deduplication (step 1/3)...")
        cursor.execute(sql_create_temp_ids)
        # conn.commit() # Commit for TEMP table DDL might not be strictly needed but can be good practice

        # Step 2: Create the new deduplicated table using the identified rowids.
        sql_create_dedup_table = f"""
            CREATE TABLE {temp_table} AS
            SELECT t.*
            FROM tweets t
            INNER JOIN _rowids_to_keep_ r ON t.rowid = r.id_to_keep;
        """
        logger.info(f"Creating deduplicated table '{temp_table}' (step 2/3)...")
        cursor.execute(sql_create_dedup_table)
        # conn.commit() # Commit for new table creation

        # Step 3: Drop the temporary table for rowids.
        sql_drop_temp_ids = "DROP TABLE _rowids_to_keep_;"
        logger.info("Cleaning up temporary data (step 3/3)...")
        cursor.execute(sql_drop_temp_ids)
        # conn.commit() # Commit for dropping temp table

        # Get new count
        cursor.execute(f"SELECT COUNT(*) FROM {temp_table}")
        new_count = cursor.fetchone()[0]
        duplicates_removed = original_count - new_count

        # Replace original table
        cursor.execute("DROP TABLE tweets")
        cursor.execute(f"ALTER TABLE {temp_table} RENAME TO tweets")

        # Recreate indexes
        logger.info("Recreating indexes after deduplication...")
        if 'tweet_id' in columns:
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_tweet_id ON tweets(tweet_id)')
        if 'created_at' in columns:
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_created_at ON tweets(created_at)')
        if 'user_id' in columns:
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON tweets(user_id)')

        conn.commit()

        logger.info(f"Duplicates removed: {duplicates_removed:,}")
        logger.info(f"Unique tweets remaining: {new_count:,}")

        return (original_count, new_count, duplicates_removed)

    except Exception as e:
        logger.error(f"Error during duplicate removal: {traceback.format_exc()}")
        if conn:
            conn.rollback()
        try:
            cursor.execute("SELECT COUNT(*) FROM tweets")
            current_count = cursor.fetchone()[0]
            return (original_count if 'original_count' in locals() else 0, current_count, 0)
        except:
            return (0, 0, 0)
    finally:
        if conn:
            conn.close()




# --- Language Detection (Optimized) ---

def ensure_language_column(db_path):
    """Ensure the language and translation columns exist and populate from tweet_details"""
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Add columns if needed
        cursor.execute("PRAGMA table_info(tweets)")
        columns = [col[1] for col in cursor.fetchall()]

        if 'lang' not in columns:
            print("Adding 'lang' column...")
            cursor.execute("ALTER TABLE tweets ADD COLUMN lang TEXT")
        conn.commit()

        # Direct SQL update using JSON extraction with better performance
        print("\nExtracting languages from tweet_details...")

        # Create index on tweet_details if it doesn't exist
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_tweet_details ON tweets(tweet_details)")
        conn.commit()

        # Process in smaller batches to avoid memory issues
        cursor.execute("""
            UPDATE tweets
            SET lang = CASE
                WHEN json_valid(tweet_details)
                AND json_extract(tweet_details, '$.lang') IS NOT NULL
                AND json_extract(tweet_details, '$.lang') != ''
                THEN lower(json_extract(tweet_details, '$.lang'))
                ELSE 'und'
            END
            WHERE lang IS NULL OR lang = '' OR lang = 'und'
        """)

        updated_rows = cursor.rowcount
        conn.commit()

        # Drop the temporary index
        cursor.execute("DROP INDEX IF EXISTS idx_tweet_details")
        conn.commit()

        print(f"Language extraction complete. Updated {updated_rows:,} tweets.")
        return True

    except Exception as e:
        print(f"Error in ensure_language_column: {traceback.format_exc()}")
        return False
    finally:
        if conn:
            conn.close()

def group_tweets_by_language(db_path):
    """Group tweets by language status with detailed categorization"""
    conn = None
    try:
        # No need to call ensure_language_column here if main calls it first
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Check if lang column exists
        cursor.execute("PRAGMA table_info(tweets)")
        if 'lang' not in [col[1] for col in cursor.fetchall()]:
             print("Error: 'lang' column not found. Run language detection first. Skipping grouping.")
             return

        cursor.execute("SELECT COUNT(*) FROM tweets")
        total_tweets = cursor.fetchone()[0]
        if total_tweets == 0:
            print("\nNo tweets in table to group by language.")
            return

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

        print("\nDetailed Language Distribution:")
        print("=" * 60)
        print(f"{'Language Status':<20} {'Count':>10} {'Percentage':>15}")
        print("-" * 60)

        for status, count in results:
            percentage = (count / total_tweets * 100) if total_tweets > 0 else 0
            if status in ['null', 'empty', 'undetermined']:
                print(f"{status:<20} {count:>10,} {percentage:>14.1f}%")
            else:
                lang_name = LANGUAGES.get(status, f"Unknown ({status})")
                print(f"{lang_name:<20} {count:>10,} {percentage:>14.1f}%")
        print("-" * 60)
        print(f"{'Total':<20} {total_tweets:>10,}")
        print("=" * 60)

    except Exception as e:
        print(f"Error grouping tweets by language: {traceback.format_exc()}")
    finally:
        if conn:
            conn.close()

# --- Translation (Optimized with Connection Pool and Better Retry Logic) ---
def clean_tweet_data(db_path: str):
    """Optimized text cleaning with chunked processing"""
    if not os.path.exists(db_path):
        logger.error(f"Database file not found at {db_path}")
        return

    # Process in chunks to reduce memory usage
    chunk_size = 50000
    total_processed = 0
    total_filtered = 0

    try:
        # First pass to count total rows
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM tweets")
            total_rows = cursor.fetchone()[0]

        if total_rows == 0:
            logger.info("The 'tweets' table is empty. No cleaning performed.")
            return

        # Process in chunks
        with tqdm(total=total_rows, desc="Cleaning tweets") as pbar:
            for chunk_offset in range(0, total_rows, chunk_size):
                # Read chunk
                with sqlite3.connect(db_path) as conn:
                    df = pd.read_sql_query(
                        f"SELECT * FROM tweets LIMIT {chunk_size} OFFSET {chunk_offset}",
                        conn
                    )

                if df.empty:
                    continue

                # Process chunk
                processed_chunk, filtered = _process_tweet_chunk(df)
                total_processed += len(processed_chunk)
                total_filtered += filtered

                # Write chunk to temp table
                with sqlite3.connect(db_path) as conn:
                    if chunk_offset == 0:
                        # Create temp table on first chunk
                        processed_chunk.to_sql(
                            'tweets_cleaned_temp',
                            conn,
                            if_exists='replace',
                            index=False
                        )
                    else:
                        # Append to temp table
                        processed_chunk.to_sql(
                            'tweets_cleaned_temp',
                            conn,
                            if_exists='append',
                            index=False
                        )

                pbar.update(len(df))

        # Replace original table with cleaned data
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DROP TABLE tweets")
            cursor.execute("ALTER TABLE tweets_cleaned_temp RENAME TO tweets")

            # Recreate indexes
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tweet_id ON tweets(tweet_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_created_at ON tweets(created_at)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_user_id ON tweets(user_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_lang ON tweets(lang)")

            conn.commit()

        logger.info(f"Processed {total_processed:,} tweets, filtered {total_filtered:,}")

    except Exception as e:
        logger.error(f"Error during tweet cleaning: {traceback.format_exc()}")


def _process_tweet_chunk(df):
    """Process a chunk of tweets"""
    # 1. Lowercase text
    df['tweet_text_cleaned'] = df['tweet_text'].astype(str).str.lower()
    df['user_screen_name_lower'] = df['user_screen_name'].astype(str).str.lower()
    df['user_id_str'] = df['user_id'].astype(str)
    # 2. Define airline patterns - now properly structured as dictionaries
    airline_patterns = {
        'KLM': {
            'keywords': ['klm', '@klm', '#klm', 'klm royal dutch airlines', 'klm airlines',
                        'klm royal dutch', 'klm air', 'klmnl', 'klm nederland'],
            'screen_names': ['klm'],
            'account_ids': ['56377143']
        },
        'British_Airways': {
            'keywords': ['british airways', '@britishairways', '#britishairways', 'britishairways', 
                        'british_airways', '@british_airways', 'brit airways', 'brit air', 
                        'british airway', 'british_airways', 'british-airways', 'britishair', 
                        'british airline', 'ba.com', '@brit_airways'],
            'screen_names': ['britishairways'],
            'account_ids': ['18332190']

        },
        'American_Air': {
            'keywords': ['american airlines', '@americanair', '@americanairlines', '#americanairlines',
                        'american_airlines', '@american_air', '@american_airlines', '#american_airlines',
                        'americanairlines', 'american_airlines', 'aa.com', 'aa airlines',
                        'american airline', 'american air', 'american-airlines'],
            'screen_names': ['americanair', 'americanairlines'],
            'account_ids': ['56377143']

        },
        'Lufthansa': {
            'keywords': ['lufthansa', '@lufthansa', '#lufthansa', 'lufthansa airlines', 'lufthansa air',
                        'deutsche lufthansa', 'lh airlines', 'lufthansa_de', 'flylufthansa'],
            'screen_names': ['lufthansa'],
            'account_ids': ['22536055']

        },
        'AirFrance': {
            'keywords': ['air france', 'airfrance', '@airfrance', '#airfrance', 'air france airlines',
                        'airfrancefr', 'air france fr', 'af airlines', 'flyairfrance', 'air france klm'],
            'screen_names': ['airfrance'],
            'account_ids': ['106062176']

        }
    }
    account_id_mapping = {account_id: airline 
                         for airline, patterns in airline_patterns.items() 
                         for account_id in patterns['account_ids']}
    
    screen_name_mapping = {screen_name: airline 
                          for airline, patterns in airline_patterns.items() 
                          for screen_name in patterns['screen_names']}

    def detect_airline(row):
        # First check if screen name matches any airline
        user_id_str = row['user_id_str']
        if user_id_str in account_id_mapping:
            return account_id_mapping[user_id_str]
        
        # SECOND: Fallback to screen name check (if IDs not available)
        user_screen_name = row['user_screen_name_lower']
        if user_screen_name in screen_name_mapping:
            return screen_name_mapping[user_screen_name]
        
        # THIRD: Check keywords in text (for non-official tweets mentioning airlines)
        text = row['tweet_text_cleaned']
        for airline, patterns in airline_patterns.items():
            if any(keyword in text for keyword in patterns['keywords']):
                return airline
        return None

    df['airline_detected'] = df.apply(detect_airline, axis=1)

    # 3. Filter relevant tweets
    df_cleaned = df[df['airline_detected'].notnull() & (df['airline_detected'] != '')].copy()
    filtered = len(df) - len(df_cleaned)

    # 4. Extract features (optimized with vectorized operations)
    df_cleaned['add'] = df_cleaned['tweet_text_cleaned'].str.findall(r'@\w+').str.join(' ')
    df_cleaned['hashtags'] = df_cleaned['tweet_text_cleaned'].str.findall(r'#\w+').str.join(' ')

    # 5. Clean text (optimized)
    df_cleaned['tweet_text'] = (
        df_cleaned['tweet_text_cleaned']
        .str.replace(r'@\w+', '', regex=True)
        .str.replace(r'#\w+', '', regex=True)
        .str.replace(r"http\S+|www\S+|https\S+", '', regex=True)
        .str.replace(r"[^\w\s]", '', regex=True)
        .str.replace(r'\s+', ' ', regex=True)
        .str.strip()
    )

    # Drop temporary column
    df_cleaned.drop(columns=['tweet_text_cleaned', 'user_screen_name_lower', 'user_id_str'], inplace=True)
    # 6. Convert 'created_at' if exists
    if 'created_at' in df_cleaned.columns:
        df_cleaned['created_at'] = pd.to_datetime(
            df_cleaned['created_at'],
            errors='coerce',
            format="%a %b %d %H:%M:%S %z %Y"
        )

    return df_cleaned, filtered

def get_processing_status(db_path):
    """Check which processing steps have been completed"""
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        status = {
            'columns_cleaned': False,
            'duplicates_removed': False,
            'text_cleaned': False,
            'language_detected': False,
            'translations_completed': False
        }

        # Check checkpoint table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cleaning_checkpoints (
                operation TEXT PRIMARY KEY,
                status TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                extra_data TEXT
            )
        """)

        # Get all completed checkpoints
        cursor.execute("SELECT operation FROM cleaning_checkpoints WHERE status = 'completed'")
        completed = [row[0] for row in cursor.fetchall()]

        # Update status based on checkpoints
        status['columns_cleaned'] = 'columns_cleaned' in completed
        status['duplicates_removed'] = 'duplicates_removed' in completed
        status['text_cleaned'] = 'text_cleaned' in completed
        status['language_detected'] = 'language_detected' in completed

        return status

    except Exception as e:
        print(f"Error checking processing status: {traceback.format_exc()}")
        return None
    finally:
        if conn:
            conn.close()

def manage_checkpoint(db_path, operation, status=None, extra_data=None):
    """
    Manage checkpoint state for data cleaning operations.
    Args:
        db_path: Path to the database
        operation: Name of the operation (e.g., 'duplicate_removal', 'translation')
        status: Status to set (None to read current status)
        extra_data: Additional data to store with the checkpoint
    Returns:
        Current checkpoint data if status=None, otherwise True/False for success
    """
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Create checkpoint table if it doesn't exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cleaning_checkpoints (
                operation TEXT PRIMARY KEY,
                status TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                extra_data TEXT
            )
        """)
        conn.commit()

        if status is None:
            # Read checkpoint
            cursor.execute(
                "SELECT status, extra_data FROM cleaning_checkpoints WHERE operation = ?",
                (operation,)
            )
            result = cursor.fetchone()
            return {
                'status': result[0] if result else None,
                'extra_data': json.loads(result[1]) if result and result[1] else None
            }
        else:
            # Update checkpoint
            cursor.execute("""
                INSERT OR REPLACE INTO cleaning_checkpoints
                (operation, status, timestamp, extra_data)
                VALUES (?, ?, CURRENT_TIMESTAMP, ?)
            """, (
                operation,
                status,
                json.dumps(extra_data) if extra_data else None
            ))
            conn.commit()
            return True

    except Exception as e:
        print(f"Error managing checkpoint for {operation}: {str(e)}")
        return False if status else None
    finally:
        if conn:
            conn.close()
# --- Main Execution (Optimized) ---

async def main():
    db_path = "/Users/marianavall/Downloads/JBG030-group32-main 3/notebooks/sample.db"
    if not os.path.isfile(db_path):
        logger.error(f"Database file not found: {db_path}")
        return

    logger.info("Starting tweet data processing pipeline...")

    try:
        # Step 1: Remove unnecessary columns 
        remove_columns(db_path, columns_to_remove=['user_name', 'place_name'])
        # Step 2: Remove duplicate tweets
        remove_duplicates_with_stats(db_path)
        # Step 4: Ensure language and translation columns exist and populate 'lang'
        ensure_language_column(db_path)
        # Step 3: Clean tweet data and extract metadata
        clean_tweet_data(db_path)
        # Step 5: Group and display tweets by language
        group_tweets_by_language(db_path)

        logger.info("Tweet data processing completed successfully.")

        # Step 6: Vacuum the database
        logger.info("Vacuuming the database to reduce file size...")
        conn = None
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("VACUUM")
            conn.commit()
            logger.info("Database vacuuming completed.")
        except Exception as e:
            logger.error(f"Error during database vacuuming: {traceback.format_exc()}")
        finally:
            if conn:
                conn.close()

    except Exception as e:
        logger.error(f"An error occurred during processing: {traceback.format_exc()}")


if __name__ == "__main__":
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop.create_task(main())
        else:
            loop.run_until_complete(main())
    except RuntimeError:
        asyncio.run(main())
