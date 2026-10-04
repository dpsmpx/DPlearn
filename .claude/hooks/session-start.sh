#!/bin/bash
# ============================================================
# Хук начала сессии Claude Code: что делать сегодня и где
# незаконченная работа.
#
#   * план на сегодня — tools/dpl next --brief по данным learner/;
#   * ветки с коммитами, которых нет в main, свежие первыми: с них
#     продолжают, а не делают заново (тот же блок, что в Galdhold
#     и DPlang).
#
# Ничего не ставит и не пишет; любая ошибка — молча мимо: хук не
# должен мешать начать сессию.
# ============================================================
PROJ="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/../.." && pwd)}"

{
    python3 -X utf8 "$PROJ/tools/dpl" next --brief 2>&1 | head -12
} || true

{
    git -C "$PROJ" fetch -q origin 2>/dev/null || true
    echo "session-start: ветки с работой, не влитой в main (свежие первыми):"
    found=0
    while read -r ref; do
        n="$(git -C "$PROJ" rev-list --count "origin/main..$ref" 2>/dev/null || echo 0)"
        [ "$n" -gt 0 ] || continue
        found=1
        echo "  ${ref#origin/}: коммитов $n, последний — $(git -C "$PROJ" log -1 --format='%cr: %s' "$ref")"
    done < <(git -C "$PROJ" for-each-ref --sort=-committerdate --format='%(refname:short)' \
                 refs/remotes/origin 2>/dev/null | grep -v -e '^origin$' -e '^origin/HEAD$' -e '^origin/main$' | head -8)
    [ "$found" -eq 1 ] || echo "  нет"
} || true
exit 0
