import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
import random
import os
from pathlib import Path
import seaborn as sns
import numpy as np 
from datetime import datetime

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
def conversation_heatmap(db_path):
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, sentiment
        FROM tweets
        WHERE conversation IS NOT NULL AND sentiment IS NOT NULL
    """, conn)
    conn.close()

    # Extract conversation ID and depth
    df["conv_id"] = df["conversation"].str.rsplit("_", n=1).str[0]
    df["depth"] = df["conversation"].str.extract(r'_(\d+)$').astype(int)

    sentiment_labels = {
        0: "Very Negative",
        1: "Negative",
        2: "Neutral",
        3: "Positive",
        4: "Very Positive"
    }

    records = []
    for conv_id, group in df.groupby("conv_id"):
        group = group.sort_values("depth")
        length = group["depth"].max() + 1
        if length < 2 or length > 8:
            continue  

        root = group[group["depth"] == 0]
        if root.empty:
            continue

        start_sent = root["sentiment"].iloc[0]
        post_sent_mean = group[group["depth"] > 0]["sentiment"].mean()
        records.append({
            "conv_id": conv_id,
            "length": length,
            "start_label": sentiment_labels.get(start_sent, "Unknown"),
            "post_mean_sentiment": post_sent_mean
        })

    heat_df = pd.DataFrame(records)

    # Create pivot table
    pivot = heat_df.pivot_table(index="start_label", columns="length",
                                values="post_mean_sentiment", aggfunc="mean")

    # Ensure rows are in sentiment scale order
    ordered_labels = ["Very Negative", "Negative", "Neutral", "Positive", "Very Positive"]
    pivot = pivot.reindex(ordered_labels)

    # Plot heatmap
    plt.figure(figsize=(12, 6))
    sns.heatmap(pivot, annot=True, fmt=".2f", cmap="coolwarm", center=2,
                linewidths=0.5, linecolor='gray', cbar_kws={"label": "Mean Sentiment After Root Tweet"})

    plt.title("Mean Sentiment After Root Tweet by Starting Sentiment and Conversation Length")
    plt.xlabel("Conversation Length")
    plt.ylabel("Starting Sentiment Label")
    plt.tight_layout()
    plt.savefig(f"{VIS_DIR}/4_heatmap_sentiment_conversation.png", dpi=300, bbox_inches='tight')
    plt.close()


#5. A graph that shows what type of sentiment airline usually send for all type of sentiment gardes out of the root tweet.
def airline_response_sentiment_by_grade(db_path):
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

    graph_df = pd.DataFrame(records)
    
    # Define consistent order for sentiment grades
    grade_order = ["Very Negative", "Negative", "Neutral", "Positive", "Very Positive"]
    
    # Create pivot table for counts
    pivot_df = graph_df.groupby(['airline', 'sentiment_grade']).size().unstack().fillna(0)
    
    # Reorder columns according to sentiment scale
    pivot_df = pivot_df[grade_order]
    
    # Get airlines in order of total response count
    airlines_ordered = pivot_df.sum(axis=1).sort_values(ascending=False).index
    
    
    plt.figure(figsize=(12, 6))
    
    # Plot stacked bars with airlines on x-axis
    pivot_df.loc[airlines_ordered].plot(kind='bar', stacked=True, 
                                      color=['#ff6b6b', '#ffb6b6', '#ced4da', '#b6e3ff', '#6bb5ff'],
                                      edgecolor='black', width=0.8)
    
    plt.title("Airline Response Sentiment Distribution")
    plt.xlabel("Airline")
    plt.ylabel("Number of Responses")
    plt.legend(title="Sentiment Grade", bbox_to_anchor=(1.05, 1), loc='upper left')
    plt.xticks(rotation=45)
    plt.grid(axis='y', linestyle='--', alpha=0.7)
    
    # spacing adjustments 
    max_total = pivot_df.loc[airlines_ordered].sum(axis=1).max()  # Get highest bar value
    plt.ylim(0, max_total * 1.15)  # Add 15% padding above tallest bar
    
    # Add total count labels with adjusted positioning
    for i, total in enumerate(pivot_df.loc[airlines_ordered].sum(axis=1)):
        plt.text(
            i,                              # x-position (bar center)
            total + (0.03 * max_total),     # y-position (3% of max height above bar)
            str(int(total)), 
            ha='center', 
            va='bottom',                    # Align text properly
            fontsize=10                     # Optional: Adjust font size
        )
    
    plt.tight_layout()
    plt.savefig(f"{VIS_DIR}/5_airline_response_sentiment_stacked.png", 
                dpi=300, bbox_inches='tight')
    plt.close()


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

    airline_response_sentiment_by_grade(db_path)
    print("- Saved airline sentiment response graph by root tweet sentiment")

    first_tweet_sentiment_stats_by_airline(db_path)
    print("- Saved sentiment grade stats of root tweets per airline")

    customer_language_distribution(db_path)
    print("- Saved customer language distribution chart")

    print(f"\nAll visualizations saved to '{VIS_DIR}' folder")

if __name__ == "__main__":
    main()


