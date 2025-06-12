import os
import sqlite3
import csv
from collections import defaultdict
from matplotlib.dates import DateFormatter
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
import re

# Define output directory
OUTPUT_DIR = "visualisations2"
DB_PATH = "../JBG030-GROUP32/fulldatasql_c.db"

# Create output directory if it doesn't exist
if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

def get_output_path(filename):
    """Helper function to get full path for output files"""
    return os.path.join(OUTPUT_DIR, filename)

def count_and_visualize_airline_conversations():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Get conversation and airline data
    cursor.execute("""
        SELECT conversation, airline_detected 
        FROM tweets 
        WHERE conversation IS NOT NULL AND airline_detected IS NOT NULL
    """)
    rows = cursor.fetchall()
    conn.close()

    # Extract unique (split, conv_id, airline) tuples
    unique_conversations = set()
    for conversation, airline in rows:
        if not conversation or not airline:
            continue

        parts = conversation.split('_')
        if parts[0] not in {'1', '2'}:
            continue
        split = parts[0]
        conv_id = parts[1]
        unique_conversations.add((split, conv_id, airline.lower()))

    # Aggregate counts
    counts = defaultdict(lambda: {'total': 0, 'split1': 0, 'split2': 0})
    for split, conv_id, airline in unique_conversations:
        counts[airline]['total'] += 1
        if split == '1':
            counts[airline]['split1'] += 1
        elif split == '2':
            counts[airline]['split2'] += 1

    # Sort for plotting
    airlines = sorted(counts.keys(), key=lambda a: counts[a]['total'], reverse=True)
    total_counts = [counts[a]['total'] for a in airlines]
    split1_counts = [counts[a]['split1'] for a in airlines]
    split2_counts = [counts[a]['split2'] for a in airlines]

    # Plot
    plt.figure(figsize=(12, 8))

    # Total
    plt.subplot(2, 2, 1)
    bars = plt.bar(airlines, total_counts, color='darkviolet')
    plt.title("Total Conversations per Airline")
    plt.ylabel("Conversations")
    plt.xticks(rotation=45, ha="right")
    for bar in bars:
        plt.text(bar.get_x() + bar.get_width()/2, bar.get_height(), str(bar.get_height()), ha='center', va='bottom')

    # Split comparison
    plt.subplot(2, 2, 2)
    index = np.arange(len(airlines))
    bar_width = 0.35
    bars1 = plt.bar(index, split1_counts, bar_width, label='Split 1', color='darkviolet')
    bars2 = plt.bar(index + bar_width, split2_counts, bar_width, label='Split 2', color='darkorange')
    plt.title("Conversations by Split")
    plt.xticks(index + bar_width / 2, airlines, rotation=45, ha="right")
    plt.ylabel("Conversations")
    plt.legend()
    for bars in [bars1, bars2]:
        for bar in bars:
            plt.text(bar.get_x() + bar.get_width()/2., bar.get_height(), str(bar.get_height()), ha='center', va='bottom')

    plt.tight_layout()
    output_path = get_output_path("airline_conversation_stats.png")
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    print(f"Saved {output_path}")

    # Save to CSV
    output_csv = get_output_path("airline_conversation_counts.csv")
    with open(output_csv, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["airline", "total_conversations", "split1_conversations", "split2_conversations"])
        writer.writeheader()
        for airline in airlines:
            writer.writerow({
                "airline": airline,
                "total_conversations": counts[airline]['total'],
                "split1_conversations": counts[airline]['split1'],
                "split2_conversations": counts[airline]['split2']
            })

    print(f"Saved {output_csv}")

