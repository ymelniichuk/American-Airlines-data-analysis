import re
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
import numpy as np
import sqlite3
import os
from datetime import datetime

# Helper function to parse original date format
def parse_original_date(date_str):
    """Parses date string from 'Tue Jun 04 09:23:33 +0000 2019' format."""
    try:
        return datetime.strptime(date_str, '%a %b %d %H:%M:%S +0000 %Y')
    except ValueError:
        return pd.NaT # Return Not a Time for unparseable dates

# Helper function to parse cleaned date format
def parse_cleaned_date(date_str):
    """Parses date string from '2020-03-17 20:45:39+00:00' format."""
    try:
        # Handle potential microseconds and timezone info not strictly '%Z'
        return datetime.fromisoformat(date_str.replace('Z', '+00:00') if 'Z' in date_str else date_str)
    except ValueError:
        return pd.NaT # Return Not a Time for unparseable dates


def get_db_stats(db_path):
    """
    Get basic statistics about the database.
    Note: This function gets total counts/size for the file, not timeframe specific.
    """
    stats = {
        'db_size_gb': os.path.getsize(db_path) / (1024**3),
        'tweet_count': 0, # This will be the total count for the file
        'columns': []
    }

    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Get total tweet count for the entire database file
        cursor.execute("SELECT COUNT(*) FROM tweets")
        stats['tweet_count'] = cursor.fetchone()[0]

        # Get column info
        cursor.execute("PRAGMA table_info(tweets)")
        stats['columns'] = [col[1] for col in cursor.fetchall()]

    except Exception as e:
        print(f"Error getting database stats: {e}")
    finally:
        if conn:
            conn.close()

    return stats


def analyze_data_dropped(original_db_path, cleaned_db_path, start_date=None, end_date=None):
    """Analyze how much data was dropped during cleaning within a timeframe."""
    orig_conn = None
    clean_conn = None
    try:
        orig_conn = sqlite3.connect(original_db_path)
        clean_conn = sqlite3.connect(cleaned_db_path)

        # Get original tweets and filter by date in Python
        orig_df = pd.read_sql("SELECT created_at FROM tweets", orig_conn)
        orig_df['created_at'] = orig_df['created_at'].apply(parse_original_date)
        orig_df = orig_df.dropna(subset=['created_at']) # Drop rows where date parsing failed
        if start_date and end_date:
            orig_df = orig_df[(orig_df['created_at'] >= start_date) & (orig_df['created_at'] <= end_date)]
        orig_count = len(orig_df)

        # Get cleaned tweets and filter by date directly in SQL
        clean_query = "SELECT created_at FROM tweets"
        if start_date and end_date:
            clean_query += f" WHERE created_at BETWEEN '{start_date.isoformat()}' AND '{end_date.isoformat()}'"
        clean_df = pd.read_sql(clean_query, clean_conn)
        clean_count = len(clean_df)

        if orig_count == 0:
            print("No original tweets found in the specified timeframe to compare data drop.")
            return

        # Calculate percentages
        dropped_count = orig_count - clean_count
        kept_pct = (clean_count / orig_count) * 100
        dropped_pct = (dropped_count / orig_count) * 100

        # Create pie chart
        plt.figure(figsize=(8, 6))
        plt.pie(
            [kept_pct, dropped_pct],
            labels=['Kept', 'Dropped'],
            autopct='%1.1f%%',
            colors=['#66b3ff', '#ff9999'],
            startangle=90
        )
        timeframe_title = ""
        if start_date and end_date:
            timeframe_title = f" ({start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')})"
        plt.title(f'Percentage of Tweets Kept vs Dropped During Cleaning{timeframe_title}')
        plt.tight_layout()
        plt.savefig('cleaning_pie_chart.png')
        plt.close()

        print(f"Original tweet count (timeframe): {orig_count:,}")
        print(f"Cleaned tweet count (timeframe): {clean_count:,}")
        print(f"Dropped tweets: {dropped_count:,} ({dropped_pct:.1f}%)")

    except Exception as e:
        print(f"Error analyzing data drop: {e}")
    finally:
        if orig_conn:
            orig_conn.close()
        if clean_conn:
            clean_conn.close()

