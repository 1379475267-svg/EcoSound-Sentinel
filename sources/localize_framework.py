"""Patch user-visible labels in a private Streamlit copy, preserving upstream install."""
from pathlib import Path
import json
import shutil

APP=Path(__file__).resolve().parents[1]
SOURCE=Path.home()/'Downloads/BirdBox/.venv/Lib/site-packages/streamlit'
TARGET=APP/'.web-deps/streamlit'
TRANSLATIONS={
    'Upload':'选择录音', 'Upload directories':'选择文件夹', 'Browse files':'浏览文件',
    'Drag and drop a file here':'拖放录音到这里', 'Drag and drop files here':'拖放文件到这里',
    'Drag and drop directories here':'拖放文件夹到这里',
    'Add files':'添加文件', 'Retry Upload':'重新上传',
    'Show/hide columns':'显示或隐藏列', 'Download as CSV':'下载表格',
    'Search':'搜索', 'Fullscreen':'全屏', 'Close fullscreen':'退出全屏',
    'Copy column name':'复制列名', 'Pin column':'固定此列', 'Unpin column':'取消固定',
    'Hide column':'隐藏此列', 'Delete row(s)':'删除所选行', 'Add row':'添加行',
    'Sort ascending':'升序排列', 'Sort descending':'降序排列',
    'No results found':'没有匹配结果', 'Select...':'请选择…',
    'Expand sidebar':'展开侧栏', 'Collapse sidebar':'收起侧栏',
    'Clear all':'全部清除', 'Remove file':'移除文件', 'Remove':'移除',
    'Close':'关闭', 'Cancel':'取消', 'Prev':'上一页', 'Next':'下一页',
}


def main():
    shutil.copytree(SOURCE,TARGET,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    report=[]
    # Read pristine source on each build so applying the patch is reproducible.
    for f in (SOURCE/'static/static/js').glob('*.js'):
        text=f.read_text(encoding='utf-8')
        changes={}
        for english,chinese in TRANSLATIONS.items():
            for quote in ('`','"'):
                old=quote+english+quote
                count=text.count(old)
                if count:
                    text=text.replace(old,quote+chinese+quote)
                    changes[english]=changes.get(english,0)+count
        old='`${c(t,u.Byte,0)} per file`'
        if old in text:
            text=text.replace(old,'`单个文件最多 ${c(t,u.Byte,0)}`')
            changes['file size limit']=1
        text=text.replace('`${e.type} files are not allowed.`','`不支持 ${e.type} 格式。`')
        if changes:
            (TARGET/'static/static/js'/f.name).write_text(text,encoding='utf-8')
            report.append(dict(file=f.name,labels=changes))
    # New asset names prevent a previous English build from remaining in browser cache.
    replacements={r['file']:r['file'][:-3]+'.zh-CN.js' for r in report}
    for f in (TARGET/'static/static/js').glob('*.js'):
        text=f.read_text(encoding='utf-8')
        updated=text
        for old,new in replacements.items():
            updated=updated.replace(old,new)
        if updated!=text:
            f.write_text(updated,encoding='utf-8')
    index=TARGET/'static/index.html'
    text=index.read_text(encoding='utf-8')
    for old,new in replacements.items():
        text=text.replace(old,new)
    index.write_text(text,encoding='utf-8')
    for old,new in replacements.items():
        (TARGET/'static/static/js'/old).replace(TARGET/'static/static/js'/new)
    (APP/'.web-deps/framework-zh-patch.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Localized framework assets:',len(report))


if __name__=='__main__':main()
