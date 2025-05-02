#############
# This script cleans the data in the following ways:
# - Removes unnecessary columns (user_name, place_name)
# - Removes duplicate tweets
# - Removes punctuation, excessive whitespace, tweets that dont mention airlines, and non-textual tweets
# - Converts created_at to datetime
# - Creates airline column
# - Creates hashtags column
# - Creates add column (for @mentions)
# - Creates lang column
# - Creates translation column
#
# Then puts this in a new file with the cleaned data.
#############

import os
import sqlite3
import json
from tqdm import tqdm
from googletrans import Translator, LANGUAGES
from langdetect import detect, DetectorFactory
import time
import asyncio
import traceback
import pandas as pd
import re
from datetime import datetime
import shutil # Import shutil for file copying

# Set seed for consistent language detection
DetectorFactory.seed = 0

# Airline account IDs (Consider moving inside relevant functions if only used there)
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

# --- Database Structure and Initial Cleaning ---

def verify_database_structure(db_path, table_name='tweets'):
    """Verify the database and table structure"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    try:
        # Check if table exists
        cursor.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table_name}'")
        if not cursor.fetchone():
            raise ValueError(f"Table '{table_name}' does not exist")

        # Get column info
        cursor.execute(f"PRAGMA table_info({table_name})")
        columns = [col[1] for col in cursor.fetchall()]
        return columns
    finally:
        conn.close()


def remove_columns(db_path, columns_to_remove):
    """Remove specified columns from the database, handling nested JSON structures"""
    conn = None
    try:
        # Verify current structure
        current_columns = verify_database_structure(db_path)

        # Check which columns actually exist and need to be removed
        actual_columns_to_remove = [col for col in columns_to_remove if col in current_columns]

        if not actual_columns_to_remove:
            print("None of the specified columns exist in the table")
            return True

        print(f"\nRemoving columns: {', '.join(actual_columns_to_remove)}")

        # Get columns to keep
        columns_to_keep = [col for col in current_columns if col not in actual_columns_to_remove]
        columns_str = ', '.join(f'"{col}"' for col in columns_to_keep) # Quote column names

        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Start transaction
        conn.execute("BEGIN TRANSACTION")

        # 1. Create new table without the columns (using temporary name)
        print("Creating temporary table structure...")
        temp_table_name = "tweets_temp_remove_cols"
        cursor.execute(f"DROP TABLE IF EXISTS {temp_table_name}") # Ensure clean state
        # Create table with specific columns to preserve types better than SELECT * WHERE 1=0
        cursor.execute(f"PRAGMA table_info(tweets)")
        col_defs = []
        for col_info in cursor.fetchall():
            col_name = col_info[1]
            col_type = col_info[2]
            if col_name in columns_to_keep:
                 col_defs.append(f'"{col_name}" {col_type}') # Quote name, keep type
        col_defs_str = ", ".join(col_defs)
        cursor.execute(f"CREATE TABLE {temp_table_name} ({col_defs_str})")


        # 2. Copy data in batches with JSON processing
        print("Copying and processing data...")
        cursor.execute("SELECT COUNT(*) FROM tweets")
        total_rows = cursor.fetchone()[0]
        batch_size = 10000

        with tqdm(total=total_rows, desc="Copying data") as pbar:
            for offset in range(0, total_rows, batch_size):
                # Get batch of tweets using original columns
                cursor.execute(f"""
                    SELECT * FROM tweets
                    LIMIT {batch_size} OFFSET {offset}
                """)
                batch = cursor.fetchall()
                original_batch_columns = [col[0] for col in cursor.description]

                # Process each tweet
                processed_rows = []
                for row in batch:
                    row_dict = dict(zip(original_batch_columns, row))

                    # Handle user_details JSON if we're keeping it and removing user_name
                    if 'user_details' in columns_to_keep and 'user_name' in actual_columns_to_remove:
                        try:
                            if row_dict.get('user_details'):
                                user_details = json.loads(row_dict['user_details'])
                                user_details.pop('name', None) # Remove 'name' if exists
                                row_dict['user_details'] = json.dumps(user_details)
                        except (json.JSONDecodeError, TypeError):
                            pass # Ignore errors in JSON processing

                    # Handle tweet_details JSON if we're keeping it (example: remove place name)
                    # Add more specific cleaning logic here if needed
                    if 'tweet_details' in columns_to_keep:
                         try:
                            if row_dict.get('tweet_details'):
                                tweet_details = json.loads(row_dict['tweet_details'])
                                if isinstance(tweet_details.get('place'), dict):
                                    tweet_details['place'].pop('name', None)
                                row_dict['tweet_details'] = json.dumps(tweet_details)
                         except (json.JSONDecodeError, TypeError):
                            pass

                    # Create tuple of values in the correct order for the new table
                    processed_row = tuple(row_dict.get(col) for col in columns_to_keep)
                    processed_rows.append(processed_row)

                # Insert processed batch into the temporary table
                if processed_rows:
                    placeholders = ', '.join(['?'] * len(columns_to_keep))
                    cursor.executemany(f"""
                        INSERT INTO {temp_table_name} ({columns_str}) VALUES ({placeholders})
                    """, processed_rows)

                pbar.update(len(batch))

        # 3. Drop old table and rename new one
        print("Replacing original table...")
        cursor.execute("DROP TABLE tweets")
        cursor.execute(f"ALTER TABLE {temp_table_name} RENAME TO tweets")

        # Recreate indexes (adjust column names if necessary)
        print("Recreating indexes...")
        if 'tweet_id' in columns_to_keep: cursor.execute('CREATE INDEX IF NOT EXISTS idx_tweet_id ON tweets(tweet_id)')
        if 'created_at' in columns_to_keep: cursor.execute('CREATE INDEX IF NOT EXISTS idx_created_at ON tweets(created_at)')
        if 'user_id' in columns_to_keep: cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON tweets(user_id)')

        conn.commit()
        print(f"\nSuccessfully removed columns: {', '.join(actual_columns_to_remove)}")
        return True

    except Exception as e:
        print(f"\nError during column removal: {traceback.format_exc()}") # Print full traceback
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

        # Verify required columns exist
        cursor.execute("PRAGMA table_info(tweets)")
        columns = [col[1] for col in cursor.fetchall()]
        required_cols = ['tweet_text', 'user_screen_name', 'created_at']
        if not all(col in columns for col in required_cols):
             missing = [col for col in required_cols if col not in columns]
             print(f"Error: Missing required columns for duplicate removal: {missing}. Skipping.")
             return (0, 0, 0) # Indicate no change

        # Get original count
        cursor.execute("SELECT COUNT(*) FROM tweets")
        original_count = cursor.fetchone()[0]

        if original_count == 0:
            print("Table is empty - nothing to process for duplicates")
            return (0, 0, 0)

        print(f"\nOriginal tweet count: {original_count:,}")

        # Create new table with only unique tweets
        print("Removing duplicates (keeping latest based on created_at)...")
        temp_table_name = "tweets_temp_dedup"
        cursor.execute(f"DROP TABLE IF EXISTS {temp_table_name}")
        cursor.execute(f"""
            CREATE TABLE {temp_table_name} AS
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

        # Remove the temporary 'rn' column if it exists (it shouldn't be needed anymore)
        # This requires recreating the table without it.
        cursor.execute(f"PRAGMA table_info({temp_table_name})")
        cols_without_rn = [f'"{col[1]}"' for col in cursor.fetchall() if col[1] != 'rn']
        cols_without_rn_str = ", ".join(cols_without_rn)

        final_table_name = "tweets_deduplicated"
        cursor.execute(f"DROP TABLE IF EXISTS {final_table_name}")
        cursor.execute(f"CREATE TABLE {final_table_name} AS SELECT {cols_without_rn_str} FROM {temp_table_name}")
        cursor.execute(f"DROP TABLE {temp_table_name}")


        # Get counts
        cursor.execute(f"SELECT COUNT(*) FROM {final_table_name}")
        new_count = cursor.fetchone()[0]
        duplicates_removed = original_count - new_count

        # Replace original table
        cursor.execute("DROP TABLE tweets")
        cursor.execute(f"ALTER TABLE {final_table_name} RENAME TO tweets")

        # Recreate indexes
        print("Recreating indexes after deduplication...")
        if 'tweet_id' in columns: cursor.execute('CREATE INDEX IF NOT EXISTS idx_tweet_id ON tweets(tweet_id)')
        if 'created_at' in columns: cursor.execute('CREATE INDEX IF NOT EXISTS idx_created_at ON tweets(created_at)')
        if 'user_id' in columns: cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON tweets(user_id)')

        conn.commit()

        print("\n" + "="*50)
        print(f"Duplicates removed: {duplicates_removed:,}")
        print(f"Unique tweets remaining: {new_count:,}")
        print("="*50)

        return (original_count, new_count, duplicates_removed)

    except Exception as e:
        print(f"Error during duplicate removal: {traceback.format_exc()}")
        if conn:
            conn.rollback()
        # Return original count if error occurred mid-process
        try:
            cursor.execute("SELECT COUNT(*) FROM tweets")
            current_count = cursor.fetchone()[0]
            return (original_count if 'original_count' in locals() else 0, current_count, 0)
        except: # If even counting fails now
             return (0,0,0)
    finally:
        if conn:
            conn.close()

