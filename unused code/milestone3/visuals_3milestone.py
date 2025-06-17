import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
import random
import os
import seaborn as sns
import numpy as np
import statistics


db_path = "fulldatasql.db"
xlsx_path = "cleaned_fixed.xlsx"

def sentiment_score_for_conv(db_path):
    ''' Plot 5 conversations with sentimnet score on y-axis and conversation length on x-axis'''
    # Load data
    
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, created_at, sentiment
        FROM tweets
        WHERE conversation IS NOT NULL AND sentiment IS NOT NULL
    """, conn)
    conn.close()

    # Create conv_id 
    df["conv_id"] = df["conversation"].str.rsplit("_", n=1).str[0]
    df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce")
    df = df.dropna(subset=["created_at", "sentiment"])

    # Choose 5 random conversations
    valid_convs = (
        df[df["conv_id"].str.startswith("2_")]
        .groupby("conv_id")
        .filter(lambda x: len(x) >= 4)
        .groupby("conv_id")
        .size()
        .index.tolist()
    )

    # Sample from valid conversation IDs
    sampled_ids = random.sample(valid_convs, min(5, len(valid_convs)))
    

    plt.figure(figsize=(12, 7))

    # Plot each conversation
    for conv_id in sampled_ids:
        sub_df = df[df["conv_id"] == conv_id].copy()
        sub_df["depth"] = sub_df["conversation"].str.extract(r'_(\d+)$').astype(int)
        sub_df = sub_df.sort_values("depth")
        plt.plot(sub_df["depth"], sub_df["sentiment"], marker='o', label=conv_id)

    plt.xlabel("Depth in Conversation")
    plt.ylabel("Sentiment Score")
    plt.title("Sentiment Trajectories in 5 Random Conversations")
    plt.legend(title="Conversation ID")
    plt.grid(True)
    plt.tight_layout()
    plt.show()
    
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

    # Plot 1: Whole dataset
    ax[0].bar(whole_counts.index, whole_counts.values, color=['gray', 'steelblue'])
    ax[0].set_title('Tweets by Verification (Whole Dataset)', weight='bold')
    ax[0].set_ylabel('Number of Tweets')
    for i, value in enumerate(whole_counts.values):
        ax[0].text(i, value + 5, str(value), ha='center', fontweight='bold')

    # Plot 2: Root tweets (conversations)
    ax[1].bar(root_counts.index, root_counts.values, color=['gray', 'steelblue'])
    ax[1].set_title('Conversations by Verified vs Unverified', weight='bold')
    ax[1].set_ylabel('Number of Conversations')
    for i, value in enumerate(root_counts.values):
        ax[1].text(i, value + 5, str(value), ha='center', fontweight='bold')

    plt.tight_layout()
    plt.show()

    # Print raw values
    print("Tweet count by user_verified (whole dataset):")
    print(whole_counts)
    print("Conversation starters by user_verified:")
    print(root_counts)

def response_time_vs_sentiment_change(db_path): 
    ''' Plot how the time taken by the airline to respond to a user's message affects the sentiment of the user's next reply.'''
    # Load data
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, created_at, sentiment, user_id, airline_detected
        FROM tweets
        WHERE conversation IS NOT NULL AND sentiment IS NOT NULL AND airline_detected IS NOT NULL
    """, conn)
    conn.close()

    # Preprocessing
    df = df[df['conversation'].str.startswith('2_')]
    df['depth'] = df['conversation'].str.extract(r'_(\d+)$').astype(int)
    df['created_at'] = pd.to_datetime(df['created_at']).dt.tz_localize(None)
    df = df.sort_values(['conversation', 'created_at'])
    df['user_id'] = df['user_id'].astype(str)

    records = []

    for conv_id, group in df.groupby('conversation'):
        group = group.sort_values('depth').reset_index(drop=True)
        for i in range(2, len(group), 2):  # every user tweet after the first pair
            user_tweet = group.iloc[i]
            airline_reply = group.iloc[i-1]
            original_user_tweet = group.iloc[i-2]

            if airline_reply['depth'] % 2 == 1:
                delta = (airline_reply['created_at'] - original_user_tweet['created_at']).total_seconds() / 60
                if 'american' in airline_reply['airline_detected'].lower():
                    airline_group = "American Air"
                else:
                    airline_group = "Other"
                records.append({
                    'response_time': delta,
                    'user_sentiment': user_tweet['sentiment'],
                    'airline_group': airline_group
                })

    # Create DataFrame
    plot_df = pd.DataFrame(records)

    # Time bins with 240 min (6 hours) difference
    plot_df['time_bin'] = (plot_df['response_time'] // 240) * 240

    # Group by binned time and airline group
    grouped = plot_df.groupby(['time_bin', 'airline_group'], as_index=False)['user_sentiment'].mean()


    # Plot
    plt.figure(figsize=(12, 6))
    sns.lineplot(data=grouped, x='time_bin', y='user_sentiment',hue='airline_group', style='airline_group', markers=True)
    plt.title("How Airline Response Time Affects User's Next Sentiment", weight='bold')
    plt.xlabel("Response Time to Previous Tweet (minutes)")
    plt.ylabel("Average Sentiment of User's Next Tweet")
    plt.legend(title="Airline")
    plt.xlim(0,10000)
    plt.grid(True)
    plt.tight_layout()
    plt.show()



    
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




def sentiment_after_first_tweet(db_path): 
    '''Plot the distribution of sentiment scores across different conversation lengths for AmericanAir and four other airlines: KLM, Lufthansa, British Airways, and Air France.'''
    # Load data from the SQLite database
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, created_at, sentiment, airline_detected
        FROM tweets
        WHERE conversation IS NOT NULL AND sentiment IS NOT NULL AND airline_detected IS NOT NULL
    """, conn)
    conn.close()

    # Parse datetime and filter relevant conversations
    df['created_at'] = pd.to_datetime(df['created_at'])
    df = df[df['conversation'].str.startswith('2_')]
    df = df.sort_values(['conversation', 'created_at'])

    # Assign position to each tweet in conversation
    df['position'] = df.groupby('conversation').cumcount()

    # Classify airline group
    df['airline_group'] = df['airline_detected'].apply(
        lambda x: 'American Air' if x == 'American_Air' else 'Other'
    )

    # Get initial sentiment and airline group for each conversation
    first = df[df['position'] == 0][['conversation', 'sentiment', 'airline_group']]
    first = first.rename(columns={'sentiment': 'initial_sentiment', 'airline_group': 'initial_airline_group'})

    # Merge into main dataframe
    df = df.merge(first, on='conversation')


    # Group to get average sentiment over position
    grouped = df.groupby(['initial_sentiment', 'initial_airline_group', 'position'])['sentiment'].mean().reset_index()

    # Prepare plots
    unique_sentiments = sorted(grouped['initial_sentiment'].unique())
    n = len(unique_sentiments)
    fig, axs = plt.subplots(n, 1, figsize=(8, 3 * n), sharex=True)

    if n == 1:
        axs = [axs]

    for i, sentiment in enumerate(unique_sentiments):
        ax = axs[i]
        data = grouped[grouped['initial_sentiment'] == sentiment]

        # Plot American Air
        aa = data[data['initial_airline_group'] == 'American Air']
        ax.plot(aa['position'], aa['sentiment'], marker='o', label='American Air', linewidth=2)

        # Plot Other Airlines( except American)
        other = data[data['initial_airline_group'] == 'Other']
        ax.plot(other['position'], other['sentiment'], marker='s', linestyle='--', label='Other Airlines', linewidth=2)

        ax.set_title(f'Initial Sentiment = {sentiment}', fontweight='bold')
        ax.set_ylabel('Avg Sentiment')
        ax.grid(True)
        ax.legend()

    axs[-1].set_xlabel('Tweet Position in Conversation (length 2–10)')
    plt.suptitle("Sentiment Evolution: American Air vs Others", fontsize=14, weight='bold')
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    plt.xlim(0, 10)
    plt.show()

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

    # Plot
    plt.figure(figsize=(8, 6))
    sns.boxplot(data=result_df, x='user_verified', y='sentiment_reply')
    plt.title("Airline Sentiment by User Verification Status", weight = 'bold')
    plt.xlabel("User Verified (0 = No, 1 = Yes)")
    plt.ylabel("Sentiment of Airline Reply")
    plt.grid(True)
    plt.tight_layout()
    plt.show()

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
    plt.show()
    
xlsx_path = r"C:\Users\20243874\Desktop\cleaned_fixed1.xlsx"


def efficiency_of_model(xlsx_path):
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
    plt.show()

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
    
    

# Run plotting
sentiment_score_for_conv(db_path)
response_time_vs_sentiment_change(db_path)
user_verification_stats(db_path)
response_time_statistics(db_path)
response_time_statistics_american(db_path)
sentiment_after_first_tweet(db_path)
verified_vs_sentiment_plot(db_path)
response_time_verified_unverified_users(db_path)
efficiency_of_model(xlsx_path)
