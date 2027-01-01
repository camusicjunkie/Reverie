#!/bin/sh
# Lists open issues that are ready to work: no open blocker, no assignee.
#
#   scripts/frontier.sh                 every open issue, lowest number first
#   scripts/frontier.sh --label L       only issues labelled L (e.g. ready-for-agent)
#   scripts/frontier.sh --map N         only open sub-issues of map issue N, in map order
#   scripts/frontier.sh --all           also show blocked and assigned issues
#
# Output is tab-separated: number, title, labels, assignees, open blockers.
# Needs only gh (filtering uses gh's built-in --jq; jq itself is not installed),
# and only its REST API: cloud sessions refuse GraphQL, which `gh issue` and
# `gh repo view` use.
set -e

label=""; map=""; all=""
while [ $# -gt 0 ]; do
    case "$1" in
        --label) label="$2"; shift 2 ;;
        --map) map="$2"; shift 2 ;;
        --all) all=1; shift ;;
        *) echo "usage: $0 [--label L] [--map N] [--all]" >&2; exit 2 ;;
    esac
done

# Prints every page of a REST list through a jq filter that yields one line per
# item. Pages are counted here because --paginate can stop silently after the
# first one in a cloud session.
list() {
    page=1
    while :; do
        batch=$(gh api --method GET "$1" -F per_page=100 -F page=$page --jq "\"size \(length)\", (.[] | $2)")
        printf '%s\n' "$batch" | sed '1d'
        [ "$(printf '%s\n' "$batch" | sed -n '1p')" = "size 100" ] || break
        page=$((page + 1))
    done
}

repo='repos/{owner}/{repo}'
tab=$(printf '\t')

# The REST issue list includes pull requests, so drop them. Each row starts with
# its count of open blockers, which the loop below replaces with their numbers.
filter='select(.state == "open" and (.pull_request | not))
  | [.issue_dependencies_summary.blocked_by, .number, .title,
     ([.labels[].name] | join(",")), ([.assignees[].login] | join(","))] | @tsv'

if [ -n "$map" ]; then
    rows=$(list "$repo/issues/$map/sub_issues" "$filter")
else
    rows=$(list "$repo/issues" "$filter")
    rows=$(printf '%s\n' "$rows" | sort -t "$tab" -n -k2,2)
fi

printf '%s\n' "$rows" | sed '/^$/d' | while IFS= read -r row; do
    count=${row%%"$tab"*}
    rest=${row#*"$tab"}
    number=${rest%%"$tab"*}
    assignees=${rest##*"$tab"}
    labels=${rest%"$tab"*}; labels=${labels##*"$tab"}

    if [ -n "$label" ]; then
        case ",$labels," in *",$label,"*) ;; *) continue ;; esac
    fi
    if [ -z "$all" ] && { [ "$count" != 0 ] || [ -n "$assignees" ]; }; then
        continue
    fi

    blockers=""
    if [ "$count" != 0 ]; then
        blockers=$(list "$repo/issues/$number/dependencies/blocked_by" \
            'select(.state == "open") | "#\(.number)"' | paste -sd, -)
    fi
    printf '%s\t%s\n' "$rest" "$blockers"
done