# --- Text Cleaning and Feature Extraction (using Pandas) ---

def clean_tweet_data(db_path: str):
    """
    Cleans tweet text, detects airlines, extracts features (@, #), filters,
    and replaces the 'tweets' table content in a SQLite database.

    Args:
        db_path: The file path to the SQLite database.

    Returns:
        None. Modifies the database in place.
    """
    if not os.path.exists(db_path):
        print(f"Error: Database file not found at {db_path}")
        return

    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Check if 'tweets' table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='tweets'")
        if not cursor.fetchone():
            print(f"Error: Table 'tweets' not found in the database {db_path}")
            return

        print(f"\nReading data from 'tweets' table for cleaning in {db_path}...")
        cursor.execute("PRAGMA table_info(tweets)")
        original_columns = [col[1] for col in cursor.fetchall()]

        # Check for essential 'tweet_text' column
        if 'tweet_text' not in original_columns:
            print("Error: 'tweet_text' column not found. Cannot perform text cleaning. Skipping.")
            return

        df = pd.read_sql_query("SELECT * FROM tweets;", conn)
        print(f"Read {len(df)} rows for cleaning.")

    except sqlite3.Error as e:
        print(f"Error connecting to or reading from database for cleaning: {e}")
        return
    except Exception as e:
        print(f"An unexpected error occurred during data reading for cleaning: {e}")
        return
    finally:
        if conn:
            conn.close() # Close initial read connection

    if df.empty:
        print("The 'tweets' table is empty. No cleaning performed.")
        return

    # --- Cleaning Steps ---
    print("Starting text cleaning and feature extraction process...")
    original_row_count = len(df)

    # 1. Lowercase text (already checked 'tweet_text' exists)
    df['tweet_text_cleaned'] = df['tweet_text'].astype(str).str.lower()

    # 2. Detect Airlines
    airlines = { # Define airlines specifically for this function
        'KLM': ['klm', '@klm'],
        'British_Airways': ['british_airways', 'britishairways', 'british airways','@britishairways', '@british_airways', 'britishair', 'british air','@britishair', '@british_air', 'british airlines', '@britishairlines', '@british_airlines'],
        'American_Air': [ 'american_airways', 'americanairways', 'american airways', '@americanairways', '@american_airways', 'american_air', 'americanair', 'american air', '@americanair', '@american_air', 'american airlines','american_airlines', '@americanairlines', '@american_airlines'],
        'Lufthansa': ['lufthansa', '@lufthansa']
        # Add other airlines if needed for this specific cleaning step
    }

    def detect_airline(tweet_text):
        if not isinstance(tweet_text, str): return 'Other'
        for airline, keywords in airlines.items():
            for keyword in keywords:
                if keyword in tweet_text:
                    return airline
        return 'Other'

    df['airline_detected'] = df['tweet_text_cleaned'].apply(detect_airline)

    # 3. Filter relevant tweets
    df_cleaned = df[df['airline_detected'] != 'Other'].copy()
    rows_filtered_out = original_row_count - len(df_cleaned)
    print(f"Filtered out {rows_filtered_out} tweets not related to specified airlines (KLM, BA, AA, LH).")
    print(f"Processing {len(df_cleaned)} relevant tweets.")

    if df_cleaned.empty:
        print("No tweets found for the specified airlines after filtering.")
        # Replace the original table with an empty one matching the expected final schema
        try:
            with sqlite3.connect(db_path) as conn_clear:
                print("Replacing 'tweets' table with an empty structure.")
                final_columns = list(original_columns)
                if 'airline_detected' not in final_columns: final_columns.append('airline_detected')
                if 'add' not in final_columns: final_columns.append('add')
                if 'hashtags' not in final_columns: final_columns.append('hashtags')
                # Add lang/translation if they were expected from previous steps
                if 'lang' not in final_columns: final_columns.append('lang')
                if 'translation' not in final_columns: final_columns.append('translation')

                empty_df = pd.DataFrame(columns=final_columns)
                empty_df.to_sql('tweets', conn_clear, if_exists='replace', index=False)
        except sqlite3.Error as e:
            print(f"Error clearing the 'tweets' table: {e}")
        except Exception as e:
             print(f"An unexpected error occurred while clearing the 'tweets' table: {e}")
        return

    # 4. Extract @mentions and #hashtags (from the lowercased text)
    def extract_add(tweet):
        if not isinstance(tweet, str): return []
        return re.findall(r'@\w+', tweet)

    def extract_hashtags(tweet):
        if not isinstance(tweet, str): return []
        return re.findall(r'#\w+', tweet)

    df_cleaned['add'] = df_cleaned['tweet_text_cleaned'].apply(extract_add)
    df_cleaned['add'] = df_cleaned['add'].apply(lambda x: ' '.join(x))

    df_cleaned['hashtags'] = df_cleaned['tweet_text_cleaned'].apply(extract_hashtags)
    df_cleaned['hashtags'] = df_cleaned['hashtags'].apply(lambda x: ' '.join(x))

    # 5. Clean tweet text (remove mentions, hashtags, URLs, symbols from 'tweet_text_cleaned')
    def clean_symbols(tweet):
        if not isinstance(tweet, str): return ''
        tweet = re.sub(r'@\w+', '', tweet) # Remove mentions
        tweet = re.sub(r'#\w+', '', tweet) # Remove hashtags
        tweet = re.sub(r"http\S+|www\S+|https\S+", '', tweet, flags=re.MULTILINE) # Remove URLs
        tweet = re.sub(r"[^\w\s]", '', tweet) # Remove non-alphanumeric (keep whitespace)
        tweet = re.sub(r'\s+', ' ', tweet).strip() # Normalize whitespace
        return tweet

    # Apply cleaning to the 'tweet_text_cleaned' column
    df_cleaned['tweet_text_cleaned'] = df_cleaned['tweet_text_cleaned'].apply(clean_symbols)

    # Decide whether to replace original 'tweet_text' or keep 'tweet_text_cleaned'
    # Let's replace 'tweet_text' with the cleaned version for simplicity downstream
    df_cleaned['tweet_text'] = df_cleaned['tweet_text_cleaned']
    df_cleaned.drop(columns=['tweet_text_cleaned'], inplace=True) # Drop the temporary column


    # 6. Convert 'created_at' (if exists)
    if 'created_at' in df_cleaned.columns:
        def change_to_datetime(created_at: str):
            if not created_at or not isinstance(created_at, str): return None
            try:
                dt_obj = datetime.strptime(created_at, "%a %b %d %H:%M:%S %z %Y")
                return dt_obj.isoformat() # Store as ISO string
            except (ValueError, TypeError):
                # print(f"Warning: Could not parse date '{created_at}'. Setting to None.")
                return None # Be less verbose, return None

        original_created_at_type = df_cleaned['created_at'].dtype
        df_cleaned['created_at'] = df_cleaned['created_at'].apply(change_to_datetime)
        # Fill NaNs introduced by parsing errors, perhaps with an empty string or keep as None
        df_cleaned['created_at'] = df_cleaned['created_at'].fillna('') # Or use None if DB allows NULL

        # Check if conversion actually happened (sometimes dates might already be parsed)
        if df_cleaned['created_at'].dtype == original_created_at_type:
             print("Warning: 'created_at' conversion might not have occurred as expected.")

    # --- Replace Original Table Content ---
    try:
        with sqlite3.connect(db_path) as conn_save:
            print(f"Replacing content of 'tweets' table with cleaned/filtered data ({len(df_cleaned)} rows)...")

            # Define final schema: original columns + new ones, minus filtered rows
            final_columns = list(original_columns)
            if 'airline_detected' not in final_columns: final_columns.append('airline_detected')
            if 'add' not in final_columns: final_columns.append('add')
            if 'hashtags' not in final_columns: final_columns.append('hashtags')
            # Ensure lang/translation columns are included if they existed before
            # Note: Their *values* will be whatever was in the df read initially,
            # likely NULL if this runs before ensure_language_column populates them.
            # This is why ensure_language_column should run *after* this function.
            if 'lang' in original_columns and 'lang' not in final_columns: final_columns.append('lang')
            if 'translation' in original_columns and 'translation' not in final_columns: final_columns.append('translation')


            # Select and reorder columns for saving
            # Ensure all columns in final_columns exist in df_cleaned, add if missing
            for col in final_columns:
                if col not in df_cleaned.columns:
                    df_cleaned[col] = None # Add missing columns with None/NULL

            df_to_save = df_cleaned[final_columns] # Select and order

            # Use 'replace' to drop the old table and create a new one
            df_to_save.to_sql('tweets', conn_save, if_exists='replace', index=False)
            print("'tweets' table replaced successfully.")

            # Recreate indexes
            print("Attempting to recreate indexes after cleaning...")
            cursor_save = conn_save.cursor()
            try:
                # Use final_columns to check existence before creating index
                if 'tweet_id' in final_columns: cursor_save.execute('CREATE INDEX IF NOT EXISTS idx_tweet_id ON tweets(tweet_id)')
                if 'created_at' in final_columns: cursor_save.execute('CREATE INDEX IF NOT EXISTS idx_created_at ON tweets(created_at)')
                if 'user_id' in final_columns: cursor_save.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON tweets(user_id)')
                if 'lang' in final_columns: cursor_save.execute('CREATE INDEX IF NOT EXISTS idx_lang ON tweets(lang)') # Index lang
                conn_save.commit()
                print("Indexes recreated (if they didn't exist).")
            except sqlite3.Error as idx_e:
                print(f"Warning: Could not recreate indexes after cleaning. Error: {idx_e}")
            finally:
                cursor_save.close()

    except sqlite3.Error as e:
        print(f"Error replacing 'tweets' table after cleaning: {e}")
    except Exception as e:
        print(f"An unexpected error occurred during table replacement after cleaning: {e}")


