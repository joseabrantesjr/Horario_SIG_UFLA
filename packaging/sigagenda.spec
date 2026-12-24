# pyinstaller packaging/sigagenda.spec   (rode a partir da raiz do repositorio)
a = Analysis(['../src/sigagenda/__main__.py'], pathex=['../src'],
             datas=[('../src/sigagenda/calendar_ufla/data', 'sigagenda/calendar_ufla/data')],
             hiddenimports=[])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name='SigAgendaUFLA', console=True)
