#code for visualizations not used on poster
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
import statistics


VIS_DIR = os.path.join("past visuals", "past png visuals", "visualizations_3")
Path(VIS_DIR).mkdir(parents=True, exist_ok=True)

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
    conv_stats = df.groupby("conv_id").agg(length=("depth", lambda x: x.max() + 1),avg_sentiment=("sentiment", "mean")).reset_index()

    # filter for conversations with length 2-10
    conv_stats = conv_stats[conv_stats["length"].between(2, 10)]

    # Group by length and calculate statistics
    length_stats = conv_stats.groupby("length").agg(count=("length", "size"),mean_sentiment=("avg_sentiment", "mean")).reset_index()

    # Create complete range 2-10 to ensure all lengths appear
    complete_range = pd.DataFrame({'length': range(2, 11)})
    length_stats = complete_range.merge(length_stats, on='length', how='left')

    # Visualization
    plt.figure(figsize=(12, 6))
    bars = plt.bar(length_stats["length"], length_stats["mean_sentiment"], color='skyblue', edgecolor='black')

    # Add count labels above bars (only for lengths with data)
    for bar, length in zip(bars, length_stats["length"]):
        row = length_stats[length_stats["length"] == length].iloc[0]
        if not pd.isna(row["count"]):
            height = bar.get_height()
            plt.text(bar.get_x() + bar.get_width()/2., height + 0.05,
                     f'n={int(row["count"])}', ha='center', va='bottom')

    # Add conversation length labels below x-axis
    for length in range(2, 11):  
        plt.text(length, -0.1, str(length), 
                ha='center', va='top', fontsize=10)

    plt.xlabel("Conversation Length (Number of Tweets)", labelpad=15)  
    plt.ylabel("Average Sentiment Score")
    plt.title("Average Sentiment by Conversation Length\n(Lengths 2-10)")
    plt.grid(axis='y', linestyle='--', alpha=0.7)
    plt.ylim(0, 4)
    plt.savefig(f"{VIS_DIR}/1_sentiment_vs_conversation_length.png", dpi=300, bbox_inches='tight')
    plt.close()

#2. Heatmap with length of tweet, starting grade of the conversation, mean of other converstaions after the first one
def conversation_heatmap(db_path, min_length=2, max_length=8):
    """
    Generate a clean heatmap without values in cells, showing only color representation.
    Maintains the 0-4 sentiment scale from red (0) to green (4).
    """
    conn = sqlite3.connect(db_path)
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
    for conv_id, group in df.groupby('conv_id'): #group tweets and keeps tweets from min to max length
        length = len(group)
        if not (min_length <= length <= max_length):
            continue
            
        root = group[group['depth'] == 0]
        if root.empty:
            continue
            
        root_sent = root['sentiment'].iloc[0] #sentiment score of root tweets
        replies = group[group['depth'] > 0]['sentiment']
        
        if len(replies) == 0:
            continue
            
        records.append({
            'conv_id': conv_id,
            'length': length,
            'root_sentiment': root_sent,
            'root_label': sentiment_labels.get(root_sent, 'Unknown'),
            'mean_reply': replies.mean()
        }) # records for each valid conversation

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
    cmap = sns.diverging_palette(10, 130, s=80, l=55, as_cmap=True)
    
    ax = sns.heatmap(
        pivot,
        annot=False,  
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
    output_path = f"{VIS_DIR}/2_conversation_heatmap_clean.png"
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"Heatmap saved to {output_path}")

#3. A graph that shows what type of sentiment airline usually send for all type of sentiment gardes out of the root tweet.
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
        if score == 0: 
            return "Very Negative"
        elif score == 1: 
            return "Negative"
        elif score == 2: 
            return "Neutral"
        elif score == 3: 
            return "Positive"
        else: 
            return "Very Positive"  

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
    percent_table = count_table.div(count_table["Total"], axis=0).mul(100).round(1) #divides each count by total count and multiplies by 100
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

