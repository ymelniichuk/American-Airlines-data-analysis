## Visualizations

**1_response_time_vs_sentiment_change.png**
→ Shows how airline response time impacts the sentiment of the user’s next tweet.

X-axis: Response time (binned in 4-hour intervals)

Y-axis: Average sentiment score

Grouped by: American Air vs Other Airlines

**2_sentiment_after_first_tweet.png**
→ Tracks how sentiment evolves after the initial tweet, grouped by initial sentiment and airline.

X-axis: Tweet position in conversation

Y-axis: Average sentiment score

Separate subplot for each initial sentiment (0 to 4)

## Requirements
**Install required Python libraries:**
```
pip install pandas matplotlib seaborn
```

## Input
The script expects a SQLite database named fulldatasql.db with a table tweets containing:

- `conversation`: e.g. `"2_3123_0"`
- `created_at`: timestamp
- `sentiment`: integer (0 = very negative, 4 = very positive)
- `user_id`: e.g. `1189614217`
- `airline_detected`: e.g. `"American_Air"`, `"KLM"`

## Custom Date Ranges
By default, both graphs use the entire dataset. To filter by date, modify the main() function:

```
from datetime import datetime

start_date1 = datetime.strptime("2019-10-01 10:00:00", "%Y-%m-%d %H:%M:%S")
end_date1 = datetime.strptime("2019-12-01 10:00:00", "%Y-%m-%d %H:%M:%S")

start_date2 = None
end_date2 = None

#Set to None for full-dataset analysis.
```

## Output
Visualizations will be saved in the folder: 
```
final visuals png/
```

