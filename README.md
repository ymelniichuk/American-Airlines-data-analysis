# JBG030-group32
Group 32 work for DBL
Use Python 3.11.9 

This repository is the full group work for American Aviators. Within the repository, there are multiple folders. The relevant code to go from raw data -> final project is within FINAL CODE.

FINAL CODE
├── json_sql_converter_new.py # Converts raw tweet JSON files into a structured SQLite database
├── Done.py # Cleans and preprocesses tweet data (punctuation, deduplication, language tagging)
├── conv_mine.py # Tags conversations in the tweets DB using the two split definitions
└── sentiment_analysis.py # Assigns sentiment scores using a multilingual transformer


1. Clone repo onto computer by writing the following into terminal:
cd ~/Documents
git clone https://github.com/catherinekasia/JBG030-group32.git
cd JBG030-group32

2. DOWNLOAD DATA
File is too large for Github, so once downloaded place it into the JBG030-group32 folder. DO NOT edit the folder name, should be "data" as was when downloaded.

3.

Structure: 
data -> tweets
notebooks -> exploratory data analysis/ non-permanent
src -> permanent, e.g. sentiment analysis