#4. Sentiment grade of the first tweets for every airline - statistics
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
        else:  
            return "Very Positive"

    df["sentiment_grade"] = df["sentiment"].apply(grade_sentiment)

    # Calculate statistics per airline
    stats = df.groupby('airline')['sentiment'].agg(['mean', 'median', 'std', 'count'])
    print("\nSentiment statistics for first tweets by airline:")
    print(stats.to_string(float_format="%.2f"))
    print("- Saved sentiment statistics for first tweets by airline")
    
#5. Bar chart for user verification status for conversations and whole dataset.
def user_verification_stats(db_path):
    ''' Plot the number of verified users vs unverified for whole dataset and for conversations only'''
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, user_verified
        FROM tweets
        WHERE user_verified IS NOT NULL
    """, conn)
    conn.close()

    # For whole dataset
    whole_counts = df['user_verified'].value_counts().sort_index()
    whole_counts.index = ['Unverified', 'Verified']

    # For conversations(check if root tweets is from verified user)
    df['depth'] = df['conversation'].str.extract(r'_(\d+)$').astype(float)
    root_tweets = df[df['depth'] == 0]
    root_counts = root_tweets['user_verified'].value_counts().sort_index()
    root_counts.index = ['Unverified', 'Verified']

    # Plot
    fig, ax = plt.subplots(1, 2, figsize=(12, 5))

    ax[0].bar(whole_counts.index, whole_counts.values, color=['gray', 'steelblue'])
    ax[0].set_title('Tweets by Verification (Whole Dataset)', weight='bold')
    ax[0].set_ylabel('Number of Tweets')
    for i, value in enumerate(whole_counts.values):
        ax[0].text(i, value + 5, str(value), ha='center', fontweight='bold')

    ax[1].bar(root_counts.index, root_counts.values, color=['gray', 'steelblue'])
    ax[1].set_title('Conversations by Verified vs Unverified', weight='bold')
    ax[1].set_ylabel('Number of Conversations')
    for i, value in enumerate(root_counts.values):
        ax[1].text(i, value + 5, str(value), ha='center', fontweight='bold')

    plt.tight_layout()
    plt.savefig(f"{VIS_DIR}/5_user_verification_stats.png", dpi=300, bbox_inches='tight')
    plt.close()

    # Print raw values
    print("Tweet count by user_verified (whole dataset):")
    print(whole_counts)
    print("Conversation starters by user_verified:")
    print(root_counts)

#6. How many people per every language ( if more Spanish people —> they should employ people who speak it)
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

        plt.savefig(f"{VIS_DIR}/6__customers_per_language.png", dpi=300, bbox_inches='tight')
        plt.close()

    except Exception as e:
        print(f"Error generating language distribution: {str(e)}")
    
#7. Box plot compares distributions of sentiment scores between verified and unverified users.
def verified_vs_sentiment_plot(db_path):
    '''Plot the distribution of sentiment scores in airline replies based on whether the conversation was initiated by a verified or unverified user.
    Specifically, this function analyzes conversations where:
    - A verified or unverified user starts the conversation (depth = 0)
    - The airline replies as the second message (depth = 1)'''
    
    # Load tweets
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, created_at, sentiment, user_verified, user_id
        FROM tweets
        WHERE conversation IS NOT NULL AND sentiment IS NOT NULL
    """, conn)
    conn.close()

    # Extract depth
    df['depth'] = df['conversation'].str.extract(r'_(\d+)$').astype(int)
    df['conv_base'] = df['conversation'].str.extract(r'^(.+)_\d+$')

    # Sort and filter to only conversations starting with user tweet
    df = df.sort_values(['conv_base', 'depth', 'created_at'])

    # Pick only depth 0 (user) and 1 (reply)
    df = df[df['depth'].isin([0, 1])]

    # Group and pivot to get user_verified and sentiment of reply
    replies = []
    for _, group in df.groupby('conv_base'):
        group = group.reset_index(drop=True)
        if len(group) >= 2 and group.loc[0, 'depth'] == 0 and group.loc[1, 'depth'] == 1:
            replies.append({
                'user_verified': group.loc[0, 'user_verified'],
                'sentiment_reply': group.loc[1, 'sentiment']
            })

    result_df = pd.DataFrame(replies)

    #Plotting
    plt.figure(figsize=(8, 6))
    sns.boxplot(data=result_df, x='user_verified', y='sentiment_reply')
    plt.title("Airline Sentiment by User Verification Status", weight='bold')
    plt.xlabel("User Verified (0 = No, 1 = Yes)")
    plt.ylabel("Sentiment of Airline Reply")
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(f"{VIS_DIR}/7_verified_vs_sentiment_plot.png", dpi=300, bbox_inches='tight')
    plt.close()
    