def analyze_conversation_lengths():
    # Connect to the database
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Query to get all conversation tags
    cursor.execute("""
        SELECT conversation
        FROM tweets
        WHERE conversation IS NOT NULL
    """)

    # Process the results
    results = cursor.fetchall()

    # Dictionary to track conversation tweet groupings
    conversation_ids = defaultdict(list)

    # Group tweets by conversation ID
    for (conversation_tag,) in results:
        if not conversation_tag:
            continue
        parts = conversation_tag.split('_')
        if len(parts) < 2:
            continue
        conv_id = f"{parts[0]}_{parts[1]}"
        conversation_ids[conv_id].append(conversation_tag)

    # Count lengths, excluding single-tweet conversations
    conversation_lengths = defaultdict(int)
    for conv_id, tags in conversation_ids.items():
        length = len(tags)
        if length <= 1:
            continue  # Exclude conversations with only one tweet
        if length >= 9:
            conversation_lengths['9+'] += 1
        else:
            conversation_lengths[str(length)] += 1

    # Sort lengths, ensuring '9+' comes last
    sorted_keys = sorted([int(k) for k in conversation_lengths if k != '9+']) + ['9+']
    counts = [conversation_lengths[str(k)] if k != '9+' else conversation_lengths['9+'] for k in sorted_keys]

    # Create visualization
    plt.figure(figsize=(10, 5))
    bars = plt.bar([str(k) for k in sorted_keys], counts, color='teal')
    plt.title('Distribution of Conversation Lengths (Tweets per Conversation)')
    plt.xlabel('Number of Tweets in Conversation')
    plt.ylabel('Number of Conversations')
    plt.grid(axis='y', linestyle='--', alpha=0.7)

    # Add count labels on top of bars
    for bar in bars:
        height = bar.get_height()
        plt.text(bar.get_x() + bar.get_width()/2., height,
                 f'{height}', ha='center', va='bottom')

    # Save and show
    plt.tight_layout()
    output_path = get_output_path('conversation_length_distribution.png')
    plt.savefig(output_path, bbox_inches='tight', dpi=300)
    print(f"Visualization saved to {output_path}")

    # Print statistics
    total_conversations = sum(counts)

    # Calculate average length manually
    avg_length = (
        sum(int(k) * conversation_lengths[str(k)] for k in range(2, 9)) +
        sum(range(9, 100)) * conversation_lengths['9+'] / max(len(range(9, 100)), 1)  # Rough estimate
    ) / total_conversations

    max_length = '9+'
    most_common_key = max(conversation_lengths, key=conversation_lengths.get)
    most_common_count = conversation_lengths[most_common_key]

    print(f"\nConversation Length Statistics:")
    print(f"Total conversations: {total_conversations}")
    print(f"Average length (approx.): {avg_length:.1f} tweets")
    print(f"Maximum length: {max_length} tweets")
    print(f"Most common length: {most_common_key} tweets ({most_common_count} conversations)")

def count_conversations_by_split():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT conversation FROM tweets WHERE conversation IS NOT NULL")
    rows = cursor.fetchall()
    conn.close()

    split1_convs = set()
    split2_convs = set()

    for (conv,) in rows:
        if not conv:
            continue
        parts = conv.split('_')
        if parts[0] not in {'1', '2'}:
            continue
        split = parts[0]
        conv_id = parts[1]
        key = f"{split}_{conv_id}"

        if split == '1':
            split1_convs.add(key)
        elif split == '2':
            split2_convs.add(key)

    print(f"Split 1: {len(split1_convs)} conversations")
    print(f"Split 2: {len(split2_convs)} conversations")

    return {
        "split1": len(split1_convs),
        "split2": len(split2_convs)
    }

def plot_response_patterns():
    conn = sqlite3.connect(DB_PATH)
    
    query = """
    SELECT created_at 
    FROM tweets
    WHERE conversation IS NOT NULL
      AND in_reply_to_status_id IS NOT NULL
      AND created_at BETWEEN '2019-04-01' AND '2020-03-31'
    """
    
    try:
        df = pd.read_sql(query, conn, parse_dates=['created_at'])
        
        # Create time features
        df['hour'] = df['created_at'].dt.hour
        df['day'] = df['created_at'].dt.day_name()
        
        # Order days correctly
        days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        heatmap_data = df.groupby(['day', 'hour']).size().unstack().reindex(days)
        
        plt.figure(figsize=(14, 8))
        plt.imshow(heatmap_data, cmap='YlOrRd', aspect='auto')
        plt.title('Response Time Patterns (Apr 2019 - Mar 2020)', fontsize=14)
        plt.xlabel('Hour of Day')
        plt.ylabel('Day of Week')
        plt.xticks(range(24), [f"{h}:00" for h in range(24)])
        plt.yticks(range(7), days)
        plt.colorbar(label='Number of Replies')
        plt.tight_layout()
        output_path = get_output_path('response_heatmap_fixed.png')
        plt.savefig(output_path, dpi=300)
        plt.close()
        print(f"Saved {output_path}")
        
    except Exception as e:
        print(f"Heatmap Error: {str(e)}")
    finally:
        conn.close()