# --- Language Detection and Translation ---

def ensure_language_column(db_path):
    """Ensure the language and translation columns exist and language is populated"""
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        updated_schema = False

        cursor.execute("PRAGMA table_info(tweets)")
        columns = [col[1] for col in cursor.fetchall()]

        if 'lang' not in columns:
            print("Adding 'lang' column...")
            cursor.execute("ALTER TABLE tweets ADD COLUMN lang TEXT")
            updated_schema = True
        if 'translation' not in columns:
            print("Adding 'translation' column...")
            cursor.execute("ALTER TABLE tweets ADD COLUMN translation TEXT")
            updated_schema = True

        if updated_schema:
            conn.commit()
            print("Schema updated with lang/translation columns.")
            # Re-fetch columns if needed, though not strictly necessary here
            # cursor.execute("PRAGMA table_info(tweets)")
            # columns = [col[1] for col in cursor.fetchall()]

        # --- Language Detection Logic ---
        cursor.execute("SELECT COUNT(*) FROM tweets WHERE lang IS NULL OR lang = '' OR lang = 'und'") # Detect null, empty, or 'und'
        count = cursor.fetchone()[0]

        if count > 0:
            print(f"\nDetecting languages for {count:,} tweets...")
            cursor.execute("SELECT id, tweet_text, tweet_details FROM tweets WHERE lang IS NULL OR lang = '' OR lang = 'und'")
            tweets_to_detect = cursor.fetchall()

            batch_size = 1000
            pbar = tqdm(total=len(tweets_to_detect), desc="Detecting languages")
            updates = []

            for tweet_id, tweet_text, tweet_details in tweets_to_detect:
                lang = 'und' # Default to undetermined
                try:
                    # 1. Try language from tweet_details JSON
                    json_lang = None
                    try:
                        if tweet_details:
                            details = json.loads(tweet_details)
                            json_lang = details.get('lang')
                    except (json.JSONDecodeError, TypeError): pass

                    if json_lang and json_lang != 'und':
                        lang = json_lang
                    else:
                        # 2. If no valid JSON lang, detect from text (if valid)
                        if tweet_text and isinstance(tweet_text, str) and len(tweet_text.strip()) >= 10: # Min length
                            try:
                                lang = detect(tweet_text)
                            except Exception: # langdetect error
                                lang = 'und'
                        else: # Invalid or short text
                            lang = 'und'

                    updates.append((lang, tweet_id))

                except Exception as e:
                    print(f"\nError processing language for tweet {tweet_id}: {e}")
                    updates.append(('und', tweet_id)) # Mark as undetermined on error

                if len(updates) >= batch_size:
                    try:
                        cursor.executemany("UPDATE tweets SET lang = ? WHERE id = ?", updates)
                        conn.commit()
                        pbar.update(len(updates))
                        updates = []
                    except sqlite3.Error as db_err:
                        print(f"\nDatabase error during language update batch: {db_err}")
                        conn.rollback()

            # Process remaining updates
            if updates:
                try:
                    cursor.executemany("UPDATE tweets SET lang = ? WHERE id = ?", updates)
                    conn.commit()
                    pbar.update(len(updates))
                except sqlite3.Error as db_err:
                    print(f"\nDatabase error during final language update batch: {db_err}")
                    conn.rollback()
            pbar.close()
            print("Language detection complete.")
        else:
            print("\nNo tweets require language detection.")

        return True # Indicate success

    except Exception as e:
        print(f"Error in ensure_language_column: {traceback.format_exc()}")
        return False # Indicate failure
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


