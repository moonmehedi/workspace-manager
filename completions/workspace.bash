# bash completion for `workspace`
_workspace() {
  local cur="${COMP_WORDS[COMP_CWORD]}" prev="${COMP_WORDS[COMP_CWORD-1]}"
  if [[ $COMP_CWORD -eq 1 ]]; then
    COMPREPLY=($(compgen -W "close open save list show delete check" -- "$cur"))
  elif [[ "$prev" =~ ^(open|show|delete|close|save)$ ]]; then
    local dir="$HOME/.config/workspace-manager/workspaces" names=""
    [[ -d "$dir" ]] && names=$(cd "$dir" && ls *.json 2>/dev/null | sed 's/\.json$//')
    COMPREPLY=($(compgen -W "$names" -- "$cur"))
  fi
}
complete -F _workspace workspace