def plot_conversation_durations_line():
    conn = sqlite3.connect(DB_PATH)
    
    query = """
    SELECT 
        conversation, 
        (JULIANDAY(MAX(created_at)) - JULIANDAY(MIN(created_at))) * 24 AS duration_hours,
        DATE(MIN(created_at)) AS start_date
    FROM tweets
    WHERE conversation IS NOT NULL
    GROUP BY conversation
    """
    
    try:
        df = pd.read_sql(query, conn, parse_dates=['start_date'])

        # Filter to conversations that started between May 2019 and March 2020
        df = df[(df['start_date'] >= '2019-05-01') & (df['start_date'] <= '2020-03-31')]

        # Prepare data for monthly line plot
        df['month'] = df['start_date'].dt.to_period('M').dt.to_timestamp()
        monthly_counts = df.groupby('month').size()

        # Plot: Conversations started per month
        plt.figure(figsize=(10, 5))
        plt.plot(monthly_counts.index, monthly_counts.values, marker='o', linestyle='-', color='teal')
        plt.title('Conversations Started Over Time (Monthly)', fontsize=14)
        plt.xlabel('Month')
        plt.ylabel('Number of Conversations')
        plt.xticks(rotation=45)
        plt.tight_layout()
        output_path = get_output_path('conversation_started_monthly.png')
        plt.savefig(output_path, dpi=300)
        plt.close()
        print(f"Saved {output_path}")

    except Exception as e:
        print(f"Duration Error: {str(e)}")
    finally:
        conn.close()

def fetch_tweet_activity():
    """Optimized version of tweet activity query."""
    with sqlite3.connect(DB_PATH) as conn:
        # Create indexes if they don't exist (one-time operation)
        conn.executescript("""
        CREATE INDEX IF NOT EXISTS idx_airline ON tweets(airline_detected);
        CREATE INDEX IF NOT EXISTS idx_reply ON tweets(in_reply_to_status_id);
        """)
        
        # Use separate optimized queries
        original_query = """
        SELECT airline_detected as airline, COUNT(*) as original_tweets
        FROM tweets
        WHERE airline_detected IS NOT NULL
          AND in_reply_to_status_id IS NULL
        GROUP BY airline_detected
        """
        
        reply_query = """
        SELECT airline_detected as airline, COUNT(*) as reply_tweets
        FROM tweets
        WHERE airline_detected IS NOT NULL
          AND in_reply_to_status_id IS NOT NULL
        GROUP BY airline_detected
        """
        
        # Get results
        original_df = pd.read_sql(original_query, conn)
        reply_df = pd.read_sql(reply_query, conn)
        
        # Merge results
        return pd.merge(original_df, reply_df, on='airline', how='outer').fillna(0)

def create_tweet_activity_chart():
    """Create grouped bar chart of original vs reply tweets."""
    # Get data
    data = fetch_tweet_activity()
    
    # Set style
    sns.set_style("whitegrid")
    plt.figure(figsize=(12, 7))
    
    # Set positions and width
    x = range(len(data))
    width = 0.35
    
    # Create bars
    original_bars = plt.bar(
        [i - width/2 for i in x],
        data['original_tweets'],
        width,
        label='Original Tweets',
        color='#4C72B0',  # Nice blue
        edgecolor='white'
    )
    
    reply_bars = plt.bar(
        [i + width/2 for i in x],
        data['reply_tweets'],
        width,
        label='Reply Tweets',
        color='#FFA500',  # Orange
        edgecolor='white'
    )
    
    # Add value labels
    for bars in [original_bars, reply_bars]:
        for bar in bars:
            height = bar.get_height()
            plt.text(
                bar.get_x() + bar.get_width()/2.,
                height + 1000,
                f"{int(height):,}",
                ha='center',
                va='bottom',
                fontsize=9
            )
    
    # Customize plot
    plt.title('Tweet Activity: Original vs Reply Tweets by Airline', fontsize=16, pad=20)
    plt.xlabel('Airline', fontsize=12, labelpad=10)
    plt.ylabel('Number of Tweets', fontsize=12, labelpad=10)
    plt.xticks(x, data['airline'], rotation=45, ha='right')
    plt.legend(frameon=True, framealpha=1)
    
    # Remove top and right spines
    sns.despine()
    
    # Adjust layout and save
    plt.tight_layout()
    output_path = get_output_path('tweet_activity_comparison.png')
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    print(f"Saved {output_path}")
    plt.show()

if __name__ == "__main__":
    # Create output directory if it doesn't exist
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)
    
    count_and_visualize_airline_conversations()
    analyze_conversation_lengths()
    count_conversations_by_split()
    plot_response_patterns()
    plot_conversation_durations_line()
    create_tweet_activity_chart()