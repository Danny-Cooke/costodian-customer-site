#!/bin/bash
# Builds the converter on this machine and tries it on real files, with no AWS
# and no network.
#
#   images/converter/test-local.sh <folder of case files> <throwaway folder>
#
# Every file under the first folder that the portal cannot read as it is (an
# old Word, Excel or PowerPoint file, an OpenDocument file, an iPhone photo, or
# a .docx that is not one inside) is converted into the second folder, in the
# same folders it was found in. Nothing is written anywhere else, and the first
# folder is mounted read-only. Delete the second folder when done.
#
# Needs docker. Prints one line per file and a summary; results.csv in the
# throwaway folder holds the same.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source_dir="$(cd "$1" && pwd)"
mkdir -p "$2"
out_dir="$(cd "$2" && pwd)"
image="converter:local"

docker build --quiet --tag "$image" "$here" >/dev/null
echo "Image: $(docker image inspect "$image" --format '{{.Size}}' | awk '{printf "%.0f MB", $1/1048576}')"

results="$out_dir/results.csv"
echo "file,converted,made_or_reason,seconds,bytes_in,bytes_out" > "$results"
converted=0; refused=0

while IFS= read -r -d '' file; do
  relative="${file#"$source_dir"/}"
  folder="$(dirname "$relative")"
  mkdir -p "$out_dir/$folder"
  # No network, nothing writable but the throwaway folder, no extra privileges,
  # and the memory and time a function would have.
  answer=$(docker run --rm --network none --read-only --tmpfs /tmp:rw,size=2g \
    --cap-drop ALL --security-opt no-new-privileges --memory 3g --user "$(id -u):$(id -g)" \
    --volume "$source_dir:/in:ro" --volume "$out_dir/$folder:/out" \
    --entrypoint python "$image" app.py "/in/$relative" /out 2>/dev/null || echo '{"converted": false, "reason": "crashed"}')
  ok=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["converted"])' "$answer")
  what=$(python3 -c 'import json,sys; d=json.loads(sys.argv[1]); print(d.get("made") or d.get("reason"))' "$answer")
  secs=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("seconds",""))' "$answer")
  size_out=""; [ "$ok" = "True" ] && size_out=$(stat -c %s "$out_dir/$folder/$what") && converted=$((converted+1)) || refused=$((refused+1))
  printf '%s,%s,%s,%s,%s,%s\n' "\"$relative\"" "$ok" "\"$what\"" "$secs" "$(stat -c %s "$file")" "$size_out" >> "$results"
  printf '%-9s %6ss  %s\n' "$([ "$ok" = "True" ] && echo converted || echo "$what")" "$secs" "$relative"
done < <(find "$source_dir" -type f \( -iname '*.doc' -o -iname '*.dot' -o -iname '*.rtf' -o -iname '*.odt' -o -iname '*.ods' -o -iname '*.odp' \
          -o -iname '*.xls' -o -iname '*.ppt' -o -iname '*.pptx' -o -iname '*.heic' -o -iname '*.heif' -o -iname '*.docx' \) -print0)

echo
echo "Converted $converted. Not converted $refused (a real .docx is refused as already modern, which is right)."
echo "Everything written is under $out_dir. Delete that folder to remove it all."
