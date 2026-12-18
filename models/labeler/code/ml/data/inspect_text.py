import json                                            
import random
from collections import Counter
from pathlib import Path 

IN_FILE = Path("data/processed/issues_labeled.jsonl")   
classes = ("bug", "feature", "question")                

with IN_FILE.open(encoding="utf-8") as f:              
    records = [json.loads(line) for line in f]         

total = Counter()                                      
empty = Counter()
has_type = Counter()
has_fence = Counter()
has_url = Counter()

for record in records:
    label = record["label"]                             
    body = record["body"]
    total[label] += 1
    if not body.strip():                                
        empty[label] += 1
    if "Type:" in body[:200]:                          
        has_type[label] += 1
    if "```" in body:                                   
        has_fence[label] += 1
    if "http" in body:                                 
        has_url[label] += 1


def share(counter, label):                              
    return f"{counter[label] / total[label]:.1%}"       


print(f"{'class':<10}{'rows':>8}{'empty':>8}{'Type:':>8}{'fence':>8}{'url':>8}")
for label in classes:
    print(
        f"{label:<10}{total[label]:>8}{share(empty, label):>8}"
        f"{share(has_type, label):>8}{share(has_fence, label):>8}{share(has_url, label):>8}"
    )

random.seed(0)                                          
for label in classes:
    print("\n===", label)
    pool = [record for record in records if record["label"] == label]
    for record in random.sample(pool, 5):              
        print(record["number"], repr(record["body"][:150]))