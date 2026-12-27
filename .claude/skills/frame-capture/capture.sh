#!/usr/bin/env bash
# Capture 10 consecutive frames and one second of video. See SKILL.md.
#
#   capture.sh --godot <project-dir> [--scene res://x.tscn] [--warmup 60] [-- game args]
#   capture.sh --video <clip> [--start <seconds>]
#   capture.sh --frames <dir of PNGs, in order>
#   common:    [--name <label>] [--fps 60] [--out <dir>]
set -euo pipefail

die() { echo "capture: $*" >&2; exit 1; }
MODE="" SRC="" SCENE="" NAME=capture FPS=60 WARMUP=60 START=0 OUT="" ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    --) shift; ARGS=("$@"); break ;;
    --*) [ $# -ge 2 ] || die "$1 needs a value" ;;
    *) die "unexpected argument: $1" ;;
  esac
  case "$1" in
    --godot|--video|--frames) [ -z "$MODE" ] || die "pick one of --godot, --video, --frames"
                              MODE="${1#--}"; SRC="$2" ;;
    --scene) SCENE="$2" ;;
    --name) NAME="$2" ;;
    --fps) FPS="$2" ;;
    --warmup) WARMUP="$2" ;;
    --start) START="$2" ;;
    --out) OUT="$2" ;;
    *) die "unknown option: $1" ;;
  esac
  shift 2
done
[ -n "$MODE" ] || die "need --godot, --video or --frames (see --help)"
[ -e "$SRC" ] || die "not found: $SRC"
[[ "$NAME" =~ ^[A-Za-z0-9._-]+$ ]] || die "--name: letters, digits, dot, dash and underscore only"
[[ "$FPS" =~ ^[0-9]+$ && "$FPS" -ge 10 ]] || die "--fps must be a whole number, 10 or more"
[[ "$WARMUP" =~ ^[0-9]+$ ]] || die "--warmup must be a whole number"
command -v ffmpeg >/dev/null || die "ffmpeg not found (brew install ffmpeg)"

if [ -z "$OUT" ]; then
  mkdir -p .ai/captures
  [ -f .ai/captures/.gitignore ] || echo '*' > .ai/captures/.gitignore
  OUT=".ai/captures/$(date +%Y%m%d-%H%M%S)-$NAME"
fi
[ ! -e "$OUT/frames" ] || die "already has a capture: $OUT"
mkdir -p "$OUT/frames"
OUT="$(cd "$OUT" && pwd)"
RAW="$(mktemp -d)"
trap 'rm -rf "$RAW"' EXIT
FF=(ffmpeg -hide_banner -loglevel error -nostdin -y)

case "$MODE" in
  godot)
    [ -f "$SRC/project.godot" ] || die "no project.godot in $SRC"
    GODOT="${GODOT:-godot}"
    command -v "$GODOT" >/dev/null || die "Godot not found: $GODOT (set GODOT=<path>)"
    cmd=("$GODOT" --path "$SRC" --write-movie "$RAW/f.png" --fixed-fps "$FPS" --disable-vsync
         --quit-after "$((WARMUP + FPS + 2))")
    [ -z "$SCENE" ] || cmd+=("$SCENE")
    [ ${#ARGS[@]} -eq 0 ] || cmd+=(-- "${ARGS[@]}")
    "${cmd[@]}" >"$OUT/godot.log" 2>&1 || { tail -20 "$OUT/godot.log" >&2; die "Godot failed; log: $OUT/godot.log"; }
    if grep -qE '^(SCRIPT )?ERROR' "$OUT/godot.log"; then echo "capture: Godot logged errors, see $OUT/godot.log" >&2; fi
    ;;
  video) WARMUP=0; "${FF[@]}" -ss "$START" -i "$SRC" -t 1 -fps_mode passthrough "$RAW/f%08d.png" ;;
  frames) WARMUP=0; SRC="$(cd "$SRC" && pwd)" ;;
esac

[ "$MODE" = frames ] && FROM="$SRC" || FROM="$RAW"
ALL=()
while IFS= read -r f; do ALL+=("$f"); done < <(find "$FROM" -maxdepth 1 -name '*.png' | sort)
total=${#ALL[@]}
[ "$total" -ge $((WARMUP + 10)) ] || die "only $total frames; need at least $((WARMUP + 10)) (did the game quit early, or is the clip too short?)"
count=$((total - WARMUP)); [ "$count" -le "$FPS" ] || count=$FPS

mkdir "$RAW/sec" "$RAW/spread"
for ((i = 0; i < count; i++)); do
  cp "${ALL[WARMUP + i]}" "$RAW/sec/$(printf %04d "$i").png"
done
for ((i = 0; i < 10; i++)); do
  cp "$RAW/sec/$(printf %04d "$i").png" "$OUT/frames/$(printf %02d $((i + 1))).png"
  cp "$RAW/sec/$(printf %04d $((i * (count - 1) / 9))).png" "$RAW/spread/$(printf %02d "$i").png"
done

tile="scale=640:-2,tile=5x2:padding=6:color=gray"
"${FF[@]}" -start_number 1 -i "$OUT/frames/%02d.png" -vf "$tile" -frames:v 1 "$OUT/sheet.png"
"${FF[@]}" -start_number 0 -i "$RAW/spread/%02d.png" -vf "$tile" -frames:v 1 "$OUT/second.png"
"${FF[@]}" -start_number 1 -i "$OUT/frames/%02d.png" \
  -vf "format=gbrp,tblend=all_mode=difference,lutrgb=r=clip(val*8\,0\,255):g=clip(val*8\,0\,255):b=clip(val*8\,0\,255),scale=640:-2,tile=3x3:padding=6:color=gray" \
  -frames:v 1 "$OUT/diff-sheet.png"
# A recorded clip may not run at --fps, so play its frames over the second they came from.
rate=$FPS; [ "$MODE" = video ] && rate=$count
"${FF[@]}" -framerate "$rate" -start_number 0 -i "$RAW/sec/%04d.png" \
  -vf "pad=ceil(iw/2)*2:ceil(ih/2)*2" -c:v libx264 -crf 12 -pix_fmt yuv420p "$OUT/clip.mp4"

echo "$OUT"
