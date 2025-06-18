#milestone 2 vis code only
import os
import sqlite3
from collections import defaultdict
from matplotlib.dates import DateFormatter
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
from pathlib import Path
from itertools import islice


VIS_DIR = os.path.join("past visuals", "past png visuals", "visualizations_2")
Path(VIS_DIR).mkdir(parents=True, exist_ok=True)

def get_output_path(filename):
    """Helper function to get full path for output files"""
    return os.path.join(VIS_DIR, filename)

#1. Bar chart - conversations for a specific time period
def count_and_visualize_airline_conversations(db_path, start_date=None, end_date=None):
    """Count and visualize airline conversations for a specific time period.
    
    Args:
        db_path: Path to the SQLite database
        start_date: Start date in 'YYYY-MM-DD' format (optional)
        end_date: End date in 'YYYY-MM-DD' format (optional)
    """
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    #find all conversations that have at least one tweet in the date range
    base_query = """
        SELECT DISTINCT conversation 
        FROM tweets 
        WHERE conversation IS NOT NULL
    """
    date_params = []
    if start_date and end_date:
        base_query += " AND date(created_at) BETWEEN ? AND ?"
        date_params.extend([start_date, end_date])
    elif start_date:
        base_query += " AND date(created_at) >= ?"
        date_params.append(start_date)
    elif end_date:
        base_query += " AND date(created_at) <= ?"
        date_params.append(end_date)
    
    cursor.execute(base_query, date_params)
    valid_conversations = set(row[0] for row in cursor.fetchall())

    if not valid_conversations:
        print("No conversations found for the specified period")
        conn.close()
        return

    # Get all tweets for these conversations to analyze complete conversations
    def chunked_iterable(iterable, size):
        iterable = iter(iterable)
        return iter(lambda: list(islice(iterable, size)), [])

    all_rows = []
    for chunk in chunked_iterable(valid_conversations, 900):
        query = f"""
            SELECT conversation, airline_detected
            FROM tweets
            WHERE conversation IN ({','.join(['?']*len(chunk))})
            AND airline_detected IS NOT NULL
        """
    cursor.execute(query, chunk)
    all_rows.extend(cursor.fetchall())

    rows = all_rows
    conn.close()

    #Process conversations and count airlines 
    conversation_data = {}
    for conversation, airline in rows:
        if not conversation or not airline:
            continue

        parts = conversation.split('_')
        if len(parts) < 2 or parts[0] not in {'1', '2'}:
            continue
        
        conv_id = parts[1]
        if conv_id not in conversation_data:
            conversation_data[conv_id] = {
                'split': parts[0],
                'airlines': []
            }
        conversation_data[conv_id]['airlines'].append(airline.lower())

    # 4. Count conversations per airline (using most frequent airline per conversation)
    counts = defaultdict(lambda: {'total': 0, 'split1': 0, 'split2': 0})
    for conv_id, data in conversation_data.items():
        if not data['airlines']:
            continue
        
        # Get most common airline for this conversation
        airline_counts = {}
        for airline in data['airlines']:
            airline_counts[airline] = airline_counts.get(airline, 0) + 1
        primary_airline = max(airline_counts.items(), key=lambda x: x[1])[0]
        
        counts[primary_airline]['total'] += 1
        if data['split'] == '1':
            counts[primary_airline]['split1'] += 1
        else:
            counts[primary_airline]['split2'] += 1

    if not counts:
        print("No valid airline conversations found")
        return

    #Prepare data for visualization
    airlines = sorted(counts.keys(), key=lambda a: counts[a]['total'], reverse=True)
    total_counts = [counts[a]['total'] for a in airlines]
    split1_counts = [counts[a]['split1'] for a in airlines]
    split2_counts = [counts[a]['split2'] for a in airlines]

    # Function to split long names into two lines for the visualisation
    def split_name(name):
        if len(name) <= 12:
            return name
        parts = name.split()
        if len(parts) >= 2:
            return '\n'.join([' '.join(parts[:len(parts)//2]), ' '.join(parts[len(parts)//2:])])
        return name

    display_names = [split_name(airline) for airline in airlines]

    #Plots
    plt.figure(figsize=(14, 10))
    plt.rcParams['font.size'] = 10
    period_title = ""
    if start_date or end_date:
        period_title = f" (Period: {start_date if start_date else 'Start'} to {end_date if end_date else 'End'})"

    # Total conversations plot
    plt.subplot(2, 1, 1)
    bars = plt.bar(display_names, total_counts, color='#14289A')
    plt.title(f"Total Conversations per Airline{period_title}", pad=20)
    plt.ylabel("Conversations")
    plt.xticks(rotation=0, ha="center")
    plt.gca().tick_params(axis='x', which='major', pad=10)
    
    # Add value labels on bars
    for bar in bars:
        height = bar.get_height()
        plt.text(bar.get_x() + bar.get_width()/2, height,
                str(height),
                ha='center', va='bottom')

    # Split comparison plot
    plt.subplot(2, 1, 2)
    index = np.arange(len(display_names))
    bar_width = 0.45
    bars1 = plt.bar(index, split1_counts, bar_width, label='Split 1', color="#14289A")
    bars2 = plt.bar(index + bar_width, split2_counts, bar_width, label='Split 2', color="#4FC4D6")
    plt.title(f"Conversations by Split{period_title}", pad=20)
    plt.xticks(index + bar_width/2, display_names, rotation=0, ha="center")
    plt.ylabel("Conversations")
    plt.legend()
    plt.gca().tick_params(axis='x', which='major', pad=10)
    
    # Add value labels on bars
    for bars in [bars1, bars2]:
        for bar in bars:
            height = bar.get_height()
            plt.text(bar.get_x() + bar.get_width()/2, height,
                    str(height),
                    ha='center', va='bottom')

    plt.savefig(f"{VIS_DIR}/1_count_and_visualize_airline_conversations.png", dpi=300, bbox_inches='tight')
    plt.close()
    
#2. Bar chart - number of tweets on conversations + statistics
def analyze_conversation_lengths(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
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
            continue 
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

    plt.savefig(f"{VIS_DIR}/2_analyze_conversation_length.png", dpi=300, bbox_inches='tight')
    plt.close()

    #Calculating statistics
    total_conversations = sum(counts)
    avg_length = (
        sum(int(k) * conversation_lengths[str(k)] for k in range(2, 9)) +
        sum(range(9, 100)) * conversation_lengths['9+'] / max(len(range(9, 100)), 1)) / total_conversations
    max_length = '9+'
    most_common_key = max(conversation_lengths, key=conversation_lengths.get)
    most_common_count = conversation_lengths[most_common_key]

    print(f"\nConversation Length Statistics:")
    print(f"Total conversations: {total_conversations}")
    print(f"Average length (approx.): {avg_length:.1f} tweets")
    print(f"Maximum length: {max_length} tweets")
    print(f"Most common length: {most_common_key} tweets ({most_common_count} conversations)")

#3. Statistics - number of conversations for Split 1 and Split 2
def count_conversations_by_split(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT conversation FROM tweets WHERE conversation IS NOT NULL")
    rows = cursor.fetchall()
    conn.close()

    #Categorize conversations into 2 groups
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

#4. Heatmap - response time patterns for day of the week and time of the day
def plot_response_patterns(db_path):
    conn = sqlite3.connect(db_path)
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
        plt.savefig(f"{VIS_DIR}/4_response_heatmap.png", dpi=300, bbox_inches='tight')
        plt.close()
        
    except Exception as e:
        print(f"Heatmap Error: {str(e)}")
    finally:
        conn.close()
        
#5. Line plot- number of conversations throughout the year
def plot_conversation_durations_line(db_path):
    conn = sqlite3.connect(db_path)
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

        # Prepare data for monthly line plot (converts dates to monthly periods)
        df['month'] = df['start_date'].dt.to_period('M').dt.to_timestamp()
        monthly_counts = df.groupby('month').size()

        # Plot: Conversations started per month
        plt.figure(figsize=(10, 5))
        plt.plot(monthly_counts.index, monthly_counts.values, marker='o', linestyle='-', color='teal')
        plt.title('Conversations Started Over Time (Monthly)', fontsize=14, weight = 'bold')
        plt.xlabel('Month')
        plt.ylabel('Number of Conversations')
        plt.xticks(rotation=45)
        plt.savefig(f"{VIS_DIR}/5_conversation_started_monthly.png", dpi=300, bbox_inches='tight')
        plt.close()

    except Exception as e:
        print(f"Duration Error: {str(e)}")
    finally:
        conn.close()

#6. Statistics - Fetch tweet activity data
def fetch_tweet_activity(db_path):
    """Fetch tweet activity data from the database after correcting mappings."""

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Query to get counts of original and reply tweets by airline
        query = """
        SELECT 
            airline_detected as airline,
            SUM(CASE WHEN in_reply_to_status_id IS NULL THEN 1 ELSE 0 END) as original_tweets,
            SUM(CASE WHEN in_reply_to_status_id IS NOT NULL THEN 1 ELSE 0 END) as reply_tweets
        FROM tweets
        WHERE airline_detected IS NOT NULL
        GROUP BY airline_detected
        ORDER BY original_tweets DESC
        """
        
        cursor.execute(query)
        data = cursor.fetchall()
        
        # Convert to a format suitable for the chart
        result = {
            'airline': [row[0] for row in data],
            'original_tweets': [row[1] for row in data],
            'reply_tweets': [row[2] for row in data]
        }
        
        return result
        
    except Exception as e:
        print(f"Error fetching tweet activity: {e}")
        return {'airline': [], 'original_tweets': [], 'reply_tweets': []}
    finally:
        if conn:
            conn.close()

#7. Bar chart - tweet activity for all 5 airlines
def create_tweet_activity_chart(db_path):
    """Create grouped bar chart of original vs reply tweets."""
    data = fetch_tweet_activity(db_path)
    if not data['airline']:
        print("No data available to create chart")
        return
    
    sns.set_style("whitegrid")
    plt.figure(figsize=(12, 7))
    
    # Set positions and width
    x = range(len(data['airline']))
    width = 0.35
    
    # Create bars
    original_bars = plt.bar(
        [i - width/2 for i in x],
        data['original_tweets'],
        width,
        label='Original Tweets',
        color='#14289A',  
        edgecolor='white'
    )
    
    reply_bars = plt.bar(
        [i + width/2 for i in x],
        data['reply_tweets'],
        width,
        label='Reply Tweets',
        color="#00BFFF",  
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
    plt.title('Tweet Activity: Original vs Reply Tweets by Airline', fontsize=16, pad=20, weight = 'bold')
    plt.xlabel('Airline', fontsize=12, labelpad=10)
    plt.ylabel('Number of Tweets', fontsize=12, labelpad=10)
    plt.xticks(x, data['airline'], rotation=45, ha='right')
    plt.legend(frameon=True, framealpha=1)
    sns.despine()
    plt.savefig(f"{VIS_DIR}/7_tweet_activity_comparison.png", dpi=300, bbox_inches='tight')
    plt.close()

#8. Bar chart - Number of tweets by semantic score
def visualize_sentiment_distribution(db_path):
    """Visualize the distribution of sentiment scores across all tweets"""
    # Connect and read data
    conn = sqlite3.connect(db_path)
    query_sentiment = "SELECT sentiment FROM tweets"
    df_sentiment = pd.read_sql_query(query_sentiment, conn)
    conn.close()

    # Count sentiment scores
    sentiment_counts = df_sentiment['sentiment'].value_counts().sort_index()

    # Set up plot
    plt.figure(figsize=(12, 6))
    bars = plt.bar(sentiment_counts.index, sentiment_counts.values, color='darkred', edgecolor='black')

    # Add value labels on bars
    for bar in bars:
        height = bar.get_height()
        plt.text(bar.get_x() + bar.get_width()/2, height + 20000,  # Offset for spacing
                 f"{int(height):,}", 
                 ha='center', va='bottom', 
                 fontsize=10, fontweight='bold', color='black')

    # Customize plot
    plt.title('Number of Tweets by Semantic Score', fontsize=16, fontweight='bold')
    plt.xlabel('Semantic Score', fontsize=12)
    plt.ylabel('Number of Tweets', fontsize=12)
    plt.xticks(sentiment_counts.index, fontsize=10)
    plt.yticks(fontsize=10)
    plt.grid(axis='y', linestyle='--', alpha=0.5)

    # Save and close
    plt.savefig(f"{VIS_DIR}/8_sentiment_distribution.png", dpi=300, bbox_inches='tight')
    plt.close()


def main():
    
    script_dir = os.path.dirname(__file__)
    base_dir = os.path.dirname(script_dir)
    db_path = os.path.join(base_dir, "JBG030-GROUP32", "fulldatasql.db")
        
    # output directory 
    if not os.path.exists(VIS_DIR):
        os.makedirs(VIS_DIR)
    
    count_and_visualize_airline_conversations(db_path, start_date="2019-12-07", end_date="2019-12-09") 
    print("\n- 1. Saved bar chart - conversations for a specific time period")
    
    analyze_conversation_lengths(db_path)
    print("\n- 2. Saved bar chart - number of tweets on conversations and statistics is printed")

    count_conversations_by_split(db_path)
    print("\n- 3. Printed statistics - number of conversations for Split 1 and Split 2")
    
    plot_response_patterns(db_path)
    print("\n- 4. Saved heatmap - response time patterns for day of the week and time of the day")
    
    plot_conversation_durations_line(db_path)
    print("\n- 5. Saved line plot- number of conversations throughout the year")
    
    fetch_tweet_activity(db_path)
    print("\n- 6. Printed statistics - Fetch tweet activity data")
    
    create_tweet_activity_chart(db_path)
    print('\n- 7.  Saved bar chart - tweet activity for all 5 airlines')
    
    visualize_sentiment_distribution(db_path)
    print("\n- 8. Saved bar chart - Number of tweets by semantic score")
    
    print('\nAll visualizations have been successfully generated and saved.')
    

if __name__ == "__main__":
    main()
    