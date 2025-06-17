
# visualization_script.py
import re
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
import numpy as np
import sqlite3
import os

def get_db_stats(db_path):
    """Get basic statistics about the database"""
    stats = {
        'db_size_gb': os.path.getsize(db_path) / (1024**3),
        'tweet_count': 0,
        'columns': []
    }

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Tweet count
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


def analyze_data_dropped(original_db_path, cleaned_db_path):
    """Analyze how much data was dropped during cleaning"""
    try:
        # Connect to both databases
        orig_conn = sqlite3.connect(original_db_path)
        clean_conn = sqlite3.connect(cleaned_db_path)

        # Get counts
        orig_count = pd.read_sql("SELECT COUNT(*) as count FROM tweets", orig_conn).iloc[0]['count']
        clean_count = pd.read_sql("SELECT COUNT(*) as count FROM tweets", clean_conn).iloc[0]['count']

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
        plt.title('Percentage of Tweets Kept vs Dropped During Cleaning')
        plt.tight_layout()
        plt.savefig('cleaning_pie_chart.png')
        plt.close()

        print(f"Original tweet count: {orig_count:,}")
        print(f"Cleaned tweet count: {clean_count:,}")
        print(f"Dropped tweets: {dropped_count:,} ({dropped_pct:.1f}%)")

    except Exception as e:
        print(f"Error analyzing data drop: {e}")
    finally:
        if orig_conn:
            orig_conn.close()
        if clean_conn:
            clean_conn.close()

def create_analysis_visualizations(db_path, output_dir='visualizations'):
    """
    Create visualizations for tweet analysis including:
    - Top 5 languages bar chart (with count labels)
    - Non-reply tweets count (with count labels)
    - Top 5 retweet counts

    Args:
        db_path: Path to SQLite database
        output_dir: Directory to save visualizations
    """
    # Create output directory if it doesn't exist
    import os
    os.makedirs(output_dir, exist_ok=True)
    conn = sqlite3.connect(db_path)

    try:
        # 1. Top 5 Languages Bar Chart with Count Labels
        plt.figure(figsize=(10, 6))
        lang_df = pd.read_sql("""
             SELECT
                json_extract(tweet_details, '$.lang') AS lang,
                COUNT(*) as count
            FROM tweets
            WHERE json_extract(tweet_details, '$.lang') IS NOT NULL
                AND json_extract(tweet_details, '$.lang') != 'und'
            GROUP BY lang
            ORDER BY count DESC
            LIMIT 5
        """, conn)

        # Map language codes to full names
        lang_names = {
            'en': 'English',
            'es': 'Spanish',
            'fr': 'French',
            'de': 'German',
            'it': 'Italian',
            'nl': 'Dutch',
            'ko': 'Korean'
        }
        lang_df['language'] = lang_df['lang'].map(lang_names).fillna(lang_df['lang'])

        ax = sns.barplot(x='language', y='count', data=lang_df, palette='viridis')
        plt.title('Top 5 Most Used Languages in Tweets')
        plt.xlabel('Language')
        plt.ylabel('Number of Tweets')

        # Add count labels on top of each bar
        for p in ax.patches:
            ax.annotate(f'{int(p.get_height()):,}',
                        (p.get_x() + p.get_width() / 2., p.get_height()),
                        ha='center', va='center',
                        xytext=(0, 10),
                        textcoords='offset points')

        #plt.xticks(rotation=45)
        plt.tight_layout()
        plt.savefig(f'{output_dir}/top_languages.png')
        plt.close()

        # 2. Non-Reply Tweets Count with Labels
        plt.figure(figsize=(8, 6))
        reply_df = pd.read_sql("""
            SELECT
                SUM(CASE WHEN in_reply_to_status_id IS NULL THEN 1 ELSE 0 END) as non_reply_tweets,
                SUM(CASE WHEN in_reply_to_status_id IS NOT NULL THEN 1 ELSE 0 END) as reply_tweets
            FROM tweets
        """, conn)

        # Convert to millions if counts are large
        if reply_df.iloc[0]['non_reply_tweets'] > 1000000:
            reply_df = reply_df / 1000000
            ylabel = "Count (in millions)"
        else:
            ylabel = "Count"

        ax = reply_df.T.plot(kind='bar', legend=False, color=['#4c72b0', '#dd8452'])
        plt.title('Reply vs Non-Reply Tweets')
        plt.xlabel('Tweet Type')
        plt.ylabel(ylabel)
        plt.xticks([0, 1], ['Non-Reply Tweets', 'Reply Tweets'], rotation=0)

        plt.tight_layout()
        plt.savefig(f'{output_dir}/reply_non_reply.png')
        plt.close()

        # 3. Top 5 Retweet Counts
        plt.figure(figsize=(10, 6))
        retweet_df = pd.read_sql("""
            SELECT
                retweet_count,
                COUNT(*) as frequency
            FROM tweets
            WHERE retweet_count > 0
            GROUP BY retweet_count
            ORDER BY frequency DESC
            LIMIT 5
        """, conn)

        ax = sns.barplot(x='retweet_count', y='frequency', data=retweet_df, palette='rocket')
        plt.title('Top 5 Most Common Retweet Counts')
        plt.xlabel('Number of Retweets')
        plt.ylabel('Frequency')


        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.savefig(f'{output_dir}/retweet_distribution.png')
        plt.close()

        print("Visualizations created successfully in", output_dir)

    except Exception as e:
        print(f"Error creating visualizations: {e}")
    finally:
        conn.close()


