"""Read only the legacy translation inputs, using the pinned archive as data."""
import hashlib
import re
import json
import zipfile
from pathlib import Path

BASE_NAME = "Suzerain_CN_Stable_SteamWin_2026-06-10.zip"
BASE_URL = ("https://github.com/SweeneyJun/Suzerain-CN-Stable-SteamWin/releases/"
            "download/v2026.06.09-3.1.0.1.175/" + BASE_NAME)
BASE_SHA = "c0226aaaf341b025a16caa4a3bc9a726cd489201a47744c131b9d82569e5e387"
ZH = re.compile(r"[\u3400-\u9fff]")
TAG = re.compile(r"<[^<>\n]{1,180}>|\{[^{}]{1,120}\}|\\[nr]")

def check(ok, message):
    if not ok:
        raise ValueError(message)

def sha(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def ref(s):
    return hashlib.sha256(s.encode()).hexdigest()[:24]

def strings(v):
    if type(v) is str:
        yield v
    elif type(v) in (dict, list):
        for value in v.values() if type(v) is dict else v:
            yield from strings(value)

def old_translations(archive):
    import UnityPy
    check(sha(archive) == BASE_SHA, '旧译压缩包校验失败，请从 README 中的原发布页重新下载。')
    out = {}
    def include(t):
        if t and ZH.search(t):
            key = ref(t)
            check(out.setdefault(key,t) == t, '旧译索引冲突')
    with zipfile.ZipFile(archive) as z:
        for prefix in ('database_assets_all_', 'defaultlocalgroup_assets_assets_database_'):
            members = [f for f in z.namelist() if Path(f).name.startswith(prefix) and f.endswith('.bundle')]
            check(len(members)==1, '旧版资料缺失')
            env = UnityPy.load(z.read(members[0]))
            for obj in env.objects:
                if obj.type.name != 'MonoBehaviour':
                    continue
                tree = obj.read_typetree()
                for c in tree.get('conversations', []):
                    for entry in c['dialogueEntries']:
                        for field in entry['fields']:
                            if field['title'] in ('en','Menu Text en'):
                                include(field['value'])
                for s in tree.values():
                    if type(s) is str and s.lstrip().startswith('{'):
                        for text in strings(json.loads(s)):
                            include(text)
            del env
    return out

