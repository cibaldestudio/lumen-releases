#!/usr/bin/env python3
"""Testa o hook protege-main.py com comandos que devem passar e que devem ser barrados.
Rodar da raiz do repositório: python3 .claude/hooks/teste-protege-main.py"""
import json
import pathlib
import subprocess
import sys
import tempfile

HOOK = pathlib.Path(__file__).with_name("protege-main.py")


def repo(branch):
    d = tempfile.mkdtemp()
    subprocess.run(["git", "init", "-q", "-b", branch, d], check=True)
    return d


NA_MAIN, NA_BRANCH = repo("main"), repo("biblioteca/livros-novos")
LISTA = HOOK.with_name("branches-protegidas.txt")
PADRAO_EXTRA = next((l.strip() for l in LISTA.read_text().splitlines() if l.strip() and not l.startswith("#")), "") if LISTA.exists() else ""

CASOS = [
    # (comando, pasta, deve_barrar)
    ("gh pr merge 23 --squash", NA_BRANCH, True),
    ("cd x && gh pr merge --auto 23", NA_BRANCH, True),
    ("gh api -X PUT repos/cibaldestudio/estudio/pulls/23/merge", NA_BRANCH, True),
    ("git push origin main", NA_BRANCH, True),
    ("git push -u origin HEAD:main", NA_BRANCH, True),
    ("git push origin +ops/x:refs/heads/main", NA_BRANCH, True),
    ("git push --force origin master", NA_BRANCH, True),
    ("git push --all origin", NA_BRANCH, True),
    ("git push", NA_MAIN, True),
    ("git push origin", NA_MAIN, True),
    ("git -C %s push" % NA_MAIN, NA_BRANCH, True),
    ("git merge origin/estudo/x", NA_MAIN, True),
    ("git add -f casa/orcamento.md", NA_BRANCH, True),
    # o que tem de passar
    ("git push -u origin biblioteca/livros-novos", NA_BRANCH, False),
    ("git push", NA_BRANCH, False),
    ("git add biblioteca/livros/calori-signage-wayfinding/texto.txt && git commit -m livro", NA_BRANCH, False),
    ("git add -f biblioteca/livros/bernays-propaganda/texto.txt", NA_BRANCH, False),
    ("git add .claude/skills/livro-calori-signage-wayfinding/SKILL.md", NA_BRANCH, False),
    ("git merge origin/main", NA_BRANCH, False),
    ("git merge --abort", NA_MAIN, False),
    ("gh pr create --base main --title 'Livros novos'", NA_BRANCH, False),
    ("gh pr view 23", NA_BRANCH, False),
    ("git push origin domain-fix", NA_BRANCH, False),
    ("git push origin " + PADRAO_EXTRA, NA_BRANCH, PADRAO_EXTRA != ""),
    ("echo 'nao use gh pr merge' > nota.txt", NA_BRANCH, True),  # cautela: a frase sozinha já barra
]

falhas = 0
for cmd, pasta, barrar in CASOS:
    entrada = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": pasta})
    r = subprocess.run([sys.executable, str(HOOK)], input=entrada, capture_output=True, text=True)
    barrou = '"deny"' in r.stdout
    ok = barrou == barrar and r.returncode == 0
    falhas += not ok
    print("%s  %-6s  %s" % ("ok " if ok else "ERRO", "barra" if barrou else "passa", cmd))
print("\n%d casos, %d com erro" % (len(CASOS), falhas))
sys.exit(1 if falhas else 0)
