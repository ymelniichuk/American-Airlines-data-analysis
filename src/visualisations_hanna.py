import pandas as pd
import sqlite3
import json
import matplotlib.pyplot as plt


conn = sqlite3.connect("fulldatasql_c.db")

query_dates = "SELECT created_at FROM tweets"
df_dates = pd.read_sql_query(query_dates, conn)
# 'created_at' is in datetime format
df_dates['created_at'] = pd.to_datetime(df_dates['created_at'])
# Extract the day of year
df_dates['day_of_year'] = df_dates['created_at'].dt.dayofyear
# Count number of tweets per day
tweet_counts = df_dates['day_of_year'].value_counts().sort_index()
# Plotting
plt.figure(figsize=(12, 6))
plt.plot(tweet_counts.index, tweet_counts.values)
plt.title('Number of Tweets by Day of Year')
plt.xlabel('Day of the year')
plt.ylabel('Number of Tweets')
plt.tight_layout()
plt.show()


query_airlines = "SELECT airline_detected FROM tweets"
df = pd.read_sql_query(query_airlines, conn)
airline_counts = df['airline_detected'].value_counts().sort_index() #count number of tweet for every airline
#plotting second graph
plt.figure(figsize=(12, 6))
plt.bar(airline_counts.index, airline_counts.values)
plt.title('Number of Tweets by Airline', fontsize=14, fontweight='bold')
plt.xlabel('Airline')
plt.ylabel('Number of Tweets')
plt.tight_layout()
plt.show()






