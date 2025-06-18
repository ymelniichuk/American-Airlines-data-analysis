import os
import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime


def response_time_vs_sentiment_change(db_path, output_dir, start_date1=None, end_date1=None):
    """
    Plot how the time taken by the airline (in time bins) 
    affects the sentiment of the user's next reply.
    """
    os.makedirs(output_dir, exist_ok=True)

    # Load and filter data
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, created_at, sentiment, user_id, airline_detected
        FROM tweets
        WHERE conversation IS NOT NULL AND sentiment IS NOT NULL AND airline_detected IS NOT NULL
    """, conn)
    conn.close()

    df = df[df['conversation'].str.startswith('2_')]
    df['depth'] = df['conversation'].str.extract(r'_(\d+)$').astype(int)
    df['created_at'] = pd.to_datetime(df['created_at']).dt.tz_localize(None)

    if start_date1 and end_date1:
        df = df[(df['created_at'] >= start_date1) & (df['created_at'] <= end_date1)]
    
    df = df.sort_values(['conversation', 'created_at'])
    df['user_id'] = df['user_id'].astype(str)

    # Calculate response delays and group data
    records = []
    for conv_id, group in df.groupby('conversation'):
        group = group.sort_values('depth').reset_index(drop=True)
        for i in range(2, len(group), 2):
            user_tweet = group.iloc[i]
            airline_reply = group.iloc[i - 1]
            original_user_tweet = group.iloc[i - 2]

            if airline_reply['depth'] % 2 == 1:
                delta = (airline_reply['created_at'] - original_user_tweet['created_at']).total_seconds() / 60
                airline_group = "American Air" if 'american' in airline_reply['airline_detected'].lower() else "Other"
                records.append({
                    'response_time': delta,
                    'user_sentiment': user_tweet['sentiment'],
                    'airline_group': airline_group
                })

    plot_df = pd.DataFrame(records)

    if plot_df.empty:
        print("[Warning] No response_time data available in selected date range.")
        return False

    # Time bins with 240 min (4 hours) difference
    plot_df['time_bin'] = (plot_df['response_time'] // 240) * 240

    # Group by binned time and airline group
    grouped = plot_df.groupby(['time_bin', 'airline_group'], as_index=False)['user_sentiment'].mean()

    # Plotting
    plt.figure(figsize=(12, 6))
    sns.lineplot(data=grouped, x='time_bin', y='user_sentiment', hue='airline_group', style='airline_group', markers=True)
    plt.title("Airline Response Time (Binned) vs. User Sentiment", weight='bold')
    plt.xlabel("Response Time Bin (min)")
    plt.ylabel("Average Sentiment of User's Next Tweet")
    plt.xlim(0, 10000)
    plt.grid(True)
    plt.legend(title="Airline")
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '1_response_time_vs_sentiment_change.png'))
    plt.close()
    return True

def sentiment_after_first_tweet(db_path, output_dir, start_date2=None, end_date2=None):
    """
    Plot sentiment evolution after initial tweet, grouped by initial sentiment and airline.
    """
    os.makedirs(output_dir, exist_ok=True)

    # Load and filter data
    conn = sqlite3.connect(db_path)
    df = pd.read_sql_query("""
        SELECT conversation, created_at, sentiment, airline_detected
        FROM tweets
        WHERE conversation IS NOT NULL AND sentiment IS NOT NULL AND airline_detected IS NOT NULL
    """, conn)
    conn.close()

    df['created_at'] = pd.to_datetime(df['created_at']).dt.tz_localize(None)
    
    if start_date2 and end_date2:
        df = df[(df['created_at'] >= start_date2) & (df['created_at'] <= end_date2)]
        
    if df.empty:
        print("[Warning] No tweets in selected date range.")
        return False

    df = df[df['conversation'].str.startswith('2_')]
    df = df.sort_values(['conversation', 'created_at'])

    df['position'] = df.groupby('conversation').cumcount()
    df['airline_group'] = df['airline_detected'].apply(
        lambda x: 'American Air' if x == 'American_Air' else 'Other'
    )

    # Merge with initial sentiment
    first = df[df['position'] == 0][['conversation', 'sentiment', 'airline_group']]
    first = first.rename(columns={'sentiment': 'initial_sentiment', 'airline_group': 'initial_airline_group'})
    df = df.merge(first, on='conversation')
    
    grouped = df.groupby(['initial_sentiment', 'initial_airline_group', 'position'])['sentiment'].mean().reset_index()
    if grouped['position'].nunique() <= 1:
        print("[Warning] Not enough conversation depth to plot sentiment evolution.")
        return False

    # Plotting
    unique_sentiments = sorted(grouped['initial_sentiment'].unique())
    n = len(unique_sentiments)
    fig, axs = plt.subplots(n, 1, figsize=(8, 3 * n), sharex=True)

    if n == 1:
        axs = [axs]

    for i, sentiment in enumerate(unique_sentiments):
        ax = axs[i]
        data = grouped[grouped['initial_sentiment'] == sentiment]

        for label, style in [('American Air', 'o'), ('Other', 's')]:
            line_data = data[data['initial_airline_group'] == label]
            ax.plot(line_data['position'], line_data['sentiment'],
                    marker=style, linestyle='--' if label == 'Other' else '-', label=label, linewidth=2)

        ax.set_title(f'Initial Sentiment = {sentiment}', fontweight='bold')
        ax.set_ylabel('Avg Sentiment')
        ax.grid(True)
        ax.legend()

    axs[-1].set_xlabel('Tweet Position in Conversation')
    plt.suptitle("Sentiment Evolution: American Air vs Others", fontsize=14, weight='bold')
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    plt.xlim(1, 10)
    plt.savefig(os.path.join(output_dir, "2_sentiment_after_first_tweet.png"))
    plt.close()
    return True

    
    
def main():
    db_path = 'fulldatasql.db'
    output_dir = 'final visuals png'
    os.makedirs(output_dir, exist_ok=True)
    
    #Set time window for first graph(response_time_vs_sentiment_change): 
    start_date1 = None      #Example: start_date1 = datetime.strptime("2019-10-01 10:00:00", "%Y-%m-%d %H:%M:%S")
    end_date1 = None        #Example: end_date1 = datetime.strptime("2019-12-01 10:00:00", "%Y-%m-%d %H:%M:%S")
    
    #Set time window for second graph(sentiment_after_first_tweet): 
    start_date2 = None      #Example: start_date2 = datetime.strptime("2019-10-01 10:00:00", "%Y-%m-%d %H:%M:%S")
    end_date2 = None        #Example: end_date2 = datetime.strptime("2019-12-01 10:00:00", "%Y-%m-%d %H:%M:%S")

    #First visualization: 
    if start_date1 and end_date1:
        print(f"\nGenerating first visualization from {start_date1.date()} to {end_date1.date()}...")
    else:
        print("\nGenerating first visualization for the entire dataset...")

    generated1 = response_time_vs_sentiment_change(db_path, output_dir, start_date1, end_date1)
    if not generated1:
        print('\nThis timeframe is invalid. Choose other dates to generate the graph.')
    else:
        print(f'\n- Saved graph (response_time_vs_sentiment_change) in {output_dir}')
        
    #Second visualization
    if start_date2 and end_date2:
        print(f"\nGenerating second visualization from {start_date2.date()} to {end_date2.date()}...")
    else:
        print("\nGenerating second visualization for the entire dataset...")
    
    generated2 = sentiment_after_first_tweet(db_path, output_dir, start_date2, end_date2)
    if not generated2:
        print('\nThis timeframe is invalid. Choose other dates to generate the graph.')
    else:
        print(f'\n- Saved graph (sentiment_after_first_tweet) in {output_dir}')
    
    print('\n\nFinished with visualizations')

if __name__ == "__main__":
    main()
