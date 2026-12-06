from pathlib import Path
import shutil
root=Path(__file__).resolve().parents[1]
target=(root/'docs').resolve()
if target.parent!=root.resolve():raise SystemExit('Unsafe Pages path')
shutil.copytree(root/'dist',target,dirs_exist_ok=True)
(target/'.nojekyll').write_text('',encoding='utf-8')
print('Pages ready:',target)