#8. Statistics for response time for from user and airlines for all airlines
def response_time_statistics(db_path):
    '''Statistics for response time from user and airlines for all airlines(AmericanAir is included )'''
    # Load data with additional useful columns
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, created_at, user_id, tweet_text
        FROM tweets
        WHERE conversation IS NOT NULL
    """, conn)
    conn.close()

    # Convert datetime and extract depth
    df['created_at'] = pd.to_datetime(df['created_at']).dt.tz_localize(None)
    df['depth'] = df['conversation'].str.extract(r'_(\d+)$').astype(int)
    
    # Extract base conversation ID (without depth)
    df['conv_base'] = df['conversation'].str.extract(r'^(.+)_\d+$')
    
    # Sort properly by conversation and time
    df = df.sort_values(['conv_base', 'created_at'])
    
    user_to_airline_deltas = []
    airline_to_user_deltas = []

    for conv_id, group in df.groupby('conv_base'):
        tweets = group.sort_values(['depth', 'created_at']).reset_index(drop=True)
        
        if len(tweets) < 2:
            continue
            
        # Debug print for first few conversations
        if len(airline_to_user_deltas) + len(user_to_airline_deltas) < 5:
            print(f"\nExamining conversation {conv_id}:")
            print(tweets[['created_at', 'depth', 'user_id']])
        
        for i in range(len(tweets)-1):
            current = tweets.iloc[i]
            next_ = tweets.iloc[i+1]
            
            # Only compare consecutive depths (0->1, 1->2, etc.)
            if next_['depth'] != current['depth'] + 1:
                continue
                
            delta = round((next_['created_at'] - current['created_at']).total_seconds() / 60)
            
            # Reply from user to airline
            if current['depth'] % 2 == 1 and next_['depth'] % 2 == 0:
                if delta >= 0:
                    user_to_airline_deltas.append(delta)
                    if len(user_to_airline_deltas) <= 5:
                        print(f"User -> Airline response: {delta:.2f} mins (depth {current['depth']}->{next_['depth']})")
            
            # Reply from airline to user
            elif current['depth'] % 2 == 0 and next_['depth'] % 2 == 1:
                if delta >= 0:
                    airline_to_user_deltas.append(delta)
                    if len(airline_to_user_deltas) <= 5:
                        print(f"Airline -> User response: {delta:.2f} mins (depth {current['depth']}->{next_['depth']})")

    # Results
    print(f"\nFinal Results:")
    print(f"Total conversations analyzed: {len(df['conv_base'].unique())}")
    print(f"User -> Airline responses: {len(user_to_airline_deltas)}")
    print(f"Airline -> User responses: {len(airline_to_user_deltas)}")
    
    if airline_to_user_deltas:
        avg = sum(airline_to_user_deltas)/len(airline_to_user_deltas)
        rounded_airline_to_user = [round(x) for x in airline_to_user_deltas]
        median_airline_to_user = np.median(rounded_airline_to_user)
        try:
            mode_airline_to_user = statistics.mode(rounded_airline_to_user)
        except statistics.StatisticsError:
            mode_airline_to_user = "No unique mode"
        print(f"Median Airline -> User response: {median_airline_to_user:.2f} mins")
        print(f"Avg Airline -> User response: {avg:.2f} mins (from {len(airline_to_user_deltas)} samples)")
        print(f"Mode Airline -> User response: {mode_airline_to_user}")
    
    if user_to_airline_deltas:
        avg = sum(user_to_airline_deltas)/len(user_to_airline_deltas)
        rounded_user_to_airline = [round(x) for x in user_to_airline_deltas]
        median_user_to_airline = np.median(rounded_user_to_airline)
        try:
            mode_user_to_airline = statistics.mode(rounded_user_to_airline)
        except statistics.StatisticsError:
            mode_user_to_airline = "No unique mode"
        print(f"Median User -> Airline response: {median_user_to_airline:.2f} mins")
        print(f"Avg User -> Airline response: {avg:.2f} mins (from {len(user_to_airline_deltas)} samples)")
        print(f"Mode User -> Airline response: {mode_user_to_airline}")
        
#9. Statistics for response time for from user and airlines for American Airline
def response_time_statistics_american(db_path):
    '''Statistics for response time from user and airlines for AmericanAir only'''
    # Load data with additional useful columns
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, created_at, user_id, tweet_text, airline_detected
        FROM tweets
        WHERE conversation IS NOT NULL AND airline_detected = 'American_Air'
    """, conn)
    conn.close()

    # Convert datetime and extract depth
    df['created_at'] = pd.to_datetime(df['created_at']).dt.tz_localize(None)
    df['depth'] = df['conversation'].str.extract(r'_(\d+)$').astype(int)
    
    # Extract base conversation ID (without depth)
    df['conv_base'] = df['conversation'].str.extract(r'^(.+)_\d+$')
    
    # Sort properly by conversation and time
    df = df.sort_values(['conv_base', 'created_at'])
    
    user_to_airline_deltas = []
    airline_to_user_deltas = []

    for conv_id, group in df.groupby('conv_base'):
        tweets = group.sort_values(['depth', 'created_at']).reset_index(drop=True)
        
        if len(tweets) < 2:
            continue
            
        # Debug print for first few conversations
        if len(airline_to_user_deltas) + len(user_to_airline_deltas) < 5:
            print(f"\nExamining conversation {conv_id}:")
            print(tweets[['created_at', 'depth', 'user_id']])
        
        for i in range(len(tweets)-1):
            current = tweets.iloc[i]
            next_ = tweets.iloc[i+1]
            
            # Only compare consecutive depths (0 -> 1, 1 -> 2, etc.)
            if next_['depth'] != current['depth'] + 1:
                continue
            
            
            delta = round((next_['created_at'] - current['created_at']).total_seconds() / 60) 
            
            # Reply from user to airline
            if current['depth'] % 2 == 1 and next_['depth'] % 2 == 0:
                if delta >= 0:
                    user_to_airline_deltas.append(delta)
                    if len(user_to_airline_deltas) <= 5:
                        print(f"User -> Airline response: {delta:.2f} mins (depth {current['depth']}->{next_['depth']})")
            
            # Reply from airline to user
            elif current['depth'] % 2 == 0 and next_['depth'] % 2 == 1:
                if delta >= 0:
                    airline_to_user_deltas.append(delta)
                    if len(airline_to_user_deltas) <= 5:
                        print(f"Airline -> User response: {delta:.2f} mins (depth {current['depth']}->{next_['depth']})")

    # Results
    print(f"\nFinal Results for AmericanAir:")
    print(f"Total conversations analyzed: {len(df['conv_base'].unique())}")
    print(f"User -> Airline responses: {len(user_to_airline_deltas)}")
    print(f"Airline -> User responses: {len(airline_to_user_deltas)}")
    
    if airline_to_user_deltas:
        avg = sum(airline_to_user_deltas)/len(airline_to_user_deltas)
        rounded_airline_to_user = [round(x) for x in airline_to_user_deltas]
        median_airline_to_user = np.median(rounded_airline_to_user)
        try:
            mode_airline_to_user = statistics.mode(rounded_airline_to_user)
        except statistics.StatisticsError:
            mode_airline_to_user = "No unique mode"
        print(f"Median Airline -> User response: {median_airline_to_user:.2f} mins")
        print(f"Avg Airline -> User response: {avg:.2f} mins (from {len(airline_to_user_deltas)} samples)")
        print(f"Mode Airline -> User response: {mode_airline_to_user}")
    
    if user_to_airline_deltas:
        avg = sum(user_to_airline_deltas)/len(user_to_airline_deltas)
        rounded_user_to_airline = [round(x) for x in user_to_airline_deltas]
        median_user_to_airline = np.median(rounded_user_to_airline)
        try:
            mode_user_to_airline = statistics.mode(rounded_user_to_airline)
        except statistics.StatisticsError:
            mode_user_to_airline = "No unique mode"
        print(f"Median User -> Airline response: {median_user_to_airline:.2f} mins")
        print(f"Avg User -> Airline response: {avg:.2f} mins (from {len(user_to_airline_deltas)} samples)")
        print(f"Mode User ->Airline response: {mode_user_to_airline}")
        
