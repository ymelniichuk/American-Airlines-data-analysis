import pandas as pd
import sqlite3
import matplotlib.pyplot as plt

# Connect and read data
conn = sqlite3.connect("fulldatasql.db")
query_sentiment = "SELECT sentiment FROM tweets"
df_sentiment = pd.read_sql_query(query_sentiment, conn)

# Count sentiment scores
sentiment_counts = df_sentiment['sentiment'].value_counts().sort_index()

# Set up plot
plt.figure(figsize=(12, 6))
bars = plt.bar(sentiment_counts.index, sentiment_counts.values, color='darkred', edgecolor='black')


for bar in bars:
    height = bar.get_height()
    plt.text(bar.get_x() + bar.get_width()/2, height + 20000,  # Offset for spacing
             f"{int(height):,}", ha='center', va='bottom', fontsize=10, fontweight='bold', color='black')


plt.title('Number of Tweets by Semantic Score', fontsize=16, fontweight='bold')
plt.xlabel('Semantic Score', fontsize=12)
plt.ylabel('Number of Tweets', fontsize=12)
plt.xticks(sentiment_counts.index, fontsize=10)
plt.yticks(fontsize=10)


