"""Rebuild Chinese resources from a verified Build 220 installation and legacy data."""
import csv
import gc
import gzip
import io
import json
import re
import struct
from pathlib import Path
from reader import check, old_translations, TAG, sha

ROOT = Path(__file__).resolve().parent
TABLE = ROOT / "zh.json.gz"
DIGEST = "126e3be15aba191a94d929b8148eaa516736a38705625349a463c2fa07b1663e"

def load_table():
    check(sha(TABLE) == DIGEST, "中文对照表已变化或下载不完整。")
    with gzip.open(TABLE, 'rt', encoding='utf-8') as stream:
        data = json.load(stream)
    check(len(data['patch']) == 292, '文件清单不完整')
    return data['patch'], data['lines']

def replace_text(source, recipe, base):
    if isinstance(recipe, str):
        parts = recipe.split('\1')
        markers = TAG.findall(source)
        check(len(parts)==len(markers)+1, '原文格式标记不匹配')
        return parts[0] + ''.join(a+b for a,b in zip(markers,parts[1:]))
    text = base[recipe[0]] if recipe[0] else source
    if len(recipe)>1:
        for i,j,s in reversed(recipe[1]):
            text = text[:i]+s+text[j:]
    return text

def changes_at(tree, changes, tr):
    for change in changes:
        node = tree
        for name in change[:-2]:
            node = node[name]
        key,index = change[-2:]
        node[key] = tr(node[key],index)

def asset_text(old, kind, edits, tr):
    if kind=='J':
        obj = json.loads(old)
        changes_at(obj,edits,tr)
        return json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    if kind=='C':
        rows = old.splitlines(keepends=True)
        for i,idx in edits:
            raw = rows[i]
            row = next(csv.reader([raw]))
            out = io.StringIO()
            csv.writer(out,lineterminator='').writerow([tr(row[0],idx),row[1]])
            rows[i] = out.getvalue() + raw[len(raw.rstrip('\r\n')):]
        return ''.join(rows)
    check(kind=='T','配置类型有误')
    byindex = dict(edits)
    count = iter(range(len(old)+1))
    def match(m):
        i = next(count)
        s = json.loads(m[2])
        if i in byindex:
            s = tr(s,byindex[i])
        return m[1] + json.dumps(s,ensure_ascii=False)
    return re.sub(r'("(?:title|displayName|description|offerTitle|offerDescription)"\s*:\s*)("(?:[^"\\]|\\.)*")', match, old)

def bundle(path, ops, tr):
    import UnityPy
    env = UnityPy.load(str(path))
    targets = {i:('MonoBehaviour' if k=='M' else 'TextAsset') for i,k,_ in ops}
    objs = {}
    for o in env.objects:
        if targets.get(o.path_id)==o.type.name:
            check(o.path_id not in objs,'资源编号重复')
            objs[o.path_id] = o
    for number,kind,edits in ops:
        o = objs[number]
        if kind=='M':
            check(o.type.name=='MonoBehaviour','场景类型有误')
            tree = o.read_typetree()
            changes_at(tree,edits,tr)
            o.save_typetree(tree)
        else:
            check(o.type.name=='TextAsset','文本类型有误')
            asset = o.read()
            asset.m_Script = asset_text(asset.m_Script,kind,edits,tr)
            asset.save()
    return env.file.save(packer='original')

def labels(path,ops,tr):
    data = path.read_bytes()
    start,offset_size,n,pos,length,total = struct.unpack_from('<6I',data,8)
    check(start+offset_size==pos and n==total+1 and offset_size==n*4,'界面布局不匹配')
    offsets = struct.unpack_from('<%dI'%n,data,start)
    values = [data[pos+a:pos+b] for a,b in zip(offsets,offsets[1:])]
    for number,idx in ops:
        values[number] = tr(values[number].decode('utf-8'),idx).encode('utf-8')
    result = bytearray(data)
    newpos = 0
    for i,s in enumerate(values):
        struct.pack_into('<I',result,start+4*i,newpos)
        newpos += len(s)
    check(newpos==length,'界面文本区域长度不匹配')
    result[pos:pos+length] = b''.join(values)
    return result

def build(patch, lines, archive, original, output, required):
    print('读取基础汉化的译文，压缩包内的程序不会运行。',flush=True)
    base = old_translations(archive)
    gc.collect()
    def tr(s,index):
        return replace_text(s,lines[index],base)
    for i,name in enumerate(required,1):
        if i%40==0 or i==1 or name.startswith('6a3ab'):
            print('生成中文文件 %d / %d' % (i,len(required)),flush=True)
        en,zh,ops = patch[name]
        src = original / name
        dst = output / name
        check(sha(src)==en,'原版备份不匹配 '+name)
        transform = labels if name.endswith('.dat') else bundle
        dst.write_bytes(transform(src,ops,tr))
        check(sha(dst)==zh,'生成校验不通过，尚未写入游戏目录。请检查依赖版本。'+name)
        if src.stat().st_size>1000000 or i%50==0:
            gc.collect()

