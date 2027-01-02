#!/bin/bash
#
# Downloads the Noto Sans faces compose.py looks for into its cache folder. They are variable
# fonts: one file covers both the 700 headline and the 400 supporting text.
#
#   ./fetch_fonts.sh                  # Noto Sans JP, the typeface touyou.dev uses
#   ./fetch_fonts.sh ko zh-Hant       # the faces for these languages

set -euo pipefail

DEST="${HOME}/.cache/store-screenshot-composer"
mkdir -p "$DEST"

for locale in "${@:-ja}"; do
  case "$locale" in
    ko)                                   file="NotoSansKR[wght].ttf" ;;
    zh-Hans)                              file="NotoSansSC[wght].ttf" ;;
    zh-Hant)                              file="NotoSansTC[wght].ttf" ;;
    th)                                   file="NotoSansThai[wdth,wght].ttf" ;;
    pl|cs|sk|hu|ro|hr|tr|vi|ru|uk|el)     file="NotoSans[wdth,wght].ttf" ;;
    ja|en|es|fr|de|it|pt|pt-*|nl|sv|da|no|fi) file="NotoSansJP[wght].ttf" ;;
    *) echo "no font is known for $locale: set fonts.$locale in the config" >&2; exit 1 ;;
  esac
  if [ -s "$DEST/$file" ]; then
    echo "already there: $DEST/$file"
    continue
  fi
  folder=$(echo "${file%%[*}" | tr '[:upper:]' '[:lower:]')
  encoded=$(echo "$file" | sed 's/\[/%5B/; s/\]/%5D/; s/,/%2C/')
  curl -fsSL -o "$DEST/$file.part" "https://raw.githubusercontent.com/google/fonts/main/ofl/$folder/$encoded"
  mv "$DEST/$file.part" "$DEST/$file"
  echo "saved: $DEST/$file"
done
