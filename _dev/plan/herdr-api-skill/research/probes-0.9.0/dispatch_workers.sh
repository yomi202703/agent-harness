#!/bin/zsh
# grok-4.7 / effort high pinned at the dispatch site.
U=~/harness/agent-harness/_dev/plan/herdr-api-skill
W=$U/research/workers-0.9.0
export GROK_CLAUDE_SKILLS_ENABLED=false GROK_CLAUDE_HOOKS_ENABLED=false GROK_CLAUDE_AGENTS_ENABLED=false GROK_CLAUDE_MCPS_ENABLED=false GROK_CLAUDE_RULES_ENABLED=false
export GROK_CURSOR_SKILLS_ENABLED=false GROK_CURSOR_HOOKS_ENABLED=false GROK_CURSOR_AGENTS_ENABLED=false GROK_CURSOR_MCPS_ENABLED=false GROK_CURSOR_RULES_ENABLED=false
run() {
  name=$1
  brief=$2
  (
    perl -e 'alarm shift; exec @ARGV' 900 grok -p "$(cat "$brief")" \
      -m grok-4.7 --effort high \
      --tools "read_file,grep,list_dir,run_terminal_cmd" \
      --disallowed-tools Agent \
      --deny 'Bash(herdr server *)' --deny 'Bash(herdr update*)' \
      --deny 'Bash(herdr session stop*)' --deny 'Bash(git commit*)' --deny 'Bash(git push*)' \
      --cwd "$U" --output-format json \
      > "$W/$name.grok.json" 2> "$W/$name.grok.err"
    echo "exit=$?" > "$W/$name.grok.exit"
  ) &
  echo "started $name pid $!"
}
run skill-vs-report "$W/briefs/skill-vs-report.md"
run public-docs "$W/briefs/public-docs.md"
run surface "$W/briefs/surface.md"
echo "workers launched"