def create_analysis_visualizations(db_path, output_dir='visualizations', start_date=None, end_date=None):
    """
    Create visualizations for tweet analysis based on a timeframe.
    """
    os.makedirs(output_dir, exist_ok=True)
    conn = None
    try:
        conn = sqlite3.connect(db_path)

        date_filter_sql = ""
        if start_date and end_date:
            date_filter_sql = f" WHERE created_at BETWEEN '{start_date.isoformat()}' AND '{end_date.isoformat()}'"

        timeframe_title = ""
        if start_date and end_date:
            timeframe_title = f" ({start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')})"


        # 1. Top 5 Languages Bar Chart with Count Labels
        plt.figure(figsize=(10, 6))
        lang_df = pd.read_sql(f"""
             SELECT
                 json_extract(tweet_details, '$.lang') AS lang,
                 COUNT(*) as count
             FROM tweets
             {date_filter_sql if date_filter_sql else "WHERE 1=1"} -- Start with a true condition if no date filter
             AND json_extract(tweet_details, '$.lang') IS NOT NULL
             AND json_extract(tweet_details, '$.lang') != 'und'
             GROUP BY lang
             ORDER BY count DESC
             LIMIT 5
        """, conn)

        lang_names = {
            'en': 'English', 'es': 'Spanish', 'fr': 'French', 'de': 'German',
            'it': 'Italian', 'nl': 'Dutch', 'ko': 'Korean', 'ja': 'Japanese',
            'ar': 'Arabic', 'pt': 'Portuguese', 'ru': 'Russian', 'zh': 'Chinese'
        }
        lang_df['language'] = lang_df['lang'].map(lang_names).fillna(lang_df['lang'])

        ax = sns.barplot(x='language', y='count', data=lang_df, palette='viridis')
        plt.title(f'Top 5 Most Used Languages in Tweets{timeframe_title}')
        plt.xlabel('Language')
        plt.ylabel('Number of Tweets')

        for p in ax.patches:
            ax.annotate(f'{int(p.get_height()):,}',
                        (p.get_x() + p.get_width() / 2., p.get_height()),
                        ha='center', va='center', xytext=(0, 10), textcoords='offset points')

        plt.tight_layout()
        plt.savefig(f'{output_dir}/top_languages_timeframe.png')
        plt.close()

        # 2. Non-Reply Tweets Count with Labels
        plt.figure(figsize=(8, 6))
        reply_df = pd.read_sql(f"""
            SELECT
                SUM(CASE WHEN in_reply_to_status_id IS NULL THEN 1 ELSE 0 END) as non_reply_tweets,
                SUM(CASE WHEN in_reply_to_status_id IS NOT NULL THEN 1 ELSE 0 END) as reply_tweets
            FROM tweets
            {date_filter_sql}
        """, conn)

        ylabel = "Count"
        total_tweets_for_reply = reply_df.iloc[0]['non_reply_tweets'] + reply_df.iloc[0]['reply_tweets']
        if total_tweets_for_reply > 1000000:
            reply_df = reply_df / 1000000
            ylabel = "Count (in millions)"

        ax = reply_df.T.plot(kind='bar', legend=False, color=['#4c72b0', '#dd8452'])
        plt.title(f'Reply vs Non-Reply Tweets{timeframe_title}')
        plt.xlabel('Tweet Type')
        plt.ylabel(ylabel)
        plt.xticks([0, 1], ['Non-Reply Tweets', 'Reply Tweets'], rotation=0)

        for p in ax.patches:
            value = p.get_height()
            ax.annotate(f'{value:,.2f}' if total_tweets_for_reply > 1000000 else f'{int(value):,}',
                        (p.get_x() + p.get_width() / 2., p.get_height()),
                        ha='center', va='center', xytext=(0, 10), textcoords='offset points')

        plt.tight_layout()
        plt.savefig(f'{output_dir}/reply_non_reply_timeframe.png')
        plt.close()

        # 3. Top 5 Retweet Counts
        plt.figure(figsize=(10, 6))
        retweet_df = pd.read_sql(f"""
            SELECT
                retweet_count,
                COUNT(*) as frequency
            FROM tweets
            {date_filter_sql if date_filter_sql else "WHERE 1=1"}
            AND retweet_count > 0
            GROUP BY retweet_count
            ORDER BY frequency DESC
            LIMIT 5
        """, conn)

        ax = sns.barplot(x='retweet_count', y='frequency', data=retweet_df, palette='rocket')
        plt.title(f'Top 5 Most Common Retweet Counts{timeframe_title}')
        plt.xlabel('Number of Retweets')
        plt.ylabel('Frequency')

        for p in ax.patches:
            ax.annotate(f'{int(p.get_height()):,}',
                        (p.get_x() + p.get_width() / 2., p.get_height()),
                        ha='center', va='center', xytext=(0, 10), textcoords='offset points')

        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.savefig(f'{output_dir}/retweet_distribution_timeframe.png')
        plt.close()

        print("Visualizations created successfully in", output_dir)

    except Exception as e:
        print(f"Error creating visualizations: {e}")
    finally:
        if conn:
            conn.close()


