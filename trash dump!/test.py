import os
import json
from pymongo import MongoClient
from datetime import datetime



def init_mongodb():
    client = MongoClient("mongodb://localhost:27017/")
    db = client["twitter_db"]
    collection = db["tweets"]

    collection.create_index("id", unique=True)
    collection.create_index("created_at")
    return collection

def process_tweets(collection, directory):
    total_processed = 0

    for file in os.listdir(directory):
        file_path = os.path.join(directory, file)

        if os.stat(file_path).st_size == 0:
            print(f"Skipping empty file: {file}")
            continue

        print(f"Processing: {file}")

        with open(file_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue

                try:
                    tweet = json.loads(line)

                    if not tweet.get("id") or not tweet.get("user"):
                        continue

                    tweet["source_file"] = file
                    tweet["import_timestamp"] = datetime.utcnow()

                    collection.insert_one(tweet)
                    total_processed += 1

                    if total_processed % 10000 == 0:
                        print(f"Processed {total_processed} tweets")

                except json.JSONDecodeError as e:
                    print(f"JSON error in {file}: {str(e)[:100]}")
                    continue
                except Exception as e:
                    print(f"Error in {file}: {str(e)[:100]}")
                    continue

    print(f"Total tweets inserted: {total_processed}")

def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(script_dir, "..", "data")

    data_dir = os.path.abspath(data_dir)

    if not os.path.exists(data_dir):
        raise FileNotFoundError(f"Data directory not found: {data_dir}")

    collection = init_mongodb()
    process_tweets(collection, data_dir)

if __name__ == "__main__":
    main()