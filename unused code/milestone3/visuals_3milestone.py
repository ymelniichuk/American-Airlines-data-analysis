import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
import random
import os
import seaborn as sns
import numpy as np
import statistics


def user_verification_stats(db_path, output_dir):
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
    plt.savefig(os.path.join(output_dir, "user_verification_stats.png"))
    plt.close()

    # Print raw values
    print("Tweet count by user_verified (whole dataset):")
    print(whole_counts)
    print("Conversation starters by user_verified:")
    print(root_counts)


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




def verified_vs_sentiment_plot(db_path,output_dir):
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

    plt.savefig(os.path.join(output_dir, "verified_vs_sentiment_plot.png"))
    plt.close()

def response_time_verified_unverified_users(db_path, output_dir):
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

    plt.savefig(os.path.join(output_dir, "response_time_verified_unverified_users.png"))
    plt.close()
    
xlsx_path = r"C:\Users\20243874\Desktop\JBG030-group32\cleaned_fixed.xlsx"


def efficiency_of_model(xlsx_path, output_dir):
    if not os.path.isfile(xlsx_path):
        raise FileNotFoundError(f"Could not find {xlsx_path}")

    # Load Excel file
    df = pd.read_excel(xlsx_path)

    # ---- 1. Split into bot and human sentiment subsets ----
    bot_df = df[df.index < 100].copy()
    bot_df = bot_df[bot_df["sentiment_for_bot"].notnull()]
    bot_df["selected_sentiment"] = bot_df["sentiment_for_bot"].astype(int)

    human_df = df[df.index >= 100].copy()
    human_df["selected_sentiment"] = human_df["sentiment"].astype(int)

    # ---- 2. Combine for comparison ----
    combined_df = pd.concat([bot_df, human_df], ignore_index=True)
    combined_df["ground_truth"] = combined_df["sentiment"].astype(int)

    # ---- 3. Plotting ----
    bot_counts = bot_df["selected_sentiment"].value_counts().sort_index()
    human_counts = human_df["selected_sentiment"].value_counts().sort_index()

    all_grades = sorted(set(bot_counts.index).union(human_counts.index))
    bot_vals = [bot_counts.get(g, 0) for g in all_grades]
    human_vals = [human_counts.get(g, 0) for g in all_grades]

    bar_width = 0.35
    x = np.arange(len(all_grades))

    plt.figure(figsize=(10, 6))
    plt.bar(x - bar_width/2, human_vals, width=bar_width, label="Twitter Team Sentiment")
    plt.bar(x + bar_width/2, bot_vals, width=bar_width, label="Bot Sentiment")
    plt.xlabel("Sentiment Grade")
    plt.ylabel("Number of Tweets")
    plt.title("Sentiment Distribution (Twitter Team vs Bot)", weight = 'bold')
    plt.xticks(x, all_grades)
    plt.legend()
    plt.grid(axis="y", linestyle="--", alpha=0.7)
    plt.tight_layout()

    plt.savefig(os.path.join(output_dir, "efficiency_of_model.png"))
    plt.close()
    # ---- 4. Statistics ----
    total = len(combined_df)
    exact_matches = (combined_df["selected_sentiment"] == combined_df["ground_truth"]).sum()
    accuracy = exact_matches / total * 100
    mismatches = total - exact_matches
    over = (combined_df["selected_sentiment"] > combined_df["ground_truth"]).sum()
    under = (combined_df["selected_sentiment"] < combined_df["ground_truth"]).sum()

    print("Sentiment Prediction Stats")
    print(f"Total tweets considered: {total}")
    print(f"Exact matches: {exact_matches} ({accuracy:.2f}%)")
    print(f"Mismatches: {mismatches} ({100 - accuracy:.2f}%)")
    print(f"  - Bot over-estimates: {over}")
    print(f"  - Bot under-estimates: {under}")
    
    
def main():
    db_path = 'fulldatasql.db'
    xlsx_path = 'cleaned_fixed.xlsx'
    output_dir = 'visualizations_3'
    os.makedirs(output_dir, exist_ok=True)

    print("Generating visualizations...")

    # Run plotting
    user_verification_stats(db_path, output_dir)
    response_time_statistics(db_path)
    response_time_statistics_american(db_path)
    verified_vs_sentiment_plot(db_path, output_dir)
    response_time_verified_unverified_users(db_path, output_dir)
    efficiency_of_model(xlsx_path, output_dir)

    print(f"Visualizations saved in '{output_dir}'")


if __name__ == "__main__":
    main()
