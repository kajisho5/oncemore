"""Deals the pictures of look.json out to the machines, two lists for each."""
import json

o = json.load(open('look.json'))
n = min(o['machines'], len(o['frames']))
jobs = [[[], []] for _ in range(n)]
for i, f in enumerate(o['frames']):
    jobs[i % n][i // n % 2].append(str(f))
print(json.dumps([{'id': i, 'lists': ' '.join(','.join(x) for x in j if x)} for i, j in enumerate(jobs)]))
