import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
import random
import os
from pathlib import Path
import seaborn as sns
import numpy as np 
from datetime import datetime
import matplotlib.colors as mcolors

#1. bar chart with length of converstaions as x-axis and sentiment in y-axis
#2. Group them by first tweet score, and then show a mean ditribution . so if the tweets was negative, then what score did it get at the second, third tweet
#3. Take 5 random tweets and make their distribution
#4. Heatmap with length of tweet, starting grade of the conversation, mean of other converstaions after the first one
#5. A graph that shows what type of sentiment airline usually send for all type of sentiment gardes out of the root tweet.
#6. Sentiment grade of the first tweets for every airline - statistics
#7. How many graphs starts with user_verified? - statistics
#8. How many people per every language ( if more Spanish people —> they should employ people who speak it)
#9. The conversations that start with user_verified (we can use gaussian filter and give a higher score since its not a robot)  and on y-axis - sentiment score and on another axis is response by airline
#10. How does responce time affect sentiment change?
#11. Statistics : average response time from airline through conversation

# Created directory for visualizations
VIS_DIR = "visualisations_3"
Path(VIS_DIR).mkdir(exist_ok=True)

def get_db_stats(db_path):
    stats = {
        'db_size_gb': os.path.getsize(db_path) / (1024**3),
        'tweet_count': 0,
        'columns': []
    }

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM tweets")
        stats['tweet_count'] = cursor.fetchone()[0]
        cursor.execute("PRAGMA table_info(tweets)")
        stats['columns'] = [col[1] for col in cursor.fetchall()]
    except Exception as e:
        print(f"Error getting database stats: {e}")
    finally:
        if conn:
            conn.close()

    return stats

def correct_airline_mappings(db_path):
    correct_mapping = {
        "56377143": "KLM",
        "124476322": "Lufthansa",
        "106062176": "AirFrance",
        "18332190": "British_Airways",
        "22536055": "American_Air"
    }

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        for user_id, correct_airline in correct_mapping.items():
            cursor.execute("""
                UPDATE tweets
                SET airline_detected = ?
                WHERE user_id = ? AND airline_detected IS NOT ?
            """, (correct_airline, user_id, correct_airline))
            print(f"Updated incorrect airline for user_id {user_id} → {correct_airline}")

        conn.commit()
        print("Finished correcting airline_detected values.")
    except Exception as e:
        print(f"Error correcting airline mappings: {e}")
    finally:
        if conn:
            conn.close()

