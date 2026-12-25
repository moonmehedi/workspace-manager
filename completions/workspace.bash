# bash completion for `workspace`
_workspace() {
  local cur="${COMP_WORDS[COMP_CWORD]}" command="${COMP_WORDS[1]:-}" words=""
  local dir="${XDG_CONFIG_HOME:-$HOME/.config}/workspace-manager/workspaces" file
  if [[ $COMP_CWORD -eq 1 ]]; then
    words="close open save list show delete check"
  elif [[ "$cur" == -* ]]; then
    case "$command" in
      close|save) words="--dry-run --only" ;;
      open) words="--no-place" ;;
      show) words="--json" ;;
    esac
  elif [[ $COMP_CWORD -eq 2 && "$command" =~ ^(open|show|delete|close|save)$ ]]; then
    for file in "$dir"/*.json; do
      [[ -e "$file" ]] && file="${file##*/}" && words+=" ${file%.json}"
    done
  fi
  mapfile -t COMPREPLY < <(compgen -W "$words" -- "$cur")
}
complete -F _workspace workspace
