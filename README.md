# JBG030-group32
Group 32 work for DBL
Use Python 3.11.9 

This repository is the full group work for American Aviators. Within the repository, there are multiple folders. The relevant code to go from raw data -> final project is within FINAL CODE.

├── FINAL CODE/
│ ├── conv_mine.py # Conversation tagging (split 1 & 2)
│ ├── data_cleaning.py # Full data cleaning
│ ├── json_sql_converter_new.py # Converts JSON tweet files to SQLite DB
│ └── sentiment_analysis.py # Sentiment classification using transformers
│
├── past visuals/ # Previously generated plots, figures
├── unused code/ # Archived or experimental scripts
│
├── requirements.txt # All Python dependencies
├── .gitignore # Files/folders to be excluded from Git
└── README.md # Current document

Key features:

Download process:
1. Clone repo onto computer by writing the following into terminal:
cd ~/Documents
git clone https://github.com/catherinekasia/JBG030-group32.git
cd JBG030-group32

2. DOWNLOAD DATA
File is too large for Github, so once downloaded place it into the JBG030-group32 folder. DO NOT edit the folder name, should be "data" as was when downloaded.

3. REQUIREMENTS
Install key packages, see requirements.txt for full list.
pip install -r requirements.txt

Usage:
***note: FINAL CODE is the only relevant code, rest is for testing/past milestone double checks. 
1. Convert raw JSON files to SQLite:
Reads all JSON files within data folder, creates a fulldatasql.db database.
python json_sql_converter_new.py

2. Clean and prepare tweets:
Removes irrelevant columns ad duplicate entries. Detects language and filters airline-related tweets.
python data_cleaning.py

3. Tag conversations
Split 1: Backtracks tweets into convos, Split 2: forward-track user-airline convo chains. Adds a conversation column to the DB and exports tagged CSV file.
python conv_mine.py

4. Run sentiment analysis 
Classify tweets using a multilingual transofrmer. Adds a sentiment column to the database.
python sentiment_analysis.py