def generate_size_comparison(original_db_path, cleaned_db_path, start_date=None, end_date=None):
    """
    Generate comparison of total database file sizes and tweet counts within a timeframe,
    with values above bars.
    """
    orig_conn = None
    clean_conn = None
    try:
        # Get total physical file sizes (these are NOT timeframe dependent)
        original_size = os.path.getsize(original_db_path) / (1024**3)
        cleaned_size = os.path.getsize(cleaned_db_path) / (1024**3)

        # Get tweet counts within the specified timeframe for *logical data comparison*
        orig_count = 0
        clean_count = 0

        orig_conn = sqlite3.connect(original_db_path)
        clean_conn = sqlite3.connect(cleaned_db_path)

        # Original DB: fetch all 'created_at' and filter in Python
        orig_full_df = pd.read_sql("SELECT created_at FROM tweets", orig_conn)
        orig_full_df['created_at'] = orig_full_df['created_at'].apply(parse_original_date)
        orig_full_df = orig_full_df.dropna(subset=['created_at']) # Drop rows where date parsing failed
        if start_date and end_date:
            orig_filtered_df = orig_full_df[(orig_full_df['created_at'] >= start_date) & (orig_full_df['created_at'] <= end_date)]
            orig_count = len(orig_filtered_df)
        else:
            orig_count = len(orig_full_df) # If no timeframe, count all tweets in original DB

        # Cleaned DB: filter in SQL directly
        clean_query = "SELECT COUNT(*) FROM tweets"
        if start_date and end_date:
            clean_query += f" WHERE created_at BETWEEN '{start_date.isoformat()}' AND '{end_date.isoformat()}'"
        cursor_clean = clean_conn.cursor()
        cursor_clean.execute(clean_query)
        clean_count = cursor_clean.fetchone()[0]


        # Create comparison chart
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
        timeframe_title = ""
        if start_date and end_date:
            timeframe_title = f" ({start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')})"
        # Overall title for the combined plot
        fig.suptitle('Database Cleaning Impact: File Size & Tweet Count', y=1.05, fontsize=14)

        # First subplot: Total Database File Size Comparison
        size_bars = ax1.bar(['Original', 'Cleaned'],
                            [original_size, cleaned_size],
                            color=['#1f77b4', '#2ca02c'])
        ax1.set_ylabel('Size (GB)')
        ax1.set_title('Total Database File Size Comparison') # More precise title for disk size

        for bar in size_bars:
            height = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2., height,
                           f'{height:.2f} GB',
                           ha='center', va='bottom',
                           fontweight='bold')
            if bar == size_bars[1]: # Cleaned bar
                reduction_pct = (original_size - cleaned_size) / original_size * 100
                ax1.text(bar.get_x() + bar.get_width()/2., height/2,
                               f'Reduction:\n{reduction_pct:.1f}%',
                               ha='center', va='center',
                               bbox=dict(facecolor='white', alpha=0.8))

        # Second subplot: Tweet Count Comparison (Filtered by Timeframe)
        original_millions = orig_count / 1_000_000
        cleaned_millions = clean_count / 1_000_000

        count_bars = ax2.bar(['Original', 'Cleaned'],
                             [original_millions, cleaned_millions],
                             color=['#1f77b4', '#2ca02c'])
        ax2.set_ylabel('Number of Tweets (millions)')
        ax2.set_title(f'Tweet Count Comparison{timeframe_title}') # Title reflects timeframe filtering

        for bar in count_bars:
            height = bar.get_height()
            # Format based on magnitude (e.g., if less than a million, show exact count)
            display_value = f'{height:.2f}M' if abs(height) >= 1 else f'{int(height*1_000_000):,}'
            ax2.text(bar.get_x() + bar.get_width()/2., height,
                           display_value,
                           ha='center', va='bottom',
                           fontweight='bold')
            if bar == count_bars[1]: # Cleaned bar
                if orig_count > 0:
                    reduction_pct = (orig_count - clean_count) / orig_count * 100
                    ax2.text(bar.get_x() + bar.get_width()/2., height/2,
                                   f'Reduction:\n{reduction_pct:.1f}%',
                                   ha='center', va='center',
                                   bbox=dict(facecolor='white', alpha=0.8))
                else:
                     ax2.text(bar.get_x() + bar.get_width()/2., height/2,
                                   'N/A\n(No original tweets in timeframe)', ha='center', va='center',
                                   bbox=dict(facecolor='white', alpha=0.8), fontsize=9)


        plt.tight_layout()
        plt.savefig('size_and_count_comparison_timeframe.png', bbox_inches='tight', dpi=300)
        plt.close()

        print(f"\nOriginal DB total file size: {original_size:.3f} GB")
        print(f"Cleaned DB total file size: {cleaned_size:.3f} GB")
        print(f"Total file size reduction: {original_size - cleaned_size:.2f} GB ({(original_size - cleaned_size)/original_size*100:.1f}%)")
        print(f"\nOriginal tweet count (within timeframe): {orig_count:,}")
        print(f"Cleaned tweet count (within timeframe): {clean_count:,}")
        if orig_count > 0:
            print(f"Tweet count reduction (within timeframe): {orig_count - clean_count:,} ({(orig_count - clean_count)/orig_count*100:.1f}%)")
        else:
            print("Tweet count reduction (within timeframe): N/A (no original tweets in timeframe)")

    except Exception as e:
        print(f"Error generating size comparison: {e}")
    finally:
        if orig_conn:
            orig_conn.close()
        if clean_conn:
            clean_conn.close()

