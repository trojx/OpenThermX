#!/bin/bash
set -e
v5_root=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$v5_root/checks/native/runtime"
exec bwrap --unshare-all --die-with-parent --clearenv \
 --ro-bind /usr /usr --ro-bind /bin /bin --ro-bind /lib /lib --ro-bind /lib64 /lib64 \
 --ro-bind /etc/fonts /etc/fonts --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
 --ro-bind /etc/passwd /etc/passwd --ro-bind /etc/group /etc/group --ro-bind /etc/localtime /etc/localtime \
 --ro-bind /tmp/ot-fps/lceda-pro /app --ro-bind /tmp/ot-fps/sys /tools \
 --ro-bind /tmp/ot-kicad/sys/usr/lib/x86_64-linux-gnu /lib_extra \
 --bind "$v5_root" /project --bind "$v5_root/checks/native/runtime" /work --chdir /work \
 --tmpfs /tmp --tmpfs /run --dev /dev --proc /proc \
 --setenv HOME /work --setenv PATH /tools/usr/bin:/app:/usr/local/python3.12.15/bin:/bin:/usr/bin \
 --setenv DISPLAY :188 --setenv LC_ALL C.UTF-8 --setenv USER root --setenv SHELL /bin/bash \
 --setenv LD_LIBRARY_PATH /tools/usr/lib/x86_64-linux-gnu:/tools/lib/x86_64-linux-gnu:/lib_extra \
 -- /bin/bash /project/tools/native_inside.sh "$@"
