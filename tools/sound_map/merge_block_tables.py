"""Merge block-table shards (block_sweep.py + block_loudness.py run with SHARD/SHARDS, as .github/workflows/block_table.yml does)
into one table, recompute the loudness target over all entries, and print how the pool compares with the app's current table.
  python tools/sound_map/merge_block_tables.py out.json part-0.json part-1.json ..."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'experiment'))
import sound_blocks as sb

out, parts = sys.argv[1], [json.loads(Path(p).read_text()) for p in sys.argv[2:]]
table = {k: v for k, v in parts[0].items() if k not in ('entries', 'loudness')}
table['entries'] = {k: e for part in parts for k, e in part['entries'].items()}
missing = [k for k, _ in sb.sweep_items() if k not in table['entries']]
if missing: sys.exit(f'{len(missing)} combinations missing, e.g. {missing[:3]}: a shard failed')
values = [v for e in table['entries'].values() for v in e['sones']]
table['loudness'] = {**parts[0]['loudness'], 'target_sones': round(float(np.median(values)), 3)}
table['source'] = 'tools/sound_map/block_sweep.py + block_loudness.py, C++ chain (audio/stem_voice.cpp, stem_player.cpp), merged from shards'
Path(out).write_text(json.dumps(table, indent=0))

old, new = sb.load_table(), table
a, b = sb.summary(old), sb.summary(new)
lines = [f'| | current table | C++ table |', '| --- | --- | --- |'] + [f'| {k} | {a[k]} | {b[k]} |' for k in ('valid', 'safe', 'distinct')]
lines += ['', '| Top | distinct now | distinct C++ |', '| --- | --- | --- |'] + [f"| {x['top']} | {x['distinct']} | {y['distinct']} |" for x, y in zip(a['tops'], b['tops'])]
gaps = [20 * np.log10(sb.gain_for(new, e, c) / sb.gain_for(old, old['entries'][k], c)) for k, e in new['entries'].items() if k in old['entries'] for c in sb.CUTOFFS]
fail = sum(1 for k, e in new['entries'].items() if k in old['entries'] for j in range(len(sb.CUTOFFS)) if old['entries'][k]['pass'][j]['rise'] and not e['pass'][j]['rise'])
lines += ['', f'Loudness target {old["loudness"]["target_sones"]} -> {new["loudness"]["target_sones"]} sones; playback gain change per point: '
          f'median {np.median(gaps):+.2f} dB, 90% within {np.percentile(np.abs(gaps), 90):.2f} dB.', f'{fail} points that passed now fail in Rising.']
print('\n'.join(lines))