def generate_size_comparison(original_db_path, cleaned_db_path):
    """Generate comparison of database sizes with values above bars"""
    try:
        original_size = os.path.getsize(original_db_path) / (1024**3)
        cleaned_size = os.path.getsize(cleaned_db_path) / (1024**3)

        # Get tweet counts
        orig_stats = get_db_stats(original_db_path)
        clean_stats = get_db_stats(cleaned_db_path)

        # Create comparison chart
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
        fig.suptitle('Database Cleaning Impact Comparison', y=1.05, fontsize=14)

        # Size comparison
        size_bars = ax1.bar(['Original', 'Cleaned'],
                          [original_size, cleaned_size],
                          color=['#1f77b4', '#2ca02c'])
        ax1.set_ylabel('Size (GB)')
        ax1.set_title('Database Size Comparison')

        # Add size values above bars
        for bar in size_bars:
            height = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2., height,
                   f'{height:.2f} GB',
                   ha='center', va='bottom',
                   fontweight='bold')

            # Add reduction percentage for cleaned bar
            if bar.get_label() == 'Cleaned':
                reduction_pct = (original_size - cleaned_size) / original_size * 100
                ax1.text(bar.get_x() + bar.get_width()/2., height/2,
                       f'Reduction:\n{reduction_pct:.1f}%',
                       ha='center', va='center',
                       bbox=dict(facecolor='white', alpha=0.8))

        # Tweet count comparison
        original_millions = orig_stats['tweet_count'] / 1_000_000
        cleaned_millions = clean_stats['tweet_count'] / 1_000_000

        count_bars = ax2.bar(['Original', 'Cleaned'],
                           [original_millions, cleaned_millions],
                           color=['#1f77b4', '#2ca02c'])
        ax2.set_ylabel('Number of Tweets (millions)')
        ax2.set_title('Tweet Count Comparison')

        # Add count values above bars
        for bar in count_bars:
            height = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2., height,
                   f'{height:.2f}M',
                   ha='center', va='bottom',
                   fontweight='bold')

            # Add reduction percentage for cleaned bar
            if bar.get_label() == 'Cleaned':
                reduction_pct = (orig_stats['tweet_count'] - clean_stats['tweet_count']) / orig_stats['tweet_count'] * 100
                ax2.text(bar.get_x() + bar.get_width()/2., height/2,
                       f'Reduction:\n{reduction_pct:.1f}%',
                       ha='center', va='center',
                       bbox=dict(facecolor='white', alpha=0.8))

        plt.tight_layout()
        plt.savefig('size_comparison_with_values.png', bbox_inches='tight', dpi=300)
        plt.close()

        print(f"\nOriginal DB size: {original_size:.3f} GB")
        print(f"Cleaned DB size: {cleaned_size:.3f} GB")
        print(f"Size reduction: {original_size - cleaned_size:.2f} GB ({(original_size - cleaned_size)/original_size*100:.1f}%)")
        print(f"\nOriginal tweet count: {orig_stats['tweet_count']:,}")
        print(f"Cleaned tweet count: {clean_stats['tweet_count']:,}")
        print(f"Tweet reduction: {orig_stats['tweet_count'] - clean_stats['tweet_count']:,} ({(orig_stats['tweet_count'] - clean_stats['tweet_count'])/orig_stats['tweet_count']*100:.1f}%)")

    except Exception as e:
        print(f"Error generating size comparison: {e}")