#1. bar chart with length of converstaions as x-axis and sentiment in y-axis
def sentiment_vs_conversation_length(db_path):
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, sentiment
        FROM tweets
        WHERE conversation IS NOT NULL AND sentiment IS NOT NULL
    """, conn)
    conn.close()

    # Extract conversation metadata
    df["conv_id"] = df["conversation"].str.rsplit("_", n=1).str[0]
    df["depth"] = df["conversation"].str.extract(r'_(\d+)$').astype(int)

    # Calculate conversation length (depth + 1 to include root tweet)
    conv_stats = df.groupby("conv_id").agg(
        length=("depth", lambda x: x.max() + 1),
        avg_sentiment=("sentiment", "mean")
    ).reset_index()

    # filter for conversations with length 2-10
    conv_stats = conv_stats[conv_stats["length"].between(2, 10)]

    # Group by length and calculate statistics
    length_stats = conv_stats.groupby("length").agg(count=("length", "size"),mean_sentiment=("avg_sentiment", "mean")).reset_index()

    # Create complete range 2-10 to ensure all lengths appear
    complete_range = pd.DataFrame({'length': range(2, 11)})
    length_stats = complete_range.merge(length_stats, on='length', how='left')

    # Visualization
    plt.figure(figsize=(12, 6))
    
    # Plot bars - ensure all lengths 2-10 appear
    bars = plt.bar(length_stats["length"], length_stats["mean_sentiment"], color='skyblue', edgecolor='black')

    # Add count labels above bars (only for lengths with data)
    for bar, length in zip(bars, length_stats["length"]):
        row = length_stats[length_stats["length"] == length].iloc[0]
        if not pd.isna(row["count"]):
            height = bar.get_height()
            plt.text(bar.get_x() + bar.get_width()/2., height + 0.05,
                     f'n={int(row["count"])}', ha='center', va='bottom')
        else:
            # For lengths with no data, add "n=0" label at the base
            plt.text(bar.get_x() + bar.get_width()/2., 0.05,
                     'n=0', ha='center', va='bottom', color='red')

    # Add conversation length labels below x-axis
    for length in range(2, 11):  
        plt.text(length, -0.1, str(length), 
                ha='center', va='top', fontsize=10)

    plt.xlabel("Conversation Length (Number of Tweets)", labelpad=15)  
    plt.ylabel("Average Sentiment Score")
    plt.title("Average Sentiment by Conversation Length\n(Lengths 2-10)")
    plt.grid(axis='y', linestyle='--', alpha=0.7)
    plt.ylim(0, 4)
    plt.tight_layout()
    plt.savefig(f"{VIS_DIR}/1_sentiment_vs_conversation_length.png", dpi=300, bbox_inches='tight')
    plt.close()


#4. Heatmap with length of tweet, starting grade of the conversation, mean of other converstaions after the first one
def conversation_heatmap(db_path, min_length=2, max_length=8):
    """
    Generate a clean heatmap without values in cells, showing only color representation.
    Maintains the 0-4 sentiment scale from red (0) to green (4).
    """
    conn = sqlite3.connect(db_path)
    
    # Get conversation data
    query = """
        SELECT conversation, sentiment
        FROM tweets
        WHERE conversation IS NOT NULL AND sentiment IS NOT NULL
    """
    df = pd.read_sql_query(query, conn)
    conn.close()

    # Parse conversation format {split}_{conv_id}_{depth}
    df['parts'] = df['conversation'].str.split('_')
    df = df[df['parts'].str.len() == 3]  # Ensure proper format
    df['conv_id'] = df['parts'].str[0] + '_' + df['parts'].str[1]
    df['depth'] = df['parts'].str[2].astype(int)

    sentiment_labels = {
        0: "Very Negative",
        1: "Negative",
        2: "Neutral",
        3: "Positive",
        4: "Very Positive"
    }

    records = []
    for conv_id, group in df.groupby('conv_id'):
        length = len(group)
        if not (min_length <= length <= max_length):
            continue
            
        root = group[group['depth'] == 0]
        if root.empty:
            continue
            
        root_sent = root['sentiment'].iloc[0]
        replies = group[group['depth'] > 0]['sentiment']
        
        if len(replies) == 0:
            continue
            
        records.append({
            'conv_id': conv_id,
            'length': length,
            'root_sentiment': root_sent,
            'root_label': sentiment_labels.get(root_sent, 'Unknown'),
            'mean_reply': replies.mean()
        })

    if not records:
        print(f"No valid conversations with {min_length}-{max_length} tweets")
        return

    heat_df = pd.DataFrame(records)
    
    # Create pivot table with proper ordering
    pivot = heat_df.pivot_table(
        index='root_label',
        columns='length',
        values='mean_reply',
        aggfunc='mean'
    ).reindex([
        "Very Negative",
        "Negative",
        "Neutral",
        "Positive",
        "Very Positive"
    ])

    # Create clean heatmap without values
    plt.figure(figsize=(12, 6))
    
    # Custom red-to-green colormap
    cmap = sns.diverging_palette(10, 130, s=80, l=55, as_cmap=True)
    
    ax = sns.heatmap(
        pivot,
        annot=False,  # This removes all numbers from cells
        cmap=cmap,
        vmin=0,
        vmax=4,
        center=2,
        linewidths=0.5,
        linecolor='gray',
        cbar_kws={
            'label': 'Sentiment Scale (0-4)',
            'ticks': [0, 1, 2, 3, 4]
        }
    )
    
    # Customize colorbar labels
    cbar = ax.collections[0].colorbar
    cbar.set_ticklabels([
        "0: Very Negative",
        "1: Negative",
        "2: Neutral",
        "3: Positive",
        "4: Very Positive"
    ])
    
    plt.title(
        f"Reply Sentiment by Conversation Length ({min_length}-{max_length} tweets)\n"
        "Color represents mean reply sentiment",
        pad=20
    )
    plt.xlabel("Total Tweets in Conversation", labelpad=10)
    plt.ylabel("Root Tweet Sentiment", labelpad=10)
    plt.xticks(rotation=0)
    
    plt.tight_layout()
    
    output_path = f"{VIS_DIR}/conversation_heatmap_clean.png"
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"Heatmap saved to {output_path}")


#5. A graph that shows what type of sentiment airline usually send for all type of sentiment gardes out of the root tweet.
def airline_response_sentiment_stats(db_path):
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, airline_detected, user_verified, sentiment, 
               CASE WHEN airline_detected IS NOT NULL THEN 1 ELSE 0 END as is_airline
        FROM tweets
        WHERE conversation IS NOT NULL 
          AND sentiment IS NOT NULL
          AND airline_detected IS NOT NULL
    """, conn)
    conn.close()

    # Extract conversation ID and depth
    df["conv_id"] = df["conversation"].str.rsplit("_", n=1).str[0]
    df["depth"] = df["conversation"].str.extract(r'_(\d+)$').astype(int)

    # Grade sentiment (same as original)
    def grade_sentiment(score):
        if score == 0: return "Very Negative"
        elif score == 1: return "Negative"
        elif score == 2: return "Neutral"
        elif score == 3: return "Positive"
        else: return "Very Positive"  # score == 4

    df["sentiment_grade"] = df["sentiment"].apply(grade_sentiment)

    # Process conversations (same as original)
    records = []
    for conv_id, group in df.groupby("conv_id"):
        group = group.sort_values("depth")
        if group["depth"].min() != 0 or group["depth"].max() == 0:
            continue  
        airline_responses = group[(group["depth"] > 0) & (group["is_airline"] == 1)]
        if not airline_responses.empty:
            airline = airline_responses.iloc[0]["airline_detected"]
            for _, row in airline_responses.iterrows():
                records.append({
                    "airline": airline,
                    "sentiment_grade": row["sentiment_grade"]
                })

    # Generate statistics instead of plotting
    if not records:
        print("Warning: No airline response data found")
        return None

    stats_df = pd.DataFrame(records)
    
    # 1. Raw counts per airline/sentiment
    count_table = pd.crosstab(
        index=stats_df['airline'],
        columns=stats_df['sentiment_grade'],
        margins=True,
        margins_name="Total"
    )[["Very Negative", "Negative", "Neutral", "Positive", "Very Positive", "Total"]]
    
    # 2. Percentage breakdown per airline
    percent_table = count_table.div(count_table["Total"], axis=0).mul(100).round(1)
    percent_table = percent_table.drop("Total", axis=1)
    
    # Combine into a multi-level DataFrame for clean output
    result = pd.concat(
        {
            'Counts': count_table,
            'Percentages (%)': percent_table
        },
        axis=1
    )
    
    # Sort by total responses (descending)
    result = result.sort_values(('Counts', 'Total'), ascending=False)
    
    # Print formatted output
    print("="*50)
    print("AIRLINE RESPONSE SENTIMENT STATISTICS")
    print("="*50)
    print(f"Total Responses Analyzed: {len(records):,}")
    print("\nBreakdown by Airline:\n")
    
    # Print each airline's stats
    for airline in result.index:
        print(f"\n{airline.upper()}")
        print("-"*len(airline))
        
        # Extract counts and percentages for this airline
        counts = result.loc[airline, 'Counts']
        percents = result.loc[airline, 'Percentages (%)']
        
        for sentiment in ["Very Negative", "Negative", "Neutral", "Positive", "Very Positive"]:
            print(f"{sentiment:<15}: {counts[sentiment]:>4} responses ({percents[sentiment]:>5.1f}%)")
        
        print(f"{'TOTAL':<15}: {counts['Total']:>4} responses")

    # Return the full stats DataFrame for further analysis
    return result

