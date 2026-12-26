#!/usr/bin/env bash
# Write the Debian 13 amd64 netinst ISO to an external USB drive (macOS only).
# Usage: ./scripts/make-debian-usb.sh [path-to-iso]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ISO_NAME="debian-13.8.0-amd64-netinst.iso"
DEFAULT_ISO="$ROOT/private/downloads/$ISO_NAME"
ISO_URL="https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/$ISO_NAME"
# "current" moves on with each point release; the archive keeps old ones.
ARCHIVE_URL="https://cdimage.debian.org/cdimage/archive/13.8.0/amd64/iso-cd/$ISO_NAME"
ISO_SHA512="825d85a068532854f81c2d99a1890d8dfa969beeafd2ace976d86fb22ca5a3b0e4012f8b681682e668db3b883bd5f4e3dcdbdb2685f945a27aef0230558eaadb"

die() { echo "Error: $*" >&2; exit 1; }
sha512_of() { shasum -a 512 "$1" | awk '{print $1}'; }

[[ "$(uname -s)" == "Darwin" ]] || die "this script only runs on macOS."
[[ $# -le 1 ]] || die "usage: $0 [path-to-iso]"

ISO="${1:-$DEFAULT_ISO}"

if [[ $# -eq 0 && ! -f "$ISO" ]]; then
  echo "Default ISO not found: $ISO"
  echo "Source: $ISO_URL"
  read -r -p "Download it now? [y/N] " answer
  [[ "$answer" == [yY] ]] || die "no ISO to write."
  mkdir -p "$(dirname "$ISO")"
  curl -fL --retry 3 -o "$ISO.part" "$ISO_URL" ||
    curl -fL --retry 3 -o "$ISO.part" "$ARCHIVE_URL" ||
    die "download failed."
  [[ "$(sha512_of "$ISO.part")" == "$ISO_SHA512" ]] ||
    die "SHA-512 mismatch on download; inspect or delete $ISO.part"
  mv "$ISO.part" "$ISO"
fi

[[ -f "$ISO" && -r "$ISO" ]] || die "ISO not readable: $ISO"

echo "Computing SHA-512 of $ISO ..."
ACTUAL_SHA512="$(sha512_of "$ISO")"
if [[ $# -eq 0 ]]; then
  [[ "$ACTUAL_SHA512" == "$ISO_SHA512" ]] || die "SHA-512 mismatch; delete $ISO and download it again."
  echo "SHA-512 verified (official Debian 13.8.0 netinst)."
else
  echo "Custom ISO. Compare this SHA-512 with the publisher's SHA512SUMS:"
  echo "  $ACTUAL_SHA512"
fi

echo
echo "External physical disks:"
EXTERNAL="$(diskutil list external physical)"
[[ -n "$EXTERNAL" ]] || die "no external physical disk found. Plug in the USB drive and retry."
echo "$EXTERNAL"
echo

read -r -p "Disk identifier to ERASE (e.g. disk4): " DISK
[[ "$DISK" =~ ^disk[1-9][0-9]*$ ]] || die "invalid identifier '$DISK' (expected diskN, never disk0)."
grep -q "^/dev/$DISK " <<<"$EXTERNAL" || die "/dev/$DISK is not in the external physical list."

INFO="$(diskutil info "/dev/$DISK")"
field() {
  awk -v key="$1" '{
    name = $0; sub(/:.*/, "", name); sub(/^[ \t]+/, "", name)
    if (name == key) { sub(/^[^:]*:[ \t]*/, ""); print; exit }
  }' <<<"$INFO"
}

[[ "$(field "Device Location")" == *External* ]] || die "/dev/$DISK is not an external device."
[[ "$(field "Virtual")" != Yes* ]] || die "/dev/$DISK is virtual (disk image or synthesized volume)."
[[ "$(field "Whole")" == Yes* ]] || die "/dev/$DISK is not a whole disk."
[[ "$(field "Protocol")" != "Disk Image" ]] || die "/dev/$DISK is a disk image."

DISK_BYTES="$(field "Disk Size" | sed -n 's/.*(\([0-9][0-9]*\) Bytes).*/\1/p')"
ISO_BYTES="$(stat -f %z "$ISO")"
if [[ -n "$DISK_BYTES" ]]; then
  (( DISK_BYTES >= ISO_BYTES )) || die "drive is smaller than the ISO."
fi

echo
echo "  Device:     /dev/$DISK"
echo "  Media Name: $(field "Device / Media Name")"
echo "  Size:       $(field "Disk Size")"
echo "  Protocol:   $(field "Protocol")"
echo
echo "EVERYTHING on this drive will be destroyed."
read -r -p "Type 'FLASH $DISK' to continue: " confirm
[[ "$confirm" == "FLASH $DISK" ]] || die "confirmation did not match; nothing was written."

diskutil unmountDisk "/dev/$DISK"
echo "Writing (sudo may ask for your macOS password) ..."
sudo dd if="$ISO" of="/dev/r$DISK" bs=4m status=progress
sync
diskutil eject "/dev/$DISK"
echo "Done. Remove the USB drive and boot the PC from it (UEFI entry)."
