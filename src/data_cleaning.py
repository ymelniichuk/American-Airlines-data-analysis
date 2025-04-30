import pandas as pd
import sqlite3
from datetime import datetime
import re

with sqlite3.connect(r"C:\Users\20243874\Desktop\JBG030-group32\fulldatasql.db") as conn:
    df = pd.read_sql_query("SELECT * FROM tweets;", conn)
    
df['tweet_text'] = df['tweet_text'].str.lower()
airlines = {
    'KLM': ['klm', '@klm'],
    'British_Airways': ['british_airways', 'britishairways', 'british airways','@britishairways', '@british_airways', 'britishair', 'british air','@britishair', '@british_air', 'british airlines', '@britishairlines', '@british_airlines'],
    'American_Air': [ 'american_airways', 'americanairways', 'american airways', '@americanairways', '@american_airways', 'american_air', 'americanair', 'american air', '@americanair', '@american_air', 'american airlines','american_airlines', '@americanairlines', '@american_airlines'],
    'Lufthansa': ['lufthansa', '@lufthansa']}

def detect_airline(tweet_text):
    for airline,keywords in airlines.items():
        for keyword in keywords:
            if keyword in tweet_text:
                return airline
    return 'Other'

df['airline_detected'] = df['tweet_text'].apply(detect_airline)
df_tweets = df[df['airline_detected'] != 'Other']
df_klm = df[df['airline_detected'] == 'KLM']
df_british_airways = df[df['airline_detected'] == 'British_Airways']
df_american_air = df[df['airline_detected'] == 'American_Air']
df_lufthansa = df[df['airline_detected'] == 'lufthansa']

def extract_add(tweet):
        return re.findall(r'@\w+', tweet)

def extract_hashtags(tweet):
        return re.findall(r'#\w+', tweet)

df_tweets = df[df['airline_detected'] != 'Other'].copy()
df_tweets['add'] = df_tweets['tweet_text'].apply(extract_add)
df_tweets['add'] = df_tweets['add'].apply(lambda x: ' '.join(x))

df_tweets['hashtags'] = df_tweets['tweet_text'].apply(extract_hashtags)
df_tweets['hashtags'] = df_tweets['hashtags'].apply(lambda x: ' '.join(x))

df_tweets['tweet_text'] = df_tweets['tweet_text'].apply(lambda x: re.sub(r'@\w+', '', x))
df_tweets['tweet_text'] = df_tweets['tweet_text'].apply(lambda x: re.sub(r'#\w+', '', x))
    

def clean_symbols(tweet):
    tweet = re.sub(r"http\S+|www\S+|https\S+", '', tweet, flags=re.MULTILINE)
    tweet = re.sub(r"[^\w\s]", '', tweet)  
    tweet = re.sub(r'\s+', ' ', tweet).strip()
    return tweet
df_tweets['tweet_text'] = df_tweets['tweet_text'].apply(clean_symbols)



class Time:
    """
    Represents the time of day.
    attributes: hour, minute, second
    """
    
    def __init__(self, hour: int = 0, minute: int = 0, second: int = 0) -> None:
        """ 
        Initializes a Time object.
        :param hour: integer value for hour
        :param minute: integer value for minute
        :param second: integer value for second
        """
        self.hour: int = hour
        self.minute: int = minute
        self.second: int = second
            
    def __str__(self) -> str:
        """ 
        Returns a string representation of the Time object.
        :returns: string representation of the Time object.
        """
        return '{:02d}:{:02d}:{:02d}'.format(self.hour, self.minute, self.second)
    
    def get_hour(self) -> int:
        """
        Returns the amount of hours
        :returns: hours
        """
        return self.hour
    def get_minute(self) -> int:
        """
        Returns the amount of minutes
        :returns: minutes
        """
        return self.minute
    
    def get_second(self) -> int:
        """
        Returns the amount of seconds
        :returns: seconds
        """
        return self.second
    
    def set_hour(self, hour: int) -> None:
        """
        Sets a new value for hours
        :param hour: integer value
        """
        self.hour = hour
    
    def set_minute(self, minute: int) -> None:
        """
        Sets a new value for minutes
        :param minute: integer value
        """
        self.minute = minute
    
    def set_second(self, second) -> None:
        """
        Sets a new value for seconds
        :param second: integer value
        """
        self.second = second
def change_to_datetime(created_at: str):
    return datetime.strptime(created_at, "%a %b %d %H:%M:%S %z %Y")
df_tweets['created_at'] = df_tweets['created_at'].apply(change_to_datetime)

with sqlite3.connect(r"C:\Users\20243874\Desktop\JBG030-group32\fulldatasql.db") as conn:
    df_tweets.to_sql('tweets_cleaned', conn, if_exists='replace', index=False)
    query = '''
        SELECT airline_detected, COUNT(tweet_text) as tweet_count
        FROM tweets_cleaned
        GROUP BY airline_detected
        ORDER BY airline_detected
    '''
    df_grouped = pd.read_sql_query(query, conn)
print(df_grouped)

