"""Windows Steam only. Run with Python 3.12. No elevation or account login needed."""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from builder import ROOT, load_table, build
from reader import BASE_NAME, BASE_SHA, BASE_URL, check, sha

BUILD = '27411434'
CATALOG = 'fcaed56e1157d6758e4da49d58e4b814424b64bb4d68e456509b833f93d38aa6'
APP = 'appmanifest_1207650.acf'

def find_game(arg):
    if arg:
        return Path(arg.strip().strip('"')).resolve(strict=True)
    options = []
    if sys.platform == 'win32':
        import winreg
        for hive,key,value in [(winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam','SteamPath'),
                               (winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\WOW6432Node\Valve\Steam','InstallPath')]:
            try:
                with winreg.OpenKey(hive,key) as k:
                    install = Path(winreg.QueryValueEx(k,value)[0])
                options.append(install)
                libs = (install/'steamapps'/'libraryfolders.vdf').read_text(encoding='utf-8-sig')
                options += [Path(s.replace('\\\\','\\')) for s in re.findall(r'"path"\s*"([^"]+)"',libs)]
            except (OSError,UnicodeError):
                pass
    games = {p.resolve() for lib in options for p in [lib/'steamapps'/'common'/'Suzerain']
             if (p/'Suzerain.exe').is_file() and (p.parent.parent/APP).is_file()}
    if len(games)==1:
        return games.pop()
    value = input('请将 Steam 库中 Suzerain 游戏文件夹的完整路径粘贴到这里，回车继续：').strip()
    check(bool(value),'已取消。')
    return find_game(value)

def closed():
    p = subprocess.run([str(Path(os.environ['SystemRoot'])/'System32'/'tasklist.exe'),'/FI','IMAGENAME eq Suzerain.exe','/FO','CSV','/NH'],
                       capture_output=True,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    check(b'suzerain.exe' not in p.stdout.lower(),'请先退出游戏，等待 Steam 完成同步。')

def check_build(game):
    check(game.name.lower()=='suzerain' and game.parent.name.lower()=='common','请指定 Steam 里的 Suzerain 游戏目录。')
    text = (game.parent.parent/APP).read_text(encoding='utf-8-sig')
    check(re.search(r'"buildid"\s*"'+BUILD+'"',text,re.I),'游戏版本不匹配。请勿覆盖新版，必要时使用 Steam 验证游戏文件。')
    check(re.search(r'"StateFlags"\s*"4"',text,re.I),'Steam 还在更新或游戏状态异常。')
    aa = game / 'Suzerain_Data/StreamingAssets/aa'
    check(sha(aa/'catalog.bin')==CATALOG,'资源目录版本有变化。请使用 Steam 验证文件。')
    return aa

def game_file(aa,name):
    if name=='global-metadata.dat':
        dest = aa.parent.parent/'il2cpp_data/Metadata'/name
    else:
        check(re.fullmatch('[0-9a-f]{32}[.]bundle',name),'资源文件名错误')
        dest = aa/'StandaloneWindows64'/name
    check(dest.resolve(strict=True)==dest and dest.is_file(),'文件缺失或重定向，已停止。')
    return dest

def check_copy(src,dst,expected,previous=None):
    check(dst.resolve()==dst and src.resolve(strict=True)==src,'不支持链接文件。')
    handle, tmp = tempfile.mkstemp(prefix='.suz-',dir=dst.parent)
    os.close(handle)
    try:
        shutil.copyfile(src,tmp)
        check(sha(tmp)==expected,'文件复制不完整。')
        if previous is not None:
            check(sha(dst)==previous,'目标文件已被其他程序更改。')
        else:
            check(not dst.exists(),'备份位置已有文件。')
        os.replace(tmp,dst)
    finally:
        Path(tmp).unlink(missing_ok=True)

def get_base(arg,cache):
    if arg:
        path = Path(arg).resolve(strict=True)
    elif (ROOT/BASE_NAME).is_file():
        path = ROOT/BASE_NAME
    else:
        path = cache/BASE_NAME
        if not path.is_file():
            print('正在从 SweeneyJun 的 GitHub Release 下载基础汉化（约 63 MB），仅用作译文输入。',flush=True)
            with urllib.request.urlopen(BASE_URL,timeout=90) as response, tempfile.NamedTemporaryFile(dir=cache,delete=False) as file:
                tmp = Path(file.name)
                try:
                    check(response.geturl().lower().startswith('https://'),'下载地址异常。')
                    for _ in range(66):
                        block = response.read(1024*1024)
                        if not block:
                            break
                        file.write(block)
                    file.close()
                    check(sha(tmp)==BASE_SHA,'压缩包校验不通过。')
                    os.replace(tmp,path)
                finally:
                    file.close()
                    tmp.unlink(missing_ok=True)
    check(sha(path)==BASE_SHA,'旧版汉化校验不通过，请提供 README 指定的完整压缩包。')
    return path

@contextmanager
def lock(cache):
    import msvcrt
    with open(cache/'patch.lock','a+b') as stream:
        stream.seek(0)
        msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
        yield

def run(mode,game,cache,basearg):
    aa = check_build(game)
    rows,lines = load_table()
    targets = {f:game_file(aa,f) for f in rows}
    current = {f:sha(dst) for f,dst in targets.items()}
    bad = [f for f,val in current.items() if val not in rows[f][:2]]
    en = sum(val==rows[f][0] for f,val in current.items())
    print('原版 %d 个，中文 %d 个，未知 %d 个。'%(en,len(rows)-en-len(bad),len(bad)),flush=True)
    check(not bad,'发现版本不符或其他模组，已停止，不会覆盖。')
    if mode=='status':
        return
    want = int(mode=='install')
    todo = [f for f in rows if rows[f][want]!=current[f]]
    if not todo:
        print('所有文件均已处于目标状态。')
        return
    closed()
    orig = cache/'Original'
    out = cache/'Chinese'
    for d in [orig,out]:
        d.mkdir(exist_ok=True)
        check(d.resolve()==d,'不支持链接目录。')
    print('原版备份保存在',orig)
    for f,(eng,zh,_) in rows.items():
        if (orig/f).exists():
            check(sha(orig/f)==eng,'本机备份异常。请用 Steam 验证文件。')
        elif current[f]==eng and want:
            check_copy(targets[f],orig/f,eng)
        elif f in todo or want:
            raise ValueError('本机原版备份不全。可使用 Steam 验证游戏文件还原。')
    if want:
        needed = [f for f in todo if not (out/f).is_file() or sha(out/f)!=rows[f][1]]
        if needed:
            archive = get_base(basearg,cache)
            with tempfile.TemporaryDirectory(dir=cache) as work:
                built = Path(work)
                build(rows,lines,archive,orig,built,needed)
                for f in needed:
                    os.replace(built/f,out/f)
    else:
        for f in todo:
            if not (out/f).is_file() or sha(out/f)!=rows[f][1]:
                check(not (out/f).exists(),'中文缓存内容有变化，已停止。')
                check_copy(targets[f],out/f,rows[f][1])
    source,rollback = (out,orig) if want else (orig,out)
    for f in todo:
        check(sha(source/f)==rows[f][want] and sha(rollback/f)==current[f],'写入前核验未通过。')
    check_build(game)
    closed()
    done = []
    try:
        for f in todo:
            check_copy(source/f,targets[f],rows[f][want],current[f])
            done.append(f)
        check(all(sha(targets[f])==rows[f][want] for f in rows),'写入后核验未通过。')
    except BaseException:
        for f in reversed(done):
            try:
                check_copy(rollback/f,targets[f],current[f],rows[f][want])
            except Exception:
                print('部分文件未能回退，请在 Steam 验证游戏文件完整性。')
        raise
    print('已启用汉化。292 个文件全部核验通过。' if want else '已还原原版。292 个文件全部核验通过。')

if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode',choices=['install','restore','status'])
    parser.add_argument('--game',help='Steam game folder containing Suzerain.exe')
    parser.add_argument('--base',help='Original unmodified upstream legacy ZIP')
    args = parser.parse_args()
    try:
        check(sys.platform=='win32' and sys.version_info[:2]==(3,12),'请使用 Windows 64 位 Python 3.12。')
        game = find_game(args.game)
        cache = Path(os.environ['LOCALAPPDATA']).resolve()/'SuzerainZH'/BUILD
        cache.mkdir(exist_ok=True,parents=True)
        check(cache.resolve()==cache,'不支持链接目录。')
        with lock(cache):
            run(args.mode,game,cache,args.base)
    except Exception as err:
        print('操作已停止。',err)
        sys.exit(1)