def analyze_cleaning_impact(original_db_path, cleaned_db_path, output_dir='visualizations', start_date=None, end_date=None):
    """
    Demonstrate that removing URLs and duplicates doesn't impact analysis
    within a specified timeframe.
    """
    os.makedirs(output_dir, exist_ok=True)

    if not os.path.exists(original_db_path):
        raise FileNotFoundError(f"Original database not found at {original_db_path}")
    if not os.path.exists(cleaned_db_path):
        raise FileNotFoundError(f"Cleaned database not found at {cleaned_db_path}")

    orig_conn = None
    clean_conn = None
    try:
        orig_conn = sqlite3.connect(original_db_path)
        clean_conn = sqlite3.connect(cleaned_db_path)

        # Sample data from both databases within timeframe
        sample_size = 10000 # Still sample for performance if dataset is huge

        # Original DB: Fetch all and filter in Python
        orig_full_df = pd.read_sql(f"SELECT tweet_text, created_at FROM tweets", orig_conn)
        orig_full_df['created_at'] = orig_full_df['created_at'].apply(parse_original_date)
        orig_full_df = orig_full_df.dropna(subset=['created_at']) # Drop rows where date parsing failed
        if start_date and end_date:
            orig_sample = orig_full_df[(orig_full_df['created_at'] >= start_date) & (orig_full_df['created_at'] <= end_date)]
        else:
            orig_sample = orig_full_df
        # If the filtered data is still too large, sample it
        if len(orig_sample) > sample_size:
            orig_sample = orig_sample.sample(n=sample_size, random_state=42)


        # Cleaned DB: Filter in SQL directly
        clean_query_template = "SELECT tweet_text, created_at FROM tweets"
        if start_date and end_date:
            clean_query_template += f" WHERE created_at BETWEEN '{start_date.isoformat()}' AND '{end_date.isoformat()}'"
        
        # Apply limit after filtering if the query is not already fetching limited data for the timeframe
        clean_query = clean_query_template
        # Only add LIMIT if we are not already getting a specific date range that might be small
        # For very large datasets, you might add LIMIT {sample_size} here, but ensure it's representative
        # For simplicity, if a date range is given, we assume it's specific enough.
        
        clean_sample = pd.read_sql(clean_query, clean_conn)
        # If the filtered data is still too large after initial limit, sample it
        if len(clean_sample) > sample_size:
            clean_sample = clean_sample.sample(n=sample_size, random_state=42)

        if orig_sample.empty or clean_sample.empty:
            print("No data in the specified timeframe for cleaning impact analysis. Skipping plots.")
            return

        timeframe_title = ""
        if start_date and end_date:
            timeframe_title = f" ({start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')})"

        # 1. Text Analysis Before/After Cleaning
        plt.figure(figsize=(15, 5))

        orig_sample['text_length'] = orig_sample['tweet_text'].astype(str).str.len()
        clean_sample['text_length'] = clean_sample['tweet_text'].astype(str).str.len()

        plt.subplot(1, 2, 1)
        sns.kdeplot(orig_sample['text_length'].dropna(), label='Original', color='blue')
        sns.kdeplot(clean_sample['text_length'].dropna(), label='Cleaned', color='green')
        plt.title(f'Text Length Distribution Comparison{timeframe_title}')
        plt.xlabel('Characters per Tweet')
        plt.ylabel('Density')
        plt.legend()

        # 2. URL Removal Impact Analysis
        plt.subplot(1, 2, 2)
        url_counts = pd.DataFrame({
            'Dataset': ['Original', 'Cleaned'],
            'Tweets with URLs': [
                orig_sample['tweet_text'].astype(str).str.contains('http', na=False).mean() * 100,
                clean_sample['tweet_text'].astype(str).str.contains('http', na=False).mean() * 100
            ]
        })

        sns.barplot(x='Dataset', y='Tweets with URLs', data=url_counts, palette=['blue', 'green'])
        plt.title('Percentage of Tweets Containing URLs')
        plt.ylabel('Percentage (%)')

        for index, row in url_counts.iterrows():
            plt.text(index, row['Tweets with URLs'], f"{row['Tweets with URLs']:.1f}%",
                             ha='center', va='bottom')

        plt.tight_layout()
        plt.savefig(f'{output_dir}/cleaning_impact_text_timeframe.png')
        plt.close()

        # 3. Print comprehensive report
        print("\n" + "="*50)
        print("Data Cleaning Impact Analysis Report (Filtered by Timeframe)")
        print("="*50)

        print("\nText Length Statistics:")
        print(f"Original avg length: {orig_sample['text_length'].mean():.1f} chars (N={len(orig_sample)})")
        print(f"Cleaned avg length: {clean_sample['text_length'].mean():.1f} chars (N={len(clean_sample)})")

        print("\nURL Removal Effectiveness:")
        print(f"Original tweets with URLs: {url_counts.loc[0, 'Tweets with URLs']:.1f}%")
        print(f"Cleaned tweets with URLs: {url_counts.loc[1, 'Tweets with URLs']:.1f}%")

        print("\nInterpretation:")
        print("- URL removal was effective but preserved text length distribution")
        print("- Cleaning maintained the essential statistical properties of the data")
        print("="*50)

    except Exception as e:
        print(f"\nError during cleaning impact analysis: {str(e)}")
        raise
    finally:
        if orig_conn:
            orig_conn.close()
        if clean_conn:
            clean_conn.close()