async def translate_with_language_validation(db_path, target_lang='en', batch_size=100):
    """Translate tweets with valid language detection and store in 'translation' column using batching."""
    conn = None
    translator = Translator() # Initialize translator once
    total_translated_in_run = 0
    processed_ids = set() # Keep track of IDs processed in this run to avoid infinite loops on error

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        cursor.execute("PRAGMA table_info(tweets)")
        columns = [col[1] for col in cursor.fetchall()]
        if not all(col in columns for col in ['id', 'tweet_text', 'lang', 'translation']):
             print("Error: Missing required columns (id, tweet_text, lang, translation). Skipping translation.")
             return 0

        while True: # Keep processing batches until no more are found
            # Select a batch of tweets needing translation
            query = f"""
                SELECT id, tweet_text, lang
                FROM tweets
                WHERE lang IS NOT NULL
                AND lang NOT IN ('', 'und', ?) -- Exclude empty, und, and target_lang
                AND translation IS NULL
                LIMIT ?
            """
            # Filter out IDs already processed in this run to prevent loops if errors occur
            # This requires fetching more than batch_size initially if many errors happen
            cursor.execute(query, (target_lang, batch_size * 2)) # Fetch a bit more to ensure we get a full batch if some are skipped

            tweets_to_process = []
            all_fetched = cursor.fetchall()
            if not all_fetched:
                 print("\nNo more translatable tweets found.")
                 break # Exit the while loop if no tweets are fetched

            for tweet_id, text, lang in all_fetched:
                 if tweet_id not in processed_ids:
                     tweets_to_process.append({'id': tweet_id, 'text': text, 'lang': lang})
                     processed_ids.add(tweet_id)
                     if len(tweets_to_process) >= batch_size:
                         break # Got a full batch

            if not tweets_to_process:
                print("\nNo new translatable tweets found in this pass.")
                break # Exit if all fetched tweets were already processed (due to errors)

            print(f"\nAttempting to translate batch of {len(tweets_to_process)} tweets to {LANGUAGES.get(target_lang, target_lang)}...")

            texts_to_translate = [tweet['text'] for tweet in tweets_to_process]
            source_langs = [('id' if tweet['lang'] == 'in' else tweet['lang']) for tweet in tweets_to_process] # Handle 'in' mapping

            translated_batch = []
            try:
                # *** Perform batch translation ***
                # Note: Translating mixed source languages in one batch might be less reliable with googletrans.
                # It might be better to group by source_lang first if issues arise.
                # For simplicity, we try translating them together here.
                # If the source_lang list causes issues, remove src=source_langs[0] or group batches by lang.
                translations = await translator.translate(texts_to_translate, dest=target_lang) # Removed src=source_langs[0] for auto-detect or mixed
                translated_batch = list(translations) # Ensure it's a list

                # Add a delay *after* the batch request
                await asyncio.sleep(1.0) # Sleep once per batch (adjust as needed)

            except Exception as e:
                print(f"\n--- ERROR during batch translation request ---")
                print(f"Error: {type(e).__name__}: {e}")
                print("Marking batch items as failed and continuing...")
                print("-----------------------------------------")
                # Mark all items in this batch as failed in DB
                for tweet in tweets_to_process:
                    try:
                        error_message = f"TRANSLATION_FAILED_BATCH: {type(e).__name__}"
                        cursor.execute("UPDATE tweets SET translation = ? WHERE id = ?", (error_message[:255], tweet['id']))
                        conn.commit()
                    except sqlite3.Error as db_err:
                        print(f"\nDB error marking tweet {tweet['id']} as FAILED: {db_err}")
                        conn.rollback()
                continue # Skip to the next batch attempt

            # Process results
            batch_translated_count = 0
            if len(translated_batch) == len(tweets_to_process):
                updates = []
                for i, translation_result in enumerate(translated_batch):
                    tweet_id = tweets_to_process[i]['id']
                    if translation_result and translation_result.text:
                        updates.append((translation_result.text, tweet_id))
                        batch_translated_count += 1
                    else:
                        # Handle empty translation result for this specific tweet
                        updates.append(('TRANSLATION_EMPTY', tweet_id))

                # Update database in bulk for the batch
                try:
                    cursor.executemany("UPDATE tweets SET translation = ? WHERE id = ?", updates)
                    conn.commit()
                except sqlite3.Error as db_err:
                    print(f"\nDB error updating batch: {db_err}")
                    conn.rollback() # Rollback failed batch update
            else:
                 print(f"\nWarning: Mismatch between requested ({len(tweets_to_process)}) and received ({len(translated_batch)}) translations.")
                 # Mark these as failed to avoid retrying
                 for tweet in tweets_to_process:
                    try:
                        cursor.execute("UPDATE tweets SET translation = 'TRANSLATION_FAILED_MISMATCH' WHERE id = ?", (tweet['id'],))
                        conn.commit()
                    except sqlite3.Error as db_err:
                        print(f"\nDB error marking tweet {tweet['id']} as MISMATCH: {db_err}")
                        conn.rollback()


            total_translated_in_run += batch_translated_count
            print(f"Batch complete. Successfully translated in batch: {batch_translated_count}")

            # Optional: Add a small delay even if the main one is after the request
            # await asyncio.sleep(0.1)

        print(f"\nTranslation process finished. Total successfully translated in this run: {total_translated_in_run}")
        return total_translated_in_run

    except Exception as e:
        print(f"Major error in translate_with_language_validation: {traceback.format_exc()}")
        return total_translated_in_run # Return count achieved so far
    finally:
        if conn:
            conn.close()