def analyze_cleaning_impact(original_db_path, cleaned_db_path, output_dir='visualizations'):
    """
    Demonstrate that removing URLs and duplicates doesn't impact analysis
    Args:
        original_db_path: Path to original uncleaned database
        cleaned_db_path: Path to cleaned database
        output_dir: Directory to save visualizations
    """

    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)

    # Verify database paths exist
    if not os.path.exists(original_db_path):
        raise FileNotFoundError(f"Original database not found at {original_db_path}")
    if not os.path.exists(cleaned_db_path):
        raise FileNotFoundError(f"Cleaned database not found at {cleaned_db_path}")

    try:
        orig_conn = sqlite3.connect(original_db_path)
        clean_conn = sqlite3.connect(cleaned_db_path)

        # Sample data from both databases (10,000 tweets each)
        sample_size = 10000
        orig_sample = pd.read_sql(f"SELECT * FROM tweets LIMIT {sample_size}", orig_conn)
        clean_sample = pd.read_sql(f"SELECT * FROM tweets LIMIT {sample_size}", clean_conn)

        # 1. Text Analysis Before/After Cleaning
        plt.figure(figsize=(15, 5))

        # Calculate text lengths
        orig_sample['text_length'] = orig_sample['tweet_text'].str.len()
        clean_sample['text_length'] = clean_sample['tweet_text'].str.len()

        # Plot distribution comparison
        plt.subplot(1, 2, 1)
        sns.kdeplot(orig_sample['text_length'].dropna(), label='Original', color='blue')
        sns.kdeplot(clean_sample['text_length'].dropna(), label='Cleaned', color='green')
        plt.title('Text Length Distribution Comparison')
        plt.xlabel('Characters per Tweet')
        plt.ylabel('Density')
        plt.legend()


        # 2. URL Removal Impact Analysis
        plt.subplot(1, 2, 2)
        url_counts = pd.DataFrame({
            'Dataset': ['Original', 'Cleaned'],
            'Tweets with URLs': [
                orig_sample['tweet_text'].str.contains('http').mean() * 100,
                clean_sample['tweet_text'].str.contains('http').mean() * 100
            ]
        })

        sns.barplot(x='Dataset', y='Tweets with URLs', data=url_counts, palette=['blue', 'green'])
        plt.title('Percentage of Tweets Containing URLs')
        plt.ylabel('Percentage (%)')

        # Add value labels on bars
        for index, row in url_counts.iterrows():
            plt.text(index, row['Tweets with URLs'], f"{row['Tweets with URLs']:.1f}%",
                    ha='center', va='bottom')

        plt.tight_layout()
        plt.savefig(f'{output_dir}/cleaning_impact_text.png')
        plt.close()

        # 3. Print comprehensive report
        print("\n" + "="*50)
        print("Data Cleaning Impact Analysis Report")
        print("="*50)

        print("\nText Length Statistics:")
        print(f"Original avg length: {orig_sample['text_length'].mean():.1f} chars")
        print(f"Cleaned avg length: {clean_sample['text_length'].mean():.1f} chars")

        print("\nURL Removal Effectiveness:")
        print(f"Original tweets with URLs: {url_counts.loc[0, 'Tweets with URLs']:.1f}%")
        print(f"Cleaned tweets with URLs: {url_counts.loc[1, 'Tweets with URLs']:.1f}%")

        print("\nInterpretation:")
        print("- URL removal was effective but preserved text length distribution")
        print("- Cleaning maintained the essential statistical properties of the data")
        print("="*50)

    except Exception as e:
        print(f"\nError during cleaning impact analysis: {str(e)}")
        raise  # Re-raise the exception after logging it
    finally:
        if 'orig_conn' in locals():
            orig_conn.close()
        if 'clean_conn' in locals():
            clean_conn.close()

