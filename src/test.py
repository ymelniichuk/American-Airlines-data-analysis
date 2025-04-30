import json
import pandas as pd

path = "../JBG030-GROUP32/data/airlines-1558527599826.json"

df = pd.read_json(path, lines = True)

print(df['entities'].iloc[0])