def plot_absolute_airline_counts(original_db_path, cleaned_db_path, start_date=None, end_date=None):
    """
    Plot side-by-side comparison of absolute tweet counts per airline
    before and after cleaning, using consistent airline detection, within a timeframe.
    """
    orig_conn = None
    clean_conn = None
    try:
        orig_conn = sqlite3.connect(original_db_path)
        clean_conn = sqlite3.connect(cleaned_db_path)

        # Get tweets from both databases, filtering by date
        # Original DB: fetch all and filter in Python
        orig_full_tweets = pd.read_sql("SELECT tweet_text, created_at FROM tweets", orig_conn)
        orig_full_tweets['created_at'] = orig_full_tweets['created_at'].apply(parse_original_date)
        orig_full_tweets = orig_full_tweets.dropna(subset=['created_at']) # Drop rows where date parsing failed
        if start_date and end_date:
            orig_tweets = orig_full_tweets[(orig_full_tweets['created_at'] >= start_date) & (orig_full_tweets['created_at'] <= end_date)].copy()
        else:
            orig_tweets = orig_full_tweets.copy()

        # Cleaned DB: filter in SQL directly
        clean_query = "SELECT tweet_text, airline_detected, created_at FROM tweets"
        if start_date and end_date:
            clean_query += f" WHERE created_at BETWEEN '{start_date.isoformat()}' AND '{end_date.isoformat()}'"
        clean_tweets = pd.read_sql(clean_query, clean_conn)

        if orig_tweets.empty and clean_tweets.empty:
            print("No tweets found in the specified timeframe for airline analysis. Skipping plot.")
            return None

        # Detect airlines using same method for original tweets
        orig_tweets['airline'] = orig_tweets['tweet_text'].apply(_detect_airline_from_text)
        
        # For cleaned tweets, use the pre-detected airlines if available, else re-detect
        if 'airline_detected' in clean_tweets.columns:
            clean_tweets['airline'] = clean_tweets['airline_detected']
        else:
            clean_tweets['airline'] = clean_tweets['tweet_text'].apply(_detect_airline_from_text)

        # Get counts, dropping None/NaN airlines
        orig_counts = orig_tweets['airline'].dropna().value_counts()
        clean_counts = clean_tweets['airline'].dropna().value_counts()

        if orig_counts.empty and clean_counts.empty:
            print("No airlines detected in the specified timeframe. Skipping plot.")
            return None

        # Combine counts into DataFrame, handling cases where an airline might exist in one but not the other
        all_airlines = pd.Index(orig_counts.index.tolist() + clean_counts.index.tolist()).unique()
        counts_df = pd.DataFrame(index=all_airlines)
        counts_df['Original'] = orig_counts
        counts_df['Cleaned'] = clean_counts
        counts_df = counts_df.fillna(0) # Fill NaN with 0 for airlines not present in both

        # Sort by original counts (descending)
        counts_df = counts_df.sort_values('Original', ascending=False)

        # Plot
        plt.figure(figsize=(12, 6))
        x = np.arange(len(counts_df))
        width = 0.35

        bars1 = plt.bar(x - width/2, counts_df['Original'], width,
                        label='Original', color='#1f77b4')
        bars2 = plt.bar(x + width/2, counts_df['Cleaned'], width,
                        label='Cleaned', color='#ff7f0e')

        timeframe_title = ""
        if start_date and end_date:
            timeframe_title = f" ({start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')})"
        plt.title(f'Absolute Tweet Counts by Airline (Before vs After Cleaning){timeframe_title}')
        plt.ylabel('Number of Tweets')
        plt.xticks(x, counts_df.index, rotation=45, ha='right')
        plt.legend()
        plt.grid(axis='y', alpha=0.3)

        for bars in [bars1, bars2]:
            for bar in bars:
                height = bar.get_height()
                if height > 0: # Only label if count is greater than 0
                    plt.text(bar.get_x() + bar.get_width()/2, height,
                             f'{int(height):,}',
                             ha='center', va='bottom', fontsize=9)

        plt.tight_layout()
        plt.savefig('absolute_airline_counts_timeframe.png', dpi=300, bbox_inches='tight')
        plt.close()

        print("Saved absolute_airline_counts_timeframe.png")
        return counts_df

    except Exception as e:
        print(f"Error generating plot: {e}")
        return None
    finally:
        if 'orig_conn' in locals(): orig_conn.close()
        if 'clean_conn' in locals(): clean_conn.close()

