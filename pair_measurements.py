"""Pareado exacto de exportaciones locales/remotas, sin consultar ni modificar M3."""
import argparse
import csv
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

PARAMETERS = ('ph', 'con', 'od', 'tur', 'tsd', 'tem')
ROOT = Path(__file__).resolve().parent


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def key(row, remote, zone):
    stamp = datetime.fromisoformat(row['fecha' if remote else 'timestamp'])
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone(zone).replace(tzinfo=None)
    return row['dispositivo_id' if remote else 'device'], stamp.isoformat()


def pair(originals, remotes, zone):
    left, right = defaultdict(list), defaultdict(list)
    for row in originals:
        left[key(row, False, zone)].append(row)
    for row in remotes:
        right[key(row, True, zone)].append(row)
    pairs, unmatched_left, unmatched_right, ambiguous = [], [], [], []
    for k in sorted(left.keys() | right.keys()):
        a, b = left[k], right[k]
        if len(a) > 1 or len(b) > 1:
            ambiguous.append({'device': k[0], 'fecha_local': k[1], 'original_count': len(a), 'remote_count': len(b)})
            unmatched_left.extend(a)
            unmatched_right.extend(b)
        elif a and b:
            pairs.append((a[0], b[0]))
        else:
            unmatched_left.extend(a)
            unmatched_right.extend(b)
    return pairs, unmatched_left, unmatched_right, ambiguous


def write(path, rows, fields):
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--remote', default='remote_virtual_data.csv',
                        help='CSV de la terminal virtual exportado del servidor remoto')
    args = parser.parse_args()
    folder = args.folder.resolve()
    if not folder.is_relative_to(ROOT):
        parser.error('La carpeta debe estar dentro de terminal_virtual')
    config = json.loads((folder / 'config_snapshot.json').read_text(encoding='utf-8'))
    start = config.get('simulation_start')
    zone = datetime.fromisoformat(start).tzinfo if start else None
    if zone is None:
        parser.error('Se requiere simulation_start con offset en config_snapshot.json para interpretar fechas remotas')
    originals, remotes = read(folder / 'virtual_measurements.csv'), read(folder / args.remote)
    pairs, missing, extra, ambiguous = pair(originals, remotes, zone)
    # Optional independent batch linkage from local SQLite, opened read-only.
    database = (ROOT / config['database']).resolve()
    local_batches = {}
    if database.is_relative_to(ROOT) and database.exists():
        with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
            local_batches = dict(db.execute('SELECT id,batch FROM measurements'))
    details = []
    differences = {p: [] for p in PARAMETERS}
    for a, b in pairs:
        expected_batch = local_batches.get(a['id'])
        row = dict(original_id=a['id'], remote_id=b['id'], device=a['device'],
                   original_timestamp=a['timestamp'], remote_timestamp=b['fecha'],
                   original_batch=expected_batch or '', remote_batch=b['lote_id'],
                   batch_match='' if expected_batch is None else expected_batch == b['lote_id'])
        equal = True
        for p in PARAMETERS:
            delta = Decimal(b[p]) - Decimal(a[p])
            differences[p].append(abs(delta))
            row.update({p+'_original': a[p], p+'_remote': b[p], p+'_difference': str(delta)})
            equal = equal and delta == 0
        row['all_values_equal'] = equal
        details.append(row)
    output = folder / ('pairing_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'))
    output.mkdir()
    fields = ['original_id', 'remote_id', 'device', 'original_timestamp', 'remote_timestamp',
              'original_batch', 'remote_batch', 'batch_match']
    fields += [p+s for p in PARAMETERS for s in ('_original', '_remote', '_difference')]
    fields += ['all_values_equal']
    write(output / 'paired_measurements.csv', details, fields)
    write(output / 'unpaired_original_measurements.csv', missing, list(originals[0]) if originals else ['id'])
    write(output / 'unpaired_remote_measurements.csv', extra, list(remotes[0]) if remotes else ['id'])
    write(output / 'ambiguous_keys.csv', ambiguous, ['device', 'fecha_local', 'original_count', 'remote_count'])
    summary = dict(original_file=str(folder / 'virtual_measurements.csv'), remote_file=str(folder / args.remote),
        criterion='exact_device_and_local_timestamp_without_value_based_matching', remote_timezone=str(zone),
        originals=len(originals), remotes=len(remotes), paired=len(pairs),
        original_coverage_pct=100*len(pairs)/len(originals) if originals else None,
        originals_unpaired=len(missing), remotes_unpaired=len(extra), ambiguous_keys=len(ambiguous),
        all_six_values_equal=sum(r['all_values_equal'] for r in details),
        rows_with_value_differences=sum(not r['all_values_equal'] for r in details),
        batches_verified=sum(r['batch_match'] is True for r in details),
        batch_mismatches=sum(r['batch_match'] is False for r in details),
        batch_unavailable=sum(r['batch_match'] == '' for r in details),
        parameters={p: {'different': sum(d != 0 for d in values),
                        'max_absolute_error': float(max(values)) if values else None,
                        'mean_absolute_error': float(sum(values)/len(values)) if values else None}
                    for p, values in differences.items()})
    (output / 'pairing_summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print('Resultados:', output)


if __name__ == '__main__':
    main()