def display_translation_samples(db_path, target_lang='en', limit=5):
    """Display sample translations stored in the 'translation' column"""
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Check required columns exist
        cursor.execute("PRAGMA table_info(tweets)")
        columns = [col[1] for col in cursor.fetchall()]
        if not all(col in columns for col in ['id', 'tweet_text', 'lang', 'translation']):
             print("Error: Missing required columns for displaying samples. Skipping.")
             return

        query = """
            SELECT id, tweet_text, lang, translation
            FROM tweets
            WHERE translation IS NOT NULL AND lang != ?
            LIMIT ?
        """
        cursor.execute(query, (target_lang, limit))
        results = cursor.fetchall()

        if not results:
            print(f"\nNo translated tweet samples found (where original lang != {target_lang}).")
            return

        print(f"\n--- Sample Translations (Original Lang != {target_lang}) ---")
        print("=" * 100)
        for tweet_id, original_text, original_lang, translated_text in results:
            print(f"ID: {tweet_id} | Original ({LANGUAGES.get(original_lang, original_lang)}):")
            print(original_text)
            print(f"\nTranslation ({LANGUAGES.get(target_lang, target_lang)}):")
            print(translated_text)
            print("-" * 100)
        print("=" * 100)

    except Exception as e:
        print(f"Error displaying translation samples: {traceback.format_exc()}")
    finally:
        if conn:
            conn.close()

