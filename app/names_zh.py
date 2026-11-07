"""Read-only Chinese display names, keyed by unchanged scientific names."""
import json
from pathlib import Path
import re

from pipeline import HERE, NET
from ui_zh import event_id

OFFICIAL = NET.parent / '_internal/birdnet_analyzer/labels/V2.4/BirdNET_GLOBAL_6K_V2.4_Labels_zh.txt'
LOCAL = HERE / 'resources/species_display_zh.json'
if not LOCAL.is_file():
    LOCAL = HERE.parents[1] / 'data/species_display_zh.json'


def is_translation(value):
    return (isinstance(value, str) and bool(re.search(r'[\u3400-\u9fff]', value))
            and value.strip() not in {'未提供中文译名', '未知', '无'})


def load_names():
    names = {}
    try:
        entries = json.loads(LOCAL.read_text(encoding='utf-8')).get('entries', {})
        for scientific, entry in entries.items():
            value = entry.get('common_name_zh') if isinstance(entry, dict) else None
            if is_translation(value):
                names[scientific] = value.strip()
    except (OSError, ValueError, AttributeError):
        pass
    try:
        for line in OFFICIAL.read_text(encoding='utf-8-sig').splitlines():
            scientific, separator, name = line.partition('_')
            if separator and is_translation(name):
                names[scientific.strip()] = name.strip()
    except (OSError, UnicodeError):
        pass
    return names


def display_name(event, names):
    if event['engine'] == 'birdbox' and event['label'] == 'bird':
        return '疑似鸟声'
    return names.get(event['label']) or event.get('common_name') or event['label']


def display_row(event, names):
    return {'编号': event_id(event), '名称': display_name(event, names),
            '来源': '鸟声检测' if event['engine']=='birdbox' else '物种识别', '开始/秒': event['start'], '结束/秒': event['end'],
            '英文名': event.get('common_name', ''),
            '学名 / 原始类别': event['label'], '原始分数': event['score'],
            '关联': '时间重叠' if event['relation'] == 'time_overlap' else '仅单侧检出'}
