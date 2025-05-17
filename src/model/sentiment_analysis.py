from transformers import AutoTokenizer, AutoModelForSequenceClassification
import torch
import sqlite3
import pandas as pd
from tqdm import tqdm
from torch.nn.functional import softmax
import numpy as np

# Load model and tokenizer
model_name = "tabularisai/multilingual-sentiment-analysis"
tokenizer = AutoTokenizer.from_pretrained(model_name)
model = AutoModelForSequenceClassification.from_pretrained(model_name)
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
model.to(device)

# Connect to DB
conn = sqlite3.connect("fulldatasql.db")
cursor = conn.cursor()
cursor.execute("ALTER TABLE tweets ADD COLUMN sentiment] INTEGER;") # Add new column
print('The column is added')
# Query for all tweets with NULL sentiment
query = "SELECT ROWID AS rowid, tweet_text FROM tweets WHERE sentiment IS NULL"

# Read in manageable chunks
def read_batches(query, chunksize=500):
    for chunk in pd.read_sql_query(query, conn, chunksize=chunksize):
        yield chunk

# Predict sentiment in sub-batches to avoid GPU memory overload
def predict_sentiment(texts, batch_size=64):
    preds = []
    for i in range(0, len(texts), batch_size):
        sub_texts = texts[i:i + batch_size]
        inputs = tokenizer(sub_texts, padding=True, truncation=True, return_tensors="pt").to(device)
        with torch.no_grad():
            logits = model(**inputs).logits
            probs = softmax(logits, dim=1)
            labels = torch.argmax(probs, dim=1).tolist()
            preds.extend(labels)
    return preds

# Processing loop for all batches
for batch in tqdm(read_batches(query)):
    print(f"Processing {len(batch)} rows...")
    sentiments = predict_sentiment(batch["tweet_text"].tolist())

    # Update sentiment in DB using rowid
    for row_index, sentiment in zip(batch["rowid"], sentiments):
        cursor.execute("UPDATE tweets SET sentiment = ? WHERE ROWID = ?", (sentiment, row_index))

    conn.commit()  # Save changes to the database

print("✅ All rows processed and sentiment updated.")