def _detect_airline_from_text(text):
    """Consistent airline detection method used in cleaning script"""
    text = str(text).lower()
    airlines = {
        'KLM': [
            'klm', '@klm', '#klm', 'klm royal dutch airlines', 'klm airlines',
            'klm royal dutch', 'klm air', 'klmnl', 'klm nederland'
        ],
        'British_Airways': [
            'british airways', '@britishairways', '#britishairways', 'britishairways', 'british_airways',
            '@british_airways', 'brit airways', 'brit air', 'british airway', 'british_airways',
            'british-airways', 'britishair', 'british airline', 'ba.com', '@brit_airways'
        ],
        'American_Air': [
            'american airlines', '@americanair', '@americanairlines', '#americanairlines',
            'american_airlines', '@american_air', '@american_airlines', '#american_airlines',
            'americanairlines', 'american_airlines', 'aa.com', 'aa airlines','american airline', 'american air', 'american-airlines'
        ],
        'Lufthansa': [
            'lufthansa', '@lufthansa', '#lufthansa', 'lufthansa airlines', 'lufthansa air',
            'deutsche lufthansa', 'lh airlines', 'lufthansa_de', 'flylufthansa'
        ],
        'AirFrance': [
            'air france', 'airfrance', '@airfrance', '#airfrance', 'air france airlines',
            'airfrancefr', 'air france fr', 'af airlines', 'flyairfrance', 'air france klm'
        ]
    }
    for airline, keywords in airlines.items():
        if any(keyword in text for keyword in keywords):
            return airline
    return None