def plot_absolute_airline_counts(original_db_path, cleaned_db_path):
    """
    Plot side-by-side comparison of absolute tweet counts per airline
    before and after cleaning, using consistent airline detection.
    """
    try:
        orig_conn = sqlite3.connect(original_db_path)
        clean_conn = sqlite3.connect(cleaned_db_path)

        # Get tweets from both databases
        orig_tweets = pd.read_sql("SELECT tweet_text FROM tweets", orig_conn)
        clean_tweets = pd.read_sql("SELECT tweet_text, airline_detected FROM tweets", clean_conn)

        # Detect airlines using same method for original tweets
        orig_tweets['airline'] = orig_tweets['tweet_text'].apply(_detect_airline_from_text)

        # For cleaned tweets, use the pre-detected airlines if available
        if 'airline_detected' in clean_tweets.columns:
            clean_tweets['airline'] = clean_tweets['airline_detected']
        else:
            clean_tweets['airline'] = clean_tweets['tweet_text'].apply(_detect_airline_from_text)

        # Get counts
        orig_counts = orig_tweets['airline'].value_counts()
        clean_counts = clean_tweets['airline'].value_counts()

        # Combine counts into DataFrame
        counts_df = pd.DataFrame({
            'Original': orig_counts,
            'Cleaned': clean_counts
        }).fillna(0)

        # Sort by original counts (descending)
        counts_df = counts_df.sort_values('Original', ascending=False)

        # Plot
        plt.figure(figsize=(12, 6))
        x = np.arange(len(counts_df))
        width = 0.35

        # Create bars
        bars1 = plt.bar(x - width/2, counts_df['Original'], width,
                       label='Original', color='#1f77b4')
        bars2 = plt.bar(x + width/2, counts_df['Cleaned'], width,
                       label='Cleaned', color='#ff7f0e')

        plt.title('Absolute Tweet Counts by Airline (Before vs After Cleaning)')
        plt.ylabel('Number of Tweets')
        plt.xticks(x, counts_df.index, rotation=45, ha='right')
        plt.legend()
        plt.grid(axis='y', alpha=0.3)

        # Add exact counts on bars
        for bars in [bars1, bars2]:
            for bar in bars:
                height = bar.get_height()
                plt.text(bar.get_x() + bar.get_width()/2, height,
                        f'{int(height):,}',
                        ha='center', va='bottom', fontsize=9)

        plt.tight_layout()
        plt.savefig('absolute_airline_counts.png', dpi=300, bbox_inches='tight')
        plt.close()

        print("Saved absolute_airline_counts.png")
        return counts_df

    except Exception as e:
        print(f"Error generating plot: {e}")
        return None
    finally:
        if 'orig_conn' in locals(): orig_conn.close()
        if 'clean_conn' in locals(): clean_conn.close()
        
def create_airline_tweet_distribution(cleaned_db_path, output_dir='visualizations'):
    """
    Detect airlines from tweet text and create distribution plot.
    Args:
        db_path: Path to SQLite database.
        output_dir: Directory to save plots.
    """
    os.makedirs(output_dir, exist_ok=True)

    # Connect to database
    try:
        conn = sqlite3.connect(cleaned_db_path)
        tweets_df = pd.read_sql("SELECT tweet_text, airline_detected FROM tweets", conn)

        # Use existing detection or apply detection logic
        if 'airline_detected' in tweets_df.columns and tweets_df['airline_detected'].notnull().any():
            tweets_df['airline'] = tweets_df['airline_detected']
        else:
            tweets_df['airline'] = tweets_df['tweet_text'].apply(_detect_airline_from_text)

        airline_counts = tweets_df['airline'].value_counts().sort_index()

        #Plotting
        plt.figure(figsize=(12, 6))
        plt.bar(airline_counts.index, airline_counts.values)
        plt.title('Number of Tweets by Airline', fontsize=14, fontweight='bold')
        plt.xlabel('Airline')
        plt.ylabel('Number of Tweets')
        plt.tight_layout()
        plt.savefig(os.path.join(output_dir, 'tweets_by_airline.png'))
        plt.close()

        print("Saved tweets_by_airline.png")
    except Exception as e:
        print(f"Error creating airline tweet distribution: {e}")
    finally:
        if 'conn' in locals():
            conn.close()

