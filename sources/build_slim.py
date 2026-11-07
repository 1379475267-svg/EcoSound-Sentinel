"""Create a fresh inference-only release, retaining the full release as fallback."""
from pathlib import Path
import json
import shutil
import subprocess

APP=Path(__file__).resolve().parents[1]
SOURCE=Path('D:/EcoSound-Releases/EcoSoundSentinel-Windows-x64-20261021')
DEST=Path('D:/EcoSound-Releases/EcoSoundSentinel-Windows-x64-20261021-slim-zh')
REMOVED=[]


def reason(rel):
    parts=rel.parts
    text=rel.as_posix()
    if '__pycache__' in parts or rel.suffix in ('.pyc','.pyo'):
        return '生成缓存'
    if text.startswith('runtime/python/Lib/site-packages/torch/'):
        if rel.suffix in ('.lib','.pdb') or '/torch/include/' in text:
            return 'PyTorch 编译开发文件'
    if text.startswith('runtime/python/Lib/') and ('test' in parts or 'tests' in parts):
        return 'Python 测试资料'
    prefix='runtime/python/Lib/site-packages/'
    if text.startswith(prefix):
        package=text[len(prefix):].split('/')[0]
        if package in ('onnx','polars','_polars_runtime_32'):
            return '训练或模型导出依赖'
        if package=='streamlit':
            return '使用随应用附带的中文界面副本'
    if text.startswith('engines/BirdNET-Analyzer/_internal/gradio/'):
        return '未使用的第三方图形界面资源'
    if text.startswith('engines/BirdNET-Analyzer/_internal/birdnet_analyzer/checkpoints/V2.4/BirdNET_GLOBAL_6K_V2.4_Model/'):
        return '未使用的 SavedModel 格式（保留 TFLite 模型）'
    if parts and parts[0] in ('app','sources'):
        return '使用新版应用源码'
    if rel.name in ('file-manifest.json','runtime.log','验证结果.json','测试范围.txt'):
        return '替换旧版验证记录'
    return None


def main():
    DEST.mkdir(exist_ok=False)
    files=[p for p in SOURCE.rglob('*') if p.is_file()]
    for i,p in enumerate(files):
        rel=p.relative_to(SOURCE)
        why=reason(rel)
        if why:
            REMOVED.append(dict(path=rel.as_posix(),bytes=p.stat().st_size,reason=why))
            continue
        out=DEST/rel
        out.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(p,out)
        if i%10000==0:print('Copy',i,'/',len(files),flush=True)
    app=DEST/'app';app.mkdir(exist_ok=True)
    for name in ('app.py','pipeline.py','names_zh.py','pcen_view.py','run_ui.py','ui_zh.py','test_pipeline.py'):
        shutil.copy2(APP/name,app/name)
    shutil.copytree(APP/'.web-deps',app/'.web-deps',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    (app/'resources').mkdir()
    shutil.copy2(APP.parents[1]/'data/species_display_zh.json',app/'resources/species_display_zh.json')
    sources=DEST/'sources';sources.mkdir()
    for name in ('Launcher.cs','build_slim.py','localize_framework.py'):
        shutil.copy2(APP/'desktop'/name,sources/name)
    compiler=Path(r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe')
    subprocess.run([str(compiler),'/nologo','/target:winexe','/platform:anycpu',
                    '/reference:System.Windows.Forms.dll','/reference:System.Drawing.dll',
                    '/reference:System.Web.Extensions.dll','/out:'+str(DEST/'声境哨兵.exe'),
                    str(APP/'desktop/Launcher.cs')],check=True)
    # Supply the MSVC runtime next to Python instead of relying on another installed app.
    for name in ('MSVCP140.dll','VCRUNTIME140.dll','VCRUNTIME140_1.dll'):
        source=DEST/'engines/BirdNET-Analyzer/_internal'/name
        shutil.copy2(source,DEST/'runtime/python'/name)
    settings=json.loads((DEST/'settings.json').read_text(encoding='utf-8'))
    settings['port']=8770
    (DEST/'settings.json').write_text(json.dumps(settings,indent=2),encoding='utf-8')
    (DEST/'licenses/framework-zh-patch.json').write_bytes((APP/'.web-deps/framework-zh-patch.json').read_bytes())
    (DEST/'精简清单.json').write_text(json.dumps(REMOVED,ensure_ascii=False,indent=2),encoding='utf-8')
    (DEST/'功能范围.txt').write_text('''精简中文版：保留鸟声检测、物种候选、增强频谱、试听、复核备注和结果导出。
本版本按推理用途裁剪，不提供模型训练、ONNX 模型导出或 C++ 扩展编译。
鸟类中文名使用已有可靠映射；没有中文名称的条目保留原英文与学名。
科研原始预测、JSON/CSV 协议字段保持原样，用户界面优先显示中文。
框架中文改动清单位于 licenses/framework-zh-patch.json，修改后的源文件随包提供。
''',encoding='utf-8-sig')
    print('SLIM STAGED',str(DEST),flush=True)
    print('Removed bytes',sum(x['bytes'] for x in REMOVED),flush=True)


if __name__=='__main__':main()
