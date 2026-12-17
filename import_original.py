"""Optional: copy a literal SYSTEM string and icon without running the old app."""
import ast
from pathlib import Path
import sys
import shutil

def run(source, dest):
    if source.resolve()==dest.resolve():
        raise ValueError("Choose your old project, not the new folder.")
    tree=ast.parse((source/'main.py').read_text(encoding='utf-8-sig'))
    values=[n.value for n in tree.body if isinstance(n,ast.Assign)
            and any(isinstance(t,ast.Name) and t.id=='SYSTEM' for t in n.targets)]
    if len(values)!=1 or not isinstance(values[0],ast.Constant) or not isinstance(values[0].value,str):
        raise ValueError("Expected a literal SYSTEM string. Copy your prompt manually instead.")
    text=values[0].value
    if not text.strip() or 'gsk_' in text:
        raise ValueError("Empty prompt or possible credential. Check manually.")
    target=dest/'app'/'persona.txt'
    if not (dest/'app'/'persona.txt.bak').exists():
        shutil.copyfile(target,dest/'app'/'persona.txt.bak')
    target.write_text(text,encoding='utf-8')
    icon=source/'echoid.png'
    if icon.is_file():
        shutil.copyfile(icon,dest/'echoid.png')
        print("Icon copied.")
    print("SYSTEM copied. Review app/persona.txt for personal details before publishing.")

if __name__=='__main__':
    if len(sys.argv)!=2:
        sys.exit('Usage: python import_original.py "path to old project"')
    try:
        run(Path(sys.argv[1]),Path(__file__).resolve().parent)
    except (OSError,SyntaxError,ValueError) as exc:
        sys.exit(f"Import stopped: {exc}")