# --- Main Execution Logic ---

async def main():
    # Define Original and Output Database Paths
    script_dir = os.path.dirname(__file__)
    base_dir = os.path.dirname(script_dir)
    original_db_path = os.path.join(base_dir, "notebooks", "fulldatasql.db")
    output_db_path = os.path.join(base_dir, "notebooks", "fulldatasql_cleaned.db") # New output file name

    # Verify original database exists
    if not os.path.exists(original_db_path):
        print(f"Error: Original database not found at {original_db_path}")
        return

    # --- Copy the database before cleaning ---
    try:
        print(f"\nCopying '{original_db_path}' to '{output_db_path}'...")
        shutil.copy2(original_db_path, output_db_path) # copy2 preserves metadata
        print("Database copied successfully.")
    except Exception as e:
        print(f"Error copying database: {e}")
        return

    print(f"\n--- Starting Cleaning Process on {output_db_path} ---")
    try:
        print(f"Initial Size (Copied DB): {os.path.getsize(output_db_path)/(1024*1024):.2f} MB")
    except OSError as e:
        print(f"Warning: Could not get database size - {e}")

    # --- Step 1: Initial Structure Cleaning (on output DB) ---
    print("\n--- Step 1: Column Removal ---")
    columns_to_remove = ['user_name'] # Example: remove user_name from top level
    remove_columns(output_db_path, columns_to_remove)

    # --- Step 2: Duplicate Removal (on output DB) ---
    print("\n--- Step 2: Duplicate Removal ---")
    remove_duplicates_with_stats(output_db_path)

    # --- Step 3: Text Cleaning, Feature Extraction, Filtering (on output DB) ---
    print("\n--- Step 3: Text Cleaning & Filtering ---")
    clean_tweet_data(output_db_path) # Modifies 'tweets' table in place

    # --- Step 4: Language Processing (on output DB) ---
    print("\n--- Step 4: Language Detection & Setup ---")
    if ensure_language_column(output_db_path): # Add lang/translation cols and detect
        group_tweets_by_language(output_db_path) # Show distribution

        print("\n--- Step 5: Translation (on output DB) ---")
        # The function now handles its own looping internally
        total_translated = await translate_with_language_validation(output_db_path, target_lang='en', batch_size=300)

        # --- Step 6: Display Results (from output DB) ---
        print("\n--- Step 6: Display Samples ---")
        display_translation_samples(output_db_path, target_lang='en', limit=5)
    else:
        print("\nSkipping language grouping, translation, and sample display due to error in language setup.")


    print(f"\n--- Cleaning Process Finished ---")
    print(f"Original database '{original_db_path}' remains unchanged.")
    print(f"Cleaned database saved as '{output_db_path}'.")
    try:
        print(f"Final Size (Cleaned DB): {os.path.getsize(output_db_path)/(1024*1024):.2f} MB")
    except OSError as e:
        print(f"Warning: Could not get final database size - {e}")


if __name__ == "__main__":
    # Ensure DetectorFactory seed is set before any detection happens
    DetectorFactory.seed = 0
    # Run the main async function
    asyncio.run(main())

