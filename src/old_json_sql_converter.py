import json
import sqlite3
import os


#create/connect to empty db for data to be loaded
conn = sqlite3.connect("../JBG030-GROUP32/fulldatasql.db")
cursor = conn.cursor()


#create tweet table structure
cursor.execute('''CREATE TABLE IF NOT EXISTS tweets
                   (created_at TEXT, id INTEGER PRIMARY KEY, id_str TEXT, text TEXT,
                   source TEXT, truncated INTEGER, in_reply_to_status_id INTEGER,
                   in_reply_to_status_id_str TEXT, in_reply_to_user_id INTEGER,
                   in_reply_to_user_id_str TEXT, in_reply_to_screen_name TEXT, user_id INTEGER,
                   user_name TEXT, user_screen_name TEXT, user_location TEXT, user_description TEXT,
                   user_protected INTEGER, user_verified INTEGER, user_followers_count INTEGER,
                   user_friends_count INTEGER, user_listed_count INTEGER, user_favourites_count INTEGER,
                   user_statuses_count INTEGER, user_created_at TEXT, user_geo_enabled INTEGER,
                   user_default_profile INTEGER, user_default_profile_image INTEGER,
                   user_contributors_enabled INTEGER, user_is_translator INTEGER, is_quote_status INTEGER,
                   quote_count INTEGER, reply_count INTEGER, retweet_count INTEGER, favorite_count INTEGER)''')


#path to general folder with data
directory = "../JBG030-GROUP32/data"
files = os.listdir(directory)


#processing each file
for file in files:
   #path to singular files
   file_path = f"../JBG030-GROUP32/data/{file}"


   #skip empty lines (chatgpt-made, ensure correct)
   if os.stat(file_path).st_size == 0:
       print(f"Skipping empty file: {file}")
       continue


   #open file w/ utf-8 encoding, there were emojis/weird charac in some so errors=replace
   with open(file_path, encoding="utf-8", errors="replace") as tweets:
       print(file)


       #read each line in file + skip blank
       for line in tweets:
           if not line.strip():
               continue


           try:
               tweet = json.loads(line)


               #skip tweet w/ no id/user
               if tweet.get('id') is None or tweet.get('user') is None:
                   continue
              
               #insert tweet to db
               user = tweet['user']
               cursor.execute(
                   '''INSERT OR IGNORE INTO tweets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                   (tweet['created_at'], tweet['id'], tweet['id_str'], tweet['text'], tweet['source'], tweet['truncated'],
                    tweet['in_reply_to_status_id'], tweet['in_reply_to_status_id_str'], tweet['in_reply_to_user_id'],
                    tweet['in_reply_to_user_id_str'], tweet['in_reply_to_screen_name'], user['id'], user['name'],
                    user['screen_name'], user['location'], user['description'], user['protected'], user['verified'],
                    user['followers_count'], user['friends_count'], user['listed_count'], user['favourites_count'],
                    user['statuses_count'], user['created_at'], user['geo_enabled'], user['default_profile'],
                    user['default_profile_image'], user['contributors_enabled'], user['is_translator'],
                    tweet['is_quote_status'], tweet['quote_count'], tweet['reply_count'],
                    tweet['retweet_count'], tweet['favorite_count']))


           #handles errors
           except Exception as e:
               print(f"something bad here")
               continue
          
   #comm changes to db after each file
   conn.commit()


conn.close()