def create_tweet_day_distribution(cleaned_db_path, output_dir='visualizations'):
    """
    Create a line plot showing the number of tweets per day of the year.
    Args:
        db_path: Path to SQLite database.
        output_dir: Directory to save plot.
    """
    os.makedirs(output_dir, exist_ok=True)
    
    # Connect to database
    try:
        conn = sqlite3.connect(cleaned_db_path)
        df_dates = pd.read_sql_query("SELECT created_at FROM tweets", conn)
        df_dates['created_at'] = pd.to_datetime(df_dates['created_at'], errors='coerce')
        df_dates = df_dates.dropna(subset=['created_at'])
        df_dates['day_of_year'] = df_dates['created_at'].dt.dayofyear

        tweet_counts = df_dates['day_of_year'].value_counts().sort_index()

        #Plotting
        plt.figure(figsize=(12, 6))
        plt.plot(tweet_counts.index, tweet_counts.values)
        plt.title('Number of Tweets by Day of Year', weight = 'bold')
        plt.xlabel('Day of the year')
        plt.ylabel('Number of Tweets')
        plt.tight_layout()
        plt.savefig(os.path.join(output_dir, 'tweets_by_day.png'))
        plt.close()

        print("Saved tweets_by_day.png")
    except Exception as e:
        print(f"Error creating tweet day distribution: {e}")
    finally:
        if 'conn' in locals():
            conn.close()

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

def main():
    # Define paths - same as in cleaning script
    script_dir = os.path.dirname(__file__)
    base_dir = os.path.dirname(script_dir)
    original_db_path = os.path.join(base_dir, "fulldatasql_old9m.db")
    #cleaned_db_path = os.path.abspath(os.path.join(base_dir, "..", "JBG030-GROUP32", "fulldatasql.db"))
    #original_db_path = os.path.abspath(os.path.join(base_dir, "..", "JBG030-GROUP32", "fulldatasql_old9m.db"))
    cleaned_db_path = os.path.join(base_dir, "fulldatasql.db")

    # Create output directory for visualizations
    output_dir = os.path.join(base_dir, "visualizations")
    os.makedirs(output_dir, exist_ok=True)
    os.chdir(output_dir)

    print("Generating visualizations...")

    # 1. Data dropped during cleaning
    print("\n1. Analyzing data dropped during cleaning...")
    #analyze_data_dropped(original_db_path, cleaned_db_path)

    # 2. Size and count comparison
    print("\n2. Comparing database sizes and tweet counts...")
    #generate_size_comparison(original_db_path, cleaned_db_path)

    # 3. Data quality preservation analysis
    print("\n3. Analyzing data distribution")
    #create_analysis_visualizations(cleaned_db_path, output_dir)

    #4. Analysis of removed URLs and duplicates
    print("\n4.Removing URLs and duplicates that does not impact the future analysis")
    #analyze_cleaning_impact(original_db_path, cleaned_db_path, output_dir)

    # 5. Airline distribution comparison
    print("\n5. Comparing airline distributions before/after cleaning...")
    #plot_absolute_airline_counts(original_db_path, cleaned_db_path)
    
    # 6. Airline detection on cleaned data
    print("\n6. Generating airline tweet distribution from cleaned data")
    create_airline_tweet_distribution(cleaned_db_path, output_dir)

    # 7. Tweets by day of year
    print("\n7. Generating tweet distribution by day")
    create_tweet_day_distribution(cleaned_db_path, output_dir)


    print("\nVisualizations saved to:", output_dir)

if __name__ == "__main__":
    main()