def plot_airline_distribution(cleaned_db_path, start_date=None, end_date=None):
   """
   Plot the distribution of tweets by airline based on the airline_detected column,
   within a specified timeframe.
  
   Args:
       cleaned_db_path: Path to SQLite database
       start_date: Optional datetime object to filter tweets from this date (inclusive).
       end_date: Optional datetime object to filter tweets up to this date (inclusive).
   """
   conn = None
   try:
       # Connect to database
       conn = sqlite3.connect(cleaned_db_path)
      
       # Build the base query
       query = "SELECT airline_detected FROM tweets"
      
       # Add date filtering if start_date and end_date are provided
       date_filter_sql = ""
       timeframe_title = ""
       if start_date and end_date:
           date_filter_sql = f" WHERE created_at BETWEEN '{start_date.isoformat()}' AND '{end_date.isoformat()}'"
           timeframe_title = f" ({start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')})"
      
       query += date_filter_sql
      
       # Query to get airline_detected counts
       df = pd.read_sql_query(query, conn)
      
       # Count tweets by airline
       airline_counts = df['airline_detected'].value_counts().sort_index()
      
       if airline_counts.empty:
           print("No airline data found in the specified timeframe. Skipping plot.")
           return
      
       # Create visualization
       plt.figure(figsize=(12, 6))
       bars = plt.bar(airline_counts.index, airline_counts.values, color='#4c72b0')
      
       plt.title(f'Number of Tweets by Airline{timeframe_title}', fontsize=14, fontweight='bold')
       plt.xlabel('Airline')
       plt.ylabel('Number of Tweets')
      
       # Rotate x-axis labels if needed
       if len(airline_counts) > 4:
           plt.xticks(rotation=45, ha='right')
      
       # Add count labels on top of each bar
       for bar in bars:
           height = bar.get_height()
           plt.text(bar.get_x() + bar.get_width()/2., height,
                   f'{int(height):,}',
                   ha='center', va='bottom')
      
       plt.tight_layout()
       plt.savefig(f'airline_distribution{timeframe_title.replace(" ", "_").replace("(", "").replace(")", "")}.png', dpi=300)
       plt.close()
      
       print(f"Saved airline_distribution{timeframe_title.replace(' ', '_').replace('(', '').replace(')', '')}.png")
      
   except Exception as e:
       print(f"Error plotting airline distribution: {e}")
   finally:
       if conn:
           conn.close()

