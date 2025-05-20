import sqlite3
import csv
from collections import defaultdict
from matplotlib.dates import DateFormatter
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt

DB_PATH = "../JBG030-GROUP32/fulldatasql_c.db"

def count_and_visualize_airline_conversations():
    # Connect to the database
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Query to get all tagged conversations with airline information
    cursor.execute("""
        SELECT conversation, airline_detected 
        FROM tweets 
        WHERE conversation IS NOT NULL
    """)
    
    # Process the results
    results = cursor.fetchall()
    
    # Dictionary to store counts
    conversation_counts = defaultdict(lambda: {
        'total': 0,
        'split1': 0,
        'split2': 0
    })
    
    # Track unique conversations per airline
    unique_conversations = defaultdict(set)
    
    for conversation_tag, airline in results:
        if not conversation_tag or not airline:
            continue
            
        # Extract conversation ID (the part after split number)
        parts = conversation_tag.split('_')
        if len(parts) < 2:
            continue
            
        split_type = parts[0]  # '1' or '2' for split type
        conversation_id = parts[1]  # The unique conversation ID
        
        # Count unique conversations
        unique_conversations[airline].add((split_type, conversation_id))
    
    # Convert to counts
    for airline, conv_set in unique_conversations.items():
        for split_type, conv_id in conv_set:
            conversation_counts[airline]['total'] += 1
            if split_type == '1':
                conversation_counts[airline]['split1'] += 1
            elif split_type == '2':
                conversation_counts[airline]['split2'] += 1
    
    # Prepare data for visualization
    airlines = []
    total_counts = []
    split1_counts = []
    split2_counts = []
    
    for airline, counts in sorted(conversation_counts.items(), key=lambda x: x[1]['total'], reverse=True):
        airlines.append(airline)
        total_counts.append(counts['total'])
        split1_counts.append(counts['split1'])
        split2_counts.append(counts['split2'])
    
    # Create visualizations
    plt.figure(figsize=(12, 8))
    
    # Bar chart 1: Total conversations per airline
    plt.subplot(2, 2, 1)
    bars = plt.bar(airlines, total_counts, color='darkviolet')
    plt.title('Total Conversations per Airline')
    plt.ylabel('Number of Conversations')
    plt.xticks(rotation=45, ha='right')
    for bar in bars:
        height = bar.get_height()
        plt.text(bar.get_x() + bar.get_width()/2., height,
                 f'{height}',
                 ha='center', va='bottom')
    
    # Bar chart 2: Split1 vs Split2 conversations
    plt.subplot(2, 2, 2)
    bar_width = 0.35
    index = np.arange(len(airlines))
    bars1 = plt.bar(index, split1_counts, bar_width, label='Split1', color='darkviolet')
    bars2 = plt.bar(index + bar_width, split2_counts, bar_width, label='Split2', color='darkorange')
    plt.title('Split1 vs Split2 Conversations')
    plt.ylabel('Number of Conversations')
    plt.xticks(index + bar_width/2, airlines, rotation=45, ha='right')
    plt.legend()
    for bars in [bars1, bars2]:
        for bar in bars:
            height = bar.get_height()
            plt.text(bar.get_x() + bar.get_width()/2., height,
                     f'{height}',
                     ha='center', va='bottom')
    
    
    # Save the visualizations
    plt.savefig('airline_conversation_stats.png', bbox_inches='tight', dpi=300)
    print("\nVisualizations saved to airline_conversation_stats.png")
    
    # Export to CSV
    with open('airline_conversation_counts.csv', 'w', newline='') as csvfile:
        fieldnames = ['airline', 'total_conversations', 'split1_conversations', 'split2_conversations']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        
        writer.writeheader()
        for airline, counts in conversation_counts.items():
            writer.writerow({
                'airline': airline,
                'total_conversations': counts['total'],
                'split1_conversations': counts['split1'],
                'split2_conversations': counts['split2']
            })
    
    print("Results saved to airline_conversation_counts.csv")
    conn.close()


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
    
    # Dictionary to track conversation lengths
    conversation_lengths = defaultdict(int)
    conversation_ids = defaultdict(list)
    
    # Extract conversation IDs and track lengths
    for (conversation_tag,) in results:
        if not conversation_tag:
            continue
            
        parts = conversation_tag.split('_')
        if len(parts) < 2:
            continue
            
        conv_id = f"{parts[0]}_{parts[1]}"  # Split and ID (e.g., "1_123")
        conversation_ids[conv_id].append(conversation_tag)
    
    # Count lengths
    for conv_id, tags in conversation_ids.items():
        length = len(tags)
        conversation_lengths[length] += 1
    
    # Prepare data for visualization
    lengths = sorted(conversation_lengths.keys())
    counts = [conversation_lengths[length] for length in lengths]
    
    # Create visualization
    plt.figure(figsize=(12, 6))
    
    bars = plt.bar([str(x) for x in lengths], counts, color='teal')
    
    plt.title('Distribution of Conversation Lengths (Tweets per Conversation)')
    plt.xlabel('Number of Tweets in Conversation')
    plt.ylabel('Number of Conversations')
    plt.grid(axis='y', linestyle='--', alpha=0.7)
    
    # Add count labels on top of bars
    for bar in bars:
        height = bar.get_height()
        plt.text(bar.get_x() + bar.get_width()/2., height,
                f'{height}',
                ha='center', va='bottom')
    
    # Save and show
    plt.tight_layout()
    plt.savefig('conversation_length_distribution.png', bbox_inches='tight', dpi=300)
    print("Visualization saved to conversation_length_distribution.png")
    
    # Print some statistics
    total_conversations = sum(counts)
    avg_length = sum(length * count for length, count in zip(lengths, counts)) / total_conversations
    max_length = max(lengths)
    
    print(f"\nConversation Length Statistics:")
    print(f"Total conversations: {total_conversations}")
    print(f"Average length: {avg_length:.1f} tweets")
    print(f"Maximum length: {max_length} tweets")
    print(f"Most common length: {lengths[counts.index(max(counts))]} tweets ({max(counts)} conversations)")
    
    conn.close()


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
        plt.savefig('response_heatmap_fixed.png', dpi=300)
        plt.close()
        print("Saved response_heatmap_fixed.png")
        
    except Exception as e:
        print(f"Heatmap Error: {str(e)}")
    finally:
        conn.close()

