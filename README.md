# JBG030-group32

**Group 32 work for DBL**  
Use Python 3.11.9

This repository is the full group work for *American Aviators*. Within the repository, there are multiple folders. The relevant code to go from raw data → final project is located inside the `FINAL CODE` directory.

```
├── FINAL CODE/
│   ├── conv_mine.py                   # Conversation tagging (split 1 & 2)
│   ├── data_cleaning.py               # Full data cleaning
│   ├── json_sql_converter_new.py      # Converts JSON tweet files to SQLite DB
│   ├── sentiment_analysis.py          # Sentiment classification using transformers
│   └── visualizations_for_poster.py   # Visualizations for final poster
│
├── final visuals/          # Generated visuals for final poster
│
├── past visuals/
│   ├── past png visuals/              # Previously generated plots, figures
│   ├── milestone1_vis.py              #Code for milestone1 visualizations
│   ├── milestone2_vis.py              #Code for milestone2 visualizations
│   └── milestone3_visunused.py        #Code for milestone3 visualizations not on poster
│
├── unused code/            # Archived or experimental scripts
├── requirements.txt        # All Python dependencies
├── .gitignore              # Files/folders to be excluded from Git
└── README.md               # Current document
```

## Key Features
> **Note:** Some visualizations within milestone 1 relating to the comparison between the cleaned db and the uncleaned db will not work without modifying directory paths.

- JSON to SQLite tweet ingestion  
- Full data cleaning and airline-based filtering  
- Conversation tagging (split 1 and split 2)  
- Multilingual sentiment analysis using HuggingFace  

##  Download Process

1. **Clone the repository** onto your computer:

   ```
   cd ~/Documents
   git clone https://github.com/catherinekasia/JBG030-group32.git
   cd JBG030-group32
   ```

2. **Download the `data/` folder**  
   This file is too large for GitHub. Once downloaded, place it directly into the `JBG030-group32/` folder.  
   **Do not** rename the folder — it must remain as `data`.

3. **Install required packages**  
   Install all necessary dependencies using the provided requirements file:

   ```
   pip install -r requirements.txt
   ```

##  Usage Instructions

> **Note:** Only files inside `FINAL CODE` are relevant for final project execution. Other folders are for previous milestones or testing.

### 1. Convert raw JSON files to SQLite

Reads all JSON files in the `data/` folder and creates a `fulldatasql.db` SQLite database.

```
python json_sql_converter_new.py
```

### 2. Clean and prepare tweets

Removes irrelevant columns and duplicate entries, detects language, and filters tweets by airline.

```
python data_cleaning.py
```

### 3. Tag conversations

- **Split 1:** Backtracks tweets into conversations  
- **Split 2:** Forward-tracks user–airline conversation chains  
Adds a `conversation` column to the database and exports a tagged CSV file.

```
python conv_mine.py
```

### 4. Run sentiment analysis

Classifies tweet sentiment using a multilingual transformer.  
Adds a `sentiment` column to the database.

```
python sentiment_analysis.py
```

## Further Repositories
To access the repository for the **LLM**, https://github.com/SpelGekko/DBL-llm.git
> **Note:** Separate README, contains the system for analyzing tweets related to American Airlines and generating PR responses using the Phi-3.5 mini LLM with vector search capabilities.


To access the repository for the **website**, https://github.com/SpelGekko/dbl-website-nextjs.git 
> **Note:** Separate README, contains the source code for the American Aviators Preview website. It houses 3 main webpages: home page, language model page, and fake twitter page.
