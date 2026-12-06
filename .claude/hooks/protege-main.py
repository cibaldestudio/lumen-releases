#!/usr/bin/env python3
"""Hook PreToolUse dos repositórios da cibalde: ninguém faz merge nem push na branch principal, e casa/ não entra no git.

Regra da casa: toda mudança vai por PR, e o merge é feito por uma pessoa. Este hook barra, antes de rodar:
  - gh pr merge (e o merge pela API do GitHub);
  - git merge com a branch principal em uso;
  - git push que escreve na branch principal (main, master, a padrão do
    GitHub e as de .claude/hooks/branches-protegidas.txt) (por nome, HEAD:main, --all, --mirror,
    ou push sem destino estando na main);
  - git add forçado (-f) de qualquer coisa dentro de casa/.

Todo o resto passa: push em qualquer outra branch, commits, e a biblioteca subindo livros,
fichas e skills (biblioteca/, .claude/skills/) por PR. O hook não olha o conteúdo do que sobe.

Entrada: o JSON do Claude Code na entrada padrão. Saída: JSON com permissionDecision "deny"
e o motivo, ou nada (deixa seguir). Teste: python3 .claude/hooks/teste-protege-main.py
"""
import json
import re
import shlex
import pathlib
import subprocess
import sys

PROTEGIDAS = {"main", "master"}
LISTA_EXTRA = pathlib.Path(__file__).with_name("branches-protegidas.txt")  # uma branch por linha, opcional
MOTIVO_PR = "Na branch principal só entra por PR, e o merge é feito por uma pessoa depois da revisão. Faça push numa branch própria e abra um PR."


def negar(motivo):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": motivo}}, ensure_ascii=False))
    sys.exit(0)


def branch_atual(pasta):
    try:
        r = subprocess.run(["git", "-C", pasta or ".", "symbolic-ref", "--short", "-q", "HEAD"],
                           capture_output=True, text=True, timeout=5)
        return r.stdout.strip()
    except Exception:
        return ""


def protegidas(pasta):
    """main, master, a branch padrão do remoto (origin/HEAD) e as da lista extra deste repositório."""
    nomes = set(PROTEGIDAS)
    try:
        r = subprocess.run(["git", "-C", pasta or ".", "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD"],
                           capture_output=True, text=True, timeout=5)
        if r.stdout.strip():
            nomes.add(r.stdout.strip().split("/", 1)[-1])
    except Exception:
        pass
    if LISTA_EXTRA.exists():
        nomes |= {l.strip() for l in LISTA_EXTRA.read_text(encoding="utf8").splitlines() if l.strip() and not l.startswith("#")}
    return nomes


def trechos(comando):
    """Divide a linha em comandos simples (;, &&, ||, |, quebra de linha)."""
    for parte in re.split(r"&&|\|\||[;|\n]", comando):
        parte = parte.strip()
        if not parte:
            continue
        try:
            yield shlex.split(parte)
        except ValueError:
            yield parte.split()


def git_sub(t):
    """Para ['git', '-C', 'x', 'push', ...] devolve ('push', args, pasta)."""
    i, pasta = 1, None
    while i < len(t) and t[i].startswith("-"):
        if t[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") and i + 1 < len(t):
            if t[i] == "-C":
                pasta = t[i + 1]
            i += 2
        else:
            i += 1
    return (t[i] if i < len(t) else ""), t[i + 1:], pasta


def destino(refspec):
    ref = refspec.lstrip("+")
    ref = ref.split(":", 1)[1] if ":" in ref else ref
    return re.sub(r"^refs/heads/", "", ref)


def checar(t, cwd):
    if not t:
        return
    base = t[0].rsplit("/", 1)[-1]
    if base in ("env", "command", "nohup", "time") and len(t) > 1:
        return checar(t[1:], cwd)
    if base == "gh":
        if len(t) >= 3 and t[1] == "pr" and t[2] == "merge":
            negar("gh pr merge está bloqueado. " + MOTIVO_PR)
        if len(t) >= 2 and t[1] == "api" and any(re.search(r"/pulls/\d+/merge\b", x) for x in t):
            negar("Merge pela API do GitHub está bloqueado. " + MOTIVO_PR)
        return
    if base != "git":
        return
    sub, args, pasta = git_sub(t)
    pasta = pasta or cwd
    prot = protegidas(pasta)
    if sub == "merge" and branch_atual(pasta) in prot and not {"--abort", "--quit"} & set(args):
        negar("git merge com a main em uso está bloqueado. " + MOTIVO_PR)
    if sub == "push":
        if {"--all", "--mirror"} & set(args):
            negar("git push --all ou --mirror escreveria na main. " + MOTIVO_PR)
        pos = [a for a in args if not a.startswith("-")]
        refs = pos[1:]  # o primeiro é o remoto
        if any(destino(r) in prot for r in refs):
            negar("git push na main está bloqueado. " + MOTIVO_PR)
        if not refs and branch_atual(pasta) in prot:
            negar("Você está na main: git push sem destino escreveria nela. " + MOTIVO_PR)
    if sub == "add" and {"-f", "--force"} & set(args):
        if any(re.search(r"(^|/)casa(/|$)", a) for a in args if not a.startswith("-")):
            negar("A pasta casa/ nunca vai para o repositório.")


def main():
    try:
        dados = json.load(sys.stdin)
    except Exception:
        return
    comando = (dados.get("tool_input") or {}).get("command") or ""
    if not isinstance(comando, str) or not comando:
        return
    if re.search(r"\bgh\s+pr\s+merge\b", comando):  # vale mesmo se a análise abaixo falhar
        negar("gh pr merge está bloqueado. " + MOTIVO_PR)
    for t in trechos(comando):
        checar(t, dados.get("cwd"))


if __name__ == "__main__":
    main()