#6. Sentiment grade of the first tweets for every airline - statistics
def first_tweet_sentiment_stats_by_airline(db_path):
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT airline_detected as airline, sentiment
        FROM tweets
        WHERE conversation LIKE '%_0' AND sentiment IS NOT NULL
          AND airline_detected IS NOT NULL
    """, conn)
    conn.close()

    # Grade sentiment based on 0-4 scale
    def grade_sentiment(score):
        if score == 0:
            return "Very Negative"
        elif score == 1:
            return "Negative"
        elif score == 2:
            return "Neutral"
        elif score == 3:
            return "Positive"
        else:  # score == 4
            return "Very Positive"

    df["sentiment_grade"] = df["sentiment"].apply(grade_sentiment)

    # Calculate statistics per airline
    stats = df.groupby('airline')['sentiment'].agg(['mean', 'median', 'std', 'count'])
    
    # Print statistics to console
    print("\nSentiment statistics for first tweets by airline:")
    print(stats.to_string(float_format="%.2f"))
    
    print("- Saved sentiment statistics for first tweets by airline")

#8. How many people per every language ( if more Spanish people —> they should employ people who speak it)
def customer_language_distribution(db_path):
    try:
        conn = sqlite3.connect(db_path)
        

        df = pd.read_sql_query("""
            SELECT DISTINCT user_id, lang
            FROM tweets
            WHERE lang IS NOT NULL
              AND lang != 'und'
        """, conn)
        conn.close()

        if len(df) == 0:
            print("Warning: No language data found in database")
            return
        
        # Count unique customers per language
        lang_counts = df['lang'].value_counts().nlargest(5)

        if len(lang_counts) == 0:
            print("Warning: No languages meet the frequency threshold")
            return

        language_names = {
            'en': 'English',
            'nl': 'Dutch',
            'fr': 'French',
            'de': 'German',
            'es': 'Spanish',
        }

        lang_counts.index = lang_counts.index.map(lambda x: language_names.get(x, x))

        # Create vertical bar plot (x-axis = languages, y-axis = count)
        plt.figure(figsize=(10, 6))
        bars = plt.bar(lang_counts.index, lang_counts.values, color='skyblue', edgecolor='black')

        plt.title("Top 5 Languages Used by Unique Customers")
        plt.xlabel("Language Code")
        plt.ylabel("Number of Unique Customers")

        # Add count labels on top of each bar
        for bar in bars:
            height = bar.get_height()
            plt.text(bar.get_x() + bar.get_width()/2, height + 2,
                     str(int(height)), ha='center', va='bottom')

        plt.tight_layout()
        plt.savefig(f"{VIS_DIR}/8_customers_per_language.png", dpi=300, bbox_inches='tight')
        plt.close()

    except Exception as e:
        print(f"Error generating language distribution: {str(e)}")



def main():
    db_path = r"fulldatasql.db"

    print("Database statistics:")
    print(get_db_stats(db_path))

    print("\nCorrecting airline mappings...")
    correct_airline_mappings(db_path)

    print("\nGenerating visualizations...")


    sentiment_vs_conversation_length(db_path)
    print("- Saved sentiment vs conversation length plot")

    conversation_heatmap(db_path)
    print("- Saved heatmap of sentiment after first tweet")

    airline_response_sentiment_stats(db_path)
    print("- Saved airline sentiment response graph by root tweet sentiment")

    first_tweet_sentiment_stats_by_airline(db_path)
    print("- Saved sentiment grade stats of root tweets per airline")

    customer_language_distribution(db_path)
    print("- Saved customer language distribution chart")

    print(f"\nAll visualizations saved to '{VIS_DIR}' folder")

if __name__ == "__main__":
    main()


