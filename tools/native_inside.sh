#!/bin/bash
set -e
Xvfb :188 -nolisten tcp -screen 0 1440x940x24 -noreset -ac > xvfb.log 2>&1 &
sleep 1
/app/lceda-pro --help --no-sandbox > /project/checks/native/client-help.txt 2> /project/checks/native/client-stderr.log
/app/lceda-pro mode --help --no-sandbox > /project/checks/native/mode-help.txt 2>> /project/checks/native/client-stderr.log
/app/lceda-pro open --help --no-sandbox > /project/checks/native/open-help.txt 2>> /project/checks/native/client-stderr.log
/app/lceda-pro mode query --no-sandbox > /project/checks/native/mode.json 2>> /project/checks/native/client-stderr.log
python3 /project/tools/native_verify.py "$@"
