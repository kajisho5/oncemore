"""Deals the pieces of the film out to the machines, the dear ones first, each to the one with the least to do."""
import json
import subprocess

o = json.load(open('order.json'))
rows = subprocess.run(['./film', 'plan', str(o['piece']), '--root', '.', '--fps', str(o['fps'])], capture_output=True, text=True, check=True).stdout.split('\n')
pieces = []
for r in filter(None, rows):
    a, b, shot = r.split(' ', 2)
    a, b = max(int(a), o['from']), min(int(b), o['to'])
    if a < b:
        name = shot.split('(')[0]
        pieces.append(((b - a) * o['cost'].get(name, 1.0), a, b))
jobs = [[0.0, []] for _ in range(o['machines'])]
for w, a, b in sorted(pieces, reverse=True):
    j = min(jobs, key=lambda j: j[0])
    j[0] += w
    j[1].append(f'{a}-{b}')
print(json.dumps([{'id': i, 'pieces': ' '.join(j[1])} for i, j in enumerate(jobs) if j[1]]))