# 10. Bar chart comparing the average response time to verified vs. unverified users for American Air
def response_time_verified_unverified_users(db_path):
    ''' Generate a bar chart comparing the average response time of an American Air to verified and unverified users. The plot illustrates how long, on average, the airline takes to reply to users based on their verification status.'''
    # Load tweets
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, created_at, user_verified
        FROM tweets
        WHERE airline_detected = 'American_Air' AND conversation IS NOT NULL AND created_at IS NOT NULL AND user_verified IS NOT NULL
    """, conn)
    conn.close()

    # Convert datetime and extract depth
    df['created_at'] = pd.to_datetime(df['created_at']).dt.tz_localize(None)
    df['depth'] = df['conversation'].str.extract(r'_(\d+)$').astype(int)
    df['conv_base'] = df['conversation'].str.extract(r'^(.+)_\d+$')

    # Sort by conversation and time
    df = df.sort_values(['conv_base', 'depth', 'created_at'])

    # Collect response times for airline replies to users
    response_data = []

    for conv_id, group in df.groupby('conv_base'):
        tweets = group.reset_index(drop=True)

        for i in range(len(tweets) - 1):
            current = tweets.iloc[i]
            next_ = tweets.iloc[i + 1]

            # Airline reply to user 
            if current['depth'] % 2 == 0 and next_['depth'] == current['depth'] + 1:
                delta = (next_['created_at'] - current['created_at']).total_seconds() / 60
                if delta >= 0:
                    response_data.append({
                        'user_verified': current['user_verified'],
                        'response_time': round(delta)
                    })

    # Convert to DataFrame
    response_df = pd.DataFrame(response_data)

    # Group by verified/unverified and compute mean
    mean_times = response_df.groupby('user_verified')['response_time'].mean().reset_index()
    meaan_time = response_df['response_time'].mean()
    print(meaan_time)

    # Plot
    plt.figure(figsize=(7, 5))
    plt.bar(mean_times['user_verified'].astype(str), mean_times['response_time'], color=['gray', 'skyblue'])
    plt.title("Mean Airline Response Time\n(Verified vs Unverified Users)", weight='bold')
    plt.xlabel("User Verified (0 = No, 1 = Yes)")
    plt.ylabel("Mean Response Time (minutes)")
    plt.grid(axis='y')
    plt.tight_layout()
    plt.savefig(f"{VIS_DIR}/10_response_time_verified_unverified_users.png", dpi=300, bbox_inches='tight')
    plt.close()
    


def main():
    script_dir = os.path.dirname(__file__)
    base_dir = os.path.dirname(script_dir)
    db_path = os.path.join(base_dir, "JBG030-GROUP32", "fulldatasql.db")
    

    print("Database statistics:")
    print(get_db_stats(db_path))

    print("\nGenerating visualizations...")

    sentiment_vs_conversation_length(db_path)
    print("- Saved sentiment vs conversation length plot")

    conversation_heatmap(db_path)
    print("- Saved heatmap of sentiment after first tweet")

    airline_response_sentiment_stats(db_path)
    print("- Saved airline sentiment response graph by root tweet sentiment")

    first_tweet_sentiment_stats_by_airline(db_path)
    print("- Saved sentiment grade stats of root tweets per airline")
    
    user_verification_stats(db_path)
    print("- Saved statistics and graph for verified and unverified user in whole dataset and in conversations")
    
    customer_language_distribution(db_path)
    print("- Saved customer language distribution chart")
    
    verified_vs_sentiment_plot(db_path)
    print('- Saved sentiment for verified vs unverified users')
    
    response_time_statistics_american(db_path)
    print('- Saved statistics for response time for AmericanAir ')
    
    response_time_verified_unverified_users(db_path)
    print('- Saved statistics for response time for all airlines ')

    print(f"\nAll visualizations saved to '{VIS_DIR}' folder")
    

if __name__ == "__main__":
    main()
    