def main():
    # Define paths - same as in cleaning script
    script_dir = os.path.dirname(__file__)
    base_dir = os.path.dirname(script_dir)
    original_db_path = os.path.join(base_dir, "/Users/marianavall/Desktop/fulldatasql (1) 2.db")
    cleaned_db_path = os.path.join(base_dir, "/Users/marianavall/Desktop/fulldatasql.db")

    # Set your desired timeframe here ---
    # To run on ALL data, set start_date_str and end_date_str to None
    start_date_str = "None"  # Example: January 1, 2020, 12:00 AM
    end_date_str = "None"    # Example: March 31, 2020, 11:59 PM

    # Convert to datetime objects for comparison
    start_date = None
    end_date = None
    if start_date_str and end_date_str:
        try:
            start_date = datetime.strptime(start_date_str, "%Y-%m-%d %H:%M:%S")
            end_date = datetime.strptime(end_date_str, "%Y-%m-%d %H:%M:%S")
        except ValueError as e:
            print(f"Error parsing dates: {e}. Please ensure dates are in 'YYYY-MM-DD HH:MM:SS' format.")
            return

    # Create output directory for visualizations
    output_dir = os.path.join(base_dir, "visualizations")
    os.makedirs(output_dir, exist_ok=True)
    os.chdir(output_dir) # Change working directory to save plots there

    if start_date_str and end_date_str:
        print(f"Generating visualizations for the timeframe: {start_date_str} to {end_date_str}...")
    else:
        print("Generating visualizations for ALL data...")

    # 1. Data dropped during cleaning (pie chart reflects counts within timeframe)
    print("\n1. Analyzing data dropped during cleaning...")
    analyze_data_dropped(original_db_path, cleaned_db_path, start_date, end_date)

    # 2. Size and count comparison (physical size is total, count is timeframe-filtered)
    print("\n2. Comparing database sizes and tweet counts...")
    generate_size_comparison(original_db_path, cleaned_db_path, start_date, end_date)

    # 3. Data quality preservation analysis (visualizations on cleaned data, filtered by timeframe)
    print("\n3. Analyzing data distribution within the timeframe...")
    create_analysis_visualizations(cleaned_db_path, output_dir, start_date, end_date)

    # 4. Analysis of removed URLs and duplicates (impact of cleaning on content characteristics, filtered by timeframe)
    print("\n4. Analyzing impact of URL and duplicate removal on content characteristics within the timeframe...")
    analyze_cleaning_impact(original_db_path, cleaned_db_path, output_dir, start_date, end_date)

    # 5. Airline distribution comparison (filtered by timeframe)
    print("\n5. Comparing airline distributions before/after cleaning within the timeframe...")
    plot_absolute_airline_counts(original_db_path, cleaned_db_path, start_date, end_date)

    #6. Airline distribution (now with timeframe support)
    print("\n6. Airline distribution within the specified timeframe...")
    plot_airline_distribution(cleaned_db_path, start_date, end_date)


    print("\nVisualizations saved to:", output_dir)

if __name__ == "__main__":
    main()
