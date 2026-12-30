from pathlib import Path
base=Path(__file__).resolve().parent/'report'
doc='\n\n'.join((base/(k+'.md')).read_text(encoding='utf8').strip() for k in ('start','part','end'))
(base/'REPORT.md').write_text(doc+'\n',encoding='utf8',newline='\n')