def plot_conversation_durations():
    conn = sqlite3.connect(DB_PATH)
    
    query = """
    SELECT conversation, (MAX(created_at) - MIN(created_at)) * 24 as duration_hours
    FROM tweets
    WHERE conversation IS NOT NULL
      AND created_at BETWEEN '2019-05-01' AND '2020-03-31'
    GROUP BY conversation
    HAVING COUNT(*) > 1
    """
    
    try:
        df = pd.read_sql(query, conn)
        
        # Bin durations
        bins = [0, 1, 6, 24, 24*7, float('inf')]
        labels = ['<1h', '1-6h', '6h-1d', '1d-1w', '>1w']
        df['duration'] = pd.cut(df['duration_hours'], bins=bins, labels=labels)
        counts = df['duration'].value_counts().reindex(labels)
        
        plt.figure(figsize=(10, 6))
        counts.plot(kind='bar', color='darkviolet')
        plt.title('Conversation Duration Distribution (May 2019 - Mar 2020)', fontsize=14)
        plt.xlabel('Duration')
        plt.ylabel('Number of Conversations')
        
        # Add percentage labels
        total = counts.sum()
        for i, v in enumerate(counts):
            plt.text(i, v + total*0.02, f"{v}\n({v/total:.1%})", ha='center')
        
        plt.tight_layout()
        plt.savefig('duration_distribution_fixed.png', dpi=300)
        plt.close()
        print("Saved duration_distribution_fixed.png")
        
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
    plt.savefig('tweet_activity_comparison.png', dpi=300, bbox_inches='tight')
    plt.show()


if __name__ == "__main__":
    count_and_visualize_airline_conversations()
    analyze_conversation_lengths()
    plot_response_patterns()
    plot_conversation_durations()
    create_tweet_activity_chart()
