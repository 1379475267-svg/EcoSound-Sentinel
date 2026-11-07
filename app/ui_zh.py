"""Chinese labels for the application; raw prediction identifiers stay intact."""
from pathlib import Path
import matplotlib

matplotlib.use('Agg')
from matplotlib import font_manager

for family in ('Microsoft YaHei', 'SimHei', 'SimSun'):
    try:
        font_manager.findfont(font_manager.FontProperties(family=family), fallback_to_default=False)
        matplotlib.rcParams['font.sans-serif'] = [family, 'DejaVu Sans']
        break
    except ValueError:
        continue
matplotlib.rcParams['axes.unicode_minus'] = False


def event_id(event):
    prefix = '鸟声' if event['engine'] == 'birdbox' else '物种'
    return prefix + str(int(event['id'].rsplit('-', 1)[-1]) + 1).zfill(2)


def history_label(path):
    import json
    from urllib.parse import unquote
    try:
        m = json.loads((Path(path) / 'manifest.json').read_text(encoding='utf-8'))
        return unquote(m['original_filename']) + ' · ' + m['run_id'][:15]
    except (OSError, KeyError, ValueError):
        return Path(path).name
